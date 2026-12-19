import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import data_dir

PUBLIC = "visibility='public' AND public_consent=1"
SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY, nickname TEXT NOT NULL, started_at TEXT NOT NULL,
    messages_json TEXT NOT NULL, draft_json TEXT, revision INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS capsules (
    capsule_id TEXT PRIMARY KEY, session_id TEXT UNIQUE REFERENCES sessions,
    title TEXT NOT NULL, author_name TEXT NOT NULL, content TEXT NOT NULL,
    original_quotes_json TEXT NOT NULL, mood_theme TEXT NOT NULL, poster_path TEXT NOT NULL,
    created_at TEXT NOT NULL, unlock_date TEXT NOT NULL,
    passcode_salt TEXT NOT NULL, passcode_hash TEXT NOT NULL, token_hash TEXT NOT NULL,
    visibility TEXT NOT NULL DEFAULT 'private', public_consent INTEGER NOT NULL DEFAULT 0,
    public_consent_at TEXT, is_demo INTEGER NOT NULL DEFAULT 0,
    CHECK ((visibility='private' AND public_consent=0 AND public_consent_at IS NULL)
        OR (visibility='public' AND public_consent=1 AND public_consent_at IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS consent_audit_logs (
    id INTEGER PRIMARY KEY, capsule_id TEXT NOT NULL REFERENCES capsules,
    action TEXT NOT NULL, consent_statement TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS nfc_write_logs (
    id INTEGER PRIMARY KEY, capsule_id TEXT NOT NULL REFERENCES capsules,
    mode TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS owner_tokens (
    capsule_id TEXT NOT NULL REFERENCES capsules, token_hash TEXT NOT NULL,
    PRIMARY KEY (capsule_id, token_hash)
);
CREATE INDEX IF NOT EXISTS public_wall ON capsules(visibility, public_consent, created_at);
CREATE INDEX IF NOT EXISTS audit_idx ON consent_audit_logs(capsule_id);
"""


def now():
    return datetime.now(timezone.utc).isoformat()


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


@contextmanager
def connect():
    conn = sqlite3.connect(data_dir() / "capsules.db", timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        with conn:
            yield conn
    finally:
        conn.close()


def initialize():
    from .seed_demo import seed
    root = data_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    (root / "posters").mkdir(mode=0o700, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        seed(conn)


def audit(conn, cid, action, statement=None):
    conn.execute("""INSERT INTO consent_audit_logs(capsule_id,action,consent_statement,created_at)
                    VALUES(?,?,?,?)""", (cid, action, statement, now()))
