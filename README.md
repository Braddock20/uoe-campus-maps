# UoE Campus Maps — real web application

A working React + MapLibre web application for the University of Eldoret. It renders a
real online map, requests real browser GPS permission, searches OpenStreetMap's
Nominatim geocoder, and requests pedestrian routes from a public Valhalla endpoint.

This is not a mockup: every service it calls was verified live, and the end-to-end
browser test (`scripts/e2e_browser_test.py`) drives the built site in headless
Chromium with a mocked GPS fix.

## What was verified, and how

| Capability | Status | Evidence |
|---|---|---|
| Production build | Works | `npm run build` → `dist/` (TypeScript strict, Vite 6) |
| Interactive MapLibre map | Works | 16/16 browser checks; real OSM tiles at z19, no blank canvas |
| Campus boundary / buildings / paths | Works, real OSM geometry | 20 places, 21 paths, 1 boundary polygon, all traceable to an OSM element id |
| Browser GPS permission | Works | `watchPosition` returns a live fix; permission prompt + denial path both handled |
| Location tracking | Works | Position marker follows the fix; accuracy shown to the user |
| Destination search | Works | Local campus directory + live Nominatim results in-browser |
| Pedestrian routing | Works | Live Valhalla `pedestrian` route, e.g. 0.58 km / 7 min across the campus |
| Click a campus place | Works | Popup with OSM provenance and a "Walk here" action |
| Console health | Clean | No console errors or warnings during the full run |

### Base map source

The base map uses the **OpenStreetMap standard raster tile server**
(`tile.openstreetmap.org`, zoom 19). It is free, needs no API key, no account and no
card.

This replaced the original OpenFreeMap vector style (`styles/liberty`). The OpenFreeMap
planet build advertises `maxzoom: 14`, and its tiles at zoom 15+ return an empty body —
so a campus map started at zoom 16 had no building detail at all. Only one building
feature survived in the z14 campus tile. The OSM raster server carries full z19 detail.

## Honest status of the campus data

The campus geometry is real, surveyed OpenStreetMap data (ODbL), pulled by
`scripts/sync_campus_data.py` from the OSM API. Nothing was invented.

**What is verified:**

- Campus boundary — OSM way `171569878`, `amenity=university`, Wikidata `Q7895375`,
  ≈ 1.04 km², spanning lon 35.3008–35.3103 / lat 0.5689–0.5844.
- 17 building footprints inside that boundary, each carrying its OSM way id.
- 21 campus paths (19 service roads, 2 footways) with their real geometry.
- The secondary UoE site on Elgeyo Road (way `800301968`) and the Eldoret Arboretum
  (way `1497127518`).

**What is still missing and was deliberately left blank:**

- **Building names.** No campus building is named in OpenStreetMap. Labels such as
  `Student Hostel A` and `Campus Building C` are *descriptive placeholders* that record
  position and OSM id — they are not claims about the real names.
- **Entrances.** OpenStreetMap contains **zero** entrance or gate nodes for this campus.
  No entrance coordinates were invented.
- **Official use of each building** (office, lecture hall, library, registry …).

`public/data/survey-worksheet.csv` is the bridge: one row per building with its map
position, the OSM id, and empty `official_name`, `entrance_lat`, `entrance_lon` columns
for whoever walks the campus with a phone. See "Collecting real campus data" below.

## Public API limitations (all verified live)

| Dependency | Limit | Risk |
|---|---|---|
| `tile.openstreetmap.org` | OSMF policy: no heavy/bulk use, attribution required, no SLA | The heaviest dependency. Fine for student/small traffic; needs a commercial or self-hosted tile source before large-scale launch |
| `nominatim.openstreetmap.org` | Strict usage policy: max 1 req/s, no bulk geocoding, a descriptive `User-Agent` or `Referer` is **required** | A bare `Mozilla/5.0` user agent is rejected with **HTTP 403**. Real browsers send a full UA + `Referer`, so it works, but self-hosted or a commercial geocoder is needed at scale |
| `valhalla1.openstreetmap.de` | Community demonstration server, no SLA, may be rate-limited | Pedestrian costing is supported and works. Not a production routing service |
| `api.openstreetmap.org` | 0.25 deg² bbox limit, read-only, rate limited | Used only by the offline sync script |

