from typing import Any

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: str
    content: str | None = None
    failed: bool | None = None
    progress: dict[str, Any] | None = None
    title: str | None = None
    detail: str | None = None
    stage: str | None = None
    exc_name: str | None = None
    raw: str | None = None

    model_config = {"extra": "allow"}


class ConversationSummary(BaseModel):
    id: str
    title: str
    updated_time: str


class HistoryGroup(BaseModel):
    label: str
    conversation_ids: list[str]


class ConversationListResponse(BaseModel):
    current_id: str
    conversations: list[ConversationSummary]
    groups: list[HistoryGroup]


class ConversationDetail(BaseModel):
    id: str
    title: str
    updated_time: str
    messages: list[dict[str, Any]]


class ConversationUpdate(BaseModel):
    title: str | None = None
    messages: list[dict[str, Any]] | None = None


class CurrentConversationRequest(BaseModel):
    conversation_id: str


class ChatStreamRequest(BaseModel):
    question: str = Field(..., min_length=1)
    use_rag: bool = True
    conversation_id: str | None = None
    history: list[dict[str, Any]] | None = None