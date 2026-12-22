"""Rescore every anonymous world on this branch.

    uv run python scripts/rescore_all.py
    uv run python scripts/rescore_all.py --only model-a
    uv run python scripts/rescore_all.py --skip-done

Writes outputs/rescore_progress.json as it goes. Stops the whole batch if
the judge becomes unavailable.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from eval.capture.llm import JudgeUnavailable  # noqa: E402
from eval.run import main as run_one  # noqa: E402

PROGRESS = REPO / "outputs" / "rescore_progress.json"


def models() -> list[str]:
    names = []
    for p in sorted((REPO / "inputs").glob("model-*")):
        if (p / "world.html").is_file():
            names.append(p.name)
    return names


def load_progress() -> dict:
    if PROGRESS.is_file():
        return json.loads(PROGRESS.read_text(encoding="utf-8"))
    return {"started": None, "done": {}, "failed": {}, "current": None}


def save_progress(data: dict) -> None:
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS.write_text(json.dumps(data, indent=2), encoding="utf-8")


def already_rescored(name: str) -> bool:
    path = REPO / "outputs" / name / "validation.json"
    manifest = REPO / "outputs" / name / "capture" / "manifest.json"
    if not path.is_file() or not manifest.is_file():
        return False
    try:
        val = json.loads(path.read_text(encoding="utf-8"))
        man = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return man.get("version") == 4 and val.get("rubric_version") == 2 and float(val.get("raw_max_score") or 0) >= 280


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--skip-done", action="store_true")
    args = parser.parse_args(argv)

    todo = [n.lower() for n in args.only] if args.only else models()
    progress = load_progress()
    progress["started"] = progress.get("started") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    save_progress(progress)

    for name in todo:
        if args.skip_done and already_rescored(name):
            print(f"skip     {name}  already rescored", flush=True)
            continue
        progress["current"] = name
        save_progress(progress)
        print(f"\n======== {name} ========", flush=True)
        started = time.monotonic()
        try:
            run_one([name])
            progress["done"][name] = {"seconds": round(time.monotonic() - started, 1)}
            progress["failed"].pop(name, None)
        except SystemExit as exc:
            code = int(exc.code or 0)
            if code == 2:
                progress["failed"][name] = "judge unavailable"
                progress["current"] = None
                save_progress(progress)
                raise
            progress["failed"][name] = f"exit {code}"
        except JudgeUnavailable as exc:
            progress["failed"][name] = str(exc)[:300]
            progress["current"] = None
            save_progress(progress)
            raise
        except Exception as exc:
            progress["failed"][name] = str(exc)[:300]
            traceback.print_exc()
        progress["current"] = None
        save_progress(progress)

    print(
        f"\nrescored {len(progress['done'])}  failed {len(progress['failed'])}",
        flush=True,
    )


if __name__ == "__main__":
    main()
