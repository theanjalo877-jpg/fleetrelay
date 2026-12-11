# FleetRelay — Architecture audit, loophole closure and product direction

Reviewed tree `bf8323d` (11 Dec 2026): `app.py`, `fleetrelay.html`, `al_ain_map.json`, `test_workflow.cjs`,
`live/pilot.html`, `live/worker.mjs`, `live/build.mjs`, `live/drizzle/`, `README.md`.
This is a source review plus local browser tests. It is not a security certification or a field test.

## 1. What is simulated and what is live

| Area | Simulated (fictional) | Live (real data) |
|---|---|---|
| Street map, road centrelines, labels (`al_ain_map.json`) | — | Real OpenStreetMap/OpenFreeMap extract, Al Ain only |
| Vehicles, drivers, passengers, ETAs, notifications (`fleetrelay.html`) | **All fictional**. Fixed seed, accelerated clock | — |
| Vehicle tracks | Precomputed OSRM car routes on OSM roads | — |
| Response "assistant" | Deterministic rules, no AI model | — |
| Driver app (simulator) | Two simulated profiles on one device | — |
| Live Desk (`live/pilot.html` + `worker.mjs`) | — | Real browser GPS from an invited driver, latest fix only, D1 storage |
| Recovery contacts (Live Desk) | — | Opens a phone call or an editable WhatsApp draft. **Nothing is sent automatically** |

## 2. Loopholes found and where each is closed

| # | Loophole | Risk | Fix (this change) |
|---|---|---|---|
| L1 | Leaflet JS/CSS loaded only from `unpkg.com`. Google Fonts referenced online | Map is blank if the CDN or the network is blocked. The incident desk becomes unusable | Leaflet 1.9.4 vendored in `static/vendor/`. `app.py` and `live/build.mjs` inline it into the page, so the Streamlit and Worker builds make no CDN request. Opening the raw HTML still uses the CDN, with a readable map-error state. Font fallback is system UI |
| L2 | Three.js header animation loaded from jsDelivr | Cosmetic only. It already falls back to SVG | Unchanged. The new 3D command view vendors Three.js and MapLibre with a CDN fallback (`fleet3d.html`) |
| L3 | Indian School marker sits on a nearby public bus stop (`approximate:true`) but nothing in the UI says so | A placeholder could be mistaken for a verified campus gate | Every approximate pin is labelled **DEMO PIN — VERIFY BEFORE PILOT** in the simulator, the 3D view and the PDF |
| L4 | No persistent SIMULATION / LIVE PILOT marking. The PDF said only "independent demo" | Simulated activity can be read as real dispatch | Fixed **SIMULATION** badge in the simulator header, map and every PDF page. **LIVE PILOT** badge on Live Desk and the driver page. Each 3D view shows its mode |
| L5 | On decline or no response there was only a log line. "No suitable vehicle" had no procedure | Dispatcher left without a checklist at the critical moment | Escalation checklist card (decline / no response / no eligible vehicle / stale GPS) plus the **Fail-Safe Protocol (If Things Go South)** with an emergency **dispatch freeze** |
| L6 | Candidate eligibility showed one reason. GPS freshness was ignored in the simulator | A nearer bus with an old position could be recommended | Eligibility engine lists every criterion (free seats, availability, road distance, next-run conflict, GPS freshness, declines), each with pass or fail. A fix older than 45 s excludes the bus until a **manual check-in** is recorded |
| L7 | Passenger handover implied by events, not tracked as custody | No single view of who has the group now | **Chain-of-custody timeline**: aggregated count, then replacement seats ≥ count (enforced in the engine), then pickup confirmation, then destination handover, then recovery receipt. No names or addresses are stored |
| L8 | Live Desk marks positions stale at 45 s but offers no fallback | Dispatcher cannot record a phone confirmation | Manual check-in endpoint (`/api/manage/checkin`, migration `0002_manual_checkin`). The check-in shows as a timed confirmation, **never as a live position**. Stale-run escalation checklist |
| L9 | Tests covered the state machine only | Routing, capacity and stale handling were unverified | `test_workflow.cjs` adds roundabout continuity, the capacity rule, stale and check-in handling, and freeze. `pytest` adds asset, offline, badge, pin and route-data checks |

## 3. Three product differentiators (implemented as product hypotheses)

