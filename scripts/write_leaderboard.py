"""Write a simple HTML leaderboard from anonymous validation.json files.

    uv run python scripts/write_leaderboard.py
"""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "leaderboard.html"

TEST_ORDER = [
    ("WC001_voxel_world", "WC001"),
    ("WC002_biome_placement", "WC002"),
    ("WC003_biome_micro_contents", "WC003"),
    ("WC004_biome_rendering", "WC004"),
    ("WC005_day_night_seasons", "WC005"),
]


def _test_score(checks: dict, prefix: str) -> tuple[float, float]:
    score = max_score = 0.0
    for key, rec in checks.items():
        if key.startswith(prefix) and isinstance(rec, dict):
            score += float(rec.get("score") or 0)
            max_score += float(rec.get("max_score") or 0)
    return score, max_score


def rows() -> list[dict]:
    found = []
    for folder in sorted((REPO / "outputs").glob("model-*")):
        path = folder / "validation.json"
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        checks = data.get("checks") or {}
        tests = {}
        weighted = data.get("weighted_tests") or {}
        for prefix, label in TEST_ORDER:
            if prefix in weighted:
                tests[label] = (float(weighted[prefix].get("score") or 0), float(weighted[prefix].get("max_score") or 0))
            else:
                tests[label] = _test_score(checks, prefix)
        manifest = folder / "capture" / "manifest.json"
        version = None
        angles = 0
        if manifest.is_file():
            man = json.loads(manifest.read_text(encoding="utf-8"))
            version = man.get("version")
            angles = sum(1 for v in (man.get("views") or {}).values() if v.get("kind") == "biome_angle")
        rubric_version = data.get("rubric_version")
        complete = bool(rubric_version) and float(data.get("total_max_score") or 0) > 0 and float(data.get("raw_max_score") or 0) >= 280
        found.append(
            {
                "complete": complete,
                "id": folder.name,
                "folder": folder.name,
                "total": float(data.get("total_score") or 0),
                "max": float(data.get("total_max_score") or 0),
                "rubric_version": rubric_version,
                "tests": tests,
                "capture_version": version,
                "angles": angles,
                "rescored": version == 4,
            }
        )
    # Pretty ids: model-a -> Model-A, model-101 -> Model-101
    for row in found:
        tail = row["folder"].split("-", 1)[1]
        row["id"] = f"Model-{tail.upper() if tail.isalpha() else tail}"
    found.sort(key=lambda r: (not r.get("complete", True), -r["total"], r["id"]))
    return found


def html(data: list[dict]) -> str:
    rescored = sum(1 for r in data if r["rescored"])
    bars = []
    peak = max((r["total"] for r in data), default=1) or 1
    for r in data:
        width = 100 * r["total"] / (r["max"] or 1)
        bars.append(
            f'<div class="barrow"><span class="bid">{r["id"]}</span>'
            f'<span class="track"><span class="fill" style="width:{width:.1f}%"></span></span>'
            f'<span class="bsc">{r["total"]:.1f}</span></div>'
        )
    body_rows = []
    for i, r in enumerate(data, 1):
        cells = "".join(
            f"<td>{r['tests'][label][0]:.1f}</td>" for _, label in TEST_ORDER
        )
        flag = "incomplete" if not r.get("complete", True) else ("rubric v2" if r.get("rubric_version") else "previous")
        body_rows.append(
            f"<tr><td>{i}</td><td>{r['id']}</td><td><b>{r['total']:.2f}</b> / {r['max']:.0f}</td>"
            f"{cells}<td>{r['angles']}</td><td>{flag}</td></tr>"
        )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>WorldBench leaderboard</title>
<style>
  body {{ font: 14px/1.4 sans-serif; margin: 24px; color: #111; }}
  h1 {{ font-size: 20px; margin: 0 0 8px; }}
  p {{ color: #444; }}
  table {{ border-collapse: collapse; margin: 16px 0 28px; }}
  th, td {{ border: 1px solid #ccc; padding: 4px 8px; text-align: right; }}
  th:nth-child(2), td:nth-child(2), td:last-child {{ text-align: left; }}
  .barrow {{ display: flex; align-items: center; gap: 8px; margin: 3px 0; }}
  .bid {{ width: 88px; }}
  .track {{ flex: 1; background: #eee; height: 12px; }}
  .fill {{ display: block; height: 12px; background: #345; }}
  .bsc {{ width: 52px; text-align: right; }}
</style>
</head>
<body>
<h1>WorldBench leaderboard</h1>
<p>{len(data)} models. Weights and the ladder total live in eval/rubric.yaml. Old /280 runs stay marked previous until regraded.</p>
<table>
<thead>
<tr><th>#</th><th>Model</th><th>Total</th><th>WC001</th><th>WC002</th><th>WC003</th><th>WC004</th><th>WC005</th><th>Angles</th><th>Run</th></tr>
</thead>
<tbody>
{''.join(body_rows)}
</tbody>
</table>
<h2>Totals</h2>
{''.join(bars)}
</body>
</html>
"""


def main() -> None:
    data = rows()
    OUT.write_text(html(data), encoding="utf-8")
    print(f"wrote {OUT}  ({len(data)} models)")


if __name__ == "__main__":
    main()
