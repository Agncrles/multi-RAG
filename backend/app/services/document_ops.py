import os
import sqlite3

from app.paths import DATA_DIR, SQLITE_PATH


def list_documents() -> list[dict]:
    if not os.path.exists(SQLITE_PATH):
        return []
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT source, chunk_count, create_time
            FROM documents
            ORDER BY create_time DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def delete_document(source: str) -> bool:
    """与 Streamlit 设置页一致：只删 documents 表登记。"""
    conn = sqlite3.connect(SQLITE_PATH)
    try:
        cur = conn.execute("DELETE FROM documents WHERE source = ?", (source,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def save_upload_bytes(filename: str, content: bytes) -> tuple[str, str]:
    name = os.path.basename(filename)
    path = os.path.join(DATA_DIR, name)
    with open(path, "wb") as f:
        f.write(content)
    return name, path