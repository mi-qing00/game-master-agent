"""Draw a social world's map from its world file, as SVG (and PNG when rsvg-convert is installed).

Everything comes from the world data: tiles, rooms, fixtures (by name), characters (by name and colour) at
their start positions, and the world version, so the picture cannot fall behind the story.

    python scripts/draw_inn_map.py                      # docs/assets/blood_moon_map.svg and .png
    python scripts/draw_inn_map.py --world blood_moon --out docs/assets/blood_moon_map.svg
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gm.core.storage import WORLDS  # noqa: E402
from gm.engine.models.world import SocialWorld  # noqa: E402
from gm.engine.session.storage import load_social_world  # noqa: E402

TILE, MARGIN, TOP, LEGEND_W = 72, 48, 70, 320
# Terminal colour names (gm.frontends.cli.terminal.PALETTE) as print colours.
HEX = {"red": "#b03a2e", "green": "#3d6b4f", "yellow": "#a8742a", "blue": "#2e5d8a", "magenta": "#7d3c78",
       "cyan": "#2a7f86", "bright_red": "#c0392b", "bright_green": "#4f8a5e", "bright_yellow": "#c9962f",
       "bright_blue": "#3b74b5", "bright_magenta": "#9b4f96", "bright_cyan": "#3a9aa2"}
ROOM_FILLS = ["#f4ead6", "#efe0c6", "#e9dcc8", "#f0e4d0"]
FIXTURE_FILL, WALL, FLOOR, DOORWAY = "#7a5532", "#3a302a", "#e8dcc4", "#e3d2b3"


def label(name: str) -> str:
    """'the front door' -> 'Front door'."""
    words = name.split()
    if words and words[0].lower() in ("the", "a", "an"):
        words = words[1:]
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def draw(world: SocialWorld) -> str:
    rows = world.map
    cols, lines = len(rows[0]), len(rows)
    width, height = MARGIN * 2 + cols * TILE + LEGEND_W, TOP + lines * TILE + MARGIN + 30
    fills = {area: ROOM_FILLS[i % len(ROOM_FILLS)] for i, area in enumerate(world.areas)}

    def px(x: int, y: int) -> tuple[int, int]:
        return MARGIN + x * TILE, TOP + y * TILE

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" font-family="Georgia, serif">',
           f'<rect width="{width}" height="{height}" fill="#fbf7ef"/>',
           f'<text x="{MARGIN}" y="40" font-size="26" fill="#2b2420" font-weight="bold">{world.title}</text>',
           f'<text x="{MARGIN + 380}" y="40" font-size="15" fill="#6b5f55">world v{world.world_version} · '
           f'{cols}×{lines} tiles · start positions</text>']
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            sx, sy = px(x, y)
            if ch == "#":
                out.append(f'<rect x="{sx}" y="{sy}" width="{TILE}" height="{TILE}" fill="{WALL}"/>')
                continue
            area = world.area_of((x, y))
            out.append(f'<rect x="{sx}" y="{sy}" width="{TILE}" height="{TILE}" '
                       f'fill="{fills.get(area, DOORWAY if area is None else FLOOR)}" stroke="#d8c9ad"/>')
            if area is None:
                out.append(f'<text x="{sx + TILE / 2}" y="{sy + TILE / 2 + 4}" font-size="11" '
                           'text-anchor="middle" fill="#7a6a5a">doorway</text>')
    for area, box in world.areas.items():
        cx = MARGIN + (box.x[0] + box.x[1] + 1) / 2 * TILE
        out.append(f'<text x="{cx}" y="{TOP + lines * TILE + 26}" font-size="18" text-anchor="middle" '
                   f'fill="#4a3f37" letter-spacing="3">{area.upper()}</text>')
    for x in range(cols):
        out.append(f'<text x="{MARGIN + x * TILE + TILE / 2}" y="{TOP - 8}" font-size="11" text-anchor="middle" '
                   f'fill="#9a8d80">{x}</text>')
    for y in range(lines):
        out.append(f'<text x="{MARGIN - 10}" y="{TOP + y * TILE + TILE / 2 + 4}" font-size="11" text-anchor="end" '
                   f'fill="#9a8d80">{y}</text>')
    for fixture_id, fixture in world.fixtures.items():
        sx, sy = px(*fixture.pos)
        out.append(f'<rect x="{sx + 5}" y="{sy + 5}" width="{TILE - 10}" height="{TILE - 10}" rx="8" '
                   f'fill="{FIXTURE_FILL}"/>')
        words = label(fixture.name or fixture_id.replace("_", " ")).split()
        for i, word in enumerate(words):
            ty = sy + TILE / 2 + 5 + (i - (len(words) - 1) / 2) * 14
            out.append(f'<text x="{sx + TILE / 2}" y="{ty}" font-size="12" text-anchor="middle" '
                       f'fill="#fff">{word}</text>')
    people = []
    for character in world.characters.values():
        name = label(character.name)
        letter, colour = name[:1].upper(), HEX.get(character.color or "", "#444")
        people.append((name, letter, colour, character.pos))
        sx, sy = px(*character.pos)
        out.append(f'<circle cx="{sx + TILE / 2}" cy="{sy + TILE / 2}" r="{TILE / 2 - 10}" fill="{colour}" '
                   'stroke="#fff" stroke-width="3"/>')
        out.append(f'<text x="{sx + TILE / 2}" y="{sy + TILE / 2 + 8}" font-size="22" text-anchor="middle" '
                   f'fill="#fff" font-weight="bold">{letter}</text>')
    nx, ny = MARGIN + cols * TILE + 40, TOP + 10
    out.append(f'<path d="M{nx} {ny} l-10 26 l10 -7 l10 7 z" fill="#2b2420"/>'
               f'<text x="{nx}" y="{ny + 46}" font-size="14" text-anchor="middle" fill="#2b2420">N</text>'
               f'<text x="{nx + 22}" y="{ny + 20}" font-size="13" fill="#6b5f55">she faces '
               f'{world.rules.facing};</text>'
               f'<text x="{nx + 22}" y="{ny + 36}" font-size="13" fill="#6b5f55">layout text is relative to that'
               '</text>')
    lx, ly = MARGIN + cols * TILE + 30, TOP + 90
    out.append(f'<text x="{lx}" y="{ly}" font-size="16" fill="#2b2420" font-weight="bold">People</text>')
    for i, (name, letter, colour, pos) in enumerate(people):
        y = ly + 26 + i * 30
        out.append(f'<circle cx="{lx + 12}" cy="{y - 5}" r="11" fill="{colour}"/>'
                   f'<text x="{lx + 12}" y="{y}" font-size="13" text-anchor="middle" fill="#fff" '
                   f'font-weight="bold">{letter}</text>'
                   f'<text x="{lx + 32}" y="{y}" font-size="14" fill="#2b2420">{name} {tuple(pos)}</text>')
    y = ly + 26 + len(people) * 30 + 10
    for i, note in enumerate(["Walls and fixtures block a path;", "people can be passed, not stood on.",
                              '"Next to" = the 8 tiles around,', "not round a wall corner."]):
        out.append(f'<text x="{lx}" y="{y + i * 18}" font-size="13" fill="#6b5f55">{note}</text>')
    out.append("</svg>")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--world", default="blood_moon", choices=sorted(WORLDS))
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "assets" / "blood_moon_map.svg")
    args = parser.parse_args()
    args.out.write_text(draw(load_social_world(WORLDS[args.world])))
    print(f"wrote {args.out}")
    if shutil.which("rsvg-convert"):
        png = args.out.with_suffix(".png")
        subprocess.run(["rsvg-convert", "-z", "2", "-o", str(png), str(args.out)], check=True)
        print(f"wrote {png}")


if __name__ == "__main__":
    main()
