"""Error classifier and Bayesian provider ranker for AutoMind RSI."""
import re
from pathlib import Path
from typing import Iterable

from rsi.memory_store import MEMORY_PATH, load_memory, record_event

ERROR_PATTERNS: list[tuple[str, str]] = [
    ("API_MODEL_ERROR", r"(model is required|invalid model|model.*not found|404.*model)"),
    ("API_AUTH_ERROR", r"(401|403|invalid api key|unauthorized|permission denied)"),
    ("API_RATE_LIMIT", r"(429|rate limit|quota exceeded|resource exhausted)"),
    ("JSON_PARSE_ERROR", r"(bad json|no json object found|jsondecodeerror)"),
    ("GRADLE_BUILD_FAIL", r"(build failed|what went wrong|compilation failed|gradle)"),
    ("PYTHON_SYNTAX_ERROR", r"(syntaxerror|indentationerror|nameerror|importerror|modulenotfounderror)"),
    ("NETWORK_ERROR", r"(timeout|connectionerror|temporary failure|502|503|504)"),
]


def classify_error(log_text: str) -> str:
    text = (log_text or "").lower()
    if not text.strip():
        return "UNKNOWN"
    for err_type, pattern in ERROR_PATTERNS:
        if re.search(pattern, text):
            return err_type
    return "UNKNOWN"


def extract_error_snippet(log_text: str, max_chars: int = 300) -> str:
    if not log_text:
        return ""
    lines = [ln.strip() for ln in log_text.splitlines() if ln.strip()]
    priority = [ln for ln in lines if re.search(r"(error|failed|exception|what went wrong|unavailable)", ln, re.I)]
    chosen = " | ".join(priority[-3:]) if priority else " | ".join(lines[-3:])
    return chosen[:max_chars]


def rank_providers(providers: Iterable[str], path: Path = MEMORY_PATH) -> list[str]:
    """Ranks providers using Laplace-smoothed reliability score (higher = better)."""
    mem = load_memory(path)
    scores = mem.get("provider_scores", {})

    def score(pid: str) -> float:
        s = scores.get(pid.strip().lower(), {"ok": 0, "fail": 0})
        ok = int(s.get("ok", 0))
        fail = int(s.get("fail", 0))
        return (ok + 1.0) / (ok + fail + 2.0)

    return sorted(providers, key=score, reverse=True)


def get_learned_rules_prompt(limit: int = 10, path: Path = MEMORY_PATH) -> str:
    mem = load_memory(path)
    lessons = mem.get("lessons", [])
    if not lessons:
        return ""
    selected = lessons[-limit:]
    lines = ["### Learned Rules (RSI Memory — Avoid repeating these errors):"]
    for i, rule in enumerate(selected, 1):
        lines.append(f"{i}. {rule}")
    return "\n".join(lines)


def evaluate_and_record(
    provider: str,
    success: bool,
    log_text: str = "",
    lesson: str = "",
    path: Path = MEMORY_PATH,
) -> dict:
    err_type = "NONE" if success else classify_error(log_text)
    snippet = "" if success else extract_error_snippet(log_text)
    record_event(
        provider=provider,
        success=success,
        error_type=err_type,
        snippet=snippet,
        lesson=lesson,
        path=path,
    )
    return {"error_type": err_type, "snippet": snippet}


if __name__ == "__main__":
    # Self-test
    res = evaluate_and_record(
        provider="gemini",
        success=False,
        log_text="Gemini unavailable for planner: model is required.",
        lesson="Always set a valid default Gemini model (gemini-2.5-flash).",
    )
    print("Classified:", res)
    print("Ranked:", rank_providers(["gemini", "mistral", "nvidia", "cohere", "sambanova", "cloudflare"]))
    print(get_learned_rules_prompt())
