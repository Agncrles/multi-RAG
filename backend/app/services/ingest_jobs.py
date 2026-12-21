import threading
import uuid
from copy import deepcopy

_LOCK = threading.Lock()
_JOBS: dict[str, dict] = {}


def job_view(job_id: str) -> dict | None:
    with _LOCK:
        job = _JOBS.get(job_id)
        return deepcopy(job) if job else None


def any_running() -> bool:
    with _LOCK:
        return any(j.get("running") for j in _JOBS.values())


def start_job(pending: list[tuple[str, str]]) -> str:
    job_id = str(uuid.uuid4())
    with _LOCK:
        _JOBS[job_id] = {
            "running": True,
            "pending": list(pending),
            "total": len(pending),
            "current": pending[0][0] if pending else None,
            "results": [],
        }
    threading.Thread(target=_worker, args=(job_id,), daemon=True).start()
    return job_id


def _worker(job_id: str) -> None:
    from knowledge import KnowledgeBaseService, sync_index

    sync_index()
    service = KnowledgeBaseService()
    while True:
        with _LOCK:
            job = _JOBS.get(job_id)
            if not job or not job["pending"]:
                break
            display_name, save_path = job["pending"].pop(0)
            job["current"] = display_name
        try:
            result = service.upload_by_file(save_path)
            outcome = {"name": display_name, "ok": True, "result": result}
        except UnicodeDecodeError:
            outcome = {
                "name": display_name,
                "ok": False,
                "result": "不是 UTF-8 文本，没有入库",
            }
        except OSError as exc:
            outcome = {
                "name": display_name,
                "ok": False,
                "result": f"保存失败：{exc}",
            }
        except Exception as exc:
            outcome = {
                "name": display_name,
                "ok": False,
                "result": f"解析失败：{exc}",
            }
        with _LOCK:
            job = _JOBS.get(job_id)
            if job:
                job["results"].append(outcome)
    with _LOCK:
        job = _JOBS.get(job_id)
        if job:
            job["running"] = False
            job["current"] = None


def public_status(job_id: str) -> dict | None:
    job = job_view(job_id)
    if not job:
        return None
    return {
        "job_id": job_id,
        "running": bool(job.get("running")),
        "total": int(job.get("total") or 0),
        "done": len(job.get("results") or []),
        "current": job.get("current"),
        "results": job.get("results") or [],
    }