No paid service, subscription, API key or card is required anywhere in this project.

## Routes follow public footpaths, not a campus graph

The walking route comes from Valhalla's global pedestrian network, which is built from
public OSM data. Inside the campus that means it uses the OSM service roads and
footways. It does **not** know about gates, staff-only shortcuts, stairwells, or which
paths are closed. Until the campus footpaths are surveyed, treat a route as a
best-effort public-OSM approximation.

## Run locally

Requires Node.js 20 or newer.

```bash
npm install
npm run dev
```

Browser GPS generally requires HTTPS or `localhost`.

## Build

```bash
npm run build          # -> dist/
npm run preview        # serve the production build
```

## Test

```bash
npm run build
npm run preview -- --port 4173 &
python3 scripts/e2e_browser_test.py http://127.0.0.1:4173
```

The test writes screenshots and a JSON report to `/workspace/output/e2e/`.

## Deploy to Cloudflare Pages

The app is a plain static site: build `dist/` and publish it. Either connect the GitHub
repository in the Cloudflare dashboard (Workers & Pages → Create → Pages → Connect to
Git, preset **Vite**, build `npm run build`, output `dist`), or push a direct upload:

```bash
npx wrangler pages deploy dist --project-name uoe-campus-maps --branch main
```

No Cloudflare secret is needed by the frontend build itself.

## Data files

| File | Contents |
|---|---|
| `public/data/campus-places.json` | Point features — campus, buildings, hostels, health centre, landmarks |
| `public/data/campus-paths.geojson` | LineString features — campus service roads and footways |
| `public/data/campus-boundary.geojson` | Polygon feature — the campus extent |
| `public/data/campus-units.json` | The official School/Department names from uoeld.ac.ke (8 schools, 31 departments), each with `location: null` |
| `public/data/survey-worksheet.csv` | Field-survey sheet — 17 building rows + 39 official-unit rows, blank name/entrance columns |

## Refresh the campus data

```bash
python3 scripts/sync_campus_data.py                 # campus geometry from the OSM API
python3 scripts/sync_campus_data.py --offline x.xml # rebuild from a saved extract
python3 scripts/sync_campus_units.py                # official School/Department names from uoeld.ac.ke
```

The script never invents a coordinate. Elements with no OSM name get a descriptive
placeholder plus the OSM id, so a later field survey can attach the official name.

## Collecting real campus data

See **[docs/CAMPUS-SURVEY.md](docs/CAMPUS-SURVEY.md)** for the full field-survey
procedure. In short: `public/data/survey-worksheet.csv` has 56 rows — 17 surveyed
buildings (geometry already known, name and entrance blank) and 39 official
Schools/Departments (names already known, position blank). Fill in the blanks on
campus and the data goes back into the app.

1. Open `public/data/survey-worksheet.csv`. Every row is a building that already has
   verified map geometry.
2. On campus, open the deployed map, tap the building, and record its official name and
   the coordinates of its public entrance (`official_name`, `entrance_lat`,
   `entrance_lon`). A phone GPS fix is accurate enough for this; note that the marker
   shown is the OSM building centroid, not the doorway.
3. Record entrances as separate rows in `campus-places.json` with
   `"category": "Entrance"` and the surveyed coordinates.
4. Survey footpaths that OSM does not have and add them to `campus-paths.geojson` as
   `LineString` features.

Attribution: map data © OpenStreetMap contributors (ODbL 1.0).

## Production checklist

- [ ] Field survey completed: building names, entrances, footpaths
- [ ] Confirm route results on foot with several phones
- [ ] Replace the public demo geocoder/routing endpoints if traffic or reliability needs it
- [ ] Move to a tile source you control or are licensed to use before scaling traffic
- [ ] Add a privacy notice and explicit consent for location use
- [ ] Test on Android Chrome, desktop browsers and slow mobile networks
- [ ] Add monitoring and error reporting
- [ ] Review the OSM attribution and tile provider terms
