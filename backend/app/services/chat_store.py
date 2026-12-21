"""对话与 chat_state 的 SQLite 读写（conversations / chat_state 表）。"""
import json
import sqlite3
import uuid
from datetime import datetime

from app.paths import SQLITE_PATH


def chat_db() -> sqlite3.Connection:
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            messages TEXT NOT NULL,
            updated_time TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_state (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def blank_conversation() -> dict:
    return {"id": uuid.uuid4().hex, "title": "新对话", "messages": []}


def save_conversation(conv: dict) -> None:
    conn = chat_db()
    try:
        conn.execute(
            """
            INSERT INTO conversations (id, title, messages, updated_time)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title = excluded.title,
                messages = excluded.messages,
                updated_time = excluded.updated_time
            """,
            (
                conv["id"],
                conv["title"],
                json.dumps(conv["messages"], ensure_ascii=False),
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def save_current_id(current_id: str) -> None:
    conn = chat_db()
    try:
        conn.execute(
            """
            INSERT INTO chat_state (key, value)
            VALUES ('current_id', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (current_id,),
        )
        conn.commit()
    finally:
        conn.close()


def load_conversations() -> tuple[list[dict], str | None]:
    conn = chat_db()
    try:
        rows = conn.execute(
            """
            SELECT id, title, messages, updated_time
            FROM conversations
            ORDER BY updated_time DESC
            """
        ).fetchall()
        current = conn.execute(
            "SELECT value FROM chat_state WHERE key = 'current_id'"
        ).fetchone()
    finally:
        conn.close()

    conversations = []
    for row in rows:
        conversations.append(
            {
                "id": row["id"],
                "title": row["title"],
                "messages": json.loads(row["messages"]),
                "updated_time": row["updated_time"],
            }
        )
    current_id = current["value"] if current else None
    if conversations and current_id not in {item["id"] for item in conversations}:
        current_id = conversations[0]["id"]
    return conversations, current_id


def get_conversation(conv_id: str) -> dict | None:
    conn = chat_db()
    try:
        row = conn.execute(
            "SELECT id, title, messages, updated_time FROM conversations WHERE id = ?",
            (conv_id,),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    return {
        "id": row["id"],
        "title": row["title"],
        "messages": json.loads(row["messages"]),
        "updated_time": row["updated_time"],
    }


def delete_conversation(conv_id: str) -> str | None:
    """删除一段对话，返回新的 current_id。"""
    conversations, current_id = load_conversations()
    conversations = [c for c in conversations if c["id"] != conv_id]
    conn = chat_db()
    try:
        conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
        conn.commit()
    finally:
        conn.close()

    if conversations and current_id != conv_id:
        save_current_id(current_id)
        return current_id
    if not conversations:
        conv = blank_conversation()
        save_conversation(conv)
        conversations = [conv]
    new_current = conversations[0]["id"]
    save_current_id(new_current)
    return new_current


def ensure_at_least_one_conversation() -> tuple[list[dict], str]:
    conversations, current_id = load_conversations()
    if not conversations:
        conv = blank_conversation()
        save_conversation(conv)
        save_current_id(conv["id"])
        return [conv], conv["id"]
    if not current_id:
        current_id = conversations[0]["id"]
        save_current_id(current_id)
    return conversations, current_id