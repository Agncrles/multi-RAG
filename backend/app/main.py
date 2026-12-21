"""FastAPI 入口。请在 RAG案例 目录下启动，以便 import rag / knowledge。"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.paths import RAG_ROOT  # noqa: F401  — 注入 sys.path
from app.routers import chat, chat_state, config, conversations, documents

app = FastAPI(
    title="RAG 知识库 API",
    version="1.0.0",
    description="本地文献 RAG 问答后端，复用 RAG案例 现有服务与 SQLite。",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (conversations, chat_state, chat, documents, config):
    app.include_router(r.router, prefix="/api/v1")


@app.get("/health")
def health():
    return {"ok": True, "rag_root": RAG_ROOT}