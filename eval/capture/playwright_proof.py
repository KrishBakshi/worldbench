"""Collect rendered proof with headless Playwright episodes.

Each episode opens the world, pins time or season when the preview allows it,
acts on the page, and writes snapshots. Scoring reads those snapshots. The
source is not consulted.
"""

from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from eval.capture.run import BIOMES, BURST_FRAMES, BURST_GAP_S, DIRECTIONS, SEASONS, TOD_PROBES
from eval.proof import frame_sha, write_ledger
from harness.status import log

HOOK_JS = (Path(__file__).with_name("hook.js")).read_text(encoding="utf-8")
VIEWPORT = {"width": 1280, "height": 800}
SETTLE_MS = 4000

HIDE_HUD = """() => {
  const canvas = [...document.querySelectorAll('canvas')].sort((a,b) => b.width*b.height - a.width*a.height)[0];
  for (const el of document.body.querySelectorAll('*')) {
    if (el === canvas || el.contains(canvas) || canvas?.contains(el)) continue;
    const style = getComputedStyle(el);
    if (style.position === 'fixed' || style.position === 'absolute' || el.id || el.className) {
      el.dataset.wbPrevDisplay = el.style.display;
      el.style.display = 'none';
    }
  }
}"""


def _url(preview: Path, tod: float | None = None, season: int | None = None) -> str:
    params = []
    if tod is not None:
        params.append(f"wb_tod={tod}")
    if season is not None:
        params.append(f"wb_season={season}")
    return preview.resolve().as_uri() + (("?" + "&".join(params)) if params else "")


def _shot(page, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(path), full_page=False)
    return path


def _drag(page, dx: float, dy: float) -> None:
    canvas = page.locator("canvas").first
    box = canvas.bounding_box()
    if not box:
        return
    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=8)
    page.mouse.up()
    page.wait_for_timeout(400)


def _luma(path: Path) -> float:
    from PIL import Image

    im = Image.open(path).convert("RGB").resize((160, 100))
    px = [c for c in im.get_flattened_data() if sum(c) > 30]
    if not px:
        return 0.0
    return sum(sum(c) / 3 for c in px) / len(px)


def _click_biome(page, biome: dict) -> str | None:
    labels = [biome["label"], *biome.get("keywords", [])]
    for label in labels:
        loc = page.get_by_text(label, exact=False)
        try:
            if loc.count():
                # A real pointer click can stall on the WebGL canvas. The legend
                # handler still runs from a DOM click, and the fly-to is the proof.
                loc.first.evaluate("el => el.click()")
                page.wait_for_timeout(2500)
                return label
        except Exception:
            continue
    return None


def collect(output_dir: Path, preview: Path, world_sha256: str) -> dict:
    """Run the proof episodes and write capture/ plus proof.json."""
    output_dir = Path(output_dir)
    cap_dir = output_dir / "capture"
    views = cap_dir / "views"
    views.mkdir(parents=True, exist_ok=True)
    episodes: list[dict] = []
    manifest = {
        "version": 5,
        "renderer": "playwright",
        "world_sha256": world_sha256,
        "views": {},
        "biomes": {},
        "preview": {"ok": preview.is_file(), "path": "preview.html"},
    }

    def record(view_id: str, path: Path, kind: str, **extra) -> None:
        manifest["views"][view_id] = {
            "path": str(path.relative_to(cap_dir)),
            "kind": kind,
            "sha256": frame_sha(path),
            **extra,
        }

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport=VIEWPORT)
        page.add_init_script(HOOK_JS)

        lumas = {}
        for tod in TOD_PROBES:
            page.goto(_url(preview, tod=tod), wait_until="load", timeout=60000)
            page.wait_for_timeout(SETTLE_MS)
            view_id = f"tod_{tod:.2f}"
            path = _shot(page, views / f"{view_id}.png")
            lumas[tod] = round(_luma(path), 2)
            record(view_id, path, "time", tod=tod, luma=lumas[tod])
            episodes.append({"id": f"time-{tod:.2f}", "frames": [view_id]})
            log(f"      proof     {view_id}  luma {lumas[tod]}")
        day_tod = max(lumas, key=lumas.get)
        night_tod = min(lumas, key=lumas.get)
        manifest["time"] = {
            "lumas": {str(k): v for k, v in lumas.items()},
            "day_tod": day_tod,
            "night_tod": night_tod,
            "pinned": (lumas[day_tod] - lumas[night_tod]) >= 4.0,
        }
        overview = views / f"tod_{day_tod:.2f}.png"
        record("overview", overview, "overview", tod=day_tod, luma=lumas[day_tod])

        page.goto(_url(preview, tod=day_tod), wait_until="load", timeout=60000)
        page.wait_for_timeout(SETTLE_MS)
        for name, (dx, dy) in DIRECTIONS.items():
            _drag(page, dx, dy)
            view_id = f"direction_{name}"
            path = _shot(page, views / f"{view_id}.png")
            record(view_id, path, "direction", tod=day_tod)
            episodes.append({"id": view_id, "frames": [view_id]})
            _drag(page, -dx, -dy)

        for season_i, season in enumerate(SEASONS):
            page.goto(_url(preview, tod=day_tod, season=season_i), wait_until="load", timeout=60000)
            page.wait_for_timeout(SETTLE_MS)
            view_id = f"season_{season}"
            path = _shot(page, views / f"{view_id}.png")
            record(view_id, path, "season", tod=day_tod, season=season)
            episodes.append({"id": view_id, "frames": [view_id]})

        for biome in BIOMES:
            page.goto(_url(preview, tod=day_tod), wait_until="load", timeout=60000)
            page.wait_for_timeout(SETTLE_MS)
            clicked = _click_biome(page, biome)
            page.evaluate(HIDE_HUD)
            view_id = f"biome_{biome['id']}"
            path = _shot(page, views / f"{view_id}.png")
            record(view_id, path, "biome", biome=biome["id"], tod=day_tod, legend=clicked)
            burst = []
            for n in range(BURST_FRAMES):
                if n:
                    page.wait_for_timeout(int(BURST_GAP_S * 1000))
                burst_path = _shot(page, views / f"{view_id}_near_{n}.png")
                record(f"{view_id}_near_{n}", burst_path, "burst", biome=biome["id"])
                burst.append(str(burst_path.relative_to(cap_dir)))
            manifest["views"][view_id]["bursts"] = {"near": burst}
            for angle, dx, dy in (("yaw_left", -220, 0), ("yaw_right", 220, 0), ("high", 0, -140), ("low", 0, 140)):
                _drag(page, dx, dy)
                angle_id = f"{view_id}_{angle}"
                angle_path = _shot(page, views / f"{angle_id}.png")
                record(angle_id, angle_path, "biome_angle", biome=biome["id"], angle=angle)
                _drag(page, -dx, -dy)
            status = "found" if clicked else "not_found"
            manifest["biomes"][biome["id"]] = {
                "status": status,
                "legend_click": clicked,
                "view": view_id,
                "reason": "" if clicked else "legend entry not found",
            }
            episodes.append({"id": view_id, "frames": [view_id, *[f"{view_id}_{a}" for a in ("yaw_left", "yaw_right", "high", "low")]]})
            log(f"      proof     {view_id}  {status}")

        browser.close()

    claims = [
        {
            "id": view_id,
            "held": True,
            "frames": [meta["path"]],
            "sha256": meta.get("sha256"),
            "kind": meta.get("kind"),
        }
        for view_id, meta in manifest["views"].items()
    ]
    write_ledger(cap_dir / "proof.json", world_sha256=world_sha256, episodes=episodes, claims=claims)
    (cap_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
