from fastapi import APIRouter, HTTPException

from app.schemas.chat import (
    ConversationDetail,
    ConversationListResponse,
    ConversationUpdate,
)
from app.services import chat_store, conversation_ops

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("", response_model=ConversationListResponse)
def list_conversations():
    return conversation_ops.list_summaries()


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: str):
    conv = chat_store.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="conversation_not_found")
    return conv


@router.post("", response_model=ConversationDetail)
def create_conversation():
    _, current_id = chat_store.ensure_at_least_one_conversation()
    return conversation_ops.start_new(current_id)


@router.put("/{conversation_id}", response_model=ConversationDetail)
def update_conversation(conversation_id: str, body: ConversationUpdate):
    conv = chat_store.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="conversation_not_found")
    if body.title is not None:
        conv["title"] = body.title
    if body.messages is not None:
        conv["messages"] = body.messages
    chat_store.save_conversation(conv)
    return chat_store.get_conversation(conversation_id)


@router.delete("/{conversation_id}")
def delete_conversation(conversation_id: str):
    conv = chat_store.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="conversation_not_found")
    new_current = chat_store.delete_conversation(conversation_id)
    return {"ok": True, "current_id": new_current}

