from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if str(Path(__file__).resolve().parents[2]) not in sys.path:
    sys.path.append(str(Path(__file__).resolve().parents[2]))

from llm import ClassifiedBiomeJS, invoke_structured, load_prompt

from eval.capture.llm import extract_model_name  # noqa: E402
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


def classify_biome_js(html_path: str, model: str | None = None) -> ClassifiedBiomeJS:
    js = strip_html(html_path)
    aliases = [
        "mountain", "forest", "highland", "jungle", "swamp", "grove",
        "grass", "delta", "desert", "volcano", "biome",
    ]
    return invoke_structured(ClassifiedBiomeJS, load_prompt("classify.md") + "\n\nSOURCE:\n" + probe_source(js, aliases),
                             model=extract_model_name(model))
