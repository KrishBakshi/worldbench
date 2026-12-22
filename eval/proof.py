"""A claim is scored only from proof collected by a rendered episode.

Code quotes, source judges, and probe reports are not proof. Proof is a
snapshot, a burst, or a pixel measurement written by a headless Playwright
episode, plus the frame names that support the claim.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def frame_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def claim(claim_id: str, *, held: bool, frames: list[str], measure: dict | None = None, note: str = "") -> dict:
    return {
        "id": claim_id,
        "held": bool(held),
        "frames": frames,
        "measure": measure or {},
        "note": note,
    }


def write_ledger(path: Path, *, world_sha256: str, episodes: list[dict], claims: list[dict]) -> None:
    path.write_text(
        json.dumps(
            {
                "world_sha256": world_sha256,
                "episodes": episodes,
                "claims": claims,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
