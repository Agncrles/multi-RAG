import asyncio
from typing import AsyncIterator

from fastapi import APIRouter, File, HTTPException, UploadFile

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