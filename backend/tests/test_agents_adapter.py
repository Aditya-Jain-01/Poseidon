"""Integration tests for Agents & Trajectory API endpoints."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient

from app.main import app
from app.agents.profiles import SoulStore
import app.api.agents as agents_adapter_module
from app.runtime.trajectory import trajectory_store


class TestAgentsAdapterAPI(unittest.TestCase):
    """Test suite for agent management, LLM settings, and trajectory REST endpoints."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.agents_dir = Path(self.tmpdir.name) / "agents"
        self.agents_dir.mkdir(parents=True, exist_ok=True)

        # Seed prebuilt souls
        for pid, name in [("poseidon", "Poseidon"), ("nereus", "Nereus"), ("kraken", "Kraken")]:
            soul_file = self.agents_dir / f"{pid}.soul.md"
            soul_file.write_text(
                f"---\ndisplay_name: {name}\navatar: {name[0]}\nrole: Test Role\nis_prebuilt: true\n---\n# {name}\n\nPersona",
                encoding="utf-8",
            )

        self.soul_store = SoulStore()
        # Patch soul_store in agents_adapter
        self._orig_soul = agents_adapter_module.soul_store
        agents_adapter_module.soul_store = self.soul_store

        self._patcher = patch("app.agents.profiles._get_agents_dir", return_value=self.agents_dir)
        self._patcher.start()

        self.tmp_config = Path(self.tmpdir.name) / "llm_config.json"
        from app.agents.providers import llm_provider
        self._orig_llm_config_path = llm_provider._config_path
        self._orig_agent_overrides = {k: dict(v) for k, v in llm_provider._agent_overrides.items()}
        llm_provider._config_path = self.tmp_config

        self.client = TestClient(app, client=('127.0.0.1', 50000))

    def tearDown(self):
        from app.agents.providers import llm_provider
        llm_provider._config_path = self._orig_llm_config_path
        llm_provider._agent_overrides = self._orig_agent_overrides
        self._patcher.stop()
        agents_adapter_module.soul_store = self._orig_soul
        self.tmpdir.cleanup()

    def test_list_agents(self):
        res = self.client.get("/agents")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertGreaterEqual(len(data), 3)
        ids = [a["id"] for a in data]
        self.assertIn("poseidon", ids)
        self.assertIn("nereus", ids)
        self.assertIn("kraken", ids)

    def test_get_agent_success_and_404(self):
        res = self.client.get("/agents/poseidon")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["display_name"], "Poseidon")

        res404 = self.client.get("/agents/nonexistent_agent")
        self.assertEqual(res404.status_code, 404)

    def test_create_and_delete_custom_agent(self):
        payload = {
            "display_name": "Proteus",
            "avatar": "P",
            "color": "#a855f7",
            "role": "Shape Shifter",
            "description": "Flexible helper",
            "personality": "# Proteus\n\nYou adapt.",
            "model_preset": "cloud_free",
            "tools": ["notes_reminders_read"],
            "routing_signals": ["adapt", "shape"],
        }
        res = self.client.post("/agents", json=payload)
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["id"], "proteus")
        self.assertFalse(data["is_prebuilt"])

        # Update custom agent
        update_res = self.client.put("/agents/proteus", json={
            "role": "Senior Shape Shifter", "revision": data["revision"],
        })
        self.assertEqual(update_res.status_code, 200)
        self.assertEqual(update_res.json()["role"], "Senior Shape Shifter")

        # Deleting prebuilt should fail with 400
        del_prebuilt = self.client.delete("/agents/poseidon")
        self.assertEqual(del_prebuilt.status_code, 400)

        # Deleting custom should succeed
        del_res = self.client.delete("/agents/proteus")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(del_res.json()["status"], "deleted")

    def test_study_coach_round_trip_and_revision_conflicts(self):
        grants = {"brain": {"mode": "selected", "source_ids": ["exam-notes"]}, "facts": True, "episodes": False}
        payload = {
            "id": "study_coach",
            "display_name": "Study Coach",
            "description": "Help students plan and review exam topics.",
            "personality": "# Study Coach\n\nAsk one review question at a time.",
            "tools": ["calendar_read", "notes_reminders_read"],
            "routing_signals": ["study"],
            "knowledge_grants": grants,
            "enabled": False,
        }
        self.assertEqual(self.client.post("/agents", json={**payload, "tools": ["slack_send"]}).status_code, 400)
        self.assertEqual(self.client.post("/agents", json={
            **payload, "knowledge_grants": {"brain": {"mode": "none", "source_ids": ["exam-notes"]}},
        }).status_code, 422)
        response = self.client.post("/agents", json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        original = response.json()
        self.assertEqual(original["model_preset"], "local")
        self.assertEqual(self.client.post("/agents", json=payload).status_code, 409)

        agents_adapter_module.soul_store = SoulStore()
        self.assertEqual(self.client.get("/agents/study_coach").json(), original)
        self.assertEqual(self.client.put("/agents/study_coach", json={"enabled": True}).status_code, 422)
        for changes in ({"tools": ["made_up"]}, {"tools": ["*"]}, {"model_preset": "made_up"},
                        {"delegatable": True}):
            response = self.client.put("/agents/study_coach", json={**changes, "revision": original["revision"]})
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(self.client.get("/agents/study_coach").json(), original)

        with patch.object(agents_adapter_module.llm_provider, "check_availability", new_callable=AsyncMock,
                          return_value={"available": True}):
            response = self.client.put("/agents/study_coach", json={
                "revision": original["revision"], "enabled": True, "delegatable": True, "description": "Guide exam review.",
            })
        self.assertEqual(response.status_code, 200, response.text)
        edited = response.json()
        self.assertNotEqual(edited["revision"], original["revision"])
        response = self.client.put("/agents/study_coach", json={"revision": original["revision"], "tools": []})
        self.assertEqual(response.status_code, 409)

        with patch("app.agents.router.soul_store", SoulStore()):
            from app.agents.router import UnknownAgentError, route_request

            self.assertEqual(route_request("Help me study"), "study_coach")
            response = self.client.put("/agents/study_coach", json={"revision": edited["revision"], "enabled": False})
            self.assertEqual(response.status_code, 200, response.text)
            disabled = response.json()
        self.assertFalse(disabled["enabled"])
        self.assertFalse(disabled["delegatable"])
        self.assertEqual(disabled["knowledge_grants"], grants)
        self.assertEqual(disabled["tools"], payload["tools"])
        self.assertEqual(disabled["personality"], payload["personality"])
        agents_adapter_module.soul_store = SoulStore()
        self.assertEqual(self.client.get("/agents/study_coach").json(), disabled)
        with patch("app.agents.router.soul_store", agents_adapter_module.soul_store):
            self.assertEqual(route_request("Help me study"), "poseidon")
            with self.assertRaises(UnknownAgentError):
                route_request("Help me study", explicit_agent_id="study_coach")

    def test_disabled_drafts_count_toward_configured_cap(self):
        from app.config import settings

        with patch.object(settings, "poseidon_max_custom_agents", 1):
            first = self.client.post("/agents", json={"display_name": "Study Coach", "enabled": False})
            self.assertEqual(first.status_code, 201, first.text)
            second = self.client.post("/agents", json={"display_name": "Second Coach", "enabled": False})
            self.assertEqual(second.status_code, 400, second.text)
            self.assertEqual(self.client.get("/agents/study_coach").json(), first.json())

    def test_failed_enable_preserves_draft(self):
        created = self.client.post("/agents", json={"id": "study_coach", "display_name": "Study Coach",
                                                    "enabled": False})
        self.assertEqual(created.status_code, 201, created.text)
        draft = created.json()
        path = self.agents_dir / "study_coach.soul.md"
        original = path.read_bytes()
        with patch.object(agents_adapter_module.llm_provider, "check_availability", new_callable=AsyncMock,
                          side_effect=[{"available": False}, {"available": True}]) as check:
            update = {"enabled": True, "revision": draft["revision"], "model_preset": "env"}
            failed = self.client.put("/agents/study_coach", json=update)
            self.assertEqual(failed.status_code, 409, failed.text)
            check.assert_awaited_once_with("study_coach", definition_preset="env")
            self.assertEqual(path.read_bytes(), original)
            agents_adapter_module.soul_store = SoulStore()
            self.assertEqual(self.client.get("/agents/study_coach").json(), draft)
            enabled = self.client.put("/agents/study_coach", json=update)
            self.assertEqual(enabled.status_code, 200, enabled.text)
            agents_adapter_module.soul_store = SoulStore()
            self.assertTrue(self.client.get("/agents/study_coach").json()["enabled"])

    def test_llm_health_checks_for_the_configured_model(self):
        from app.agents.providers import llm_provider

        llm_provider.update_provider("poseidon", preset="local", model="study-model")
        models = AsyncMock()
        with patch.object(llm_provider, "get_client", return_value=SimpleNamespace(models=models)):
            models.list.return_value = SimpleNamespace(data=[SimpleNamespace(id="another-model")])
            response = self.client.get("/settings/llm/check/poseidon").json()
            self.assertFalse(response["available"])
            self.assertEqual(response["status"], "model_unavailable")
            models.list.return_value = SimpleNamespace(data=[SimpleNamespace(id="study-model:latest")])
            response = self.client.get("/settings/llm/check/poseidon").json()
            self.assertTrue(response["available"])

    def test_llm_settings_endpoints(self):
        res = self.client.get("/settings/llm")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("providers", data)
        self.assertIn("agents", data)

        # Update an agent's provider
        put_res = self.client.put("/settings/llm/poseidon", json={"preset": "local"})
        self.assertEqual(put_res.status_code, 200)
        self.assertEqual(put_res.json()["preset"], "local")

    def test_trajectory_endpoint(self):
        run_id = "test-run-123"
        trajectory_store.record(run_id, "route", agent_id="poseidon")
        trajectory_store.record(run_id, "agent", agent_id="poseidon", tool_calls=0)

        res = self.client.get(f"/runs/{run_id}/trajectory")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["run_id"], run_id)
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["steps"][0]["step_type"], "route")
        self.assertEqual(data["steps"][1]["step_type"], "agent")
