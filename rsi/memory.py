"""One memory for AutoMind: coding lessons and provider reliability."""
import json
import os
import tempfile
import threading
from pathlib import Path

MEMORY_PATH = Path(".automind/rsi_memory.json")
_LOCK = threading.Lock()


def load_memory() -> dict:
    try:
        data = json.loads(MEMORY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict) or data.get("version") != 2:
        data = {"version": 2}  # version 1 held generic, unverified entries
    data.setdefault("lessons", [])
    data.setdefault("provider_scores", {})
    return data


def save_memory(data: dict) -> None:
    MEMORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=MEMORY_PATH.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    os.replace(tmp, MEMORY_PATH)


def score(provider: str, ok: bool) -> None:
    with _LOCK:
        data = load_memory()
        entry = data["provider_scores"].setdefault(provider, {"ok": 0, "fail": 0})
        entry["ok" if ok else "fail"] += 1
        if entry["ok"] + entry["fail"] > 40:  # forget old history gradually
            entry["ok"], entry["fail"] = entry["ok"] // 2, entry["fail"] // 2
        save_memory(data)


def reliability(provider: str) -> float:
    entry = load_memory()["provider_scores"].get(provider, {})
    return (entry.get("ok", 0) + 1) / (entry.get("ok", 0) + entry.get("fail", 0) + 2)
