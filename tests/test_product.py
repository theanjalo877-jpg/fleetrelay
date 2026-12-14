"""Assets, honesty labels, offline resilience and the JS engine (via node)."""
import json
import re
import shutil
import subprocess

import pytest

import fleetassets
from fleetassets import ROOT

PAGES = ["fleetrelay.html", "fleet3d.html", "live/pilot.html"]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_node_workflow_suite():
    out = subprocess.run(["node", str(ROOT / "test_workflow.cjs")], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert re.search(r"\d+ workflow checks passed", out.stdout)


def test_vendored_engines_with_licences():
    for rel in ["leaflet/leaflet.js", "leaflet/leaflet.css", "leaflet/LICENSE", "maplibre/maplibre-gl.js",
                "maplibre/maplibre-gl.css", "maplibre/LICENSE.txt", "three/three.module.min.js", "three/LICENSE"]:
        assert (ROOT / "static" / "vendor" / rel).stat().st_size > 0, rel


@pytest.mark.parametrize("name", ["fleetrelay.html", "fleet3d.html"])
def test_built_pages_do_not_need_a_cdn_for_core_engines(name):
    html = fleetassets.page(name)
    head = html.split("OFFLINE_LEAFLET")[0]
    assert "unpkg.com/leaflet" not in head  # Leaflet is inlined
    assert 'id="localMapData" type="application/json"></script>' not in html  # map extract embedded
    if name == "fleet3d.html":
        assert 'id="routeData" type="application/json"></script>' not in html
        assert "three/three.module.min.js" in html and "maplibre/maplibre-gl.js" in html


def test_maplibre_accepts_opaque_iframe_origin():
    js = read("static/vendor/maplibre/maplibre-gl.js")
    assert '"null"!==e.origin&&"null"!==location.origin' in js, "re-apply PATCHES.md after upgrading MapLibre"


def test_standalone_simulator_falls_back_to_bundled_leaflet():
    html = read("fleetrelay.html")
    assert "if(!window.L)" in html and "static/vendor/leaflet/leaflet.js" in html


def test_mode_badges_everywhere():
    assert "SIMULATION" in read("fleetrelay.html")
    sim3d = read("fleet3d.html")
    assert sim3d.count("SIMULATION") >= 4  # header, map, card, footer
    assert "LIVE PILOT" in read("live/pilot.html")


def test_unverified_pins_are_labelled():
    assert "DEMO PIN — VERIFY BEFORE PILOT" in read("fleetrelay.html")
    assert "DEMO PIN — VERIFY BEFORE PILOT" in read("fleet3d.html")
    routes = json.loads(read("data/uae_routes.json"))
    assert any(s.get("approximate") for s in routes["schools"])


def test_pricing_and_guide_content():
    html = read("fleet3d.html")
    for text in ["AED 12,500", "50% advance", "Up to 25 buses", "AED 16,500", "Up to 75 buses", "AED 2,400",
                 "Hosting", "Map and OSRM routing updates", "Backups", "WhatsApp and email support SLA",
                 "dispatch.yourfleet.ae", "Zero-install driver links", "safely parked"]:
        assert text in html, text


def test_no_trademarks_or_personal_data_claims():
    for name in PAGES:
        html = read(name).lower()
        assert "ashok" not in html and "leyland" not in html
    sim = read("fleet3d.html")
    assert "no manufacturer badge" in sim
    assert "never names or addresses" in sim.lower() or "no student names" in sim.lower()


def test_stale_threshold_is_consistent():
    assert "STALE_AFTER=45" in read("fleetrelay.html")
    assert "staleAfter = 45000" in read("live/worker.mjs")
    assert "45" in read("live/pilot.html")


def test_manual_checkin_migration_and_endpoint():
    sql = read("live/drizzle/0002_manual_checkin.sql")
    assert "checkin_at" in sql
    worker = read("live/worker.mjs")
    assert "/api/manage/checkin" in worker
    journal = json.loads(read("live/drizzle/meta/_journal.json"))
    assert any(e["tag"] == "0002_manual_checkin" for e in journal["entries"])


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_worker_build_serves_vendored_assets(tmp_path):
    out = tmp_path / "worker.mjs"
    res = subprocess.run(["node", str(ROOT / "live" / "build.mjs"), str(ROOT), str(out)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    worker = out.read_text(encoding="utf-8")
    assert "<!--FLEET_" not in worker and "<!--VENDOR_" not in worker
    assert "/static/vendor/three/three.module.min.js" in worker
    assert subprocess.run(["node", "--check", str(out)]).returncode == 0


def test_basemaps_are_free_keyless_and_credited():
    satellite = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
    for name in ["fleetrelay.html", "fleet3d.html"]:
        html = read(name)
        assert satellite in html, name
        assert re.search(r"Imagery © (<a [^>]*>)?Esri", html), name
        assert 'data-basemap="dark"' in html and 'data-basemap="satellite"' in html, name
        assert ">Dark Vector<" in html and ">Real Satellite<" in html, name
        assert not re.search(r"(api[_-]?key|access_token)=", html, re.I), name
    # Live Map (MapLibre): OpenFreeMap dark, then CARTO Dark Matter, then the bundled extract.
    live = read("fleet3d.html")
    assert "https://tiles.openfreemap.org/styles/dark" in live
    assert "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json" in live
    # Dispatch Desk: plain raster tiles (no WebGL workers) over the bundled road underlay.
    desk = read("fleetrelay.html")
    assert "Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}" in desk
    assert "Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}" in desk
    assert "dark_all" not in desk  # CARTO raster tiles now require an API key
    assert "maplibre" not in desk.lower()
    assert "pane.style.zIndex=150" in desk  # bundled roads sit beneath the tiles: instant, but never a seam
    assert "setMaxBounds" not in desk and "minZoom:6" in desk  # whole-UAE coverage


def test_vendor_base_resolves_from_app_root_inside_component():
    html = fleetassets.page("fleetrelay.html")
    assert "window.FLEET_VENDOR_BASE=new URL('app/static/vendor/', document.baseURI.replace(/component\\/.*$/, '')).href" in html


def test_dispatch_futuristic_layer_is_front_end_only_and_inlined():
    css = read("static/dispatch_futuristic.css")
    js = read("static/dispatch_futuristic.js")
    assert "hue-rotate" in css and ".fx-drawer-tab" in css and ".fx-full" in css
    for needle in ["Whole UAE", "requestFullscreen", "Hide desk", "Operations desk", "data-pitch"]:
        assert needle in js, needle
    # no storage/session calls from the cosmetic layer
    assert "workspaceCall" not in js and "dispatchStore" not in js
    assert 'aria-pressed="false" title="Tilted perspective view">3D</button>' in js  # 2D | 3D pitch toggle (renamed on request)
    html = fleetassets.page("fleetrelay.html")
    assert 'href="static/dispatch_futuristic.css"' not in html and 'src="static/dispatch_futuristic.js"' not in html
    assert html.count('data-asset="futuristic"') == 2
