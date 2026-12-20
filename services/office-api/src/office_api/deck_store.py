# Issue #141: SQLite WAL deck store — DeckRecord single source of truth,
# expected_revision CAS patches, revision TTL, and content-addressed blob
# storage. The per-deck JSON state.json is only a legacy import source.
from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from .deck_ast import DeckNotFoundError, RevisionMismatchError

log = logging.getLogger("office_api.deck_store")

DEFAULT_RETAINED_REVISIONS = 10
REVISION_TTL_ENV = "FUSION_OFFICE_DECK_REVISION_TTL"


def retained_revisions() -> int:
    raw = os.environ.get(REVISION_TTL_ENV, "")
    if not raw:
        return DEFAULT_RETAINED_REVISIONS
    try:
        value = int(raw)
    except ValueError:
        log.warning("invalid %s=%r; falling back to %d", REVISION_TTL_ENV, raw, DEFAULT_RETAINED_REVISIONS)
        return DEFAULT_RETAINED_REVISIONS
    if value < 1:
        log.warning("invalid %s=%d; must be >= 1", REVISION_TTL_ENV, value)
        return DEFAULT_RETAINED_REVISIONS
    return value


class DeckStore:
    def __init__(self, workspace_dir: Path, retained: int | None = None) -> None:
        self.workspace = Path(workspace_dir)
        self.db_path = self.workspace / "decks.db"
        self.blobs_dir = self.workspace / "blobs"
        self.retained = retained if retained is not None else retained_revisions()
        self._blob_guard = threading.Lock()
        self._init_schema()
        log.info("deck store ready at %s (retained_revisions=%d)", self.db_path, self.retained)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS deck_records (
                    deck_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    revision INTEGER NOT NULL,
                    state TEXT NOT NULL,
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS artifact_blobs (
                    sha256 TEXT PRIMARY KEY,
                    refcount INTEGER NOT NULL,
                    size_bytes INTEGER NOT NULL
                )
                """
            )

    def _blob_path(self, digest: str) -> Path:
        return self.blobs_dir / digest[:2] / digest

    def create(self, deck_id: str, state: dict) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO deck_records (deck_id, tenant_id, owner_id, revision, state, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    deck_id,
                    str(state.get("tenant_id", "")),
                    str(state.get("owner_id", "")),
                    int(state.get("revision", 1)),
                    json.dumps(state, ensure_ascii=False),
                    time.time(),
                ),
            )

    def import_legacy(self, deck_id: str, state: dict) -> None:
        try:
            self.create(deck_id, state)
            log.info("imported legacy state.json for deck %s", deck_id)
        except sqlite3.IntegrityError:
            log.info("legacy import skipped; deck %s already present in store", deck_id)

    def get(self, deck_id: str) -> dict:
        with self._connect() as conn:
            row = conn.execute("SELECT state FROM deck_records WHERE deck_id = ?", (deck_id,)).fetchone()
        if row is None:
            raise DeckNotFoundError(f"deck {deck_id} not found")
        return json.loads(row[0])

    def deck_ids(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT deck_id FROM deck_records").fetchall()
        return [row[0] for row in rows]

    def patch(self, deck_id: str, expected_revision: int, state: dict) -> None:
        payload = json.dumps(state, ensure_ascii=False)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT revision FROM deck_records WHERE deck_id = ?", (deck_id,)).fetchone()
            if row is None:
                conn.execute("ROLLBACK")
                raise DeckNotFoundError(f"deck {deck_id} not found")
            if int(row[0]) != int(expected_revision):
                conn.execute("ROLLBACK")
                log.info("deck CAS mismatch deck_id=%s expected=%d latest=%d", deck_id, expected_revision, int(row[0]))
                raise RevisionMismatchError(int(row[0]), [])
            conn.execute(
                "UPDATE deck_records SET revision = ?, state = ?, updated_at = ? WHERE deck_id = ?",
                (int(state["revision"]), payload, time.time(), deck_id),
            )
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.OperationalError:
                pass
            raise
        finally:
            conn.close()

    def put_blob(self, data: bytes) -> str:
        digest = hashlib.sha256(data).hexdigest()
        blob = self._blob_path(digest)
        if not blob.is_file():
            with self._blob_guard:
                if not blob.is_file():
                    blob.parent.mkdir(parents=True, exist_ok=True)
                    tmp = blob.with_name(f".tmp-{uuid.uuid4().hex}")
                    tmp.write_bytes(data)
                    tmp.chmod(0o600)
                    os.replace(tmp, blob)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO artifact_blobs (sha256, refcount, size_bytes) VALUES (?, 1, ?) ON CONFLICT(sha256) DO UPDATE SET refcount = refcount + 1",
                (digest, len(data)),
            )
        return digest

    def release_blob(self, digest: str) -> None:
        unlink = False
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT refcount FROM artifact_blobs WHERE sha256 = ?", (digest,)).fetchone()
            if row is None:
                conn.execute("COMMIT")
                log.warning("release_blob for unknown digest %s; removing file if present", digest)
                unlink = True
            elif int(row[0]) <= 1:
                conn.execute("DELETE FROM artifact_blobs WHERE sha256 = ?", (digest,))
                conn.execute("COMMIT")
                unlink = True
            else:
                conn.execute("UPDATE artifact_blobs SET refcount = refcount - 1 WHERE sha256 = ?", (digest,))
                conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.OperationalError:
                pass
            raise
        finally:
            conn.close()
        if unlink:
            self._blob_path(digest).unlink(missing_ok=True)

    def open_blob(self, digest: str) -> bytes:
        if not (len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)):
            raise DeckNotFoundError("artifact blob not found")
        path = self._blob_path(digest)
        if not path.is_file():
            raise DeckNotFoundError("artifact blob not found")
        return path.read_bytes()
