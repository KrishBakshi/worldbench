"""What a code probe is allowed to read of world.html.

Current worlds fit in one call. Worlds ~1000x larger will not: a single
paste of the whole source blows the probe's token cap and also lets a
judge score by recognising a familiar coding style. Past the budget, the
probe sees numbered windows around biome aliases and placement verbs,
not the whole file.
"""

from __future__ import annotations

import re
from pathlib import Path

from eval.capture.llm import setting

WINDOW = 40
ALIAS_RE_CACHE: dict[tuple[str, ...], re.Pattern[str]] = {}


def max_source_chars() -> int:
    return int(setting("probe", "max_source_chars"))


def _alias_re(aliases: tuple[str, ...]) -> re.Pattern[str]:
    cached = ALIAS_RE_CACHE.get(aliases)
    if cached is not None:
        return cached
    parts = [re.escape(a) for a in aliases if a and len(a) >= 3]
    parts.extend(
        [
            r"scene\.add",
            r"InstancedMesh",
            r"BoxGeometry",
            r"requestAnimationFrame",
            r"setAnimationLoop",
        ]
    )
    pat = re.compile("|".join(parts), re.I)
    ALIAS_RE_CACHE[aliases] = pat
    return pat


def probe_source(js: str, aliases: list[str] | tuple[str, ...] | None = None) -> str:
    """Full source when it fits; otherwise numbered windows the probe can quote from."""
    budget = max_source_chars()
    if len(js) <= budget:
        return js
    lines = js.splitlines()
    keys = tuple(aliases or ())
    hit = _alias_re(keys)
    keep: set[int] = set()
    for i, line in enumerate(lines):
        if hit.search(line):
            lo = max(0, i - WINDOW)
            hi = min(len(lines), i + WINDOW + 1)
            keep.update(range(lo, hi))
    if not keep:
        # No alias hit: still give the head and tail so a probe can say absent
        # with evidence, rather than inventing from an empty prompt.
        keep.update(range(min(WINDOW * 2, len(lines))))
        keep.update(range(max(0, len(lines) - WINDOW * 2), len(lines)))
    numbered = [f"{i + 1}: {lines[i]}" for i in sorted(keep)]
    header = (
        f"[source truncated: {len(js)} chars > {budget}; "
        f"{len(keep)}/{len(lines)} lines shown around biome aliases and placement calls]\n"
    )
    return header + "\n".join(numbered)


def strip_html(html_path: str) -> str:
    """Inline JS only — drop CSS and vendored three.js (or similar) bundles."""
    raw = Path(html_path).read_text(encoding="utf-8", errors="ignore")
    no_css = re.sub(r"<style\b[^>]*>.*?</style>", "", raw, flags=re.I | re.S)
    scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", no_css, flags=re.I | re.S)
    kept: list[str] = []
    for s in scripts:
        s = s.strip()
        if not s:
            continue
        if "three.js authors" in s or "three.js.org" in s[:2000]:
            continue
        kept.append(s)
    return "\n\n".join(kept)
