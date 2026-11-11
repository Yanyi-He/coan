"""Regenerate the committed map. Never runs during application startup/build.

Natural Earth v5.1.2 (public domain), Lambert conformal conic, parallels 49/77.
Statistics Canada table 98-10-0351-01, 2021 counts, all ages and genders, Chinese.
Run with Python 3: python scripts/build-canada-map.py
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
BOUNDARIES = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_50m_admin_1_states_provinces.geojson"
CENSUS = "https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810035101"
REGIONS = {
    "AB": ("阿尔伯塔省", -114, 54), "BC": ("不列颠哥伦比亚省", -125, 54),
    "MB": ("曼尼托巴省", -98, 54), "NB": ("新不伦瑞克省", -66.7, 46.5),
    "NL": ("纽芬兰与拉布拉多省", -58.5, 52), "NS": ("新斯科舍省", -62, 43.6),
    "NT": ("西北地区", -120, 65), "NU": ("努纳武特地区", -93, 69),
    "ON": ("安大略省", -85, 49), "PE": ("爱德华王子岛省", -61.2, 47.7),
    "QC": ("魁北克省", -71, 51), "SK": ("萨斯喀彻温省", -106, 54),
    "YT": ("育空地区", -135, 64),
}


def project(lon: float, lat: float) -> tuple[float, float]:
    p1, p2 = math.radians(49), math.radians(77)
    t = lambda p: math.tan(math.pi / 4 + p / 2)
    n = math.log(math.cos(p1) / math.cos(p2)) / math.log(t(p2) / t(p1))
    f = math.cos(p1) * t(p1) ** n / n
    rho = f / t(math.radians(lat)) ** n
    theta = n * math.radians(lon + 96)
    return rho * math.sin(theta), rho * math.cos(theta)


def simplify(points: list[tuple[float, float]], tolerance: float = 0.48) -> list[tuple[float, float]]:
    if len(points) <= 3:
        return points
    start, end = points[0], points[-1]
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    distances = [abs(dx * (start[1] - y) - (start[0] - x) * dy) / length if length else math.hypot(x - start[0], y - start[1]) for x, y in points]
    index = max(range(len(points)), key=distances.__getitem__)
    if distances[index] <= tolerance:
        return [start, end]
    return simplify(points[:index + 1], tolerance)[:-1] + simplify(points[index:], tolerance)


def build(boundary_bytes: bytes, census_html: str) -> dict:
    features = [f for f in json.loads(boundary_bytes)["features"] if f["properties"].get("admin") == "Canada"]
    assert len(features) == 13
    line = next(line.strip() for line in census_html.splitlines() if line.strip().startswith("prepareTable("))
    table = json.loads(line[len("prepareTable("):].rstrip(";").rstrip(")"))
    headers = table["headers"]["columnHeaders"]
    assert headers[0]["values"][0]["value"] == "Total - Age"
    assert headers[1]["values"][0]["value"] == "Total - Gender"
    assert headers[2]["values"][0]["value"] == "2021 Counts"
    index = next(i for i, c in enumerate(headers[3]["values"], 1) if c["value"] == "Chinese")
    counts = {row["values"][0]["value"]: int(float(row["values"][index]["value"])) for row in table["rows"]}
    polygons = {}
    for f in features:
        geometry = f["geometry"]
        polys = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        polygons[f["properties"]["postal"]] = [[project(*p[:2]) for p in ring] for poly in polys for ring in poly]
    all_points = [p for rings in polygons.values() for ring in rings for p in ring]
    min_x, max_x = min(p[0] for p in all_points), max(p[0] for p in all_points)
    min_y, max_y = min(p[1] for p in all_points), max(p[1] for p in all_points)
    scale = min(940 / (max_x - min_x), 620 / (max_y - min_y))
    ox, oy = (1000 - (max_x - min_x) * scale) / 2, (680 - (max_y - min_y) * scale) / 2
    screen = lambda p: ((p[0] - min_x) * scale + ox, (p[1] - min_y) * scale + oy)
    output = []
    for f in features:
        props = f["properties"]
        code = props["postal"]
        name = "Quebec" if code == "QC" else props["name"]
        cn, lon, lat = REGIONS[code]
        parts = []
        for ring in polygons[code]:
            points = simplify([screen(p) for p in ring])
            if len(points) < 4:
                continue
            parts.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in points) + "Z")
        x, y = screen(project(lon, lat))
        output.append({"code": code, "name": {"en": name, "zh": cn}, "count": counts[name], "x": round(x, 1), "y": round(y, 1), "path": "".join(parts)})
    return {"year": 2021, "national": counts["Canada"], "source": CENSUS, "boundarySource": BOUNDARIES,
            "boundarySha256": hashlib.sha256(boundary_bytes).hexdigest(), "regions": output}


if __name__ == "__main__":
    result = build(urlopen(BOUNDARIES, timeout=45).read(), urlopen(CENSUS, timeout=45).read().decode())
    target = ROOT / "src/content/canada.json"
    target.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"Wrote {target.name}: {len(result['regions'])} regions, {result['national']:,} people")
