"""Strip world.html to inline JS, then ask whether global day/night and
season cycles are implemented in SOURCE.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from llm import CycleReport, invoke_structured, load_prompt, load_templates

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.append(str(_ROOT))
from harness.status import log  # noqa: E402
from eval.capture.llm import probe_model_name  # noqa: E402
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


def probe_cycle(html_path: str, model: str | None = None) -> CycleReport:
    log("      probing  day/night + seasons  (llm)")
    js = strip_html(html_path)
    templates = load_templates()
    prompt = load_prompt().replace("{TEMPLATES}", json.dumps(templates, indent=2)).replace(
        "{SOURCE}", probe_source(js, ["sun", "moon", "season", "day", "night", "cloud"])
    )
    report = invoke_structured(CycleReport, prompt + QUOTE_RULES, model=probe_model_name(model))
    repair_quotes(report, js, label="cycle")
    return report
