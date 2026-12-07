"""SQLite database (Member 3).

Tables
  users(username, pw_hash)                 - registration
  sessions(token, username)                - stay logged in after reload
  messages(seq, sender, msg_id, recipient, group_id, body, ts)
  groups(id, name, owner), group_members(group_id, username)

Key design decisions
  * seq is a global counter (INTEGER PRIMARY KEY). The server is the single
    source of truth for order, and a client resyncs with "give me seq > N".
  * UNIQUE(sender, msg_id): if a client re-sends a message after a network
    drop, the second copy is detected and NOT stored again -> no duplicates.
  * Every message is committed to disk BEFORE the server sends the ACK.
    So a server restart never loses an accepted message.
  * A group message is stored ONCE (group_id set, recipient NULL);
    members read it through group_members.
"""
import re
import sqlite3
import time

from .auth import hash_password, check_password, new_token

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{2,20}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    pw_hash  TEXT NOT NULL,
    created  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token    TEXT PRIMARY KEY,
    username TEXT NOT NULL REFERENCES users(username)
);
CREATE TABLE IF NOT EXISTS groups (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL,
    owner TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS group_members (
    group_id INTEGER NOT NULL REFERENCES groups(id),
    username TEXT NOT NULL REFERENCES users(username),
    PRIMARY KEY (group_id, username)
);
CREATE TABLE IF NOT EXISTS messages (
    seq       INTEGER PRIMARY KEY,
    sender    TEXT NOT NULL,
    msg_id    TEXT NOT NULL,
    recipient TEXT,
    group_id  INTEGER,
    body      TEXT NOT NULL,
    ts        INTEGER NOT NULL,
    UNIQUE (sender, msg_id)
);
CREATE INDEX IF NOT EXISTS idx_msg_recipient ON messages(recipient);
CREATE INDEX IF NOT EXISTS idx_msg_group ON messages(group_id);
"""


class Database:
    def __init__(self, path: str = "chat.db"):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")   # safe + fast writes
        self.conn.execute("PRAGMA synchronous=FULL")   # really on disk at commit
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ---------- users & login ----------
    def register(self, username: str, password: str):
        """Returns (ok, error_text)."""
        if not USERNAME_RE.match(username or ""):
            return False, "Username: 2-20 letters, digits, _ . -"
        if len(password or "") < 4:
            return False, "Password must be at least 4 characters"
        try:
            self.conn.execute(
                "INSERT INTO users(username, pw_hash, created) VALUES (?,?,?)",
                (username, hash_password(password), int(time.time())))
            self.conn.commit()
            return True, None
        except sqlite3.IntegrityError:
            return False, "Username already taken"

    def login(self, username: str, password: str) -> bool:
        row = self.conn.execute("SELECT pw_hash FROM users WHERE username=?",
                                (username,)).fetchone()
        return bool(row) and check_password(password or "", row["pw_hash"])

    def create_session(self, username: str) -> str:
        token = new_token()
        self.conn.execute("INSERT INTO sessions(token, username) VALUES (?,?)",
                          (token, username))
        self.conn.commit()
        return token

    def user_for_token(self, token: str):
        row = self.conn.execute("SELECT username FROM sessions WHERE token=?",
                                (token or "",)).fetchone()
        return row["username"] if row else None

    def all_users(self):
        return [r["username"] for r in
                self.conn.execute("SELECT username FROM users ORDER BY username")]

    def user_exists(self, username: str) -> bool:
        return self.conn.execute("SELECT 1 FROM users WHERE username=?",
                                 (username,)).fetchone() is not None

    # ---------- groups ----------
    def create_group(self, name: str, owner: str, members):
        members = sorted(set(members) | {owner})
        cur = self.conn.execute("INSERT INTO groups(name, owner) VALUES (?,?)",
                                (name, owner))
        gid = cur.lastrowid
        self.conn.executemany(
            "INSERT INTO group_members(group_id, username) VALUES (?,?)",
            [(gid, m) for m in members])
        self.conn.commit()
        return gid, members

    def group(self, gid: int):
        row = self.conn.execute("SELECT id, name FROM groups WHERE id=?",
                                (gid,)).fetchone()
        if not row:
            return None
        return {"id": row["id"], "name": row["name"],
                "members": self.group_members(gid)}

    def group_members(self, gid: int):
        return [r["username"] for r in self.conn.execute(
            "SELECT username FROM group_members WHERE group_id=? ORDER BY username",
            (gid,))]

    def groups_of(self, username: str):
        rows = self.conn.execute(
            "SELECT group_id FROM group_members WHERE username=?", (username,))
        return [self.group(r["group_id"]) for r in rows]

    # ---------- messages ----------
    def save_message(self, sender, msg_id, body, recipient=None, group_id=None):
        """Store a message once. Returns (row_dict, is_new).

        If (sender, msg_id) already exists this is a re-send after a network
        drop: we return the stored row and is_new=False, so the caller only
        re-ACKs it and does NOT deliver it a second time.
        """
        old = self.conn.execute(
            "SELECT * FROM messages WHERE sender=? AND msg_id=?",
            (sender, msg_id)).fetchone()
        if old:
            return dict(old), False
        ts = int(time.time() * 1000)
        cur = self.conn.execute(
            "INSERT INTO messages(sender, msg_id, recipient, group_id, body, ts)"
            " VALUES (?,?,?,?,?,?)",
            (sender, msg_id, recipient, group_id, body, ts))
        self.conn.commit()  # on disk BEFORE the ACK is sent
        return {"seq": cur.lastrowid, "sender": sender, "msg_id": msg_id,
                "recipient": recipient, "group_id": group_id,
                "body": body, "ts": ts}, True

    def messages_since(self, username: str, last_seq: int):
        """Everything this user should have with seq > last_seq, in order:
        1-to-1 messages sent to or by them + messages of their groups."""
        rows = self.conn.execute(
            """SELECT * FROM messages
               WHERE seq > ? AND (
                    recipient = ? OR (sender = ? AND recipient IS NOT NULL)
                 OR group_id IN (SELECT group_id FROM group_members WHERE username = ?))
               ORDER BY seq""",
            (last_seq, username, username, username))
        return [dict(r) for r in rows]

    def count_messages(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]

    def close(self):
        self.conn.close()
