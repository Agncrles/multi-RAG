import asyncio
import threading
from collections.abc import AsyncIterator
from typing import Any

from app.deps import get_rag_service
from app.services import chat_store, conversation_ops
from app.util.progress import progress_record, title_from_user_text
from app.util.sse import format_sse
from app.util.error_record import error_record


async def stream_ask(
    question: str,
    use_rag: bool,
    conversation_id: str | None,
    history: list[dict[str, Any]] | None,
) -> AsyncIterator[str]:
    conv = None
    rag_history: list[dict]

    if conversation_id:
        conv = chat_store.get_conversation(conversation_id)
        if not conv:
            yield format_sse("error", {"code": "conversation_not_found", "message": "对话不存在"})
            return
        if not any(m.get("role") == "user" for m in conv["messages"]):
            conv["title"] = title_from_user_text(question)
        conv["messages"].append({"role": "user", "content": question})
        chat_store.save_conversation(conv)
        chat_store.save_current_id(conversation_id)
        rag_history = conversation_ops.history_for_rag(conv["messages"][:-1])
    elif history is not None:
        rag_history = conversation_ops.history_for_rag(history)
    else:
        rag_history = []

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    last_state: dict = {}

    def on_progress(state: dict) -> None:
        last_state.clear()
        last_state.update(state)
        loop.call_soon_threadsafe(queue.put_nowait, ("progress", state))

    def run() -> None:
        try:
            answer, state = get_rag_service().ask_tracked(
                question,
                rag_history,
                on_progress=on_progress,
                use_rag=use_rag,
            )
            loop.call_soon_threadsafe(
                queue.put_nowait, ("done", answer, state or last_state.copy())
            )
        except Exception as exc:
            stage = ""
            for entry in reversed(last_state.get("logs") or []):
                title = entry.get("title", "")
                if entry.get("status") == "failed" and title != "本轮中断":
                    stage = title
                    break
            err = error_record(exc, stage)
            loop.call_soon_threadsafe(
                queue.put_nowait,
                ("error", exc, err, dict(last_state)),
            )

    threading.Thread(target=run, daemon=True).start()

    while True:
        item = await queue.get()
        kind = item[0]

        if kind == "progress":
            yield format_sse("progress", item[1])
            continue

        if kind == "done":
            answer, state = item[1], item[2]
            record = progress_record(state)
            if conv is not None:
                conv["messages"].append(
                    {
                        "role": "assistant",
                        "content": answer,
                        "progress": record,
                    }
                )
                chat_store.save_conversation(conv)
            yield format_sse(
                "done",
                {"answer": answer, "progress": record, "conversation_id": conversation_id},
            )
            return

        if kind == "error":
            _exc, err_payload, state = item[1], item[2], item[3]
            failed_progress = progress_record({**state, "failed": True}) or state
            if conv is not None:
                conv["messages"].append({"role": "assistant", **err_payload})
                chat_store.save_conversation(conv)
            yield format_sse(
                "error",
                {
                    "error": err_payload,
                    "progress": failed_progress,
                    "conversation_id": conversation_id,
                },
            )
            return