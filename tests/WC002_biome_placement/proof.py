"""Placement proof from rendered frames, not from source.

The overview, the top orbit, and each blind-confirmed biome frame are the
evidence. A neighbor or elevation claim has to be visible in those frames.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from llm import ExtractedGraph

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.append(str(_ROOT))

from eval.capture.llm import invoke_structured  # noqa: E402
from eval.capture.run import BIOMES, confirmed_biome_view, ensure_capture, view_paths  # noqa: E402

LABELS = {b["id"]: b["label"] for b in BIOMES}

PROMPT = """These frames are rendered proof of one voxel island. Do not use source code.
Images: {images}

For each biome, say which other biomes visibly touch it, and order all ten from
highest visible elevation to lowest. evidence must name the frame that shows the
relation. If a biome is not visible, give it no neighbors.

Biomes:
{biomes}
"""


def placement_from_frames(html_path: str, model: str | None = None) -> tuple[ExtractedGraph, dict[str, bool]]:
    manifest = ensure_capture(html_path, model)
    images: dict[str, Path] = {}
    images.update(view_paths(html_path, manifest, "overview", "direction"))
    covered = {}
    for biome in BIOMES:
        view = confirmed_biome_view(manifest, biome["id"])
        covered[biome["id"]] = view is not None
        if view:
            images[view] = Path(html_path).parent / "capture" / manifest["views"][view]["path"]
    prompt = PROMPT.format(
        images=", ".join(images),
        biomes="\n".join(f"- {bid}: {label}" for bid, label in LABELS.items()),
    )
    graph = invoke_structured(ExtractedGraph, prompt, list(images.values()), model)
    return graph, covered
