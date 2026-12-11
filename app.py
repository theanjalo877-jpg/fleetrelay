import streamlit as st

from fleetassets import page

st.set_page_config(page_title="FleetRelay | Fleet response demo", page_icon="↗", layout="wide", initial_sidebar_state="collapsed")
st.html('''<style>
.stApp,[data-testid="stAppViewContainer"]{background:#07080A!important}
[data-testid="stMainBlockContainer"]{max-width:100%!important;padding:0!important}
[data-testid="stVerticalBlock"]{gap:0!important}
[data-testid="stHeader"]{display:none!important}
.st-key-fr_nav{position:fixed;top:10px;left:50%;transform:translateX(-50%);z-index:999;width:auto!important}
.st-key-fr_nav [data-testid="stButtonGroup"]{background:#07080Acc;border-radius:12px;padding:3px;backdrop-filter:blur(10px)}
iframe[title^="FleetRelay"]{display:block;width:100%!important;height:100dvh!important;min-height:640px;border:0!important}
[data-testid="stElementContainer"]:has(iframe){height:100dvh!important;min-height:640px}
</style>''')

VIEWS = {"3D Command (UAE)": "fleet3d.html", "Dispatcher simulator": "fleetrelay.html"}
with st.container(key="fr_nav"):
    choice = st.segmented_control("View", list(VIEWS), default="3D Command (UAE)", label_visibility="collapsed") or "3D Command (UAE)"


@st.cache_data(show_spinner=False)
def built(name: str) -> str:
    return page(name)


st.iframe(built(VIEWS[choice]), height=1000, alt=f"FleetRelay {choice}")
