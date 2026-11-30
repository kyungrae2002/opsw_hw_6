"""SQLite 저장소 (계정, 세션, 마감, LLM 통계)."""
import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from app.dates import KST
from app.deadlines import title_key
from app.extract import Deadline
from app.llm import LLMStats

SCHEMA_VERSION = 1
PBKDF2_ITERATIONS = 100_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    pw_salt BLOB NOT NULL,
    pw_hash BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS deadlines (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    course TEXT NOT NULL,
    title TEXT NOT NULL,
    title_key TEXT NOT NULL,
    due TEXT NOT NULL,
    evidence TEXT NOT NULL,
    UNIQUE (user_id, course, title_key, due)
);
CREATE TABLE IF NOT EXISTS stats (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    calls INTEGER NOT NULL DEFAULT 0,
    failures INTEGER NOT NULL DEFAULT 0,
    discarded INTEGER NOT NULL DEFAULT 0,
    fallbacks INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO stats (id) VALUES (1);
"""


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)


class Storage:
    def __init__(self, path: str):
        self.path = path
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with self._conn() as c:
            c.executescript(_SCHEMA)
            c.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # --- 계정 / 세션 ---

    def create_user(self, username: str, password: str) -> int:
        salt = os.urandom(16)
        try:
            with self._conn() as c:
                cur = c.execute(
                    "INSERT INTO users (username, pw_salt, pw_hash) VALUES (?, ?, ?)",
                    (username, salt, _hash(password, salt)),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError as e:
            raise ValueError("username taken") from e

    def authenticate(self, username: str, password: str) -> int | None:
        with self._conn() as c:
            row = c.execute("SELECT id, pw_salt, pw_hash FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            return None
        uid, salt, stored = row
        return uid if hmac.compare_digest(_hash(password, salt), stored) else None

    def create_session(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        with self._conn() as c:
            c.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user_id))
        return token

    def user_for_session(self, token: str) -> int | None:
        if not token:
            return None
        with self._conn() as c:
            row = c.execute("SELECT user_id FROM sessions WHERE token = ?", (token,)).fetchone()
        return row[0] if row else None

    def username(self, user_id: int) -> str:
        with self._conn() as c:
            row = c.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
        return row[0] if row else ""

    def delete_session(self, token: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM sessions WHERE token = ?", (token,))

    # --- 마감 ---

    def add_deadlines(self, user_id: int, items: list[Deadline]) -> int:
        added = 0
        with self._conn() as c:
            for d in items:
                cur = c.execute(
                    "INSERT OR IGNORE INTO deadlines (user_id, course, title, title_key, due, evidence) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (user_id, d.course.strip(), d.title, title_key(d.title),
                     d.due.astimezone(KST).isoformat(), d.evidence),
                )
                added += cur.rowcount
        return added

    def list_deadlines(self, user_id: int) -> list[tuple[int, Deadline]]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT id, course, title, due, evidence FROM deadlines WHERE user_id = ? ORDER BY due, id",
                (user_id,),
            ).fetchall()
        return [
            (rid, Deadline(course=course, title=title, due=datetime.fromisoformat(due), evidence=ev))
            for rid, course, title, due, ev in rows
        ]

    def delete_deadline(self, user_id: int, deadline_id: int) -> bool:
        with self._conn() as c:
            cur = c.execute("DELETE FROM deadlines WHERE id = ? AND user_id = ?", (deadline_id, user_id))
            return cur.rowcount > 0

    # --- 통계 / 상태 ---

    def add_stats(self, delta: LLMStats) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE stats SET calls = calls + ?, failures = failures + ?, "
                "discarded = discarded + ?, fallbacks = fallbacks + ? WHERE id = 1",
                (delta.calls, delta.failures, delta.discarded, delta.fallbacks),
            )

    def get_stats(self) -> LLMStats:
        with self._conn() as c:
            calls, failures, discarded, fallbacks = c.execute(
                "SELECT calls, failures, discarded, fallbacks FROM stats WHERE id = 1"
            ).fetchone()
        return LLMStats(calls=calls, failures=failures, discarded=discarded, fallbacks=fallbacks)

    def ping(self) -> bool:
        try:
            with self._conn() as c:
                c.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    def schema_version(self) -> int:
        with self._conn() as c:
            return c.execute("PRAGMA user_version").fetchone()[0]
