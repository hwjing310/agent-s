"""长期偏好存储与会话标识：显式写入，按用户隔离。"""
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

# 只允许这三类长期偏好，不开放任意个人属性
KEYS = {"learning_level", "answer_style", "learning_goal"}


def valid_id(value):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", value):
        raise ValueError("用户和会话ID须为1至32位英文、数字、下划线或连字符")
    return value


def thread_key(user, session):
    """把用户与会话组合后哈希，避免不同用户同名会话共用检查点。"""
    pair = [valid_id(user), valid_id(session)]
    return hashlib.sha256(json.dumps(pair).encode()).hexdigest()


class Preferences:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as conn, conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS preferences (
                user_id TEXT, key TEXT, value TEXT,
                source TEXT, updated_at TEXT,
                PRIMARY KEY (user_id, key))""")

    def connect(self):
        return sqlite3.connect(self.path)

    def all(self, user):
        valid_id(user)
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT key,value FROM preferences WHERE user_id=?",
                (user,)).fetchall()
        return dict(rows)

    def save(self, user, key, value):
        valid_id(user)
        if key not in KEYS or not 1 <= len(value.strip()) <= 200:
            raise ValueError("偏好键不合法，或内容长度不在1至200字符之间")
        now = datetime.now(timezone.utc).isoformat()
        with closing(self.connect()) as conn, conn:
            # 同一键重复保存视为更新，并记录来源与时间
            conn.execute("""INSERT INTO preferences VALUES (?,?,?,?,?)
                ON CONFLICT(user_id,key) DO UPDATE SET
                value=excluded.value, source=excluded.source,
                updated_at=excluded.updated_at""",
                (user, key, value.strip(), "explicit_command", now))

    def forget(self, user, key):
        valid_id(user)
        if key not in KEYS:
            raise ValueError("偏好键不合法")
        with closing(self.connect()) as conn, conn:
            conn.execute("DELETE FROM preferences WHERE user_id=? AND key=?",
                         (user, key))
