# AutoMind Apps

This repository contains generated app/website projects. AutoMind Studio itself is hosted separately in `automind-gb`.

## Strict build routing

- AutoMind Studio dispatches `.github/workflows/agent_build.yml` with the required `target` input (`apk` or `web`).
- `web`: the agent may change only root `index.html`, `style.css`, and `app.js`. After a successful agent commit, only `pages.yml` is dispatched.
- `apk`: the agent may change only native Gradle Android project files (`settings.gradle[.kts]`, root Gradle files, `app/**`, and `gradle/**`). After a successful agent commit, only `build_apk.yml` is dispatched.
- Neither deployment workflow listens to `workflow_run` or blindly triggers from another workflow.

## GitHub Actions secrets

Add any AI provider keys you use under **Settings → Secrets and variables → Actions**:

- `GEMINI_API_KEY`
- `OPENAI_API_KEY`
- `ANTHROPIC_API_KEY`
- `DEEPSEEK_API_KEY`
- `OPENROUTER_API_KEY`
- `GROQ_API_KEY`
- `CLOUDFLARE_API_TOKEN` (Workers AI API token)
- `CLOUDFLARE_ACCOUNT_ID` (Cloudflare account ID)

For Cloudflare Workers AI, both Cloudflare secrets are required. The runner uses the OpenAI-compatible Workers AI endpoint from GitHub Actions, so browser CORS is not involved. Optional repository variable: `CLOUDFLARE_MODEL` (default `@cf/meta/llama-3.1-8b-instruct-fast`).

## Build workflows

- `Agent Build`: manually dispatched by AutoMind Studio with explicit `target`.
- `Build Native Android APK`: runs `gradle assembleDebug` against a native Android Gradle project.
- `Deploy Static Web App`: publishes only the three root web files.
- `Apps Repository Checks`: syntax and offline checks; does not deploy or build an APK.

For GitHub Pages, enable Pages with **GitHub Actions** as the source.
