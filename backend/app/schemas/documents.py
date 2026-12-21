from typing import Any

from pydantic import BaseModel


class DocumentItem(BaseModel):
    source: str
    chunk_count: int
    create_time: str


class DocumentListResponse(BaseModel):
    documents: list[DocumentItem]


class IngestStartResponse(BaseModel):
    job_id: str


class IngestResultItem(BaseModel):
    name: str
    ok: bool
    result: str


class IngestStatusResponse(BaseModel):
    job_id: str
    running: bool
    total: int
    done: int
    current: str | None = None
    results: list[IngestResultItem]