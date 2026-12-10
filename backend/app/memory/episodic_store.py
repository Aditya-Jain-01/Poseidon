"""Episodic Memory Store — SQLite structured log + sqlite-vec vector RAG.

- Persistent episodic store on disk (`memory-store/state.db`).
- SQLite table for chronological dated events and chat history.
- Owner-scoped similarity ranking over stored vectors.
- SQL recency retrieval + Vector RAG relevance retrieval blended into Working Memory.
- Consolidation counting support ("only after N new chats").
"""

import json
import struct
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Generator

from app.config import settings
from app.storage.connection import connection
from app.storage.migrations import apply_migrations
from app.embeddings import embedding_service


class EpisodicStore:
    """SQLite-backed episodic memory with sqlite-vec vector search (RAG)."""

    def __init__(self, db_path: Path | str | None = None, embed_svc=None) -> None:
        if db_path is None:
            self.db_path = Path(settings.poseidon_db_path)
        else:
            self.db_path = Path(db_path)
        self._embed = embed_svc or embedding_service
        self._dim = settings.poseidon_embedding_dim

    @contextmanager
    def _get_connection(self):
        self.init_db()
        with connection(self.db_path, vectors=True) as conn:
            yield conn

    def init_db(self):
        """Explicitly apply ordered migrations; also supports direct repository use."""
        apply_migrations(self.db_path, settings.poseidon_embedding_dim)

    def log_event(
        self,
        user_id: str,
        role: str,
        content: str,
        channel: str = "web",
        run_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        created_at: str | datetime | None = None,
    ) -> int:
        """Log a single episodic event and store its vector embedding.

        Returns the newly created event ID.
        """
        meta_json = json.dumps(metadata) if metadata else None
        ts = created_at.isoformat() if isinstance(created_at, datetime) else created_at

        vector = self._embed.embed_text(content)
        vec_json = json.dumps(vector)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            if ts:
                cursor.execute(
                    """
                    INSERT INTO episodic_events (user_id, channel, run_id, role, content, metadata, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, channel, run_id, role, content, meta_json, ts),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO episodic_events (user_id, channel, run_id, role, content, metadata)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, channel, run_id, role, content, meta_json),
                )
            event_id = cursor.lastrowid

            try:
                cursor.execute(
                    "INSERT INTO vec_episodes(rowid, embedding) VALUES (?, ?)",
                    (event_id, vec_json),
                )
            except Exception:
                pass

            conn.commit()
            return int(event_id)

    def log_exchange(
        self,
        user_id: str,
        human_msg: str,
        ai_msg: str,
        channel: str = "web",
        run_id: str | None = None,
    ) -> tuple[int, int]:
        """Log a full conversation turn (User prompt + AI reply).

        Returns tuple of (user_event_id, ai_event_id).
        """
        user_id_int = self.log_event(
            user_id=user_id,
            role="user",
            content=human_msg,
            channel=channel,
            run_id=run_id,
        )
        ai_id_int = self.log_event(
            user_id=user_id,
            role="assistant",
            content=ai_msg,
            channel=channel,
            run_id=run_id,
        )
        return user_id_int, ai_id_int

    def record_completed_turn(self, conversation_key_json, user_id, user_text, reply, run_id, channel):
        """Commit history and episodic persistence together, once per run."""
        messages = [('user', user_text), ('assistant', reply)]
        vectors = [json.dumps(self._embed.embed_text(content)) for _, content in messages]
        with self._get_connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            try:
                if conn.execute('SELECT 1 FROM completed_turns WHERE run_id=?', (run_id,)).fetchone():
                    conn.rollback()
                    return False
                for (role, content), vector in zip(messages, vectors):
                    cursor = conn.execute('INSERT INTO episodic_events(user_id,channel,run_id,role,content) VALUES (?,?,?,?,?)', (user_id, channel, run_id, role, content))
                    conn.execute('INSERT INTO vec_episodes(rowid,embedding) VALUES (?,?)', (cursor.lastrowid, vector))
                conn.execute('INSERT INTO completed_turns(run_id,conversation_key_json,user_text,reply) VALUES (?,?,?,?)', (run_id, conversation_key_json, user_text, reply))
                conn.commit()
                return True
            except BaseException:
                conn.rollback()
                raise

    def get_recent(
        self,
        user_id: str,
        limit: int = 10,
        since: str | datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve recent episodic events for a user (recency retrieval).

        Returns events ordered chronologically (oldest to newest).
        """
        query = "SELECT id, user_id, channel, run_id, role, content, created_at, metadata, consolidated FROM episodic_events WHERE user_id = ?"
        params: list[Any] = [user_id]

        if since:
            since_str = since.isoformat() if isinstance(since, datetime) else str(since)
            query += " AND created_at >= ?"
            params.append(since_str)

        query += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(limit)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()
            events = [dict(row) for row in reversed(rows)]
            return events

    def search_relevant(
        self,
        user_id: str,
        query: str,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Rank only this owner's episodes, for native and fallback vector storage."""
        if not query.strip():
            return []

        query_vector = self._embed.embed_text(query)
        dimension = len(query_vector)
        query_norm = sum(value * value for value in query_vector) ** 0.5
        if not query_norm:
            return []

        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT e.*, v.embedding FROM episodic_events e "
                "JOIN vec_episodes v ON v.rowid=e.id WHERE e.user_id=?",
                (user_id,),
            ).fetchall()

        scored = []
        for row in rows:
            raw = row["embedding"]
            try:
                vector = json.loads(raw) if isinstance(raw, str) else struct.unpack(f"<{dimension}f", raw)
                if len(vector) != dimension:
                    continue
                norm = sum(value * value for value in vector) ** 0.5
                if not norm:
                    continue
                distance = 1.0 - sum(a * b for a, b in zip(query_vector, vector)) / (query_norm * norm)
            except (TypeError, ValueError, struct.error):
                continue
            item = dict(row)
            item.pop("embedding")
            item["_vec_distance"] = distance
            scored.append(item)
        return sorted(scored, key=lambda item: (item["_vec_distance"], item["id"]))[:limit]

    def retrieve(
        self,
        user_id: str,
        query: str,
        recency_limit: int = 5,
        relevance_limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Hybrid retrieval: vector similarity when a query is provided,
        plain recency otherwise. This avoids polluting Working Memory
        with unrelated chat history from prior sessions.
        """
        if not query or not query.strip():
            return self.get_recent(user_id, limit=recency_limit)

        relevant_events = self.search_relevant(user_id, query.strip(), limit=relevance_limit)
        seen_ids = set()
        combined: list[dict[str, Any]] = []

        for ev in relevant_events:
            if ev["id"] not in seen_ids:
                seen_ids.add(ev["id"])
                ev.pop("_vec_distance", None)
                combined.append(ev)

        combined.sort(key=lambda x: (x["created_at"], x["id"]))
        return combined

    def count_unconsolidated(self, user_id: str | None = None) -> int:
        """Count episodic events that have not yet been consolidated."""
        query = "SELECT COUNT(*) FROM episodic_events WHERE consolidated = 0"
        params: list[Any] = []
        if user_id:
            query += " AND user_id = ?"
            params.append(user_id)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor.fetchone()[0]

    def mark_consolidated(
        self,
        event_ids: list[int] | None = None,
        up_to_id: int | None = None,
    ) -> int:
        """Mark episodic events as consolidated."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if event_ids is not None:
                valid_ids = [int(i) for i in event_ids if i is not None]
                if not valid_ids:
                    return 0
                placeholders = ",".join("?" for _ in valid_ids)
                cursor.execute(
                    f"UPDATE episodic_events SET consolidated = 1 WHERE id IN ({placeholders})",
                    valid_ids,
                )
            elif up_to_id is not None:
                cursor.execute(
                    "UPDATE episodic_events SET consolidated = 1 WHERE id <= ?",
                    (int(up_to_id),),
                )
            else:
                cursor.execute("UPDATE episodic_events SET consolidated = 1 WHERE consolidated = 0")
            affected = cursor.rowcount
            conn.commit()
            return affected

    def clear(self, user_id: str | None = None) -> None:
        """Clear episodic memory records (useful for test isolation)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if user_id:
                cursor.execute("SELECT id FROM episodic_events WHERE user_id = ?", (user_id,))
                ids = [row[0] for row in cursor.fetchall()]
                cursor.execute("DELETE FROM episodic_events WHERE user_id = ?", (user_id,))
                for eid in ids:
                    cursor.execute("DELETE FROM vec_episodes WHERE rowid = ?", (eid,))
            else:
                cursor.execute("DELETE FROM episodic_events")
                cursor.execute("DELETE FROM vec_episodes")
            conn.commit()


episodic_store = EpisodicStore()
