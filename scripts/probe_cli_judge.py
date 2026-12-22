"""Ask each local CLI one tiny structured question. No repo files, no images.

    uv run python scripts/probe_cli_judge.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.cli_endpoint import complete  # noqa: E402

PROMPT = (
    "Answer with JSON only, no markdown. "
    '{"ok": true, "sum": 2+2} but replace 2+2 with the integer result.'
)


def main() -> None:
    results = {}
    for backend in ("claude", "grok", "pi"):
        try:
            text = complete(backend, PROMPT, timeout=120)
            results[backend] = {"ok": True, "text": text[:400]}
        except Exception as exc:
            results[backend] = {"ok": False, "error": str(exc)[:400]}
        print(backend, json.dumps(results[backend])[:300], flush=True)
    Path("/tmp/wb-cli-probe.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
