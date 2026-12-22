"""Strip world.html to inline JS, then ask the per-biome prompt whether
each required / forbidden micro-feature is in that biome's scope.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from llm import BIOME_IDS, BiomeMicroReport, invoke_structured, load_prompt, load_requirements

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.append(str(_ROOT))
from harness.status import log  # noqa: E402
from eval.capture.llm import JudgeUnavailable, probe_model_name  # noqa: E402
from eval.quote_repair import QUOTE_RULES, repair_quotes  # noqa: E402
from eval.source_view import probe_source  # noqa: E402


def strip_html(html_path: str) -> str:
    """Inline JS only — drop CSS and vendored three.js (or similar) bundles.

    Some worlds ship a full three.js build in a second <script>; including it
    blows past the probe models' tpm caps (~230k) while adding nothing the
    biome / cycle judges need.
    """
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


def probe_biome(js: str, biome_id: str, model: str | None = None) -> BiomeMicroReport:
    requirements = load_requirements(biome_id)
    prompt = (
        load_prompt(biome_id)
        .replace("{REQUIREMENTS}", json.dumps(requirements, indent=2))
        .replace("{SOURCE}", probe_source(js, requirements.get("scope_aliases") or []))
    )
    report = invoke_structured(BiomeMicroReport, prompt + QUOTE_RULES, model=probe_model_name(model))
    repair_quotes(report, js, label=biome_id)
    return report


def probe_all(
    html_path: str,
    model: str | None = None,
    biome_ids: tuple[str, ...] | None = None,
) -> dict[str, BiomeMicroReport | dict]:
    js = strip_html(html_path)
    reports: dict[str, BiomeMicroReport | dict] = {}
    ids = tuple(biome_ids or BIOME_IDS)
    n = len(ids)
    log(f"      probing  {n} biome{'s' if n != 1 else ''}  (llm)")
    for i, biome_id in enumerate(ids, 1):
        log(f"      {i}/{n}  {biome_id}")
        try:
            reports[biome_id] = probe_biome(js, biome_id, model)
        except JudgeUnavailable:
            raise
        except Exception as exc:
            log(f"      {i}/{n}  {biome_id}  error: {exc}")
            reports[biome_id] = {"error": str(exc)}
    return reports
