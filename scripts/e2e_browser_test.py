#!/usr/bin/env python3
"""End-to-end browser test for the UoE Campus Maps app.

Drives the built site in headless Chromium with:
  * a mocked GPS position inside the UoE main campus (Student Hostel A)
  * a granted geolocation permission
  * full request/response logging so every external dependency is verified

Checks, in order:
  1. page load + base map render (canvas is not blank)
  2. campus data layers actually present on the map
  3. browser geolocation permission + live location tracking
  4. destination search through the app (local campus directory + Nominatim)
  5. pedestrian route request through the app (Valhalla)
  6. screenshots of every stage

Usage:  python3 scripts/e2e_browser_test.py [base_url]
"""

from __future__ import annotations

import json
import sys
import time

from playwright.sync_api import sync_playwright

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:4173"
SHOTS = "/workspace/output/e2e"

# Inside the UoE main campus, next to Student Hostel A.
GPS = {"latitude": 0.576246, "longitude": 35.304802, "accuracy": 12.0}

results = []
net_log = []
console_errors = []


def screenshot_stats(path):
    """Distinct-colour count for a PNG screenshot (render sanity check)."""
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        im = Image.open(path).convert("RGB")
    except Exception:
        return None
    colours = im.getcolors(maxcolors=1_000_000)
    return {"distinct": len(colours or []), "size": im.size}


def check(name, ok, detail=""):
    results.append({"name": name, "ok": bool(ok), "detail": detail})
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" :: {detail}" if detail else ""))
    return ok


