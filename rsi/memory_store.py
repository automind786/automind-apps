"""Atomic, versioned memory store for AutoMind RSI."""
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MEMORY_PATH = Path(".automind/rsi_memory.json")
MAX_HISTORY = 50
MAX_LESSONS = 30

DEFAULT_MEMORY: dict[str, Any] = {
    "version": 1,
    "lessons": [],
    "provider_scores": {},
    "history": [],
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def load_memory(path: Path = MEMORY_PATH) -> dict[str, Any]:
    if not path.exists():
        return json.loads(json.dumps(DEFAULT_MEMORY))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return json.loads(json.dumps(DEFAULT_MEMORY))
        for k, v in DEFAULT_MEMORY.items():
            data.setdefault(k, json.loads(json.dumps(v)))
        return data
    except (json.JSONDecodeError, OSError):
        return json.loads(json.dumps(DEFAULT_MEMORY))


def save_memory(data: dict[str, Any], path: Path = MEMORY_PATH) -> None:
    """Atomic write so a crash never corrupts rsi_memory.json."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp:
            json.dump(data, tmp, indent=2, ensure_ascii=False)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def record_event(
    provider: str,
    success: bool,
    error_type: str = "NONE",
    snippet: str = "",
    lesson: str = "",
    path: Path = MEMORY_PATH,
) -> dict[str, Any]:
    mem = load_memory(path)

    # Update provider score
    pid = (provider or "unknown").strip().lower()
    stats = mem["provider_scores"].setdefault(pid, {"ok": 0, "fail": 0, "last_seen": ""})
    stats["ok" if success else "fail"] += 1
    stats["last_seen"] = _now_iso()

    # Append bounded history
    mem["history"].append({
        "time": _now_iso(),
        "provider": pid,
        "success": bool(success),
        "error_type": error_type,
        "snippet": (snippet or "")[:300],
    })
    mem["history"] = mem["history"][-MAX_HISTORY:]

    # Deduplicated lessons
    clean_lesson = (lesson or "").strip()
    if clean_lesson and clean_lesson not in mem["lessons"]:
        mem["lessons"].append(clean_lesson)
        mem["lessons"] = mem["lessons"][-MAX_LESSONS:]

    save_memory(mem, path)
    return mem
