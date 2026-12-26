"""Isolated git sandbox, verification gates, and auto-rollback for AutoMind RSI."""
import json
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROTECTED_PREFIXES = (
    ".github/workflows/",
    "agent_runner.py",
)


def _run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True)


def current_branch(repo_dir: Path = Path(".")) -> str:
    res = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_dir)
    return res.stdout.strip() if res.returncode == 0 else "main"


def is_clean_tree(repo_dir: Path = Path(".")) -> bool:
    res = _run(["git", "status", "--porcelain"], cwd=repo_dir)
    return res.returncode == 0 and res.stdout.strip() == ""


def verify_python_syntax(files: list[Path]) -> tuple[bool, str]:
    py_files = [str(f) for f in files if f.suffix == ".py" and f.exists()]
    if not py_files:
        return True, "No Python files to check."
    res = _run(["python3", "-m", "py_compile", *py_files])
    return (res.returncode == 0, (res.stderr or res.stdout).strip())


def verify_json_files(files: list[Path]) -> tuple[bool, str]:
    for f in files:
        if f.suffix == ".json" and f.exists():
            try:
                json.loads(f.read_text(encoding="utf-8"))
            except Exception as exc:
                return False, f"Invalid JSON in {f}: {exc}"
    return True, "All JSON files valid."


def run_repo_selftest(repo_dir: Path = Path(".")) -> tuple[bool, str]:
    selftest = repo_dir / "selftest.py"
    if not selftest.exists():
        return True, "No selftest.py found; skipped."
    res = _run(["python3", "selftest.py"], cwd=repo_dir)
    return (res.returncode == 0, (res.stderr or res.stdout).strip()[-400:])


def check_patch_safety(patch_text: str, allow_protected: bool = False) -> tuple[bool, str]:
    if not patch_text or not patch_text.strip():
        return False, "Empty patch."
    if not allow_protected:
        for line in patch_text.splitlines():
            if line.startswith("+++ b/") or line.startswith("--- a/"):
                rel = line[6:].strip()
                if any(rel == p or rel.startswith(p) for p in PROTECTED_PREFIXES):
                    return False, f"Blocked edit to protected path: {rel}"
    return True, "Patch paths allowed."


def test_patch_in_sandbox(
    patch_text: str,
    repo_dir: Path = Path("."),
    allow_protected: bool = False,
) -> dict[str, Any]:
    """Applies a unified diff on an isolated branch, runs gates, and always restores original state if failed."""
    safe, reason = check_patch_safety(patch_text, allow_protected=allow_protected)
    if not safe:
        return {"ok": False, "stage": "policy", "detail": reason}

    orig_branch = current_branch(repo_dir)
    if not is_clean_tree(repo_dir):
        return {"ok": False, "stage": "precheck", "detail": "Working tree is not clean; commit or stash first."}

    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    sandbox_branch = f"rsi/auto-{ts}"

    with tempfile.NamedTemporaryFile("w", suffix=".patch", delete=False, encoding="utf-8") as tmp:
        tmp.write(patch_text)
        patch_path = Path(tmp.name)

    try:
        # 1. Dry-run apply check before touching any branch
        chk = _run(["git", "apply", "--check", str(patch_path)], cwd=repo_dir)
        if chk.returncode != 0:
            return {"ok": False, "stage": "apply_check", "detail": (chk.stderr or chk.stdout).strip()}

        # 2. Create isolated branch
        br = _run(["git", "checkout", "-b", sandbox_branch], cwd=repo_dir)
        if br.returncode != 0:
            return {"ok": False, "stage": "branch", "detail": br.stderr.strip()}

        # 3. Apply patch
        ap = _run(["git", "apply", str(patch_path)], cwd=repo_dir)
        if ap.returncode != 0:
            _rollback(repo_dir, orig_branch, sandbox_branch)
            return {"ok": False, "stage": "apply", "detail": ap.stderr.strip()}

        # 4. Collect changed files & run verification gates
        diff = _run(["git", "diff", "--name-only"], cwd=repo_dir)
        changed = [repo_dir / line.strip() for line in diff.stdout.splitlines() if line.strip()]

        for gate_name, (ok, msg) in [
            ("py_compile", verify_python_syntax(changed)),
            ("json_check", verify_json_files(changed)),
            ("selftest", run_repo_selftest(repo_dir)),
        ]:
            if not ok:
                _rollback(repo_dir, orig_branch, sandbox_branch)
                return {"ok": False, "stage": gate_name, "detail": msg}

        # 5. Commit on sandbox branch only (never merges into main)
        _run(["git", "add", "-A"], cwd=repo_dir)
        _run(["git", "commit", "-m", f"RSI sandbox patch ({sandbox_branch})"], cwd=repo_dir)
        _run(["git", "checkout", orig_branch], cwd=repo_dir)

        return {
            "ok": True,
            "stage": "passed",
            "sandbox_branch": sandbox_branch,
            "changed_files": [str(f.relative_to(repo_dir)) for f in changed],
        }
    finally:
        patch_path.unlink(missing_ok=True)


def _rollback(repo_dir: Path, orig_branch: str, sandbox_branch: str) -> None:
    _run(["git", "reset", "--hard"], cwd=repo_dir)
    _run(["git", "clean", "-fd"], cwd=repo_dir)
    _run(["git", "checkout", orig_branch], cwd=repo_dir)
    _run(["git", "branch", "-D", sandbox_branch], cwd=repo_dir)


if __name__ == "__main__":
    # Safe self-test (no repo mutation)
    ok_mem, msg_mem = verify_json_files([Path(".automind/rsi_memory.json")])
    ok_py, msg_py = verify_python_syntax([Path("rsi/memory_store.py"), Path("rsi/evaluator.py"), Path("rsi/reflector.py"), Path("rsi/sandbox.py")])
    blocked, b_msg = check_patch_safety("--- a/agent_runner.py\n+++ b/agent_runner.py\n")
    print("Python syntax:", ok_py, msg_py or "OK")
    print("JSON memory:", ok_mem, msg_mem)
    print("Protected file blocked:", not blocked, f"({b_msg})")
