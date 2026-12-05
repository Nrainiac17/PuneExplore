import json
import math
from collections import defaultdict

GRID_STEP = 0.01  # ~1.1 km per tile
tiles = defaultdict(list)
adj = defaultdict(list)
node_coords = {}

with open("pune_full.geojson", "r", encoding="utf-8") as f:
    data = json.load(f)

for feat in data.get("features", []):
    geom = feat.get("geometry")
    props = feat.get("properties", {})
    if not geom or not geom.get("coordinates"):
        continue

    # Extract first coordinate to assign tile bucket
    coords = geom["coordinates"]
    first_pt = coords[0][0] if geom["type"] in ("Polygon", "MultiLineString") else (
        coords[0][0][0] if geom["type"] == "MultiPolygon" else (
            coords[0] if geom["type"] == "LineString" else coords
        )
    )
    if not isinstance(first_pt, list) or len(first_pt) < 2:
        continue

    lon, lat = first_pt[0], first_pt[1]
    tile_key = f"tile_{math.floor(lat / GRID_STEP)}_{math.floor(lon / GRID_STEP)}"
    tiles[tile_key].append(feat)

    # Build A* road graph from LineString highways
    if geom["type"] == "LineString" and "highway" in props:
        for i in range(len(coords) - 1):
            u = f"{coords[i][0]:.6f},{coords[i][1]:.6f}"
            v = f"{coords[i+1][0]:.6f},{coords[i+1][1]:.6f}"
            node_coords[u] = coords[i][:2]
            node_coords[v] = coords[i+1][:2]
            dist = math.hypot(coords[i+1][0] - coords[i][0], coords[i+1][1] - coords[i][1])
            adj[u].append((v, round(dist, 7)))
            if props.get("oneway") != "yes":
                adj[v].append((u, round(dist, 7)))

import os
os.makedirs("public/map_tiles", exist_ok=True)
for key, feats in tiles.items():
    with open(f"public/map_tiles/{key}.json", "w", encoding="utf-8") as out:
        json.dump({"type": "FeatureCollection", "features": feats}, out, separators=(",", ":"))

with open("public/pune_astar_graph.json", "w", encoding="utf-8") as g_out:
    json.dump({"nodes": node_coords, "adj": adj}, g_out, separators=(",", ":"))

print(f"Generated {len(tiles)} tiles and {len(node_coords)} road nodes.")
