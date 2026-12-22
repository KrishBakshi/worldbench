"""Build anonymous model folders for the rewiring-rubrics branch.

    uv run python scripts/anonymize_models.py

Creates data/anon_map.json (gitignored), symlinks inputs/model-1xx and
outputs/model-1xx, and rewrites .cursorignore so only the anonymous
folders are visible. Real names stay on disk for the pipeline.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
INPUTS = REPO / "inputs"
OUTPUTS = REPO / "outputs"
MAP_PATH = REPO / "data" / "anon_map.json"
CURSORIGNORE = REPO / ".cursorignore"
LOCK_BEGIN = "# ── rewiring-rubrics branch lock (generated) ─────────────────────────"
LOCK_END = "# ── end rewiring-rubrics branch lock ─────────────────────────────────"


def _real_dirs(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    names = []
    for p in sorted(root.iterdir()):
        if not p.is_dir() or p.name.startswith("."):
            continue
        if p.name.startswith("model-"):
            continue
        names.append(p.name)
    return names


def _anon_id(index: int) -> str:
    # Model-A .. Model-Z, then Model-101, Model-102, ...
    if index < 26:
        return f"Model-{chr(ord('A') + index)}"
    return f"Model-{101 + (index - 26)}"


def _folder(anon: str) -> str:
    return anon.lower()


def _link(src: Path, dest: Path) -> None:
    if dest.is_symlink() or dest.exists():
        if dest.is_symlink() and dest.resolve() == src.resolve():
            return
        if dest.is_symlink():
            dest.unlink()
        else:
            return
    dest.symlink_to(src.name)


def _rewrite_cursorignore(real_inputs: list[str], real_outputs: list[str]) -> None:
    original = CURSORIGNORE.read_text(encoding="utf-8") if CURSORIGNORE.is_file() else ""
    if LOCK_BEGIN in original and LOCK_END in original:
        pre = original.split(LOCK_BEGIN)[0].rstrip() + "\n\n"
        post = original.split(LOCK_END, 1)[1].lstrip("\n")
    else:
        pre = original.rstrip() + "\n\n"
        post = ""
    lines = [
        LOCK_BEGIN,
        "# Only this local branch's anonymous model folders are visible.",
        "# Real model names, the identity map, and other worktrees stay hidden.",
        "data/anon_map.json",
        ".anon/",
        "",
    ]
    for name in real_inputs:
        lines.append(f"inputs/{name}/")
        lines.append(f"inputs/{name}")
    for name in real_outputs:
        lines.append(f"outputs/{name}/")
        lines.append(f"outputs/{name}")
    lines.append(LOCK_END)
    text = pre + "\n".join(lines) + "\n"
    if post:
        text += "\n" + post
    CURSORIGNORE.write_text(text, encoding="utf-8")


def _rewrite_tracked_names(by_real: dict[str, str]) -> int:
    """Replace scored-model names in tracked text with anonymous ids."""
    skip = {".git", ".venv", "venv", "inputs", "outputs", "dry_runs", "data", "node_modules"}
    exts = {".py", ".md", ".yaml", ".yml", ".json", ".txt", ".cff", ".toml"}
    pairs = sorted(by_real.items(), key=lambda kv: len(kv[0]), reverse=True)
    # Historical short names used in comments.
    extras = {
        "Model-D": by_real.get("Model-D"),
        "Model-T": by_real.get("Model-T"),
        "Model-W": by_real.get("Model-W"),
    }
    for short, anon in extras.items():
        if anon:
            pairs.append((short, anon))
    pairs = sorted({k: v for k, v in pairs if v}.items(), key=lambda kv: len(kv[0]), reverse=True)
    changed = 0
    for path in REPO.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in exts:
            continue
        if any(part in skip for part in path.parts):
            continue
        if path.name in {"uv.lock", "anon_map.json"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        new = text
        for real, anon in pairs:
            # Do not rewrite provider model ids such as vendor/name:free.
            new = re.sub(rf"(?<![\w./-]){re.escape(real)}(?![\w./-])", anon, new)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed += 1
    return changed


def main() -> None:
    reals = sorted(set(_real_dirs(INPUTS)) | set(_real_dirs(OUTPUTS)))
    by_real = {name: _anon_id(i) for i, name in enumerate(reals)}
    MAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    MAP_PATH.write_text(
        json.dumps({"by_real": by_real, "by_anon": {v: k for k, v in by_real.items()}}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    for real, anon in by_real.items():
        folder = _folder(anon)
        src_in = INPUTS / real
        if src_in.is_dir():
            _link(src_in, INPUTS / folder)
        src_out = OUTPUTS / real
        if src_out.is_dir():
            _link(src_out, OUTPUTS / folder)
    _rewrite_cursorignore(_real_dirs(INPUTS), _real_dirs(OUTPUTS))
    n = _rewrite_tracked_names(by_real)
    print(f"mapped {len(by_real)} models; rewrote names in {n} tracked files")
    for anon in by_real.values():
        print(f"  {anon:10}  {_folder(anon)}")


if __name__ == "__main__":
    main()
