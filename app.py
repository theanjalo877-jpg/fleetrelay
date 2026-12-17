import secrets
from pathlib import Path
from streamlit.components.v1 import declare_component
from dispatch_store import dispatch, init_db
import streamlit as st

from fleetassets import page

st.set_page_config(page_title="FleetRelay | Fleet response demo", page_icon="↗", layout="wide", initial_sidebar_state="collapsed")
# The pages carry their own header with the UAE Live Map / Dispatch Desk toggle. That toggle drives the
# segmented control below, which stays in the DOM for state but is moved off-screen so nothing overlaps.
st.html('''<style>
.stApp,[data-testid="stAppViewContainer"]{background:#07080A!important}
[data-testid="stMainBlockContainer"]{max-width:100%!important;padding:0!important}
[data-testid="stVerticalBlock"]{gap:0!important}
[data-testid="stHeader"]{display:none!important}
.st-key-fr_nav{position:fixed!important;left:-10000px!important;top:0;width:1px!important;height:1px!important;overflow:hidden}
iframe[title$="dispatch_desk"],iframe[title^="FleetRelay"]{display:block;width:100%!important;height:calc(100dvh - 41px)!important;min-height:640px;border:0!important}
[data-testid="stElementContainer"]:has(iframe){height:calc(100dvh - 41px)!important;min-height:640px}
</style>''')


# Preserve bookmarked workspaces and deep links. The branded page launches this app.
st.html("""
<style>
a.aw-product, a.aw-product:visited {
  display:flex; justify-content:center; align-items:center; gap:8px;
  min-height:40px; padding:0 4px; background:#110e0c; color:#ffda97;
  text-decoration:none; font:500 clamp(12px,3.6vw,15px)/1.3 system-ui,sans-serif;
  border-bottom:1px solid #805f39;
}
a.aw-product:is(:hover,:focus-visible) {color:#fff3d9; background:#30231b}
a.aw-product:focus-visible {outline:2px solid #ffda97; outline-offset:-3px}
@media (prefers-reduced-motion:no-preference) {
  .aw-product span {animation:aw-unfold .65s ease-out}
  .aw-product b {transition:transform .25s ease}
  .aw-product:is(:hover,:focus-visible) b {transform:translate(2px,-2px)}
}
@keyframes aw-unfold {from{opacity:0; transform:translateY(5px)}}
</style>
<a class="aw-product" href="https://fleetrelay.anjalowilson.com/" target="_blank" rel="noopener noreferrer">
  <span>fleetrelay.anjalowilson.com</span><b aria-hidden="true">↗</b>
</a>
""")

VIEWS = {"UAE Live Map": "fleet3d.html", "Dispatch Desk": "fleetrelay.html"}
start = "Dispatch Desk" if st.query_params.get("view") == "dispatch" else "UAE Live Map"
# ?drill=1 opens the Dispatch Desk with the breakdown simulation already started.
drill = st.query_params.get("drill") == "1"
with st.container(key="fr_nav"):
    choice = st.segmented_control("View", list(VIEWS), default=start, label_visibility="collapsed") or start


def front_end_stamp(name: str) -> str:
    # The cached page must change when its front-end sources do, or a redeploy keeps serving the old HTML.
    root = Path(__file__).parent
    files = [root / name, root / "fleetassets.py", *sorted((root / "static").glob("*.*"))]
    return ",".join(f"{f.name}:{f.stat().st_mtime_ns}:{f.stat().st_size}" for f in files if f.exists())


@st.cache_data(show_spinner=False)
def built(name: str, stamp: str = "") -> str:
    return page(name)


engine = st.cache_resource(show_spinner=False)(init_db)()
bridge = Path(__file__).parent / "bridge"
desk = declare_component("dispatch_desk", path=str(bridge))


def respond():
    message = st.session_state["dispatch"]
    if message.get("init"):
        st.session_state.pop("dispatch_reply", None)
        return
    result = dispatch(engine, message["payload"])
    st.session_state["dispatch_reply"] = dict(id=message["id"], **result)


html = built(VIEWS[choice], front_end_stamp(VIEWS[choice]))
if choice == "Dispatch Desk":
    session_key = st.session_state.setdefault("private_desk", secrets.token_hex(32))
    client = (bridge / "client.js").read_text(encoding="utf-8")
    html = html.replace("<head>", f"<head><script>window.dispatchStore='{session_key}';{client}</script>", 1)
    if drill:
        html = html.replace("<body", '<body data-drill="1"', 1)
    label = "Local Fallback"
    if engine is not None and engine.dialect.name == "postgresql":
        label = "Supabase PostgreSQL" if ".supabase." in (engine.url.host or "") else "PostgreSQL"
    html = html.replace("Real streets · Simulated fleet", "DB: " + label, 1)
    desk(key="dispatch", page=None if st.session_state.get("dispatch_reply") else html, reply=st.session_state.get("dispatch_reply"), on_change=respond)
else:
    st.iframe(html, height=1000, alt=f"FleetRelay {choice}")
