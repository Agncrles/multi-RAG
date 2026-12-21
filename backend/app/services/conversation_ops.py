from datetime import datetime

from app.services import chat_store


def history_groups(conversations: list[dict]) -> list[dict]:
    """与 app_file_upload._history_groups 一致。"""
    today = datetime.now().date()
    buckets = {"今天": [], "昨天": [], "七天内": [], "更早": []}
    for conv in conversations:
        day_str = (conv.get("updated_time") or "")[:10]
        try:
            conv_day = datetime.strptime(day_str, "%Y-%m-%d").date()
        except ValueError:
            buckets["更早"].append(conv["id"])
            continue
        delta = (today - conv_day).days
        if delta == 0:
            buckets["今天"].append(conv["id"])
        elif delta == 1:
            buckets["昨天"].append(conv["id"])
        elif delta <= 7:
            buckets["七天内"].append(conv["id"])
        else:
            buckets["更早"].append(conv["id"])
    return [
        {"label": name, "conversation_ids": ids}
        for name, ids in buckets.items()
        if ids
    ]


def list_summaries() -> dict:
    conversations, current_id = chat_store.ensure_at_least_one_conversation()
    summaries = [
        {
            "id": c["id"],
            "title": c["title"],
            "updated_time": c["updated_time"],
        }
        for c in conversations
    ]
    return {
        "current_id": current_id,
        "conversations": summaries,
        "groups": history_groups(conversations),
    }


def start_new(current_id: str) -> dict:
    conversations, _ = chat_store.ensure_at_least_one_conversation()
    current = next((c for c in conversations if c["id"] == current_id), conversations[0])
    if not current["messages"]:
        chat_store.save_current_id(current["id"])
        return {
            "id": current["id"],
            "title": current["title"],
            "messages": current["messages"],
            "updated_time": current["updated_time"],
        }
    conv = chat_store.blank_conversation()
    chat_store.save_conversation(conv)
    chat_store.save_current_id(conv["id"])
    return conv


def select_conversation(conversation_id: str) -> None:
    if not chat_store.get_conversation(conversation_id):
        raise ValueError("conversation_not_found")
    chat_store.save_current_id(conversation_id)


def history_for_rag(messages: list[dict]) -> list[dict]:
    """去掉 failed 助手消息，供 ask_tracked 使用。"""
    return [m for m in messages if not m.get("failed")]