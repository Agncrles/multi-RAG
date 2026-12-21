from fastapi import APIRouter, HTTPException

from app.schemas.chat import CurrentConversationRequest
from app.services import conversation_ops

router = APIRouter(prefix="/chat-state", tags=["chat-state"])


@router.put("/current")
def set_current_conversation(body: CurrentConversationRequest):
    try:
        conversation_ops.select_conversation(body.conversation_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="conversation_not_found") from None
    return {"ok": True, "current_id": body.conversation_id}