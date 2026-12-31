import asyncio
import os
from typing import AsyncIterator

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from app.schemas.documents import (
    DocumentListResponse,
    IngestStartResponse,
    IngestStatusResponse,
)
from app.services import document_ops, ingest_jobs
from app.util.sse import format_sse

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_SUFFIX = {".txt", ".pdf", ".docx"}


@router.get("", response_model=DocumentListResponse)
def list_documents():
    return {"documents": document_ops.list_documents()}


@router.delete("/{source}")
def delete_document(source: str):
    if not document_ops.delete_document(source):
        raise HTTPException(status_code=404, detail="document_not_found")
    return {"ok": True, "source": source}


@router.get("/{source}/content")
def document_text_content(source: str):
    """TXT 全文 JSON，供前端弹窗阅读（不新开标签）。"""
    path = document_ops.resolve_data_file(source)
    if not path or not path.lower().endswith(".txt"):
        raise HTTPException(status_code=404, detail="text_not_found")
    name = os.path.basename(path)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=415, detail="txt_not_utf8") from exc
    return {"source": name, "content": text}


@router.get("/{source}/file")
def open_document_file(source: str):
    """返回 data/ 下原始文献，供聊天页「参考资料」在新标签页打开。"""
    path = document_ops.resolve_data_file(source)
    if not path:
        raise HTTPException(status_code=404, detail="file_not_found")
    name = os.path.basename(path)
    if name.lower().endswith(".txt"):
        try:
            page = document_ops.txt_preview_html(name, path)
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=415, detail="txt_not_utf8") from exc
        return HTMLResponse(content=page, media_type="text/html; charset=utf-8")

    return FileResponse(
        path,
        media_type=document_ops.media_type_for_path(path),
        filename=name,
        content_disposition_type="inline",
    )


@router.post("/ingest", response_model=IngestStartResponse)
async def start_ingest(files: list[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="no_files")
    pending = []
    for upload in files:
        ext = "." + (upload.filename or "").rsplit(".", 1)[-1].lower()
        if ext not in ALLOWED_SUFFIX:
            raise HTTPException(
                status_code=400,
                detail=f"unsupported_type:{upload.filename}",
            )
        try:
            data = await upload.read()
            pending.append(document_ops.save_upload_bytes(upload.filename or "file", data))
        except OSError as exc:
            raise HTTPException(
                status_code=500,
                detail=f"save_failed:{upload.filename}:{exc}",
            ) from exc
    job_id = ingest_jobs.start_job(pending)
    return {"job_id": job_id}


@router.get("/ingest/{job_id}", response_model=IngestStatusResponse)
def get_ingest_status(job_id: str):
    status = ingest_jobs.public_status(job_id)
    if not status:
        raise HTTPException(status_code=404, detail="job_not_found")
    return status


async def _ingest_sse(job_id: str) -> AsyncIterator[str]:
    while True:
        status = ingest_jobs.public_status(job_id)
        if not status:
            yield format_sse("error", {"code": "job_not_found"})
            return
        yield format_sse("status", status)
        if not status["running"]:
            yield format_sse("done", status)
            return
        await asyncio.sleep(1)


@router.get("/ingest/{job_id}/events")
async def ingest_events(job_id: str):
    from starlette.responses import StreamingResponse

    if not ingest_jobs.public_status(job_id):
        raise HTTPException(status_code=404, detail="job_not_found")
    return StreamingResponse(
        _ingest_sse(job_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )