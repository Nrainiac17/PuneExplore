#!/usr/bin/env python3
"""
Downloads ALL of Pune (the whole 3D model, about 37 km across, centred on VIT Kondhwa, which covers
Pune city and Pimpri-Chinchwad) from OpenStreetMap and writes the data files puneexplore.html loads.

Default = whole city in full detail:
  * every road of every class the page draws (motorway ... residential, unclassified) + street names
  * every building footprint, in a grid of ~3 km cells ("Area 1-1", "Area 1-2", ...)

Output (split so the page starts fast):
  pune-osm-data.js            core: every road + street names + campus buildings (loads first)
  pune-osm-data.zone-N.js     detailed buildings of grid cell N (the page loads a cell only when the viewer goes near it)
Upload all of them to the same folder as puneexplore.html.

Run:         python3 fetch_osm.py
Smaller:     python3 fetch_osm.py --street-radius 8        (small streets only within 8 km of campus; shrinks the core file a lot)
Old mode:    python3 fetch_osm.py --popular-only           (full detail only around campus + the popular areas in ZONES, simple
                                                            box buildings elsewhere; also supports --zone-radius, --min-area,
                                                            --no-zones, --no-far, --single)
Needs only Python 3. Resumable: finished chunks are cached in ./.osm_cache, so if the server is busy or you stop it,
just run it again. A whole-city run is thousands of requests to the free Overpass servers: expect several hours.
The core file holds every road, so it can reach tens of MB; --street-radius keeps it lighter.
"""
import argparse, json, math, os, random, sys, time, urllib.parse, urllib.request, hashlib

VIT = (18.4636, 73.8682)
SERVERS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
           "https://overpass.private.coffee/api/interpreter",
           "https://overpass.osm.jp/api/interpreter"]
CLS = ["motorway", "trunk", "primary", "secondary", "tertiary", "residential", "unclassified"]
CACHE = ".osm_cache"
# Popular / well-known parts of Pune drawn in full detail (name, lat, lng). Edit freely.
ZONES = [
    ("Camp / MG Road", 18.5120, 73.8790), ("Pune Station", 18.5286, 73.8743),
    ("Deccan / FC-JM Road", 18.5170, 73.8410), ("Shivajinagar", 18.5300, 73.8470),
    ("Old city / Shaniwar Wada", 18.5195, 73.8553), ("Swargate", 18.5018, 73.8636),
    ("Koregaon Park", 18.5362, 73.8938), ("Kalyani Nagar", 18.5464, 73.9033),
    ("Viman Nagar", 18.5679, 73.9143), ("Kharadi", 18.5515, 73.9435),
    ("Magarpatta / Hadapsar", 18.5120, 73.9270), ("Kothrud", 18.5074, 73.8077),
    ("Aundh", 18.5580, 73.8075), ("Baner", 18.5590, 73.7868),
    ("Wakad", 18.5987, 73.7615), ("Hinjewadi", 18.5910, 73.7380),
]
POLITE_DELAY = 1.5   # seconds between fresh requests, to be kind to the free servers

def box(km, c=VIT):
    dlat = km * 1000 / 111320
    dlng = km * 1000 / (111320 * math.cos(math.radians(c[0])))
    return (c[0] - dlat, c[1] - dlng, c[0] + dlat, c[1] + dlng)

def inside(lat, lon, b):
    return b[0] <= lat <= b[2] and b[1] <= lon <= b[3]

def simplify(geom, tol_m=1.0):
    """Douglas-Peucker on a closed ring (keeps first==last). Cuts vertex count ~25%."""
    pts = geom[:-1]
    if len(pts) < 5: return geom
    ky = 111320; kx = 111320 * math.cos(math.radians(VIT[0]))
    P = [((p["lon"]) * kx, (p["lat"]) * ky) for p in pts]
    keep = [False] * len(P); keep[0] = keep[-1] = True
    stack = [(0, len(P) - 1)]
    while stack:
        i, j = stack.pop()
        (x1, y1), (x2, y2) = P[i], P[j]; dx, dy = x2 - x1, y2 - y1; L = math.hypot(dx, dy) or 1e-9
        best, bi = 0, -1
        for k in range(i + 1, j):
            d = abs(dy * (P[k][0] - x1) - dx * (P[k][1] - y1)) / L
            if d > best: best, bi = d, k
        if best > tol_m and bi > 0: keep[bi] = True; stack += [(i, bi), (bi, j)]
    out = [pts[k] for k in range(len(pts)) if keep[k]]
    if len(out) < 3: return geom
    return out + [out[0]]

