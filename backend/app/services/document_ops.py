import html
import os
import sqlite3
from mimetypes import guess_type

from app.paths import DATA_DIR, SQLITE_PATH

ALLOWED_SUFFIX = {".txt", ".pdf", ".docx"}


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


def resolve_data_file(source: str) -> str | None:
    """将参考资料文件名解析为 data/ 下的绝对路径，拒绝路径穿越。"""
    name = os.path.basename((source or "").strip())
    if not name or name != (source or "").strip():
        return None
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_SUFFIX:
        return None
    path = os.path.join(DATA_DIR, name)
    if os.path.isfile(path):
        return path
    return None


def media_type_for_path(path: str) -> str:
    guessed, _ = guess_type(path)
    if guessed:
        return guessed
    ext = os.path.splitext(path)[1].lower()
    return {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain; charset=utf-8",
    }.get(ext, "application/octet-stream")


def txt_preview_html(filename: str, path: str) -> str:
    """把 UTF-8 文本包成可在浏览器内联阅读的 HTML（规避 text/plain 白屏）。"""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    safe_name = html.escape(filename)
    safe_text = html.escape(text)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{safe_name}</title>
  <style>
    body {{
      margin: 0;
      font-family: "Noto Sans SC", "Segoe UI", system-ui, sans-serif;
      background: #f4f5f7;
      color: #1c1c1c;
    }}
    .wrap {{
      max-width: 42rem;
      margin: 0 auto;
      padding: 1.5rem 1.25rem 2.5rem;
    }}
    h1 {{
      font-size: 0.95rem;
      font-weight: 600;
      color: #5c5c5c;
      margin: 0 0 0.75rem;
      word-break: break-all;
    }}
    pre {{
      margin: 0;
      padding: 1.1rem 1.25rem;
      background: #fff;
      border: 1px solid #e2e4e8;
      border-radius: 12px;
      line-height: 1.65;
      font-size: 0.92rem;
      white-space: pre-wrap;
      word-wrap: break-word;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>{safe_name}</h1>
    <pre>{safe_text}</pre>
  </div>
</body>
</html>"""