"""Build self-contained FleetRelay pages.

Leaflet is inlined so the dispatcher map never depends on a CDN. MapLibre and
Three are large, so pages load them from the bundled ``static/vendor`` folder
first (served by Streamlit static serving or the Worker) and only then try a CDN.
"""
from pathlib import Path

ROOT = Path(__file__).parent
VENDOR = ROOT / "static" / "vendor"
LEAFLET_CSS_TAG = ('<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" '
                   'integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">')
LEAFLET_JS_TAG = ('<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" '
                  'integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>')
MAP_SLOT = '<script id="localMapData" type="application/json"></script>'
ROUTE_SLOT = '<script id="routeData" type="application/json"></script>'


def _safe_script(text: str) -> str:
    return text.replace("</script", "<\\/script")


def inline_leaflet(html: str) -> str:
    css = (VENDOR / "leaflet" / "leaflet.css").read_text(encoding="utf-8")
    js = (VENDOR / "leaflet" / "leaflet.js").read_text(encoding="utf-8")
    html = html.replace(LEAFLET_CSS_TAG, f"<style data-vendor=\"leaflet\">{css}</style>", 1)
    return html.replace(LEAFLET_JS_TAG, f"<script data-vendor=\"leaflet\">{_safe_script(js)}</script>", 1)


FUTURISTIC_CSS = '<link rel="stylesheet" href="static/dispatch_futuristic.css" data-asset="futuristic">'
FUTURISTIC_JS = '<script src="static/dispatch_futuristic.js" data-asset="futuristic"></script>'


def inline_futuristic(html: str) -> str:
    """Inline the Dispatch Desk's front-end layer so it loads inside Streamlit's srcdoc frames."""
    static = ROOT / "static"
    if FUTURISTIC_CSS in html:
        css = (static / "dispatch_futuristic.css").read_text(encoding="utf-8")
        html = html.replace(FUTURISTIC_CSS, f"<style data-asset=\"futuristic\">{css}</style>", 1)
    if FUTURISTIC_JS in html:
        js = (static / "dispatch_futuristic.js").read_text(encoding="utf-8").replace("</", "<\\/")
        html = html.replace(FUTURISTIC_JS, f"<script data-asset=\"futuristic\">{js}</script>", 1)
    return html


def page(name: str, vendor_base: str = "app/static/vendor/") -> str:
    html = (ROOT / name).read_text(encoding="utf-8")
    html = inline_leaflet(html)
    html = inline_futuristic(html)
    if MAP_SLOT in html:
        data = (ROOT / "al_ain_map.json").read_text(encoding="utf-8").replace("</", "<\\/")
        html = html.replace(MAP_SLOT, f'<script id="localMapData" type="application/json">{data}</script>', 1)
    if ROUTE_SLOT in html:
        routes = (ROOT / "data" / "uae_routes.json").read_text(encoding="utf-8").replace("</", "<\\/")
        html = html.replace(ROUTE_SLOT, f'<script id="routeData" type="application/json">{routes}</script>', 1)
    # Resolve against the app root: inside the dispatch bridge the srcdoc's base URL is the component path
    # (/component/<name>/index.html), so a plain relative path would miss Streamlit's static folder.
    root = "document.baseURI.replace(/component\\/.*$/, '')"
    return html.replace(
        "<head>", f"<head><script>window.FLEET_VENDOR_BASE=new URL({vendor_base!r}, {root}).href;</script>", 1
    )
