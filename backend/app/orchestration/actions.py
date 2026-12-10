"""Park team proposals and settle approved local effects atomically."""

import json

from app.models import InboundEvent
from app.agents.profiles import soul_store
from app.orchestration.contracts import ProposedAction
from app.runtime.approval_store import ApprovalStore, now
from app.storage.connection import connection
from app.tools.builtins.notes_reminders import create_approved_team_note


POLICY = "team-actions-v1"
TOOL = "notes_reminders_create"


class TeamActions:
    def __init__(self, team):
        self.team = team
        self.approvals = ApprovalStore(team.store.db_path)

    def _allowed(self):
        profile = soul_store.get_agent("poseidon")
        if not profile or not profile.get("enabled", True):
            return False
        services = self.team.runtime.services
        return any(schema["function"]["name"] == TOOL for schema in services.tools.schemas_for_agent("poseidon"))

    def park(self, root_id, reply, status):
        root = self.team.store.root(root_id)
        event = InboundEvent.model_validate_json(root["event_json"])
        ids = []
        for task in self.team.store.children(root_id):
            if task["agent_id"] != "planner" or not task["result_json"]:
                continue
            result = self.team._delivery(task).result
            for index, proposal in enumerate(result.proposed_actions):
                if not self._allowed():
                    continue
                kind = "note" if proposal.kind == "record_decision" else "reminder"
                call = {"id": f'{task["id"]}:{index}', "name": TOOL,
                        "arguments": {"kind": kind, **proposal.arguments}}
                parked = self.approvals.park(root_id, call, {
                    "conversation_key": event.conversation_key.model_dump(),
                    "policy_decision": {"policy_version": POLICY},
                })
                ids.append(parked["id"])
        if not ids:
            return False
        with self.team.store._write() as conn:
            changed = conn.execute(
                "UPDATE team_runs SET status='awaiting_approval', result_json=? "
                "WHERE id=? AND status IN ('queued','running') AND deadline>?",
                (json.dumps({"reply": reply, "completion_status": status,
                             "approval_ids": ids, "receipts": {}}), root_id, self.team.store.clock()),
            ).rowcount
        return bool(changed)

    def _pending(self, conn, root_id):
        return conn.execute(
            "SELECT * FROM approvals WHERE run_id=? AND policy_version=? AND status='pending' "
            "AND expires_at>? ORDER BY created_at,approval_id", (root_id, POLICY, now().isoformat()),
        ).fetchall()

    def snapshot(self, root_id):
        with self.team.store._write() as conn:
            root = self.team.store._get(conn, "team_runs", root_id)
            payload = json.loads(root["result_json"]) if root["result_json"] else {}
            pending = self._pending(conn, root_id) if root["status"] == "awaiting_approval" else []
            if root["status"] == "awaiting_approval" and not pending:
                root["status"] = payload["completion_status"]
                conn.execute("UPDATE team_runs SET status=? WHERE id=?", (root["status"], root_id))
            return root, self.approvals.public(dict(pending[0])) if pending else None, payload.get("receipts", {})

    def is_team_approval(self, approval_id):
        with connection(self.team.store.db_path) as conn:
            return conn.execute("SELECT 1 FROM approvals WHERE approval_id=? AND policy_version=?",
                                (approval_id, POLICY)).fetchone() is not None

    def resolve(self, approval_id, owner_id, decision):
        with self.team.store._write() as conn:
            row = conn.execute("SELECT * FROM approvals WHERE approval_id=? AND policy_version=?",
                               (approval_id, POLICY)).fetchone()
            if row is None or row["owner_id"] != owner_id:
                raise KeyError("Approval request not found")
            root = self.team.store._get(conn, "team_runs", row["run_id"])
            payload = json.loads(root["result_json"]) if root["result_json"] else {}
            if root["owner_id"] != owner_id or approval_id not in payload.get("approval_ids", []):
                raise KeyError("Approval request not found")
            receipts = payload["receipts"]
            if approval_id in receipts:
                if receipts[approval_id]["decision"] != decision:
                    raise ValueError("Approval already resolved.")
                return {"run_id": root["id"], "receipt": receipts[approval_id]}
            if root["status"] != "awaiting_approval" or row["status"] != "pending":
                raise ValueError("Approval is no longer pending.")
            args = json.loads(row["canonical_arguments_json"])
            kind = args.pop("kind")
            proposal = ProposedAction(kind={"note": "record_decision", "reminder": "create_reminder"}[kind],
                                      arguments=args)
            event = InboundEvent.model_validate_json(root["event_json"])
            call = {"id": row["tool_call_id"], "name": TOOL, "arguments": {"kind": kind, **proposal.arguments}}
            self.approvals.validate(row, owner_id, call, event.conversation_key.model_dump(), policy_version=POLICY)
            receipt = {"approval_id": approval_id, "decision": decision}
            if decision == "approved":
                if conn.execute("SELECT paused FROM guardrail_state WHERE id=1").fetchone()[0]:
                    raise ValueError("Tool execution is paused.")
                if not self._allowed() or self.team.evidence_changed(root["id"]):
                    raise ValueError("Permissions or supporting evidence changed.")
                receipt["effect"] = create_approved_team_note(
                    conn, owner_id, approval_id, kind, proposal.arguments["text"], proposal.arguments.get("due_at"),
                )
            timestamp = now().isoformat()
            conn.execute("UPDATE approvals SET status=?,resolved_at=?,consumed_at=? WHERE approval_id=?",
                         ("consumed" if decision == "approved" else "denied", timestamp,
                          timestamp if decision == "approved" else None, approval_id))
            receipts[approval_id] = receipt
            status = "awaiting_approval" if self._pending(conn, root["id"]) else payload["completion_status"]
            conn.execute("UPDATE team_runs SET status=?,result_json=? WHERE id=?",
                         (status, json.dumps(payload), root["id"]))
            return {"run_id": root["id"], "receipt": receipt}
