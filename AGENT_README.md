# AutoMind Apps Agent

This repository is the target for generated projects. The AutoMind Studio dashboard is hosted separately in `automind-gb`.

## Strict target routing

AutoMind Studio dispatches `.github/workflows/agent_build.yml` with an explicit `target` input.

- `web`: only root `index.html`, `style.css`, and `app.js` may be created or edited. A successful run dispatches only `pages.yml`.
- `apk`: only native Android Gradle project files may be created or edited (`settings.gradle[.kts]`, root Gradle files, `gradle.properties`, `app/**`, and `gradle/**`). A successful run dispatches only `build_apk.yml`.
- `build_apk.yml` runs `gradle assembleDebug` on the native project; it does not wrap web pages in Capacitor.
- No downstream workflow uses `workflow_run`.

## Agent files

- `agent_runner.py`: provider routing, strict target allowlists, planning, single-writer coding, validation and repair.
- `master_prompt.txt`: current request/spec.
- `tasks.json`: resumable task state.
- `agent_log.md`: recent run summaries.
- `selftest.py`: offline unit/integration tests.
- `web_check.py`: browser smoke test for web builds.

## Local checks

```bash
python -m pip install -r requirements.txt
python selftest.py
python -m compileall -q .
node --check app.js
python web_check.py
```

The self-test uses mocks and does not spend live API credits.