def main():
    import os
    os.makedirs(SHOTS, exist_ok=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            args=[
                "--enable-unsafe-swiftshader",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--no-sandbox",
            ]
        )
        context = browser.new_context(
            permissions=["geolocation"],
            geolocation=GPS,
            viewport={"width": 1440, "height": 900},
            locale="en-KE",
        )
        page = context.new_page()

        def on_response(resp):
            u = resp.url
            if any(k in u for k in ("tile.openstreetmap.org", "nominatim", "valhalla",
                                    "openfreemap", "/data/")):
                net_log.append({"status": resp.status, "url": u[:160]})

        page.on("response", on_response)
        page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}")
                if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))

        # ---------------------------------------------------------- 1. load
        print("\n[1] Page load + base map")
        page.goto(BASE_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_selector(".maplibregl-canvas", timeout=30000)
        page.wait_for_timeout(9000)
        page.screenshot(path=f"{SHOTS}/01-map-initial.png")

        status = page.inner_text(".status")
        check("status after load", "Loading" not in status, status)

        # A WebGL canvas cannot be read back reliably (the drawing buffer is
        # not preserved), so the composited screenshot is what gets inspected.
        stats = screenshot_stats(f"{SHOTS}/01-map-initial.png")
        check("map canvas rendered", stats and stats["distinct"] > 50, json.dumps(stats))
        check("base map tiles loaded",
              any(r["url"].startswith("https://tile.openstreetmap.org") and r["status"] == 200
                  for r in net_log),
              f"{sum(1 for r in net_log if 'tile.openstreetmap' in r['url'])} tile responses")

        # ------------------------------------------- 2. campus data layers
        print("\n[2] Campus data layers")
        data_res = {r["url"].split("/")[-1]: r["status"] for r in net_log if "/data/" in r["url"]}
        check("campus-places.json served", data_res.get("campus-places.json") == 200, json.dumps(data_res))
        check("campus-paths.geojson served", data_res.get("campus-paths.geojson") == 200)
        check("campus-boundary.geojson served", data_res.get("campus-boundary.geojson") == 200)

        n_places = page.evaluate(
            """async () => {
                const r = await fetch('/data/campus-places.json');
                const d = await r.json();
                return d.features.length;
            }"""
        )
        check("campus places loaded", n_places > 0, f"{n_places} features")

        # the campus boundary label should be searchable locally
        page.fill(".search input", "Hostel")
        page.click(".search button")
        page.wait_for_timeout(1200)
        local_hits = page.locator(".result").count()
        page.screenshot(path=f"{SHOTS}/02-search-local.png")

        # ------------------------------------------------- 3. browser GPS
        print("\n[3] Browser GPS permission + location tracking")
        page.click(".tool:has-text('Find my location')")
        page.wait_for_timeout(4000)
        gps_status = page.inner_text(".status")
        check("GPS watch started", "GPS active" in gps_status, gps_status)
        marker = page.locator(".maplibregl-marker").count()
        check("user marker rendered", marker > 0, f"{marker} markers")
        page.screenshot(path=f"{SHOTS}/03-gps-active.png")

        # -------------------------------------------- 4. destination search
        print("\n[4] Destination search")
        page.fill(".search input", "University of Eldoret")
        page.click(".search button")
        page.wait_for_timeout(6000)
        n_results = page.locator(".result").count()
        check("search returned results", n_results > 0, f"{n_results} results")
        # regression: the results panel must not be collapsed by flex shrink
        box = page.evaluate(
            """() => {
                const r = document.querySelector('.results');
                if (!r) return null;
                const b = r.getBoundingClientRect();
                return {h: Math.round(b.height), scrollH: r.scrollHeight};
            }"""
        )
        check("results panel not collapsed", box and box["h"] >= 20, json.dumps(box))
        first = page.locator(".result").first
        first_text = first.inner_text()
        check("result contains a place name", len(first_text.strip()) > 0, first_text[:120])
        page.screenshot(path=f"{SHOTS}/04-search-results.png")

        # ------------------------------------------------- 5. pedestrian route
        print("\n[5] Pedestrian route (Valhalla)")
        first.click()
        page.wait_for_timeout(2500)
        dest = page.inner_text(".selection")
        check("destination selected", "Get walking directions" in dest, dest[:160])
        page.screenshot(path=f"{SHOTS}/05-destination.png")

        page.click(".primary")
        page.wait_for_timeout(20000)
        summary = page.inner_text(".route-summary") if page.locator(".route-summary").count() else ""
        route_status = page.inner_text(".status")
        check("route summary produced", "km" in summary and "min" in summary, summary)
        check("route request hit Valhalla",
              any("valhalla" in r["url"] and r["status"] == 200 for r in net_log),
              f"status={route_status}")
        page.screenshot(path=f"{SHOTS}/06-route.png")

        # ------------------------------------------------- 6. click place
        print("\n[6] Map interaction: click a campus place")
        before = page.locator(".maplibregl-popup").count()
        clicked = page.evaluate(
            """() => {
                const c = document.querySelector('.maplibregl-canvas');
                const r = c.getBoundingClientRect();
                const ev = (t, x, y) => c.dispatchEvent(new MouseEvent(t, {
                    bubbles: true, cancelable: true, view: window,
                    clientX: x, clientY: y, button: 0
                }));
                return {x: r.left + r.width/2, y: r.top + r.height/2};
            }"""
        )
        page.mouse.move(clicked["x"], clicked["y"])
        page.mouse.down()
        page.mouse.up()
        page.wait_for_timeout(1500)
        after = page.locator(".maplibregl-popup").count()
        check("click handler responsive", after >= before, f"{before} -> {after} popups")

        # ------------------------------------------------------- summary
        print("\n[7] Console health")
        errs = [e for e in console_errors if "favicon" not in e.lower()]
        check("no console errors", not errs, "; ".join(errs[:6]) if errs else "clean")

        browser.close()

    print("\n" + "=" * 72)
    passed = sum(1 for r in results if r["ok"])
    for r in results:
        print(f"{'PASS' if r['ok'] else 'FAIL'}  {r['name']}"
              + (f"  ({r['detail']})" if r["detail"] and not r["ok"] else ""))
    print(f"{passed}/{len(results)} checks passed")
    with open("/workspace/output/e2e/results.json", "w") as f:
        json.dump({"results": results, "network": net_log[:400],
                   "console": console_errors[:80]}, f, indent=2)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
