#!/usr/bin/env python3
"""Send one tiny request to every configured provider and explain each failure."""
import os

import agent_runner as agent

HINTS = {"401": "key galat hai, secret dobara daalein", "403": "key ko is model ki permission nahi",
         "402": "account mein credit/plan chahiye", "404": "model naam badlein (repo variable <PROVIDER>_MODEL)",
         "410": "model band ho chuka hai, <PROVIDER>_MODEL badlein", "429": "quota/rate limit, thodi der baad",
         "400": "request reject hui; key aur model check karein"}


def main() -> int:
    brain = agent.Brain(os.getenv("GEMINI_API_KEY", "").strip())
    rows = ["| Provider | Model | Result |", "|---|---|---|"]
    working = 0
    for p in brain.providers:
        try:
            brain._generate(p, "Reply with the single word OK.", role="fast")
            result, working = "✅ chal raha hai", working + 1
        except Exception as error:
            text = str(error).replace("|", "/").replace("\n", " ")[:160]
            hint = next((v for k, v in HINTS.items() if f" {k}" in text), "")
            result = f"❌ {text} {('→ ' + hint) if hint else ''}"
        rows.append(f"| {p['label']} | {p['models']['fast']} | {result} |")
    rows.append(f"\n{working} of {len(brain.providers)} providers working.")
    report = "\n".join(rows)
    print(report)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(report + "\n")
    return 0 if working else 1


if __name__ == "__main__":
    raise SystemExit(main())
