# PuneExplore

PuneExplore is a single-file web page (`puneexplore.html`) from **VITcore**. It has two parts:

1. **A 2D student map of Pune.** Students pin places they like, and the pins are stored on a Supabase backend.
2. **A 3D model of Pune.** It is about 37 km across, centred on VIT Kondhwa, and has terrain, roads and textured buildings. You can orbit it, or drop into a first-person **street view** and drive, ride, walk or fly around it.

Everything is plain HTML, CSS and JavaScript with no build step. Three.js and the other libraries load from CDNs.

---

## Contents

- [Quick start](#quick-start)
- [Files](#files)
- [Where the map data comes from](#where-the-map-data-comes-from)
- [Generating the OSM data (`fetch_osm.py`)](#generating-the-osm-data-fetch_osmpy)
- [Using it](#using-it)
- [Street view](#street-view)
- [How it works](#how-it-works)
- [Configuration](#configuration)
- [Customising](#customising)
- [Performance notes](#performance-notes)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)
- [Credits and licences](#credits-and-licences)

---

## Quick start

Browsers block some features on `file://` URLs, so serve the folder over HTTP:

```bash
cd the-folder-with-puneexplore.html
python3 -m http.server 8000
# open http://localhost:8000/puneexplore.html
```

You need an internet connection when the page loads. It fetches:

| What | From |
|---|---|
| three.js 0.170 and its add-ons | `cdn.jsdelivr.net` |
| Terrain heights | `s3.amazonaws.com/elevation-tiles-prod` (Terrarium tiles) |
| 2D map library and base map | Leaflet from `cdnjs.cloudflare.com`, tiles from `tile.openstreetmap.org` |
| Fonts | Google Fonts |
| Student places | the Supabase function set in `API` near the top of the 2D map script |

With no map data files the page still works, but it asks the public OpenStreetMap servers for roads and buildings. That is slow and can fail when the servers are busy, so generate the data files below.

---

## Files

| File | Purpose |
|---|---|
| `puneexplore.html` | The whole app. The models (car, bike, cycle, jet) are embedded in it, so the page is about 3.7 MB. |
| `fetch_osm.py` | Run on your own machine. Downloads roads and buildings from OpenStreetMap and writes the data files below. Needs only Python 3. |
| `pune-osm-data.js` | Core data: every road, street names and the campus buildings. Loaded first. |
| `pune-osm-data.far.js` | Simplified city-wide skyline. Loaded in the background. |
| `pune-osm-data.zone-N.js` | Detailed buildings for popular area N (1 to 16). Loaded only when you go near it. |
| `.osm_cache/` | Scratch folder used only by `fetch_osm.py` so it can resume. The page never reads it. Don't upload it. |
| `map_tiles/` (optional) | Pre-cut GeoJSON tiles, `tile_<i>_<j>.json`. If present they take priority over the files above. |

Put all the data files in the same folder as `puneexplore.html`.

---

## Where the map data comes from

For roads and buildings the page tries these sources in order and uses the first that works:

1. **Map tiles.** It looks for `map_tiles/tile_<i>_<j>.json` (a 0.01° grid of GeoJSON features) in `/map_tiles/`, `map_tiles/`, `./public/map_tiles/` and `/public/map_tiles/`. Roads load from the tiles. Buildings stream in around wherever you are looking, and far-away tiles are dropped again.
2. **Bundled OSM data.** The `pune-osm-data*.js` files made by `fetch_osm.py`.
3. **Live OpenStreetMap servers.** A last-resort fallback that queries the public Overpass servers directly.

Terrain heights always come from the Terrarium elevation tiles.

---

## Generating the OSM data (`fetch_osm.py`)

```bash
python3 fetch_osm.py
```

The defaults are fine. A fresh run can take 30 to 90 minutes because the free servers are slow. It is **resumable**: every finished chunk is cached in `./.osm_cache`, so if it stops, just run it again from the same folder. Re-running after an upgrade is fast because the cached chunks are reused.

**Output (default, split)**

```
pune-osm-data.js            core: roads + street names + campus buildings
pune-osm-data.far.js        simplified skyline for the whole city
pune-osm-data.zone-1.js …   detailed buildings per popular area
```

The script prints each file's size when it finishes. Upload every file it wrote.

**Options**

| Flag | Default | Meaning |
|---|---|---|
| `--radius` | 2.0 | km of full-detail buildings around the VIT campus |
| `--zone-radius` | 0.8 | km of full detail around each popular area (edit the `ZONES` list in the script) |
| `--no-zones` | | campus only, no popular areas |
| `--street-radius` | 4.0 | km of small streets around the campus |
| `--span` | 18.6 | half-width of the whole model in km |
| `--min-area` | 200 | smallest simplified building (m²) kept as a box |
| `--no-far` | | skip the city-wide simplified buildings |
| `--single` | | write one big `pune-osm-data.js` instead of core + far + zone files |
| `--out` | `pune-osm-data.js` | output file name (the other files are named from it) |

Keep the same flags when you re-run, or the cached chunks will not match and will be downloaded again. A lighter, smaller output is `--zone-radius 0.6 --min-area 400`.

---

## Using it

### 3D terrain (orbit view)

- **Mouse:** drag to rotate, right-drag to pan, scroll to zoom. The scroll wheel zooms toward the cursor.
- **Closest zoom:** about 45 m from the target, close enough that one building fills about half the screen.
- **Click a place:** click a landmark pin, its label, the VIT beacon or a student-added place to centre the view on it.
- **Right-hand rail:**
  - Auto-rotate, focus campus, reset view.
  - **Layers:** contours, buildings, roads, trees and grass, and a terrain height slider (1× to 8×).
  - **Search:** type a landmark name to fly to it.
  - **Route:** pick a start and a destination from the lists, or use the pick button and click the map, then press Go.
  - **Ride:** choose how you travel.
  - **Street view:** the green button.
  - **Badges.**

### Landmarks

About 60 landmarks are grouped by type: heritage, temples and spiritual places, malls, education, hospitals, transport, IT parks, parks and outdoors, and areas. The list is the `LM` array in the page. Landmark pins keep a constant size on screen, and their labels appear as you zoom in.

---

## Street view

Press the green street-view button. The terrain flattens to real height, and you appear on a road junction in first person.

**Left dock.** In street view a dock of vehicle icons appears on the left: walk, car, bike, cycle and jet. Click one to switch immediately. The same choice is in the Ride menu.

**Roaming.** You move from junction to junction and cannot leave the roads, so you never clip into buildings.

| Key | Action |
|---|---|
| `W` / Up arrow | Drive the selected road to the next junction. Hold it to keep going through junctions. |
| `A` / `D` (or Left / Right) | At a junction, choose the next road to the left or right. The ground arrows show the options; green is the selected one. |
| `S` / Down arrow | Take the road behind you. |
| `Shift` | Boost speed. |
| Mouse or finger drag | Look around. |
| `V` | Switch between first-person and chase camera. |
| `Space` | Pause or resume while on a route. |
| `Esc` | Exit street view. |

The rail has a speed button (×1, ×2, ×4), a full-screen button and an exit button. On touch screens there are on-screen W, A, S and D buttons.

**Routes.** Choose a start and a destination, then press Go. The page finds the shortest road route with Dijkstra's algorithm on a graph of junctions, and then drives you along it with the amber route line. A small box shows the road you are on. The route is sped up if needed so a trip takes about 80 seconds at ×1. When you arrive you can keep roaming from there.

**Vehicles**

| Vehicle | Top speed | Notes |
|---|---|---|
| Walk | 9 m/s | First person only, no model. |
| Car | 24 m/s | Your `car.glb`. The wheels spin. Right-hand-drive view from inside. |
| Bike | 18 m/s | Your `bike.glb`, an e-bike. Leans into turns. |
| Cycle | 7 m/s | Your `cycle.glb`. The wheels spin, and it has an odometer. |
| Jet | 95 m/s | Your fighter jet. It follows the road network but flies 110 m above it, banks into turns and accelerates quickly. |

**What you see**

- **Street names:** small names are painted on the road surface. The current road, or the road you are facing at a junction, is shown in a box in the corner.
- **Landmark name plates:** each landmark gets a coloured plate on top of its building, found by looking for the real building model at that spot.
- **Trees and grass:** see below.
- **Hidden badge:** there is a hidden badge for sustained cycling. The cycle odometer and badge are saved in the browser.

---

## How it works

### World and terrain

- The model plane is a square of `SPAN = 512` map pixels at zoom `Z = 11`, drawn as `SIZE = 10` world units. One world unit is about 3.7 km (`MPU` metres per unit).
- Heights come from Terrarium tiles and are drawn as a 256×256 grid mesh with a contour texture.
- The **height slider** exaggerates the terrain in orbit view. Street view always uses 1×.

### Buildings and textures

- **Detailed buildings** are extruded from OSM footprints and merged into a few large meshes. Heights come from the `height` or `building:levels` tags, otherwise a pseudo-random 6 to 13 m that is the same on every load.
- **The skyline layer** is simple boxes drawn with instancing. Where a popular area's detailed buildings are loaded, the boxes in that area are hidden.
- **Twelve facade textures** are drawn in code into one atlas: red brick, cream apartment, blue glass, grey concrete, sandstone, white modern, terracotta, yellow stucco, dark glass tower, salmon apartment, teal mosaic and industrial metal. Each building gets one by a hash of its OSM id, so it is stable between loads. Buildings over 35 m choose from the four modern styles. The texture repeats every 12 m along a wall, so windows are a consistent size.
- **Campus buildings** (VIT) use the sandstone texture with a warm tint.

### Roads, junctions and routing

- Roads are drawn as dark ribbons in street view, and as thin lines in orbit view.
- A **graph** is built from the road geometry. A junction is a point shared by three or more roads, or a dead end. The stretch of road between two junctions is a **link**. The graph is built once, the first time you enter street view or start a route.
- Only the largest connected group of roads is used, so you can't be placed on an isolated road fragment.
- The route search is **Dijkstra**. A\* would need only a few lines more, since every junction has coordinates.

### Data loading

- The core file loads first, so the page is usable quickly. The skyline then loads in the background.
- Each popular area's detail file loads only when you get close: about 3.6 km from the map centre in orbit view, or about 2.6 km from you in street view. A failed download is retried after 8 seconds.
- Landmark name plates are re-seated onto roofs each time a nearby area loads.

### Trees and grass

- There are **12 low-poly tree models** built in code: neem, gulmohar with red flowers, pine, spruce, coconut palm, banyan, flat-top acacia, poplar, shrub, mango, tamarind and a yellow-flowering tree. Instancing keeps them cheap.
- **Where they stand** is decided by a seeded random draw per 100 m square, so a place always gets the same trees:
  - About 88% chance on road verges, dropping to about 30% right beside a building.
  - About 55% on open ground over 25 m from any building, with soft clumps and clearings. This drops to about 35% between 12 and 25 m, and to 14% closer than that.
  - Never on the tarmac or inside a building, and always a few metres apart.
- The **tree type** is a weighted random pick that depends on the place: verges favour street trees, open ground favours shrubs and conifers, and spots near buildings are mostly shrubs.
- **Grass tufts** appear within about 300 m in street view only.
- Trees appear in street view and when zoomed in close in orbit view. The Layers menu has a "Trees & grass" switch. They are replanted about once a second as buildings stream in, so they don't end up inside late arrivals.

### Streaming and performance

- Buildings, trees and name plates all keep a spatial index of footprints and roads so lookups stay fast.
- Markers (pins and the VIT beacon) are rescaled every frame to keep a constant on-screen size.
- The camera's near and far clip planes tighten as you zoom in, so close-up buildings are not cut off.

---

## Configuration

Set these on `window` **before** the page's script runs, for example in a small `<script>` above the data files.

| Setting | Effect |
|---|---|
| `window.PUNE_DATA_BASE = 'https://cdn.example.com/pune/'` | Prefix used to load the skyline and zone files. Point it at a CDN or other static host. The core file is loaded by the `<script src>` tag for `pune-osm-data.js`, so change that tag's `src` too. |
| `window.PUNE_TILE_BASE = '/my_tiles/'` | Use this folder for `tile_<i>_<j>.json` map tiles, instead of searching the default locations. |

Other constants worth knowing, all near the top of the 3D script:

- `Z`, `SPAN`, `SIZE`: extent and resolution of the terrain.
- `VIT`: the centre point of the model.
- `API` (2D map script): the Supabase function that stores student places.

---

## Customising

- **Landmarks:** edit the `LM` list. Each entry is `[name, category, lat, lng, tier, flag]`. Tier 1 labels show from far away, tier 3 only when zoomed in. The flag is `'A'` for an area (no name plate), `'E'` for an existing pin, or blank for a building with a name plate.
- **Vehicle speeds, camera and altitude:** edit the `VT` table. Each entry has an eye position, top speed, chase-camera distance and, for the jet, an altitude.
- **Swap a model:** the car, bike, cycle and jet are `.glb` files embedded as base64 (`CAR_B64`, `BIKE_B64`, `JET_B64` and the cycle). To replace one, convert your new `.glb` to base64 and replace the string. Models should be in metres, with the front pointing along +Z and the wheels touching the ground. The texture sizes were reduced to 1024×1024 for the bike and jet to keep the page light.
- **Trees:** the `W_ROAD`, `W_OPEN` and `W_NEAR` arrays set how likely each tree type is on verges, open ground and near buildings. The probabilities in `genTile` set how many trees there are.
- **Facade textures:** the `makeAtlas` function draws all 12 in plain canvas code, so you can edit or add styles there.
- **Colours and layout:** the CSS variables at the top of the file.

---

## Performance notes

- The page is a lot of 3D. A recent phone or laptop is fine, but the closest zoom and the dense popular areas are the heaviest.
- A smaller data set loads faster: run `fetch_osm.py --zone-radius 0.6 --min-area 400`.
- Serve the data files compressed (gzip or brotli). Most static hosts do this automatically and it cuts the size by about three times.
- The first time you enter street view, building the road graph takes a second or two.

---

## Troubleshooting

| Problem | Likely cause and fix |
|---|---|
| Page says "OSM server busy…" | No data files were found, so the page is querying the public servers. Run `fetch_osm.py` and put the files beside the HTML. |
| "Road tiles not found" | The `map_tiles` folder isn't being served. Check the **Network** tab, or set `PUNE_TILE_BASE`. If you use the bundled data instead, ignore it. |
| No street names | The data was made by an older `fetch_osm.py`. Re-run the current script. |
| "City skyline file missing" | `pune-osm-data.far.js` is not next to the HTML, or you used `--no-far`. |
| A popular area stays empty | Its `pune-osm-data.zone-N.js` is missing. Upload all the files the script wrote. |
| No trees | Trees need the road data to have loaded, and appear in street view or when zoomed in close. Check the "Trees & grass" switch. |
| A landmark plate sits on the wrong building | The coordinates in `LM` are approximate. Fix that entry's lat and lng. |
| Terrain doesn't load | The elevation tiles at `s3.amazonaws.com` were blocked or timed out. Check your network and reload. |
| Fetch errors on `file://` | Use a local web server, as in Quick start. |

---

## Known limitations

- Trees and grass are placed from building and road data only. There is no land-use data, so a pond, paved ground with no building on it, or a building too small to be in the data can get a tree or tuft of grass.
- OSM data in Pune is uneven. Some areas have missing or low-detail buildings, and building heights are often guessed.
- Landmark coordinates were typed from memory and some are a few hundred metres off.
- The jet and the other vehicles stay on the road network. They cannot go cross-country.
- The bike model is a single mesh, so its wheels do not spin.
- Roads on bridges and flyovers are treated as ordinary roads that follow the terrain.

---

## Credits and licences

- **Map data:** © OpenStreetMap contributors, under the [Open Database Licence](https://www.openstreetmap.org/copyright). Keep the attribution line in the page.
- **Elevation:** Mapzen Terrain Tiles on AWS (SRTM and other sources). See the Terrarium tile attribution.
- **Libraries:** [three.js](https://threejs.org) (MIT), [Leaflet](https://leafletjs.com) (BSD 2-Clause).
- **3D models:** the car, bike, cycle and jet models were supplied by the project owner. Check each model's licence before publishing the page publicly.
- **Fonts:** DM Mono, Fraunces and Plus Jakarta Sans from Google Fonts.
