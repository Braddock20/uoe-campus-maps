# Collecting accurate UoE campus data

This guide covers the part of the project that cannot be done from a desk:
recording what is actually on the ground at the University of Eldoret.

Live app: **https://uoe-campus-maps.pages.dev**

---

## What is already verified, and what is not

| Item | State | Source |
|---|---|---|
| Campus boundary | ✅ Verified geometry | OSM way `171569878` (Wikidata `Q7895375`), ≈ 1.04 km² |
| 17 building footprints | ✅ Verified geometry, ❌ unnamed | OSM ways `295051327`–`295051353` |
| 21 campus paths | ✅ Verified geometry | OSM ways inside the boundary |
| 8 Schools, 31 Departments | ✅ Verified **names**, ❌ no position | `uoeld.ac.ke/schools` |
| Building entrances | ❌ **Nothing exists yet** | OSM has zero entrance nodes for this campus |
| Official use of each building | ❌ **Nothing exists yet** | not recorded anywhere surveyed |

That last two rows are the whole job. Everything else is already in place.

---

## Step 1 — open the worksheet

`public/data/survey-worksheet.csv` has 56 rows:

- **17 rows** for the surveyed buildings (`kind` = `building`, `hostel`, `clinic`) —
  these already have `map_lat` / `map_lon` and an `osm_id`, because the geometry is
  real. Fill in `official_name`, `entrance_lat`, `entrance_lon`, `entrance_note`.
- **39 rows** for the official Schools and Departments (`kind` = `official-school`,
  `official-department`) — these have `official_name` already, but **no position**.
  Fill in `map_lat` / `map_lon` (where the unit actually sits) and the entrance
  columns.

Columns:

| Column | Fill in |
|---|---|
| `record_id` | leave alone — it is the key that links the row to the app |
| `osm_type`, `osm_id` | leave alone for building rows; put the OSM way id for official-unit rows once matched |
| `kind` | leave alone |
| `map_label` | the placeholder currently shown on the map (e.g. `Student Hostel A`) |
| `map_lat`, `map_lon` | the **position of the building** for official-unit rows |
| `official_name` | the real name, e.g. `School of Engineering` |
| `entrance_lat`, `entrance_lon` | the **doorway** a student should walk to |
| `entrance_note` | `main gate`, `rear gate`, `staff only`, `open 8am-5pm`, … |

## Step 2 — survey on the ground

Open the live app on a phone. Each blue dot is a surveyed building; tap it to see
its OSM id. Walk to that building and record:

1. Its **official name** (the sign on the door, not the OSM placeholder).
2. The **public entrance** a visitor should use — the doorway, not the building
   centroid. A phone's GPS fix is accurate enough (≈ 5–10 m); stand a couple of
   metres outside the door and take the reading there.
3. Which **official unit** occupies it, if any.

Then walk the campus footpaths and record any path that OSM is missing, especially:
the main gate and any gate that is closed to students, stairs and shortcuts, paths
between hostels and lecture halls, and the route from the bus stop.

> Tip: the marker on the map is the OSM building **centroid**, which is often the
> middle of the building. The entrance can be tens of metres away.

## Step 3 — publish the result

Two ways:

**A. Edit the data files directly** — add a Point feature to
`public/data/campus-places.json` for each surveyed entrance:

```json
{
  "type": "Feature",
  "properties": {
    "id": "entrance-engineering-main",
    "name": "School of Engineering - Main Entrance",
    "category": "Entrance",
    "description": "Main public entrance, verified by survey on 2026-12-20.",
    "source": "field-survey",
    "verified": true
  },
  "geometry": { "type": "Point", "coordinates": [35.304500, 0.576900] }
}
```

and add surveyed paths to `public/data/campus-paths.geojson` as `LineString`
features.

**B. Let the agent do it** — send over the filled
`public/data/survey-worksheet.csv` and it will be converted into
`campus-places.json` / `campus-paths.geojson` entries, rebuilt and redeployed.

## Step 4 — refresh from OpenStreetMap

```bash
python3 scripts/sync_campus_data.py     # campus geometry from OSM
python3 scripts/sync_campus_units.py     # official School/Department names from uoeld.ac.ke
```

If a building is renamed or newly mapped at UoE, it will appear in OSM and be
picked up by the first script. **Everything the app shows as a campus marker is
traceable to an OSM element id**, so this refresh never invents anything.

---

## How to keep OSM itself accurate

The campus data in this app is a copy of OpenStreetMap, so improving OSM improves
the app. UoE's campus has 17 building footprints with no names and no entrances at
all — adding names and entrance nodes to OSM is the single highest-value
contribution, and it makes every future refresh of this app better.

OpenStreetMap is free and anyone can edit it. Use the **ID editor** on
`openstreetmap.org`, and tag:

- Building name → `name=School of Engineering`
- Entrance → a node on the doorway with `entrance=yes` (or `entrance=main`)
- Path → `highway=footway` with `surface=*` if known

---

## Rules the project follows

1. **No invented coordinates.** Every position in the app traces to an OSM element
   id or to a survey record.
2. **No invented names.** Unnamed OSM buildings get descriptive placeholders
   (`Student Hostel A`) that state they are placeholders.
3. **Official units carry no marker** until they have a surveyed position.
4. **Attribution stays.** Map data © OpenStreetMap contributors (ODbL 1.0).
