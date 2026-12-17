export const EARTH_RADIUS = 6371008.8;

export function haversine(aLat: number, aLon: number, bLat: number, bLon: number): number {
  const toRad = (d: number) => (d * Math.PI) / 180;
  const dLat = toRad(bLat - aLat);
  const dLon = toRad(bLon - aLon);
  const s =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(aLat)) * Math.cos(toRad(bLat)) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_RADIUS * Math.asin(Math.min(1, Math.sqrt(s)));
}

export function formatDistance(metres: number): string {
  if (!isFinite(metres)) return "-";
  if (metres < 1000) return Math.round(metres) + " m";
  if (metres < 10000) return (metres / 1000).toFixed(1) + " km";
  return (metres / 1000).toFixed(0) + " km";
}

export function formatDuration(seconds: number): string {
  if (!isFinite(seconds)) return "-";
  const mins = Math.round(seconds / 60);
  if (mins < 60) return mins + " min";
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return h + " h " + (m ? m + " min" : "");
}

export function formatClock(seconds: number): string {
  const mins = Math.round(seconds / 60);
  return mins + " min";
}

export function bboxOf(map: any, pad = 0): [number, number, number, number] {
  const b = map.getBounds();
  const w = b.getWest(), s = b.getSouth(), e = b.getEast(), n = b.getNorth();
  const dx = (e - w) * pad;
  const dy = (n - s) * pad;
  return [w - dx, s - dy, e + dx, n + dy];
}

export function inBbox(lon: number, lat: number, bbox: number[]): boolean {
  return lon >= bbox[0] && lat >= bbox[1] && lon <= bbox[2] && lat <= bbox[3];
}

/**
 * UoE dedicated map territory: fixed 4 km × 4 km square.
 * Anchor = UoE Clinic / Dispensary (geographic centre of campus, not Admin by assumption).
 * Source of truth: /data/map-grid-config.json (admin-editable).
 */
export const MAP_SQUARE_SIDE_M = 4000.0;
export const COVERAGE_SPAN_KM = 4.0;

export const COVERAGE_CENTER: [number, number] = [35.30556, 0.577198];
export const ANCHOR_BUILDING = {
  id: "clinic",
  name: "UoE Clinic / Dispensary",
  lat: 0.577198,
  lon: 35.30556,
};

/** [[west, south], [east, north]] — MapLibre maxBounds */
export const COVERAGE_BOUNDS: [[number, number], [number, number]] = [
  [35.28759272497618, 0.5592316668229799],
  [35.32352727502382, 0.5951642764210106],
];

export const CAMERA = {
  center: COVERAGE_CENTER as [number, number],
  initialZoom: 13.2,
  minZoom: 12.5,
  maxZoom: 20,
};

export function compassIcon(heading: number | null): string {
  if (heading === null || !isFinite(heading)) return "arrow-up";
  const dirs = ["arrow-up", "arrow-up-right", "arrow-right", "arrow-down-right",
                "arrow-down", "arrow-down-left", "arrow-left", "arrow-up-left"];
  const idx = Math.round(((heading % 360) + 360) % 360 / 45) % 8;
  return dirs[idx];
}
