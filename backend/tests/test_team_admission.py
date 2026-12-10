import pytest

from app.models import InboundEvent
from app.orchestration.store import TaskConflict, TeamStore
from app.storage.migrations import apply_migrations


def test_team_admission_is_idempotent_and_limits_active_conversations(tmp_path):
    db = tmp_path / "team.db"
    apply_migrations(db)
    store = TeamStore(db)
    event = InboundEvent(text="Review Atlas")
    first = store.admit(event, "request", source_ids=["alpha"])
    assert store.admit(event, "request", source_ids=["alpha"]) == first
    with pytest.raises(TaskConflict):
        store.admit(event, "request", source_ids=["beta"])
    with pytest.raises(TaskConflict):
        store.admit(event, "second", source_ids=["alpha"])
    store.finish_root(first, "completed", {"reply": "Done"})
    assert store.admit(event, "second", source_ids=["alpha"]) != first
