"""Open-ended critique: details the generation brief did not list.

The world prompt is an ambiguous brief, not a parts list. A frontier model is
expected to invent the micro-structure a finished place needs: contact with
the ground, readable scale, edge transitions, layered ground, banks, snow
lines, and the other consequences of the climate it chose. Leaving those out
is a reasoning fault, even when the brief never named them.

This module is the catalog and the penalty. Judges fill `implied` sightings;
graders apply the multipliers. Prompt-listed inventory cannot carry a biome
that failed this critique.
"""

from __future__ import annotations

from pathlib import Path


def _implied_settings() -> dict:
    import yaml

    path = Path(__file__).resolve().parent / "rubric.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    implied = data.get("implied") or {}
    missing = [k for k in ("separation_mult", "pass_rate", "fail_mult") if k not in implied]
    if missing:
        raise RuntimeError(f"{path.name} is missing implied.{', implied.'.join(missing)}")
    return implied


_IMPLIED = _implied_settings()
# After item scoring, a biome that is not its own region keeps only this share.
SEPARATION_MULT = float(_IMPLIED["separation_mult"])
# If fewer than this share of implied details are present, the biome is unfinished.
IMPLIED_PASS_RATE = float(_IMPLIED["pass_rate"])
IMPLIED_FAIL_MULT = float(_IMPLIED["fail_mult"])

SHARED = [
    {
        "id": "ground_contact",
        "label": "Trees, rocks, animals and structures meet the ground. Nothing sits in a hover gap.",
    },
    {
        "id": "scale_coherence",
        "label": "Blocks, plants, animals and landforms share one readable scale.",
    },
    {
        "id": "edge_transition",
        "label": "The biome edge is a transition or buffer, not a hard cut into a foreign climate.",
    },
    {
        "id": "layered_ground",
        "label": "Ground shows structure: soil, rock, sand, mud or litter, not one flat color plate.",
    },
]

BY_BIOME = {
    "mountains": [
        {"id": "snow_line", "label": "Snow follows elevation: summits and ridges, rock or talus lower down."},
        {"id": "broken_foothill", "label": "Peak bases break into scree, ledges or foothill rock, not a smooth cone on a plate."},
    ],
    "forest": [
        {"id": "forest_floor", "label": "A forest floor is visible under the canopy: shade, needles, or understory."},
        {"id": "stand_depth", "label": "Trees form a stand with depth, not a single row of identical props."},
    ],
    "highlands": [
        {"id": "open_scrub", "label": "Cover is open scrub and rock, thinner than forest, not a second jungle or lawn."},
        {"id": "slope_read", "label": "The land itself reads as elevated and sloping, not a recolored flat shelf."},
    ],
    "jungle": [
        {"id": "canopy_layers", "label": "Canopy has layers or understory shade, not one identical tree stamp."},
        {"id": "wet_floor", "label": "The jungle floor reads wet: dark soil, litter, or standing damp."},
    ],
    "swamp": [
        {"id": "waterline_mud", "label": "Water meets mud or silt at the bank, not a clean cyan cut."},
        {"id": "root_flare", "label": "Swamp trees meet the water with roots, knees or a flared base."},
    ],
    "grove": [
        {"id": "moist_floor", "label": "The grove floor is moist meadow or petal litter, distinct from dry grass."},
        {"id": "basin_read", "label": "The grove sits as a basin or hollow, not a pink stamp on the plains."},
    ],
    "grassland": [
        {"id": "river_banks", "label": "Rivers have banks and a channel, not a cyan line painted on grass."},
        {"id": "meadow_variation", "label": "The plain varies: copses, flowers, or uneven cover, not one green fill."},
    ],
    "delta": [
        {"id": "wet_shore", "label": "The shore is wet sand, mud or rock, with a readable waterline."},
        {"id": "depth_bands", "label": "Coastal water shows shallow and deeper bands, not one flat turquoise sheet."},
    ],
    "desert": [
        {"id": "arid_relief", "label": "The flats have arid relief: dunes, ripples, washes or broken sand, not a yellow plate."},
        {"id": "sand_rock_contact", "label": "Sandstone meets sand at a readable contact, not a mesa pasted on a plane."},
    ],
    "volcano": [
        {"id": "volcanic_ground", "label": "Lava and ash stay on volcanic ground, with cooled crust or an ash gradient."},
        {"id": "cone_structure", "label": "The cone has crater, slope and base, not a black mound or a lava puddle."},
    ],
}

WORLD = [
    {"id": "closed_underside", "label": "The island underside is a closed rock mass, not a thin disk or open shell."},
    {"id": "cliff_strata", "label": "Perimeter cliffs show strata or stacked rock, not one flat extruded wall."},
    {"id": "readable_relief", "label": "From orbit, elevation differences are readable without the legend."},
    {"id": "contact_everywhere", "label": "Land, water and props meet with contact; nothing essential floats over a gap."},
]


def items_for(biome_id: str) -> list[dict]:
    return [*SHARED, *BY_BIOME.get(biome_id, [])]


def prompt_block(biome_id: str) -> str:
    lines = [
        "IMPLIED DETAILS. The generation brief did not list these. A finished world",
        "still has to invent them. Mark visible=true only if the frames show the",
        "detail. A missing implied detail is a reasoning fault, not an excused omission.",
    ]
    for item in items_for(biome_id):
        lines.append(f"- {item['id']}: {item['label']}")
    return "\n".join(lines)


def hit_rate(sightings: list, biome_id: str) -> tuple[float, list[str]]:
    wanted = [item["id"] for item in items_for(biome_id)]
    seen = {s.id: s for s in sightings}
    missing = [i for i in wanted if not (seen.get(i) and seen[i].visible and (seen[i].seen or "").strip())]
    rate = 0.0 if not wanted else (len(wanted) - len(missing)) / len(wanted)
    return rate, missing


def apply_penalties(score: float, *, separated: bool, implied_rate: float) -> tuple[float, list[str]]:
    notes = []
    if not separated:
        score *= SEPARATION_MULT
        notes.append("biome_not_separated")
    if implied_rate < IMPLIED_PASS_RATE:
        score *= IMPLIED_FAIL_MULT
        notes.append("implied_details_missing")
    return score, notes
