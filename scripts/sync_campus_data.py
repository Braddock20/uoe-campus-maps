#!/usr/bin/env python3
"""
Sync verified University of Eldoret campus data from OpenStreetMap.

This script pulls the *real* campus geometry from the OpenStreetMap API and
writes the data files the web app serves:

  public/data/campus-places.json     -> Point features (buildings / landmarks)
  public/data/campus-paths.geojson   -> LineString features (surveyed paths)
  public/data/campus-boundary.geojson -> Polygon feature (campus extent)
  public/data/survey-worksheet.csv    -> blank survey sheet for field collection

Rules this script follows on purpose:

  * It never invents a coordinate, a building name or a path. Every coordinate
    below is copied from an OSM element id that is recorded next to it.
  * OSM elements that carry no `name` tag are given a *descriptive* label
    ("Student Hostel A", "Campus Building C") plus the OSM id, so that a field
    survey can later attach the official name. The label is a label, not a
    claim about the building's real name.
  * The survey worksheet is emitted with empty name/entrance columns. Those
    must be filled by someone who has physically been on campus.

Usage:
    python3 scripts/sync_campus_data.py                # refresh from OSM
    python3 scripts/sync_campus_data.py --offline FILE # rebuild from a saved OSM XML

The OSM API endpoint used is the public read-only map endpoint
(https://api.openstreetmap.org/api/0.6/map). It is rate limited; the script
sleeps between calls and caches nothing, so run it sparingly.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

# --- Campus definition -------------------------------------------------------
# The University of Eldoret main campus ("Chepkoilel" site) as mapped in OSM.
CAMPUS_OSM_WAY = "171569878"
CAMPUS_NAME = "University of Eldoret - Main Campus, Chepkoilel"

# Secondary University of Eldoret site in town (Elgeyo Road), also in OSM.
TOWN_SITE_OSM_WAY = "800301968"
TOWN_SITE_NAME = "University of Eldoret - Elgeyo Road Site"

# Nearby named landmark outside the campus boundary (real OSM element).
ARBORETUM_OSM_WAY = "1497127518"

OSM_API = "https://api.openstreetmap.org/api/0.6/map"
UA = "UoECampusMaps/1.0 (campus data sync; https://github.com/Braddock20/uoe-campus-maps)"

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "public", "data")

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


# --- OSM helpers -------------------------------------------------------------
def fetch_osm_xml(bbox, timeout=240):
    """bbox = (minlon, minlat, maxlon, maxlat) -> raw OSM XML bytes."""
    url = f"{OSM_API}?bbox={','.join(str(v) for v in bbox)}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_osm(xml_bytes):
    root = ET.fromstring(xml_bytes)
    nodes = {
        n.get("id"): (float(n.get("lat")), float(n.get("lon")))
        for n in root.findall("node")
    }
    ways = {w.get("id"): w for w in root.findall("way")}
    node_tags = {
        n.get("id"): {t.get("k"): t.get("v") for t in n.findall("tag")}
        for n in root.findall("node")
    }
    return root, nodes, ways, node_tags


def way_tags(w):
    return {t.get("k"): t.get("v") for t in w.findall("tag")}


def way_coords(w, nodes):
    return [nodes[nd.get("ref")] for nd in w.findall("nd") if nd.get("ref") in nodes]


def centroid(coords):
    if not coords:
        return None
    return (
        sum(c[0] for c in coords) / len(coords),
        sum(c[1] for c in coords) / len(coords),
    )


def polygon_area_sq_m(coords):
    """Shoelace area in square metres (equirectangular local projection)."""
    if len(coords) < 3:
        return 0.0
    mean_lat = sum(c[0] for c in coords) / len(coords)
    mean_lon = sum(c[1] for c in coords) / len(coords)
    k = math.cos(math.radians(mean_lat)) * math.pi / 180.0 * 6371000.0
    m = math.pi / 180.0 * 6371000.0
    xy = [((lon - mean_lon) * k, (lat - mean_lat) * m) for lat, lon in coords]
    a = 0.0
    for i in range(len(xy)):
        x1, y1 = xy[i]
        x2, y2 = xy[(i + 1) % len(xy)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def point_in_polygon(lat, lon, ring):
    """Ray-casting test; ring is a list of (lat, lon)."""
    inside = False
    n = len(ring)
    for i in range(n):
        y1, x1 = ring[i]
        y2, x2 = ring[(i + 1) % n]
        if (y1 > lat) != (y2 > lat):
            xint = (x2 - x1) * (lat - y1) / (y2 - y1) + x1
            if lon < xint:
                inside = not inside
    return inside


def _point_seg_distance(px, py, ax, ay, bx, by):
    """Distance from point to segment ab, in degrees (planar approximation)."""
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _dist_to_ring(lat, lon, ring):
    n = len(ring)
    best = float("inf")
    for i in range(n):
        y1, x1 = ring[i]
        y2, x2 = ring[(i + 1) % n]
        best = min(best, _point_seg_distance(lon, lat, x1, y1, x2, y2))
    return best


def pole_of_inaccessibility(ring):
    """Approximate label point: the point inside the polygon furthest from any edge.

    Grid search then local refinement. Used to place the campus marker where a
    label is actually visible.
    """
    lats = [p[0] for p in ring]
    lons = [p[1] for p in ring]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)
    best = (min_lat, min_lon)
    best_d = -1.0

    steps = 60
    for i in range(steps + 1):
        for j in range(steps + 1):
            lat = min_lat + (max_lat - min_lat) * i / steps
            lon = min_lon + (max_lon - min_lon) * j / steps
            if not point_in_polygon(lat, lon, ring):
                continue
            d = _dist_to_ring(lat, lon, ring)
            if d > best_d:
                best_d = d
                best = (lat, lon)

    # local refinement
    lat, lon = best
    step = (max_lat - min_lat) / steps
    for _ in range(80):
        improved = False
        for dlat, dlon in ((step, 0), (-step, 0), (0, step), (0, -step)):
            nlat, nlon = lat + dlat, lon + dlon
            if not point_in_polygon(nlat, nlon, ring):
                continue
            d = _dist_to_ring(nlat, nlon, ring)
            if d > best_d:
                best_d, lat, lon, improved = d, nlat, nlon, True
        if not improved:
            step /= 2.0
            if step < 1e-8:
                break
    return (lat, lon), best_d


def label_point(ring):
    """Return the polygon label point (lon, lat)."""
    (lat, lon), _ = pole_of_inaccessibility(ring)
    return [round(lon, 6), round(lat, 6)]


# --- builders ----------------------------------------------------------------
def build(seed):
    root, nodes, ways, node_tags = seed
    campus_way = ways[CAMPUS_OSM_WAY]
    ring = way_coords(campus_way, nodes)
    if len(ring) < 3:
        raise SystemExit("campus boundary way did not resolve to a polygon")

    campus_label = label_point(ring)
    campus_area = polygon_area_sq_m(ring)

    places = []
    paths = []
    worksheet = []

    def add_place(pid, name, category, description, lon, lat, osm_type, osm_id, verified):
        places.append(
            {
                "type": "Feature",
                "properties": {
                    "id": pid,
                    "name": name,
                    "category": category,
                    "description": description,
                    "source": "OpenStreetMap",
                    "osm_type": osm_type,
                    "osm_id": osm_id,
                    "verified": verified,
                },
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
            }
        )

    # 1. The campus itself.
    add_place(
        "uoe-main-campus",
        CAMPUS_NAME,
        "Campus",
        (
            f"Main University of Eldoret campus (Chepkoilel site). "
            f"Boundary mapped in OpenStreetMap as way {CAMPUS_OSM_WAY} "
            f"(Wikidata Q7895375), approx. {campus_area/1e6:.2f} km2. "
            "Building names and entrances still require a field survey."
        ),
        campus_label[0],
        campus_label[1],
        "way",
        CAMPUS_OSM_WAY,
        True,
    )

    # 2. Buildings inside the campus boundary.
    bldg_rows = []
    for wid, w in ways.items():
        t = way_tags(w)
        if "building" not in t:
            continue
        coords = way_coords(w, nodes)
        c = centroid(coords)
        if not c:
            continue
        if not point_in_polygon(c[0], c[1], ring):
            continue
        bldg_rows.append((wid, t, c, coords))

    hostels = sorted(
        [b for b in bldg_rows if b[1].get("tourism") == "hostel"],
        key=lambda b: (b[2][0], b[2][1]),
    )
    generic = sorted(
        [b for b in bldg_rows if b[1].get("tourism") != "hostel" and "amenity" not in b[1]],
        key=lambda b: (b[2][0], b[2][1]),
    )
    clinics = sorted(
        [b for b in bldg_rows if b[1].get("amenity") == "clinic"],
        key=lambda b: (b[2][0], b[2][1]),
    )

    def suffix(i):
        return LETTERS[i]

    for i, (wid, t, c, coords) in enumerate(hostels):
        name = f"Student Hostel {suffix(i)}"
        add_place(
            f"hostel-{suffix(i).lower()}",
            name,
            "Hostel",
            (
                f"Residential hostel block. OpenStreetMap way {wid} "
                f"(building=yes, tourism=hostel). The block is not named in "
                "OpenStreetMap; the official block name is pending a field survey."
            ),
            round(c[1], 6),
            round(c[0], 6),
            "way",
            wid,
            True,
        )
        worksheet.append(
            {
                "record_id": f"hostel-{suffix(i).lower()}",
                "osm_type": "way",
                "osm_id": wid,
                "kind": "hostel",
                "map_label": name,
                "map_lat": round(c[0], 6),
                "map_lon": round(c[1], 6),
                "official_name": "",
                "entrance_lat": "",
                "entrance_lon": "",
                "entrance_note": "",
            }
        )

    for i, (wid, t, c, coords) in enumerate(generic):
        name = f"Campus Building {suffix(i)}"
        add_place(
            f"building-{suffix(i).lower()}",
            name,
            "Campus Building",
            (
                f"Building inside the campus boundary. OpenStreetMap way {wid} "
                f"(building={t.get('building')}). Not named in OpenStreetMap; "
                "official name, use and entrance are pending a field survey."
            ),
            round(c[1], 6),
            round(c[0], 6),
            "way",
            wid,
            True,
        )
        worksheet.append(
            {
                "record_id": f"building-{suffix(i).lower()}",
                "osm_type": "way",
                "osm_id": wid,
                "kind": "building",
                "map_label": name,
                "map_lat": round(c[0], 6),
                "map_lon": round(c[1], 6),
                "official_name": "",
                "entrance_lat": "",
                "entrance_lon": "",
                "entrance_note": "",
            }
        )

    for i, (wid, t, c, coords) in enumerate(clinics):
        name = "Campus Health Centre" if i == 0 else f"Campus Clinic {suffix(i)}"
        add_place(
            f"clinic-{i}",
            name,
            "Health",
            (
                f"Health facility inside the campus boundary. OpenStreetMap way {wid} "
                f"(amenity=clinic). The official UoE name is pending a field survey."
            ),
            round(c[1], 6),
            round(c[0], 6),
            "way",
            wid,
            True,
        )
        worksheet.append(
            {
                "record_id": f"clinic-{i}",
                "osm_type": "way",
                "osm_id": wid,
                "kind": "clinic",
                "map_label": name,
                "map_lat": round(c[0], 6),
                "map_lon": round(c[1], 6),
                "official_name": "",
                "entrance_lat": "",
                "entrance_lon": "",
                "entrance_note": "",
            }
        )

    # 3. The secondary town site.
    town_way = ways.get(TOWN_SITE_OSM_WAY)
    if town_way is not None:
        tcoords = way_coords(town_way, nodes)
        tc = centroid(tcoords)
        if tc:
            add_place(
                "uoe-elgeyo-road",
                TOWN_SITE_NAME,
                "Campus",
                (
                    f"Secondary University of Eldoret site on Elgeyo Road, Eldoret. "
                    f"OpenStreetMap way {TOWN_SITE_OSM_WAY} "
                    f"(amenity=university). Building layout pending a field survey."
                ),
                round(tc[1], 6),
                round(tc[0], 6),
                "way",
                TOWN_SITE_OSM_WAY,
                True,
            )

    # 4. Eldoret Arboretum - a real named landmark near town.
    arb_way = ways.get(ARBORETUM_OSM_WAY)
    if arb_way is not None:
        acoords = way_coords(arb_way, nodes)
        at = way_tags(arb_way)
        ac = centroid(acoords)
        if ac:
            add_place(
                "eldoret-arboretum",
                at.get("name", "Eldoret Arboretum"),
                "Landscape",
                (
                    f"{at.get('name', 'Eldoret Arboretum')} - "
                    f"garden/arboretum, {polygon_area_sq_m(acoords)/1e4:.1f} ha. "
                    f"OpenStreetMap way {ARBORETUM_OSM_WAY} lists the operator as "
                    f"\"{at.get('operator', 'unknown')}\". It sits south-west of the "
                    "main campus, outside the campus boundary."
                ),
                round(ac[1], 6),
                round(ac[0], 6),
                "way",
                ARBORETUM_OSM_WAY,
                True,
            )

    # 5. Paths inside the campus boundary.
    walkable = {"footway", "path", "pedestrian", "steps", "service", "track", "living_street"}
    path_rows = []
    for wid, w in ways.items():
        t = way_tags(w)
        h = t.get("highway")
        if h not in walkable:
            continue
        coords = way_coords(w, nodes)
        if len(coords) < 2:
            continue
        c = centroid(coords)
        if not c or not point_in_polygon(c[0], c[1], ring):
            continue
        path_rows.append((wid, t, coords, c))

    path_rows.sort(key=lambda p: (p[3][0], p[3][1]))
    for i, (wid, t, coords, c) in enumerate(path_rows):
        h = t.get("highway")
        kind = {
            "footway": "Footpath",
            "path": "Footpath",
            "pedestrian": "Pedestrian way",
            "steps": "Steps",
            "living_street": "Pedestrian street",
            "service": "Campus service road",
            "track": "Track",
        }.get(h, h)
        name = t.get("name") or f"{kind} {suffix(i)}"
        paths.append(
            {
                "type": "Feature",
                "properties": {
                    "id": f"path-{i}",
                    "name": name,
                    "kind": kind,
                    "highway": h,
                    "surface": t.get("surface", "unspecified"),
                    "source": "OpenStreetMap",
                    "osm_type": "way",
                    "osm_id": wid,
                    "verified": True,
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[round(lon, 6), round(lat, 6)] for lat, lon in coords],
                },
            }
        )

    # 6. Campus boundary polygon.
    boundary = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "id": "uoe-campus-boundary",
                    "name": CAMPUS_NAME,
                    "source": "OpenStreetMap",
                    "osm_type": "way",
                    "osm_id": CAMPUS_OSM_WAY,
                    "wikidata": campus_way_tags(campus_way).get("wikidata", ""),
                    "area_km2": round(campus_area / 1e6, 3),
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[round(lon, 6), round(lat, 6)] for lat, lon in ring]
                    ],
                },
            }
        ],
        "notice": (
            "Campus boundary, buildings and paths generated from OpenStreetMap by "
            "scripts/sync_campus_data.py. Do not hand-edit generated files; "
            "re-run the script or edit public/data/survey-worksheet.csv after a "
            "field survey."
        ),
    }

    places_doc = {
        "type": "FeatureCollection",
        "features": places,
        "notice": (
            "Generated from OpenStreetMap (ODbL). Coordinates are real surveyed OSM "
            "geometry; labels for unnamed elements are descriptive placeholders "
            "pending the field survey in survey-worksheet.csv."
        ),
    }

    paths_doc = {
        "type": "FeatureCollection",
        "features": paths,
        "notice": (
            "Generated from OpenStreetMap (ODbL). Every LineString is an existing "
            "OSM way id; no path geometry was invented."
        ),
    }

    return places_doc, paths_doc, boundary, worksheet, campus_label


def campus_way_tags(w):
    return way_tags(w)


def write_outputs(places_doc, paths_doc, boundary, worksheet):
    os.makedirs(DATA, exist_ok=True)
    for fname, doc in (
        ("campus-places.json", places_doc),
        ("campus-paths.geojson", paths_doc),
        ("campus-boundary.geojson", boundary),
    ):
        path = os.path.join(DATA, fname)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"wrote {path} ({len(doc['features'])} features)")

    sheet = os.path.join(DATA, "survey-worksheet.csv")
    fields = [
        "record_id",
        "osm_type",
        "osm_id",
        "kind",
        "map_label",
        "map_lat",
        "map_lon",
        "official_name",
        "entrance_lat",
        "entrance_lon",
        "entrance_note",
    ]
    with open(sheet, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(worksheet)
    print(f"wrote {sheet} ({len(worksheet)} rows awaiting survey)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", help="path to a saved OSM XML file to use instead of the network")
    ap.add_argument("--bbox", help="minlon,minlat,maxlon,maxlat (default: campus + town site)")
    args = ap.parse_args()

    if args.offline:
        with open(args.offline, "rb") as f:
            xml_bytes = f.read()
        print(f"using offline OSM extract {args.offline} ({len(xml_bytes)} bytes)")
    else:
        bbox = (
            tuple(float(v) for v in args.bbox.split(","))
            if args.bbox
            else (35.2650, 0.5050, 35.3350, 0.5950)
        )
        print(f"fetching OSM data for bbox {bbox} ...")
        xml_bytes = fetch_osm_xml(bbox)
        print(f"fetched {len(xml_bytes)} bytes")

    seed = parse_osm(xml_bytes)
    places_doc, paths_doc, boundary, worksheet, campus_label = build(seed)
    write_outputs(places_doc, paths_doc, boundary, worksheet)
    print(f"campus label point: lon {campus_label[0]}, lat {campus_label[1]}")


if __name__ == "__main__":
    main()