def grid(b, tile_km):
    s, w, n, e = b
    km_lat = (n - s) * 111.32
    T = max(1, math.ceil(km_lat / tile_km))
    return [(s + (n - s) * i / T, w + (e - w) * j / T, s + (n - s) * (i + 1) / T, w + (e - w) * (j + 1) / T)
            for i in range(T) for j in range(T)]

_fails = {}   # per-server consecutive failures
_rest = {}    # per-server: time until which it is left alone

def _read_limited(r, deadline):
    """Read the response, but give up if the whole download takes too long (handles servers that trickle bytes)."""
    buf = []
    while True:
        if time.time() > deadline: raise TimeoutError("download too slow, switching server")
        chunk = r.read(65536)
        if not chunk: break
        buf.append(chunk)
    return b"".join(buf).decode("utf-8")

def query(q):
    """Never gives up: rotates servers, rests each failing server with growing backoff, keeps going until it works.
    Ctrl+C is safe at any time; finished chunks stay cached."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, hashlib.md5(q.encode()).hexdigest() + ".json")
    if os.path.exists(path):
        try: return json.load(open(path))
        except Exception: os.remove(path)          # half-written / corrupt cache file: fetch again
    while True:
        now = time.time()
        ready = [s for s in SERVERS if _rest.get(s, 0) <= now]
        if not ready:
            wait = max(1, min(_rest.values()) - now)
            print(f"      all servers resting, next try in {wait:.0f}s")
            time.sleep(wait); continue
        url = random.choice(ready)
        host = url.split("/")[2]
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(),
                                         headers={"User-Agent": "VITcore-PuneExplore/1.0 (student project)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                txt = _read_limited(r, time.time() + 170)
            if not txt.lstrip().startswith("{"):
                raise RuntimeError("server busy")
            data = json.loads(txt)
            remark = (data.get("remark") or "").lower()
            if "error" in remark or "timed out" in remark or "out of memory" in remark:
                raise RuntimeError("server gave partial result (" + remark[:50] + ")")
            els = data.get("elements", [])
            tmp = path + ".tmp"
            json.dump(els, open(tmp, "w")); os.replace(tmp, path)   # atomic: never leaves a corrupt cache file
            _fails[url] = 0
            time.sleep(POLITE_DELAY)
            return els
        except KeyboardInterrupt:
            raise
        except Exception as e:
            _fails[url] = _fails.get(url, 0) + 1
            rest = min(300, 8 * 2 ** min(_fails[url], 6)) * random.uniform(0.7, 1.3)
            if isinstance(e, urllib.error.HTTPError) and e.code == 429: rest = max(rest, 90)
            _rest[url] = time.time() + rest
            print(f"      {host}: {e}; resting it {rest:.0f}s")

def delta(geom):
    out, la0, lo0 = [], 0, 0
    for p in geom:
        la, lo = round(p["lat"] * 1e5), round(p["lon"] * 1e5)
        out += [la - la0, lo - lo0]; la0, lo0 = la, lo
    return out

def height_of(t):
    try: return float(str(t.get("height", "")).split()[0])
    except (ValueError, IndexError): pass
    try: return float(t.get("building:levels", "")) * 3.3 + 1
    except ValueError: return 0.0

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--radius", type=float, default=2.0, help="km of full-detail buildings around the VIT campus")
    ap.add_argument("--zone-radius", type=float, default=0.8, help="km of full detail around each popular area")
    ap.add_argument("--no-zones", action="store_true", help="(--popular-only) skip the popular areas, campus only")
    ap.add_argument("--popular-only", action="store_true", help="old behaviour: full detail only around campus + the popular areas, simple boxes elsewhere")
    ap.add_argument("--cell", type=float, default=3.0, help="km size of each full-detail download cell in whole-city mode (keep <= 3.6)")
    ap.add_argument("--street-radius", type=float, default=None, help="km of small streets around campus (default: the whole model; 4 with --popular-only)")
    ap.add_argument("--span", type=float, default=18.6, help="half-width of whole model in km")
    ap.add_argument("--min-area", type=float, default=200, help="smallest far building (m2) kept as a box")
    ap.add_argument("--no-far", action="store_true", help="(--popular-only) skip the simplified city-wide buildings")
    ap.add_argument("--out", default="pune-osm-data.js")
    ap.add_argument("--single", action="store_true", help="write one big pune-osm-data.js instead of core + far + per-zone files")
    a = ap.parse_args()

    roads, seen = [], set()
    names, nmap = [""], {"": 0}          # street-name table; roads point into it (0 = unnamed)
    def add_roads(els):
        for el in els:
            if el["id"] in seen or "geometry" not in el: continue
            seen.add(el["id"]); c = el.get("tags", {}).get("highway")
            if c in CLS:
                t = el.get("tags", {}); nm = (t.get("name:en") or t.get("name") or t.get("ref") or "").strip()
                if nm not in nmap: nmap[nm] = len(names); names.append(nm)
                roads.append([CLS.index(c), delta(el["geometry"]), nmap[nm]])

    full = not a.popular_only
    if full and a.single: sys.exit("--single can't hold a whole-city download (one enormous file). Drop --single, or add --popular-only.")
    if full and a.cell > 3.6: print("warning: --cell above 3.6 km can leave cell corners unloaded in the page (it loads a cell when you are within ~2.6 km of its centre)")
    if full: a.no_far = True            # every building is already drawn in full detail, so no simplified skyline is needed

    whole = box(a.span)
    tl = grid(whole, 6.5)
    areas = [("VIT Kondhwa campus", VIT, a.radius)]; cellbox = {}   # detail areas: index 0 = campus, then grid cells (or popular zones)
    if full:
        cells = grid(whole, a.cell); T = round(math.sqrt(len(cells)))
        for k, cb in enumerate(cells):
            areas.append((f"Area {k // T + 1}-{k % T + 1}", ((cb[0] + cb[2]) / 2, (cb[1] + cb[3]) / 2), a.cell / 2)); cellbox[len(areas) - 1] = cb
    elif not a.no_zones: areas += [(n, (la, lo), a.zone_radius) for n, la, lo in ZONES]
    if len(areas) > 254: sys.exit(f"{len(areas)} download areas is more than the page supports (254). Use a larger --cell (at most 3.6).")
    dboxes = [cellbox.get(i) or box(r, c) for i, (_, c, r) in enumerate(areas)]

    if full and a.street_radius is None: stiles = grid(whole, 1.6)
    else:
        stiles = grid(box(a.street_radius or 4.0), 1.6)
        if not full:
            for _, c, r in areas[1:]: stiles += grid(box(r + 0.3, c), 1.6)
    btiles = [grid(b, 1.3) for b in dboxes]
    reqs = 1 + len(tl) + len(stiles) + sum(len(t) for t in btiles)
    print(f"Plan: {'whole city, full detail' if full else 'campus + popular areas'} | {len(areas)} detail areas | about {reqs:,} requests "
          f"(roughly {reqs * 6 / 3600:.1f}-{reqs * 15 / 3600:.1f} hours on the free servers; cached chunks are skipped on re-runs)")

    print("1/4  Main + secondary roads across the whole model")
    add_roads(query(f'[out:json][timeout:120];way["highway"~"^(motorway|trunk|primary|secondary)$"]({whole[0]:.4f},{whole[1]:.4f},{whole[2]:.4f},{whole[3]:.4f});out geom qt;'))

    print(f"2/4  Tertiary roads across the whole model ({len(tl)} chunks)")
    for k, (s, w, n, e) in enumerate(tl, 1):
        print(f"   chunk {k}/{len(tl)}")
        add_roads(query(f'[out:json][timeout:120];way["highway"="tertiary"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});out geom qt;'))

    print(f"3/4  Small streets ({len(stiles)} chunks)")
    for k, (s, w, n, e) in enumerate(stiles, 1):
        print(f"   chunk {k}/{len(stiles)}  ({len(roads):,} roads so far)")
        add_roads(query(f'[out:json][timeout:120];way["highway"~"^(residential|unclassified)$"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});out geom qt;'))

    print(f"4/4  Detailed buildings in {len(areas)} areas")
    blds, bseen = [], set()
    for zi, (name, c, r) in enumerate(areas):
        bt = btiles[zi]
        print(f"   {name}  ({len(bt)} chunks)")
        for k, (s, w, n, e) in enumerate(bt, 1):
            for el in query(f'[out:json][timeout:120];way["building"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});out geom qt;'):
                g = el.get("geometry")
                if el["id"] in bseen or not g or len(g) < 4: continue
                bseen.add(el["id"]); t = el.get("tags", {})
                name_l = (t.get("name") or "").lower()
                campus = 1 if ("vishwakarma" in name_l or "vidyapeeth" in name_l or " vit" in " " + name_l) else 0
                blds.append([el["id"], round(height_of(t), 1), campus, delta(simplify(g)), zi])
            print(f"      {len(blds):,} buildings so far")

    far = []
    if not a.no_far:
        tl = grid(whole, 3.0)
        print(f"+    Simplified buildings across the whole model ({len(tl)} chunks, min {a.min_area:.0f} m2)")
        kmx = 111320 * math.cos(math.radians(VIT[0]))
        fseen = set()
        for k, (s, w, n, e) in enumerate(tl, 1):
            print(f"   chunk {k}/{len(tl)}  ({len(far):,} kept)")
            for el in query(f'[out:json][timeout:180];way["building"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});out tags bb qt;'):
                b = el.get("bounds")
                if el["id"] in fseen or not b: continue
                clat, clon = (b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2
                zf = next((i + 1 for i, db in enumerate(dboxes) if inside(clat, clon, db)), 0)   # 0 = outside every detailed area
                if zf and a.single: continue                      # one-file mode: detailed areas are drawn in full detail only
                if el["id"] in bseen and not zf: continue
                wm = (b["maxlon"] - b["minlon"]) * kmx; dm = (b["maxlat"] - b["minlat"]) * 111320
                if wm * dm < a.min_area: continue
                fseen.add(el["id"])
                far.append((round(clat * 1e5), round(clon * 1e5), min(400, round(wm)), min(400, round(dm)),
                            min(250, round(height_of(el.get("tags", {})))), zf))
        far.sort()
        enc, la0, lo0 = [], 0, 0
        for la, lo, wm, dm, h, zf in far:
            enc.append([la - la0, lo - lo0, wm, dm, h] + ([] if a.single else [zf])); la0, lo0 = la, lo
        far = enc

    zones = [[n, c[0], c[1]] for n, c, _ in areas]
    J = lambda o: json.dumps(o, separators=(",", ":"))
    if a.single:
        with open(a.out, "w") as fh:
            fh.write("window.PUNE_OSM=" + J({"v": 4, "names": names, "roads": roads, "bld": blds, "far": far, "zones": zones}) + ";")
        print(f"\nDone: {len(roads):,} roads, {len(blds):,} detailed + {len(far):,} simplified buildings"
              f" in {len(areas)} detailed areas -> {a.out} ({os.path.getsize(a.out)/1e6:.1f} MB)")
    else:
        base = a.out[:-3] if a.out.endswith(".js") else a.out
        put = lambda path, key, obj: open(path, "w").write('(window.PUNE_PARTS=window.PUNE_PARTS||{})[' + J(key) + ']=' + J(obj) + ';')
        parts, written = {"zones": {}}, []
        if far:
            parts["far"] = os.path.basename(base) + ".far.js"; put(base + ".far.js", "far", {"far": far}); written.append(base + ".far.js")
        for zi in range(1, len(areas)):
            lst = [b for b in blds if b[4] == zi]
            if lst:
                fn = f"{base}.zone-{zi}.js"; parts["zones"][str(zi)] = os.path.basename(fn); put(fn, f"zone-{zi}", {"bld": lst}); written.append(fn)
        campus = [b for b in blds if b[4] == 0]
        with open(a.out, "w") as fh:
            fh.write("window.PUNE_OSM=" + J({"v": 5, "names": names, "roads": roads, "bld": campus, "far": [], "zones": zones, "parts": parts}) + ";")
        print(f"\nDone: {len(roads):,} roads, {len(blds):,} detailed + {len(far):,} simplified buildings in {len(areas)} detailed areas")
        print(f"  core (loads first)  {a.out:36s} {os.path.getsize(a.out)/1e6:6.2f} MB   roads + campus ({len(campus):,} buildings)")
        for p in written:
            print(f"  {'background' if p.endswith('.far.js') else 'on demand  '}        {p:36s} {os.path.getsize(p)/1e6:6.2f} MB")
    print("Put every written file in the same folder as puneexplore.html and reload the page.")

if __name__ == "__main__": main()
