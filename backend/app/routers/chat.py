from fastapi import APIRouter
from starlette.responses import StreamingResponse

from app.schemas.chat import ChatStreamRequest
from app.services.rag_stream import stream_ask

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/stream")
async def chat_stream(body: ChatStreamRequest):
    return StreamingResponse(
        stream_ask(
            question=body.question.strip(),
            use_rag=body.use_rag,
            conversation_id=body.conversation_id,
            history=body.history,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )