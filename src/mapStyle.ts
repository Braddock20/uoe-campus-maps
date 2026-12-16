import { CATEGORIES, poiIconSvg } from "./categories";

export interface Basemap {
  id: string;
  label: string;
  tiles: string[];
  attribution: string;
  maxzoom: number;
  note: string;
}

const OSM_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

/**
 * Free raster basemaps - no API key, no account, no card.
 * The vector options were checked and rejected: OpenFreeMap's planet build
 * returns empty tiles above z14, CARTO now demands a key, and Esri's street
 * map has no data for Eldoret.
 */
export const BASEMAPS: Basemap[] = [
  {
    id: "osm",
    label: "Standard",
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    attribution: OSM_ATTR,
    maxzoom: 19,
    note: "OpenStreetMap standard tiles"
  },
  {
    id: "cyclosm",
    label: "CyclOSM",
    tiles: [
      "https://a.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png",
      "https://b.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png",
      "https://c.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png"
    ],
    attribution: OSM_ATTR + " · CyclOSM",
    maxzoom: 20,
    note: "CyclOSM, cycling-oriented OpenStreetMap rendering"
  },
  {
    id: "satellite",
    label: "Satellite",
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
    ],
    attribution: "Tiles &copy; Esri — Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community",
    maxzoom: 19,
    note: "Esri World Imagery (aerial / satellite)"
  },
  {
    id: "hybrid",
    label: "Hybrid",
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
    ],
    attribution: "Tiles &copy; Esri — Source: Esri, Maxar, Earthstar Geographics",
    maxzoom: 19,
    note: "Esri World Imagery (use with labels overlay)"
  },
  {
    id: "topo",
    label: "Topographic",
    tiles: ["https://tile.opentopomap.org/{z}/{x}/{y}.png"],
    attribution: OSM_ATTR + " · OpenTopoMap",
    maxzoom: 17,
    note: "OpenTopoMap"
  }
];

export function buildStyle(basemap: Basemap) {
  return {
    version: 8 as const,
    glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
    sources: {
      basemap: {
        type: "raster" as const,
        tiles: basemap.tiles,
        tileSize: 256,
        maxzoom: basemap.maxzoom,
        attribution: basemap.attribution
      }
    },
    layers: [{ id: "basemap", type: "raster" as const, source: "basemap" }]
  };
}

/** Data-driven icon expression: one sprite per category. */
export function poiIconExpression() {
  const expr: any = ["match", ["get", "category"]];
  for (const c of CATEGORIES) expr.push(c.id, "poi-" + slug(c.id));
  expr.push("poi-dot");
  return expr;
}

export function slug(id: string): string {
  return id.toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

/** Adds every POI sprite to the map, then calls back. */
export function loadPoiIcons(map: any, onReady: () => void) {
  const ids = [...new Set([...CATEGORIES.map(c => c.id), "Campus"])];
  let pending = ids.length;
  const done = () => { if (--pending <= 0) onReady(); };
  for (const id of ids) {
    const size = 44;
    const img = new Image(size, size);
    img.onload = () => {
      try { map.addImage("poi-" + slug(id), img, { pixelRatio: 2 }); } catch { /* ignore */ }
      done();
    };
    img.onerror = () => done();
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(poiIconSvg(id));
  }
}
