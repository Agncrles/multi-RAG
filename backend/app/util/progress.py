def progress_record(state: dict | None) -> dict | None:
    """持久化助手消息里的 progress 字段（回放时可折叠展示检索过程）。"""
    if not state or not state.get("logs"):
        return None
    return {
        "macro_step": int(state.get("macro_step") or 3),
        "progress_pct": int(state.get("progress_pct") or 100),
        "done": True,
        "failed": bool(state.get("failed")),
        "logs": state.get("logs") or [],
        "total_sec": state.get("total_sec"),
    }


def title_from_user_text(text: str) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= 16:
        return compact or "新对话"
    return compact[:16] + "…"