1. **Chain-of-custody passenger handover timeline.** The dispatcher sees, step by step, who is responsible for the
   group. Only aggregated counts are kept. The replacement must have free seats ≥ the count, otherwise dispatch and
   transfer are refused. Pickup, destination handover and recovery receipt each need an explicit confirmation.
2. **Transparent candidate eligibility engine.** Every backup vehicle shows why it is in or out: free seats, distance
   along the road network, conflict with its next scheduled run, GPS freshness, and decline history. The engine
   recommends; only the dispatcher approves.
3. **Offline and stale-signal resilience.**
   - A bundled map and engine work without a CDN.
   - An explicit `STALE (>45s)` badge appears on any old fix.
   - A manual driver check-in fallback is available.
   - The fail-safe protocol checklist includes an emergency dispatch freeze, which blocks new dispatch actions until it is lifted. It is recorded on the timeline.

These are hypotheses to validate with operators. They are not claims of uniqueness or proven savings.

## 4. 3D command view (`fleet3d.html`)

- **Base map.**
  - When online: MapLibre GL across the whole UAE (OpenFreeMap vector tiles, extruded buildings), with optional terrain from the public AWS Terrarium tiles.
  - When offline or blocked: the bundled Al Ain extract is drawn instantly as GeoJSON.
- **Vehicles.** A Three.js custom layer holds the buses, a backup van and a recovery flatbed.
  - Each school has its own livery: AJ green, IS blue, OE bronze, AS teal-green, AD purple/gold, plus the generic UAE school-bus amber.
  - The models are generic 52-seat heavy-duty school buses with no manufacturer badge or trademark.
- **Routing.** Vehicles move only along precomputed OSRM road centrelines.
  - Roundabouts are detected from the bundled road rings and replaced by entry tangent → counter-clockwise circular arc → exit tangent, matching right-hand traffic.
  - A speed profile slows vehicles for curvature, intersections and roundabouts.
  - Abu Dhabi and Dubai school zones are **demo pins only**: parked vehicles, with no simulated routes, because no road data is bundled there.

## 5. Implementation status (this change)

| Item | Where | Verified by |
|---|---|---|
| L1 offline engines | `static/vendor/`, `fleetassets.py`, `live/build.mjs`; `fleetrelay.html` falls back to the bundled Leaflet if unpkg fails | Playwright with all CDNs blocked (standalone and Streamlit) |
| L3 demo pins | Indian School gate, Abu Dhabi / Dubai / Sharjah zones labelled `DEMO PIN — VERIFY BEFORE PILOT` | `tests/test_product.py` |
| L4 badges | SIMULATION in simulator header, map, every PDF page; SIMULATION throughout `fleet3d.html`; LIVE PILOT in `live/pilot.html` | node PDF check (one badge per page), pytest |
| L5 escalation / fail-safe | escalation checklist (decline, no reply, no eligible vehicle, stale GPS, recovery declined), Fail-Safe Protocol, dispatch freeze | `test_workflow.cjs` |
| L6 eligibility | `FleetEngine.explain()` lists every criterion; stale fixes excluded until manual check-in | `test_workflow.cjs` |
| L7 custody | `FleetEngine.chain()`; transfer refused if seats < passengers | `test_workflow.cjs` |
| L8 live check-in | `POST /api/manage/checkin`, migration `0002_manual_checkin`, stale checklist in the Live Desk | pytest (static); not exercised against a live D1 database here |
| Routing | `fleetroutes.py` → `data/uae_routes.json` (roundabout arcs, fillets, speed profile) | `tests/test_routes.py`, node playback check |

Not verified in this environment: OpenFreeMap online tiles and 3D buildings (host blocked by the sandbox proxy; the
offline fallback with AWS terrain was verified instead), the Cloudflare Worker deployment and the D1 migration.

MapLibre carries one documented local patch (`static/vendor/maplibre/PATCHES.md`) so it works inside Streamlit's
sandboxed iframe, whose origin is opaque.

## 6. Not production-ready (unchanged scope)

Production use needs:
- authenticated multi-user roles;
- licensed or self-hosted routing (an operator OSRM instance) and bus-specific restrictions;
- reliable notification delivery;
- retention and privacy design for school transport;
- an independent security review;
- field testing with operators.

FleetRelay is not an emergency service or a safety guarantee.
