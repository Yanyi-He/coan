"""Regenerate src/content/earth-lights.ts, the data behind the home page's night-time map.

    python -m venv .venv-geo && .venv-geo/bin/pip install numpy global-land-mask geonamescache
    .venv-geo/bin/python scripts/earth-lights.py

Land: global-land-mask (MIT; mask from NOAA GLOBE). Places and populations: GeoNames via
geonamescache (CC BY 4.0, credited on /credits).
"""

import base64
import math
import struct
import zlib
from pathlib import Path

import geonamescache
from global_land_mask import globe

STEP, TOP, BOTTOM = 1.25, 78.0, -56.0
OUT = Path(__file__).resolve().parent.parent / "src" / "content" / "earth-lights.ts"

# One row of dots per latitude step, with about STEP degrees between dots along the row
rows = []
lat = TOP
while lat >= BOTTOM - 1e-9:
    rows.append((lat, max(1, round(360 * math.cos(math.radians(lat)) / STEP))))
    lat -= STEP
land = [[bool(globe.is_land(lat, -180 + (i + 0.5) * 360 / n)) for i in range(n)] for lat, n in rows]
people = [[0.0] * n for _, n in rows]


def cell(lat: float, lon: float):
    r = round((TOP - lat) / STEP)
    if not 0 <= r < len(rows):
        return None
    n = rows[r][1]
    return r, int(((lon + 180) % 360) / 360 * n) % n


def nearest_land(r: int, c: int):
    """Coastal cities can fall on a sea dot; move them to the closest land dot."""
    for d in range(4):
        for rr in range(r - d, r + d + 1):
            if not 0 <= rr < len(rows):
                continue
            n = rows[rr][1]
            centre = round(c / rows[r][1] * n)
            for cc in range(centre - d, centre + d + 1):
                if land[rr][cc % n]:
                    return rr, cc % n
    return None


for city in geonamescache.GeonamesCache(min_city_population=15000).get_cities().values():
    if city["population"] < 50000 or not (rc := cell(city["latitude"], city["longitude"])):
        continue
    if not (rc := nearest_land(*rc)):
        continue
    r, c = rc
    p, n = city["population"], rows[r][1]
    people[r][c] += p * 0.7
    # A little spill-over to the neighbouring dots, like suburbs
    for dc in (-1, 1):
        if land[r][(c + dc) % n]:
            people[r][(c + dc) % n] += p * 0.08
    for dr in (-1, 1):
        if 0 <= (rr := r + dr) < len(rows):
            cc = round(c / n * rows[rr][1]) % rows[rr][1]
            if land[rr][cc]:
                people[rr][cc] += p * 0.07

bits, levels = [], []
for r, (_, n) in enumerate(rows):
    for c in range(n):
        bits.append(land[r][c])
        if land[r][c]:
            v = people[r][c]
            levels.append(0 if v < 40000 else min(15, 1 + int((math.log10(v) - 4.6) * 4.2)))

mask = bytearray((len(bits) + 7) // 8)
for i, b in enumerate(bits):
    if b:
        mask[i >> 3] |= 1 << (i & 7)
nibbles = bytearray((len(levels) + 1) // 2)
for i, v in enumerate(levels):
    nibbles[i >> 1] |= v << (4 * (i & 1))

raw = struct.pack("<H", len(rows)) + b"".join(struct.pack("<H", n) for _, n in rows) + bytes(mask) + bytes(nibbles)
encoded = base64.b64encode(zlib.compress(raw, 9)).decode()

text = OUT.read_text(encoding="utf-8")
head = text[: text.index("export const EARTH_LIGHTS =")]
chunks = [encoded[i : i + 100] for i in range(0, len(encoded), 100)]
body = " +\n".join(f'  "{chunk}"' for chunk in chunks)
OUT.write_text(f"{head}export const EARTH_LIGHTS =\n{body};\n", encoding="utf-8")
print(f"{len(levels)} land dots, {sum(1 for v in levels if v)} lit, {len(encoded)} base64 characters")
