# Local patch to MapLibre GL JS 4.7.1 (BSD-3-Clause)

`maplibre-gl.js` is the unmodified npm build except for one change in the
`Actor.receive` origin check. MapLibre already accepts messages when either side
reports a `file://` or `resource://android` origin. We add the opaque origin
`"null"` to that list.

Why: Streamlit renders `st.iframe(html)` as a sandboxed `srcdoc` document whose
origin is opaque (`"null"`), while the blob web worker reports the server origin.
Without the patch every worker message is dropped and no map source ever loads.
The check only filters messages between the page and its own map workers, so
accepting `"null"` does not open the page to other windows.

Re-apply after upgrading: search for `"resource://android"!==location.origin&&`
and insert `"null"!==e.origin&&"null"!==location.origin&&` after it.
