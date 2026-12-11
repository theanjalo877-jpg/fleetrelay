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
iframe[title^="FleetRelay"]{display:block;width:100%!important;height:100dvh!important;min-height:640px;border:0!important}
[data-testid="stElementContainer"]:has(iframe){height:100dvh!important;min-height:640px}
</style>''')

VIEWS = {"UAE Live Map": "fleet3d.html", "Dispatch Desk": "fleetrelay.html"}
start = "Dispatch Desk" if st.query_params.get("view") == "dispatch" else "UAE Live Map"
# ?drill=1 opens the Dispatch Desk with the breakdown simulation already started.
drill = st.query_params.get("drill") == "1"
with st.container(key="fr_nav"):
    choice = st.segmented_control("View", list(VIEWS), default=start, label_visibility="collapsed") or start


@st.cache_data(show_spinner=False)
def built(name: str) -> str:
    return page(name)


html = built(VIEWS[choice])
if drill and choice == "Dispatch Desk":
    html = html.replace("<body", '<body data-drill="1"', 1)
st.iframe(html, height=1000, alt=f"FleetRelay {choice}")
