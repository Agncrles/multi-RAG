"""RAG 案例根目录与数据路径。backend 与 rag.py 等模块同级于 RAG案例/。"""
import os
import sys

RAG_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if RAG_ROOT not in sys.path:
    sys.path.insert(0, RAG_ROOT)

DATA_DIR = os.path.join(RAG_ROOT, "data")
os.makedirs(DATA_DIR, exist_ok=True)

import config_data as config  # noqa: E402

SQLITE_PATH = config.sqlite_path