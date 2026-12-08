"""Unit tests for SoulStore and agent system."""

import gc
from concurrent.futures import ThreadPoolExecutor
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.agents.profiles import AgentConflictError, SoulStore
import app.agents.profiles as soul_module


class TestSoulStore(unittest.TestCase):
    """Test suite for drop-in agent souls and lifecycle management."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_agents_dir = Path(self.tmpdir.name) / "agents"
        self.test_agents_dir.mkdir(parents=True, exist_ok=True)

        # Seed prebuilt agents in test dir
        (self.test_agents_dir / "poseidon.soul.md").write_text(
            "---\ndisplay_name: Poseidon\navatar: P\ncolor: \"#39ff14\"\nrole: Personal assistant\n"
            "model_preset: local\ntools:\n  - crm_read\n  - crm_write\nrouting_signals:\n  - default\n  - remind\n"
            "is_prebuilt: true\n---\n# Poseidon Persona\n\nWarm and concise right hand.",
            encoding="utf-8",
        )
        (self.test_agents_dir / "nereus.soul.md").write_text(
            "---\ndisplay_name: Nereus\navatar: N\ncolor: \"#00bfff\"\nrole: Research agent\n"
            "model_preset: cloud_free\ntools:\n  - notes_reminders_create\nrouting_signals:\n  - research\n"
            "is_prebuilt: true\n---\n# Nereus Persona\n\nDeep-dive research oracle.",
            encoding="utf-8",
        )
        (self.test_agents_dir / "kraken.soul.md").write_text(
            "---\ndisplay_name: Kraken\navatar: K\ncolor: \"#ff4500\"\nrole: POC builder\n"
            "model_preset: cloud_free\ntools: []\nrouting_signals:\n  - write code\n"
            "is_prebuilt: true\n---\n# Kraken Persona\n\nRelentless code builder.",
            encoding="utf-8",
        )

        self._orig_agents_dir_fn = soul_module._get_agents_dir
        soul_module._get_agents_dir = lambda: self.test_agents_dir

        self.store = SoulStore()
        self.store.reload()

    def tearDown(self):
        soul_module._get_agents_dir = self._orig_agents_dir_fn
        del self.store
        gc.collect()
        self.tmpdir.cleanup()

    def test_load_all_prebuilt_agents(self):
        """Verify prebuilt agents load in order with correct metadata."""
        agents = self.store.load_all_agents()
        self.assertGreaterEqual(len(agents), 3)

        agent_ids = [a["id"] for a in agents[:3]]
        self.assertEqual(agent_ids, ["poseidon", "nereus", "kraken"])

        poseidon = self.store.get_agent("poseidon")
        self.assertIsNotNone(poseidon)
        self.assertEqual(poseidon["display_name"], "Poseidon")
        self.assertEqual(poseidon["model_preset"], "local")
        self.assertIn("crm_read", poseidon["tools"])
        self.assertTrue(poseidon["is_prebuilt"])

    def test_routing_signals_aggregation(self):
        """Verify signals are aggregated across all agents."""
        signals = self.store.get_routing_signals()
        self.assertEqual(signals.get("default"), "poseidon")
        self.assertEqual(signals.get("remind"), "poseidon")
        self.assertEqual(signals.get("research"), "nereus")
        self.assertEqual(signals.get("write code"), "kraken")

    def test_create_and_delete_custom_agent(self):
        """Verify creation, retrieval, and deletion of custom agents."""
        config = {
            "id": "triton",
            "display_name": "Triton",
            "avatar": "T",
            "color": "#38bdf8",
            "role": "Messenger Agent",
            "description": "Broadcasts marine notifications",
            "model_preset": "cloud_free",
            "tools": ["notes_reminders_read"],
            "routing_signals": ["broadcast", "notify"],
            "personality": "# Triton\n\nMessenger of the depths.",
        }

        created = self.store.create_agent(config)
        self.assertEqual(created["id"], "triton")
        self.assertFalse(created["is_prebuilt"])
        self.assertTrue((self.test_agents_dir / "triton.soul.md").exists())

        # Verify retrieval
        agent = self.store.get_agent("triton")
        self.assertIsNotNone(agent)
        self.assertEqual(agent["role"], "Messenger Agent")

        # Verify deletion
        success = self.store.delete_agent("triton")
        self.assertTrue(success)
        self.assertIsNone(self.store.get_agent("triton"))
        self.assertFalse((self.test_agents_dir / "triton.soul.md").exists())

    def test_custom_agent_limit_enforced(self):
        """Count saved drafts toward the configured maximum."""
        self.assertEqual(soul_module.settings.poseidon_max_custom_agents, 10)
        with patch.object(soul_module.settings, "poseidon_max_custom_agents", 1):
            self.store.create_agent({"id": "draft", "enabled": False})
            with self.assertRaisesRegex(ValueError, "Maximum limit of 1"):
                SoulStore().create_agent({"id": "another"})

    def test_prevent_prebuilt_deletion(self):
        """Ensure prebuilt agents cannot be deleted."""
        with self.assertRaises(ValueError) as ctx:
            self.store.delete_agent("poseidon")

        self.assertIn("Cannot delete prebuilt agent", str(ctx.exception))

    def test_update_agent(self):
        """Ensure updates modify the soul file while preserving prebuilt flag."""
        updated = self.store.update_agent(
            "poseidon",
            {"description": "Updated assistant description", "model_preset": "cloud_free"},
            revision=self.store.get_agent("poseidon")["revision"],
        )
        self.assertEqual(updated["description"], "Updated assistant description")
        self.assertEqual(updated["model_preset"], "cloud_free")
        self.assertTrue(updated["is_prebuilt"])

    def test_concurrent_edits_from_same_revision(self):
        original = self.store.create_agent({"id": "coach", "description": "Original"})

        def edit(description):
            try:
                return SoulStore().update_agent("coach", {"description": description}, revision=original["revision"])
            except AgentConflictError:
                return None

        with ThreadPoolExecutor(max_workers=2) as workers:
            first, second = workers.map(edit, ["First edit", "Second edit"])
        self.assertNotEqual(first is None, second is None)
        self.assertEqual(SoulStore().get_agent("coach"), first or second)

    def test_failed_replace_preserves_saved_definition(self):
        original = self.store.create_agent({"id": "coach"})
        with patch("app.agents.profiles.os.replace", side_effect=OSError("replace failed")):
            with self.assertRaisesRegex(OSError, "replace failed"):
                self.store.update_agent("coach", {"description": "Unsaved"}, revision=original["revision"])
        self.assertEqual(SoulStore().get_agent("coach"), original)
        self.assertEqual(list(self.test_agents_dir.glob("*.tmp")), [])

    def test_manual_file_edit_invalidates_revision(self):
        original = self.store.create_agent({"id": "coach"})
        path = Path(original["file_path"])
        with path.open("a", encoding="utf-8") as soul:
            soul.write("\nA manual edit.\n")
        with self.assertRaises(AgentConflictError):
            self.store.update_agent("coach", {"description": "Stale edit"}, revision=original["revision"])
        self.assertTrue(SoulStore().get_agent("coach")["personality"].endswith("A manual edit."))

    def test_legacy_agent_keeps_direct_access_and_defaults_to_no_knowledge_grants(self):
        path = self.test_agents_dir / "legacy.soul.md"
        path.write_text("---\ntools: [calendar_read]\n---\nLegacy instructions.", encoding="utf-8")
        original = self.store.reload()[-1]
        self.assertTrue(original["enabled"])
        self.assertFalse(original["delegatable"])
        self.assertEqual(original["knowledge_grants"], {
            "brain": {"mode": "none", "source_ids": []}, "facts": False, "episodes": False,
        })
        self.store.update_agent("legacy", {"description": "Edited"}, revision=original["revision"])
        saved = SoulStore().get_agent("legacy")
        self.assertEqual(saved["knowledge_grants"], original["knowledge_grants"])
        self.assertEqual(saved["tools"], ["calendar_read"])
        self.assertEqual(saved["personality"], "Legacy instructions.")

    def test_build_system_prompt(self):
        """Verify prompt generation returns the markdown persona."""
        prompt = self.store.build_system_prompt("nereus")
        self.assertIn("Nereus Persona", prompt)
        self.assertIn("Deep-dive research oracle", prompt)


if __name__ == "__main__":
    unittest.main()
