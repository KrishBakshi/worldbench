"""Recapture and regrade the current top anonymous models.

    uv run python scripts/regrade_top.py --n 10
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from eval.capture.run import capture  # noqa: E402
from eval.run import main as run_one  # noqa: E402


def ranked(n: int) -> list[str]:
    rows = []
    for folder in (REPO / "outputs").glob("model-*"):
        path = folder / "validation.json"
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        rows.append((float(data.get("total_score") or 0), folder.name))
    rows.sort(reverse=True)
    return [name for _, name in rows[:n]]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=10)
    parser.add_argument("--skip-capture", action="store_true")
    args = parser.parse_args()
    names = ranked(args.n)
    print("top", ", ".join(names), flush=True)
    for name in names:
        out = REPO / "outputs" / name
        if not args.skip_capture:
            print(f"capture  {name}", flush=True)
            capture(out, force=True)
        print(f"grade    {name}", flush=True)
        run_one([name])


if __name__ == "__main__":
    main()
