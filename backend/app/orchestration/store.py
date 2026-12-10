"""SQLite admission, claims, budgets, and results for internal team tasks."""

from contextlib import contextmanager
import hashlib
import json
import time
from uuid import uuid4

from app.storage.connection import connection


TERMINAL = {"completed", "partial", "failed", "timed_out", "cancelled"}
LIMITS = {"model_calls": (4, 12), "tool_calls": (6, 20)}
MAX_TASKS = 4
RUN_SECONDS = 300
LEASE_SECONDS = 90  # Longer than the worker's 75-second ceiling.


class TaskConflict(ValueError):
    pass


class TaskStopped(Exception):
    def __init__(self, status: str, code: str):
        super().__init__(code)
        self.status = status
        self.code = code


def _serialize(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _digest(value):
    return hashlib.sha256(_serialize(value).encode()).hexdigest()


def agent_has_active_tasks(db_path, agent_id):
    if not db_path.is_file():
        return False
    with connection(db_path) as conn:
        return bool(conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='team_tasks'"
        ).fetchone() and conn.execute(
            "SELECT 1 FROM team_tasks WHERE agent_id=? AND status IN ('queued','running') LIMIT 1",
            (agent_id,),
        ).fetchone())


class TeamStore:
    def __init__(self, db_path, *, clock=time.time):
        self.db_path = db_path
        self.clock = clock

    @contextmanager
    def _write(self):
        with connection(self.db_path) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            yield conn

    @staticmethod
    def _get(conn, table, ident):
        row = conn.execute(f"SELECT * FROM {table} WHERE id=?", (ident,)).fetchone()
        if row is None:
            raise KeyError(ident)
        return dict(row)

    def root(self, root_id):
        with connection(self.db_path) as conn:
            return self._get(conn, "team_runs", root_id)

    def task(self, task_id):
        with connection(self.db_path) as conn:
            return self._get(conn, "team_tasks", task_id)

    def children(self, root_id):
        with connection(self.db_path) as conn:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM team_tasks WHERE root_id=? ORDER BY rowid", (root_id,))]

    def unfinished(self):
        with connection(self.db_path) as conn:
            return [row["id"] for row in conn.execute(
                "SELECT id FROM team_runs WHERE status IN ('queued','running','cancel_requested','awaiting_approval')")]

    def reserve_root(self, root_id, kind):
        with self._write() as conn:
            root = self._get(conn, "team_runs", root_id)
            if root["status"] in TERMINAL | {"cancel_requested"} or self.clock() >= root["deadline"]:
                raise TaskStopped("failed", "team_stopped")
            if root[kind] >= LIMITS[kind][1]:
                raise TaskStopped("failed", "team_budget_exhausted")
            conn.execute(f"UPDATE team_runs SET status='running',{kind}={kind}+1 WHERE id=?", (root_id,))

    def expire_root(self, root_id):
        with self._write() as conn:
            root = self._get(conn, "team_runs", root_id)
            if self.clock() < root["deadline"] or root["status"] in TERMINAL:
                return
            conn.execute("UPDATE team_tasks SET status='timed_out',finished_at=?,lease_token=NULL,lease_until=NULL "
                         "WHERE root_id=? AND status IN ('queued','running')", (self.clock(), root_id))
            conn.execute("UPDATE team_runs SET status='timed_out' WHERE id=?", (root_id,))

    def admit(self, event, request_id, *, source_ids=None):
        data = event.model_dump(mode="json")
        normalized_sources = sorted(set(source_ids)) if source_ids is not None else None
        payload = {key: val for key, val in data.items() if key != "timestamp"}
        digest = _digest(payload if normalized_sources is None else {**payload, "source_ids": normalized_sources})
        with self._write() as conn:
            previous = conn.execute(
                "SELECT id,input_hash FROM team_runs WHERE owner_id=? AND request_id=?",
                (event.user_id, request_id),
            ).fetchone()
            if previous:
                if previous["input_hash"] != digest:
                    raise TaskConflict("The request ID already belongs to different input.")
                return previous["id"]
            active = conn.execute(
                "SELECT 1 FROM team_runs WHERE owner_id=? AND thread_id=? "
                "AND (status='awaiting_approval' OR "
                "(status IN ('queued','running','cancel_requested') AND deadline>?)) LIMIT 1",
                (event.user_id, event.channel_thread_id, self.clock()),
            ).fetchone()
            if active:
                raise TaskConflict("This conversation already has an active team run.")
            root_id = str(uuid4())
            conn.execute(
                "INSERT INTO team_runs(id,owner_id,request_id,thread_id,input_hash,event_json,deadline,source_ids_json) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (root_id, event.user_id, request_id, event.channel_thread_id, digest,
                 _serialize(data), self.clock() + RUN_SECONDS,
                 _serialize(normalized_sources) if normalized_sources is not None else None),
            )
            return root_id

    def queue(self, root_id, call_id, request, snapshot):
        digest = _digest(request)
        with self._write() as conn:
            root = self._get(conn, "team_runs", root_id)
            previous = conn.execute(
                "SELECT id,input_hash FROM team_tasks WHERE parent_run_id=? AND call_id=?",
                (root_id, call_id),
            ).fetchone()
            if previous:
                if previous["input_hash"] != digest:
                    raise TaskConflict("The delegation call ID already belongs to different input.")
                return previous["id"]
            if root["status"] in TERMINAL | {"cancel_requested"} or self.clock() >= root["deadline"]:
                raise TaskConflict("This run cannot queue more work.")
            if not snapshot:
                raise TaskConflict("The worker profile is unavailable.")
            dependencies = request.get("dependency_ids", [])
            if snapshot["agent_id"] == "planner":
                if not dependencies:
                    raise TaskConflict("Planner requires completed Knowledge findings.")
                for dependency_id in dependencies:
                    dependency = conn.execute(
                        "SELECT 1 FROM team_tasks WHERE id=? AND root_id=? AND agent_id='knowledge' AND status='completed'",
                        (dependency_id, root_id),
                    ).fetchone()
                    if not dependency:
                        raise TaskConflict("Planner dependency must be completed Knowledge work in the same run.")
            count = conn.execute("SELECT count(*) FROM team_tasks WHERE root_id=?", (root_id,)).fetchone()[0]
            if count >= MAX_TASKS:
                raise TaskConflict("The delegation limit has been reached.")
            task_id = f"worker-{uuid4()}"
            conn.execute(
                "INSERT INTO team_tasks(id,root_id,parent_run_id,call_id,checkpoint_id,input_hash,request_json,agent_id,scope_json,dependencies_json) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (task_id, root_id, root_id, call_id, task_id, digest, _serialize(request),
                 snapshot["agent_id"], _serialize(snapshot), _serialize(dependencies)),
            )
            return task_id

    @staticmethod
    def _settle_root(conn, root):
        active = conn.execute(
            "SELECT 1 FROM team_tasks WHERE root_id=? AND status='running'", (root["id"],)
        ).fetchone()
        if root["status"] == "cancel_requested" and not active:
            conn.execute("UPDATE team_runs SET status='cancelled' WHERE id=?", (root["id"],))
            return "cancelled"
        return root["status"]

    def claim(self, task_id):
        with self._write() as conn:
            task = self._get(conn, "team_tasks", task_id)
            if task["status"] in TERMINAL:
                return task, None
            root = self._get(conn, "team_runs", task["root_id"])
            now = self.clock()
            active = conn.execute(
                "SELECT id,lease_until FROM team_tasks WHERE root_id=? AND status='running'", (root["id"],)
            ).fetchone()
            if root["status"] in {"cancel_requested", "cancelled"} or now >= root["deadline"]:
                status = "cancelled" if root["status"] in {"cancel_requested", "cancelled"} else "timed_out"
                conn.execute("UPDATE team_tasks SET status=?,finished_at=?,lease_token=NULL,lease_until=NULL "
                             "WHERE root_id=? AND (status='queued' OR (status='running' AND lease_until<=?))",
                             (status, now, root["id"], now))
                if status == "timed_out":
                    conn.execute("UPDATE team_runs SET status=? WHERE id=?", (status, root["id"]))
                else:
                    self._settle_root(conn, root)
                return self._get(conn, "team_tasks", task_id), None
            if active and (active["id"] != task_id or active["lease_until"] > now):
                raise TaskConflict("A worker is already active. Resume the interrupted worker first.")
            token = uuid4().hex
            conn.execute("UPDATE team_tasks SET status='running',lease_token=?,lease_until=?,"
                         "started_at=COALESCE(started_at,?) WHERE id=?",
                         (token, now + LEASE_SECONDS, now, task_id))
            conn.execute("UPDATE team_runs SET status='running' WHERE id=?", (root["id"],))
            return self._get(conn, "team_tasks", task_id), token

    def reserve(self, task_id, token, kind):
        child_limit, root_limit = LIMITS[kind]
        with self._write() as conn:
            task = self._get(conn, "team_tasks", task_id)
            root = self._get(conn, "team_runs", task["root_id"])
            now = self.clock()
            if task["lease_token"] != token or task["status"] != "running" or now >= task["lease_until"]:
                raise TaskConflict("The worker claim has expired.")
            if root["status"] in {"cancel_requested", "cancelled"}:
                raise TaskStopped("cancelled", "worker_cancelled")
            if now >= root["deadline"]:
                raise TaskStopped("timed_out", "worker_timeout")
            if task[kind] >= child_limit or root[kind] >= root_limit:
                raise TaskStopped("failed", "worker_limit")
            conn.execute(f"UPDATE team_tasks SET {kind}={kind}+1 WHERE id=?", (task_id,))
            conn.execute(f"UPDATE team_runs SET {kind}={kind}+1 WHERE id=?", (root["id"],))

    def finish(self, task_id, token, status, result):
        with self._write() as conn:
            task = self._get(conn, "team_tasks", task_id)
            if task["lease_token"] != token or task["status"] != "running":
                return task
            root = self._get(conn, "team_runs", task["root_id"])
            now = self.clock()
            if root["status"] in {"cancel_requested", "cancelled"}:
                status, result = "cancelled", None
            elif now >= root["deadline"]:
                status, result = "timed_out", None
                conn.execute("UPDATE team_runs SET status='timed_out' WHERE id=?", (root["id"],))
                conn.execute("UPDATE team_tasks SET status='timed_out',finished_at=? WHERE root_id=? AND status='queued'",
                             (now, root["id"]))
            elif now >= task["lease_until"]:
                raise TaskConflict("The worker claim has expired.")
            conn.execute(
                "UPDATE team_tasks SET status=?,result_json=?,finished_at=?,lease_token=NULL,lease_until=NULL WHERE id=?",
                (status, _serialize(result) if result is not None else None, now, task_id),
            )
            self._settle_root(conn, root)
            return self._get(conn, "team_tasks", task_id)

    def finish_root(self, root_id, status, result):
        if status not in {"completed", "partial", "failed"}:
            raise ValueError("Expected a completed, partial, or failed root outcome.")
        with self._write() as conn:
            root = self._get(conn, "team_runs", root_id)
            if root["status"] in TERMINAL:
                return root
            if root["status"] == "cancel_requested" or conn.execute(
                "SELECT 1 FROM team_tasks WHERE root_id=? AND status IN ('queued','running')",
                (root_id,),
            ).fetchone():
                raise TaskConflict("The root still has unsettled work.")
            if self.clock() >= root["deadline"]:
                status, result = "timed_out", None
            conn.execute("UPDATE team_runs SET status=?,result_json=? WHERE id=?",
                         (status, _serialize(result) if result is not None else None, root_id))
            return self._get(conn, "team_runs", root_id)

    def cancel(self, root_id):
        with self._write() as conn:
            root = self._get(conn, "team_runs", root_id)
            if root["status"] in TERMINAL:
                return root["status"]
            root["status"] = "cancel_requested"
            conn.execute("UPDATE team_runs SET status='cancel_requested' WHERE id=?", (root_id,))
            now = self.clock()
            conn.execute("UPDATE team_tasks SET status='cancelled',finished_at=?,lease_token=NULL,lease_until=NULL "
                         "WHERE root_id=? AND (status='queued' OR (status='running' AND lease_until<=?))",
                         (now, root_id, now))
            return self._settle_root(conn, root)
