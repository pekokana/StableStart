"""Seed-generated world map.

Value-noise heightmap with a radial falloff option: island worlds are
surrounded by sea, continent worlds run to the map edge (land borders
with neighbours). Region names are fully random syllable combinations.
"""
import hashlib, random

SYLLABLES = ["ka","mi","ta","ro","se","na","hi","yu","ra","to","wa","shi","ku","mo","ha","ri",
             "ze","va","lu","or","an","el","is","ur","ga","do","fe","ny","xa","qo"]

def _rng(seed_text):
    return random.Random(int(hashlib.sha256(seed_text.encode()).hexdigest(), 16))

def random_region_name(rng):
    n = "".join(rng.choice(SYLLABLES) for _ in range(rng.randint(2, 4)))
    return n.capitalize()

def generate_map(seed_text, width=48, height=32, kind=None):
    """kind: 'island' | 'continent' | None (seed decides)."""
    rng = _rng(f"map:{seed_text}")
    kind = kind or rng.choice(["island", "continent"])
    # coarse noise grid, bilinear upsample
    gw, gh = 9, 7
    grid = [[rng.random() for _ in range(gw)] for _ in range(gh)]
    cells = []
    for y in range(height):
        row = []
        for x in range(width):
            fx, fy = x / width * (gw - 1), y / height * (gh - 1)
            x0, y0 = int(fx), int(fy)
            x1, y1 = min(x0 + 1, gw - 1), min(y0 + 1, gh - 1)
            tx, ty = fx - x0, fy - y0
            v = (grid[y0][x0] * (1-tx) * (1-ty) + grid[y0][x1] * tx * (1-ty)
                 + grid[y1][x0] * (1-tx) * ty + grid[y1][x1] * tx * ty)
            if kind == "island":
                dx, dy = (x / width - 0.5) * 2, (y / height - 0.5) * 2
                v -= (dx*dx + dy*dy) * 0.55
            row.append(round(v, 3))
        cells.append(row)
    land = [(x, y) for y in range(height) for x in range(width) if cells[y][x] > 0.42]
    regions = []
    if land:
        for i in range(6):
            x, y = land[rng.randrange(len(land))]
            regions.append({"name": random_region_name(rng), "x": x, "y": y})
    return {"kind": kind, "width": width, "height": height,
            "cells": cells, "regions": regions,
            "land_ratio": round(len(land) / (width * height), 3)}

def map_svg(world_map, cell=10):
    w, h = world_map["width"] * cell, world_map["height"] * cell
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">']
    for y, row in enumerate(world_map["cells"]):
        for x, v in enumerate(row):
            color = "#2e6f9e" if v <= 0.42 else ("#7fae5a" if v < 0.62 else "#b8a06a")
            parts.append(f'<rect x="{x*cell}" y="{y*cell}" width="{cell}" height="{cell}" fill="{color}"/>')
    for r in world_map["regions"]:
        parts.append(f'<circle cx="{r["x"]*cell+cell//2}" cy="{r["y"]*cell+cell//2}" r="3" fill="#c0392b"/>'
                     f'<text x="{r["x"]*cell+6}" y="{r["y"]*cell+4}" font-size="9">{r["name"]}</text>')
    parts.append("</svg>")
    return "".join(parts)
