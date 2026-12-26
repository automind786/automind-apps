"""AI-powered error reflector for AutoMind RSI (stdlib only, multi-provider)."""
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from rsi.evaluator import classify_error, extract_error_snippet, rank_providers
from rsi.memory_store import MEMORY_PATH, record_event

SYSTEM_PROMPT = (
    "You are an automated CI/CD debugging assistant for an Android & Python repo. "
    "Analyze the error log and reply ONLY with a single valid JSON object (no markdown fences) "
    'matching this exact schema: {"root_cause": "short sentence", "lesson": "one actionable rule to prevent this error", "severity": "low|medium|high"}.'
)


def _extract_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    cleaned = re.sub(r"```(?:json)?", "", text).replace("```", "").strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        obj = json.loads(cleaned[start : end + 1])
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _http_post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int = 25) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_configured_providers() -> dict[str, dict[str, str]]:
    providers: dict[str, dict[str, str]] = {}

    if os.getenv("GEMINI_API_KEY", "").strip():
        providers["gemini"] = {
            "type": "gemini",
            "key": os.getenv("GEMINI_API_KEY", "").strip(),
            "model": os.getenv("GEMINI_MODEL", "").strip() or "gemini-2.5-flash",
        }

    oai_specs = [
        ("mistral", "MISTRAL_API_KEY", "https://api.mistral.ai/v1/chat/completions", "mistral-small-latest"),
        ("nvidia", "NVIDIA_API_KEY", "https://integrate.api.nvidia.com/v1/chat/completions", "meta/llama-3.1-70b-instruct"),
        ("cohere", "COHERE_API_KEY", "https://api.cohere.ai/compatibility/v1/chat/completions", "command-a-03-2025"),
        ("sambanova", "SAMBANOVA_API_KEY", "https://api.sambanova.ai/v1/chat/completions", "Meta-Llama-3.3-70B-Instruct"),
    ]
    for pid, env_key, url, default_model in oai_specs:
        key = os.getenv(env_key, "").strip()
        if key:
            providers[pid] = {"type": "openai", "key": key, "url": url, "model": default_model}

    cf_tok = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    cf_acc = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if cf_tok and cf_acc:
        providers["cloudflare"] = {
            "type": "openai",
            "key": cf_tok,
            "url": f"https://api.cloudflare.com/client/v4/accounts/{cf_acc}/ai/v1/chat/completions",
            "model": os.getenv("CLOUDFLARE_MODEL", "").strip() or "@cf/meta/llama-3.1-8b-instruct-fast",
        }

    return providers


def _call_provider(cfg: dict[str, str], user_prompt: str) -> str:
    if cfg["type"] == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['model']}:generateContent?key={cfg['key']}"
        payload = {
            "contents": [{"parts": [{"text": f"{SYSTEM_PROMPT}\n\n{user_prompt}"}]}],
            "generationConfig": {"temperature": 0.1},
        }
        res = _http_post_json(url, payload, {})
        return res["candidates"][0]["content"]["parts"][0]["text"]

    payload = {
        "model": cfg["model"],
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    res = _http_post_json(cfg["url"], payload, {"Authorization": f"Bearer {cfg['key']}"})
    return res["choices"][0]["message"]["content"]


def reflect_on_error(log_text: str, path: Path = MEMORY_PATH) -> dict[str, Any]:
    """Analyzes an error log via best-ranked available AI provider and saves the lesson."""
    err_type = classify_error(log_text)
    snippet = extract_error_snippet(log_text, max_chars=800)
    configured = _get_configured_providers()

    if not configured:
        lesson = f"[{err_type}] Inspect error log: {snippet[:140]}"
        record_event(provider="local-fallback", success=True, error_type=err_type, snippet=snippet, lesson=lesson, path=path)
        return {"provider": "local-fallback", "root_cause": snippet[:140], "lesson": lesson, "severity": "medium"}

    ordered = rank_providers(list(configured.keys()), path=path)
    user_prompt = f"Error type: {err_type}\nLog snippet:\n{snippet}"

    for pid in ordered:
        try:
            raw = _call_provider(configured[pid], user_prompt)
            parsed = _extract_json(raw)
            if parsed and parsed.get("lesson"):
                lesson = str(parsed["lesson"]).strip()
                root_cause = str(parsed.get("root_cause", "")).strip()
                severity = str(parsed.get("severity", "medium")).strip().lower()
                record_event(provider=pid, success=True, error_type=err_type, snippet=snippet, lesson=lesson, path=path)
                return {"provider": pid, "root_cause": root_cause, "lesson": lesson, "severity": severity}
            record_event(provider=pid, success=False, error_type="JSON_PARSE_ERROR", snippet=raw[:200], path=path)
        except Exception as exc:
            record_event(provider=pid, success=False, error_type="NETWORK_ERROR", snippet=str(exc)[:200], path=path)

    return {"provider": "none", "root_cause": snippet[:140], "lesson": "", "severity": "high"}


if __name__ == "__main__":
    out = reflect_on_error("BUILD FAILED in 3s\nWhat went wrong: Could not resolve Gradle dependency.")
    print("Reflection result:", json.dumps(out, indent=2))
