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
  return lon >= bbox[0] && lat >= bbox[1] && lon <= bbox[2] && lat >= bbox[3];
}

/** "8 km x 8 km" coverage window centred on the campus. */
export const COVERAGE_CENTER: [number, number] = [35.306707, 0.574191];
export const COVERAGE_SPAN_KM = 8;
export const COVERAGE_BOUNDS: [[number, number], [number, number]] = [
  [35.270637, 0.538191],
  [35.342777, 0.610191]
];

export function compassIcon(heading: number | null): string {
  if (heading === null || !isFinite(heading)) return "arrow-up";
  const dirs = ["arrow-up", "arrow-up-right", "arrow-right", "arrow-down-right",
                "arrow-down", "arrow-down-left", "arrow-left", "arrow-up-left"];
  const idx = Math.round(((heading % 360) + 360) % 360 / 45) % 8;
  return dirs[idx];
}
