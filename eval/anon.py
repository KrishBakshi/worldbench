"""Anonymous model ids for this branch.

Real folder names under inputs/ and outputs/ stay on disk. Every public
surface — CLI args, logs, reports written for review — uses Model-101,
Model-102, … The mapping lives in data/anon_map.json, which is gitignored
and cursorignored so a rubric pass cannot see which system built a world.
"""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MAP_PATH = REPO_ROOT / "data" / "anon_map.json"


def _load() -> dict:
    if not MAP_PATH.is_file():
        return {"by_real": {}, "by_anon": {}}
    data = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    by_real = {str(k): str(v) for k, v in (data.get("by_real") or {}).items()}
    by_anon = {v: k for k, v in by_real.items()}
    by_anon.update({str(k): str(v) for k, v in (data.get("by_anon") or {}).items()})
    return {"by_real": by_real, "by_anon": by_anon}


def resolve(name: str) -> str:
    """CLI / folder name -> real on-disk folder. Unknown names pass through."""
    key = name.strip()
    mapped = _load()["by_anon"].get(key) or _load()["by_anon"].get(key.lower())
    if mapped:
        return mapped
    # Accept Model-101 and model-101 alike.
    folded = {k.lower(): v for k, v in _load()["by_anon"].items()}
    return folded.get(key.lower(), key)


def public_name(name: str) -> str:
    """Real folder -> Model-101. Unknown names pass through."""
    mapped = _load()["by_real"].get(name)
    return mapped or name


def mapping() -> dict[str, str]:
    return dict(_load()["by_real"])
