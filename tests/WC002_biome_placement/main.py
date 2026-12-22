"""strip → classify → coverage → extract → grade.

Coverage + placement in one test (the old keyword-coverage test is folded in here). Per
biome: 2 points only when it is covered and every placement rule passes.
An uncovered biome scores 0/2 and is drawn grey "not covered".

Writes classified.json, coverage.json, graph.json (website), graph.svg
(local preview), and score.json (per-rule earned/lost/skipped).

    uv run python tests/WC002_biome_placement/main.py [world.html] [out_dir]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from classify import classify_biome_js, strip_html
from coverage import biome_coverage
from extract import extract_graph
from grade import RULES, grade_graph
from plot import write_graph
from llm import CheckResult, ClassifiedBiomeJS, ExtractedGraph

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.append(str(_ROOT))
from harness.status import log  # noqa: E402
from eval.capture.run import confirmed_biome_view, ensure_capture  # noqa: E402

def write_artifacts(html_path: str, out_dir: Path, classified: ClassifiedBiomeJS, coverage: dict, graph: ExtractedGraph, result: CheckResult) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    classified_path = out_dir / "classified.json"
    classified_path.write_text(classified.model_dump_json(indent=2), encoding="utf-8")
    (out_dir / "coverage.json").write_text(json.dumps(coverage, indent=2) + "\n", encoding="utf-8")
    files = write_graph(graph, result, out_dir / "graph.json", out_dir / "graph.svg")
    score_path = out_dir / "score.json"
    score_path.write_text(json.dumps(result.details["scorecard"], indent=2) + "\n", encoding="utf-8")
    return {"classified": classified_path.name, "coverage": "coverage.json", "score": score_path.name, **files}


def check_biome_placement(html_path: str, out_dir: Path | None = None, model: str | None = None) -> CheckResult:
    log("      proof     placement from rendered frames")
    from proof import placement_from_frames

    graph, covered = placement_from_frames(html_path, model)
    coverage = {bid: {"covered": covered.get(bid, False), "by": ["frame"]} for bid in RULES}
    log(f"      coverage  {sum(covered.values())}/{len(RULES)} confirmed frames")
    log("      grade")
    result = grade_graph(graph, covered)
    result.details["coverage"] = coverage
    dest = Path(out_dir) if out_dir is not None else Path(html_path).parent
    classified = ClassifiedBiomeJS(biomes={})
    result.details["artifacts"] = write_artifacts(html_path, dest, classified, coverage, graph, result)
    return result


if __name__ == "__main__":
    path = sys.argv[1]
    out_dir = Path(sys.argv[2]) / f"{Path(path).parent.name}__WC002_biome_placement"
    out_dir.mkdir(parents=True, exist_ok=True)
    log(f"WC002  {path}")
    result = check_biome_placement(path, out_dir)
    print(f"passed={result.passed} score={result.details['score']}/{result.details['max_score']}", flush=True)
    print(result.reason, flush=True)
    for name in ("classified.json", "graph.json", "graph.svg", "score.json"):
        print(f"{out_dir}/{name}", flush=True)
