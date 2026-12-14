# FleetRelay — Fleet response prototype

An Anjalo Theophine Wilson project demo.

A map-first portfolio prototype showing how a passenger-transport operator could coordinate a replacement vehicle, backup driver and recovery unit during a breakdown. Tailored demonstrations and proposed adaptations can be discussed with prospective business clients on request, based on their operational priorities.

## Try the demo
1. Select **Try a breakdown scenario**.
2. Compare the backup buses. B03 is nearer but conflicts with another pickup; V02 has too few seats.
3. Select **Approve & notify B07**.
4. Open **Driver app**, then **Accept job**. Close it to watch the bus travel.
5. Select **Send recovery request**. In Driver app choose **Recovery driver**, accept and return to the map.
6. After arrival, confirm the passenger transfer. Then confirm vehicle recovery.
7. Download the management PDF report, inspect Fleet / Activity, or restart.

Try declining the first backup request to see the alternative recommendation. Declining both suitable drivers requires manual follow-up. Declining recovery requires a simulated availability recheck.

## UAE Live Map

`fleet3d.html` is a scroll story and the UAE Live Map. It opens first in the Streamlit app; the header toggle
switches to the **Dispatch Desk** (`fleetrelay.html`). `?view=dispatch` opens the desk directly; the map's **Simulate breakdown** button (or `?view=dispatch&drill=1`) opens it with the B12 breakdown drill already started. The Worker serves the
map at `/map` (and `/3d` for old links).

- **Scroll-to-zoom hero.** A generic 52-seat heavy-duty school bus (no manufacturer badge) drives in. The camera
  zooms onto its face, orbits along the side as a replacement bus pulls alongside, then rises to an aerial view.
  The model follows the UAE heavy-duty school coach in the reference photos (raked one-piece windscreen, LED board,
  bull-horn mirrors, kerb-side front door, stop arm, twin rear tyres). Livery chips switch between school yellow and
  each demo school's colours.
- **Live map.** MapLibre GL with a Three.js vehicle layer. Every school's buses carry that school's (fictional) livery,
  with a backup van and an amber recovery flatbed alongside.
  - Motion (`Kine` in `fleet3d.html`): each vehicle drives a closed circuit of road legs, densified into uniform 6 m
    centreline steps (Catmull-Rom, so roundabout arcs stay round), advanced by arc length in sub-steps of at most
    0.05 s. Speed drops to 35% of cruise in roundabouts and sharp turns and to 25 km/h near school gates; every run
    ends with a stop. Dead ends and gate turnarounds use a bulb U-turn. Front wheels steer from the yaw rate and all
    wheels spin by distance.
  - Each school bus drives its school's full day (three school runs, three home runs). The flatbed drives to the
    breakdown, loads B12 onto its deck and carries it to the workshop.
  - Online: OpenFreeMap vector tiles with extruded buildings and AWS Terrarium terrain.
  - Offline: the bundled Al Ain road extract.
  - Hover or tap a vehicle to tilt the camera onto it and open its glass card: school/zone, ID, seats, aggregated
    load, next run window, GPS freshness and SIMULATED status.
  - Region buttons jump to the UAE overview, Al Ain, Abu Dhabi, Dubai, Sharjah and the Northern Emirates.
  - Abu Dhabi, Dubai and Sharjah only show parked demo vehicles at pins marked `DEMO PIN — VERIFY BEFORE PILOT`.
- **Routing.** `python fleetroutes.py` rebuilds `data/uae_routes.json` from the precomputed OSRM tracks in
  `data/routes_source.json`.
  - Roundabouts found in the bundled road rings become entry tangent → counter-clockwise arc → exit tangent.
  - Junction corners get bus-radius fillets that stay inside the carriageway.
  - The speed profile caps lateral acceleration, slows for junctions and 250 m school-gate zones, and limits
    acceleration and braking.
- **Guide and pricing.** The page includes the executive overview, the UAE implementation steps and indicative
  AED pricing.

## Dispatcher assurance (simulator)

- **Eligibility.** Every candidate lists each criterion as a pass or a fail: seats, road distance, next-run
  conflict, GPS freshness (45 s) and declines. A fix older than 45 s is badged `STALE (>45s)`. That vehicle is
  excluded until the dispatcher records a manual check-in after a phone call.
- **Chain of custody.** The handover chain records the aggregated count, replacement seats ≥ count (enforced at
  transfer), pickup, destination handover and recovery receipt. It holds no names or addresses.
- **Escalation and fail-safe.** Escalation checklists appear for declines, missing replies, no eligible vehicle,
  stale GPS and declined recovery. The **Fail-Safe Protocol (If Things Go South)** panel includes an emergency
  dispatch freeze.
- **PDF.** The management PDF carries a SIMULATION badge on every page, plus the custody chain and the
  eligibility reasons.

## Offline engines

Leaflet 1.9.4, MapLibre GL 4.7.1 and Three.js r169 are bundled in `static/vendor/` with their licences.

- `fleetassets.py` (Streamlit) and `live/build.mjs` (Worker) inline Leaflet and the map data.
- MapLibre and Three load from the bundled copies first and only then try a CDN.
- `.streamlit/config.toml` enables static serving.

## Tests

```sh
node test_workflow.cjs
pip install -r requirements-dev.txt && pytest -q
```

## Run with Streamlit
Use Python 3.11 or newer:

```sh
pip install -r requirements.txt
streamlit run app.py
```

## Hosting

On Streamlit Community Cloud, deploy this repository from the `main` branch with
`app.py` as the entry point. Keep `fleetrelay.html` and `al_ain_map.json` beside it. The frontend is also
a standalone page and can be served over HTTPS. No map API key is required for
the demo.

## Map

The **Map language** control switches between English and Arabic without
restarting the drill. Arabic uses local Arabic names where present. The bundled
map covers the Al Ain demonstration area and renders with Leaflet Canvas,
without WebGL or live tile requests. Keep `al_ain_map.json` next to the HTML
file for static hosting. The Streamlit wrapper embeds it in the map iframe.

The bundled geographic extract comes from OpenFreeMap's November 15, 2026
OpenMapTiles snapshot. The source tile template and coverage are recorded in
`al_ain_map.json`. Geographic data is © OpenStreetMap contributors, available under
the [Open Database License](https://www.openstreetmap.org/copyright).
[OpenFreeMap](https://openfreemap.org/) and [OpenMapTiles](https://openmaptiles.org/)
are credited on the map.

## Honest scope
- The street map is real. Vehicles, drivers, assignments, ETAs and notifications are fictional. Demo vehicle tracks are precomputed OSRM car routes based on OpenStreetMap. The breakdown is staged at a fixed mapped roadside point. The school bus pauses for fictional pickups and unloads at the mapped school approach. The demo does not calculate live traffic or certify bus-specific restrictions.
- The assistant uses deterministic rules, **not a connected AI model**. The prototype demonstrates an AI-assisted product concept without claiming live AI capabilities.
- The selection checks 28-passenger capacity, driver availability, an illustrative 35-minute response-service allowance against the next assignment, and GPS freshness (45 s, or a recorded manual check-in). Road distances and GPS ages are demo values.
- Driver accounts are simulated views on one device, not authenticated logins. No push messages or SMS are sent.
- Travel is accelerated to 28/38 seconds; displayed arrival estimates are scenario values, not calculated traffic predictions.
- The Streamlit desk resumes from a private browser key. Standalone drills reset on refresh. PDF reports are generated locally and only downloaded on request. They include a plain-English summary, outstanding actions, selection rationale and a chronological timeline. Embedded subset fonts are derived from Liberation Sans under the SIL Open Font License; attribution and licence text are included in the HTML source.
- No emergency dispatch, signal control, real-time tracking or operational safety guarantee is provided.
- Reduced-motion preferences pause the simulation initially; Resume motion starts it.

## Production requirements
Authenticated accounts and permissions; consented location telemetry; licensed mapping/routing; driver eligibility and duty checks; reliable notification delivery and timeout escalation; secure server-side state and audit logs; privacy/retention controls; incident procedures; integration and field testing. Business suitability and requirements must be validated with operators before production use.

## Validation
Run `node test_workflow.cjs` to check the state machine, eligibility, rejection, arrival and handover ordering. The frontend has no build step. `fleetrelay.html` can also be opened directly in a modern browser.

## School transport drill

Open **School drill** and select one of five example schools. The four school-colored
buses use fictional driver names and licence numbers. Hover or tap a marker
to inspect its driver and passenger count. Use **Fleet** for Mulkiya, insurance,
driver licence, vehicle inspection, oil-change and scheduled-service checks.

Start the drill to watch a simulated traffic queue, then supervise unloading
at the demonstration gate and confirm the handover. Schools are examples only.
The road routes connect fictional stops to mapped school approaches, and the drill contains no children's
names, addresses, home pins or live telemetry. The drill demonstrates the
district-level dispatch view. It does not implement production accounts or
permissions for private stops.

## Live pilot

Open **Live desk** on the private FleetRelay site. The site owner should select
**Set up management** before granting any other accounts site access. Create a
school run and copy its one-time driver link. The driver opens it in an authorized
browser, signs in to the site if prompted, accepts the assignment, and starts
GPS sharing while safely stopped. Use a second device to see positions update.
The run list refreshes every 3 seconds, identifies stale positions after 45
seconds, and displays GPS accuracy. The latest position is cleared on stop or
run removal. The pilot has one manager and stores no student records or location
history. Use only test or appropriately authorized driver data.

The driver page is a foreground browser pilot. Screen wake is requested when
available, but background or locked-screen tracking depends on the phone and is
not guaranteed. Third-party recovery contacts open a call or an editable
WhatsApp draft and do not send automatically.

The Sites deployment uses the Worker assembled by
`node live/build.mjs . <worker-output.mjs>` and its D1 migration in
`live/drizzle`. The existing Streamlit simulator links to the hosted live desk.
Public campus pins in the demo use the published Al Ain Juniors and Al Dhafra
school pins and published GEMS Our Own and Al Sanawbar location data. The Indian
School marker uses the nearby public bus stop pending campus-pin verification. Pickup locations are fictional.

### Fleet comparison and map detail

Use **Response → Scenario** to select the B09 breakdown where B07 is full.
FleetRelay compares staffed vehicles by arrival estimate, free seats and next
assignment. It rejects B07 with 35 occupied seats and checks the remaining
fleet for a single bus that can safely take all 28 passengers. The demo
does not split a student group automatically. Completed response routes are
cleared and boarding totals update after the confirmed handover.

Use **Fleet → Add a bus or recovery unit** to add demo vehicles at
mapped staging locations. Recovery units can be selected when requesting
recovery. The map's search control covers the bundled Al Ain extent, with
street, landmark and named business labels from OpenStreetMap/OpenFreeMap
and an independently sourced STMC location. Label density increases as you
zoom. Coverage reflects the source snapshot.

### Full school day and live run monitoring

The drill roster contains 20 buses, four for each of the five listed schools.
Complete morning handover to open the parking and duty board, then run the
11:30 junior and 14:30 senior home trips. The depot's full-size and small-bus
bays, parking alternatives, driver breaks, emergency replacement and missed
report events are simulated. Each return uses its own directional road route
and updates passenger counts after a confirmed fictional handover.

Vehicle travel is shown at 6× playback using path distance and modelled
vehicle speeds. The 60/80 km/h school thresholds are scenario settings, not
a posted-limit database. The breakdown location is a staged coordinate with
a nearby street label where the map has one.

Live Desk shares the school liveries. Configure a reporting deadline, driver
phone, and verified run speed threshold when creating an assignment. Live
speed comes from the phone when the device reports it. Stale or low-accuracy
fixes do not trigger speed warnings. Dispatch can call or open WhatsApp, and
can reference the bus ID as a radio call sign. Alerts do not automatically
send a message to the driver or transmit to a radio.

An optional HTTPS camera portal link opens the operator's authorized camera
vendor page. FleetRelay does not receive or store camera video or vendor
credentials. The live assignment metadata uses migration `0001_run_monitoring`.

### Finding the full fleet, school day, and Live Desk

The opening map shows 20 school buses (four per school), plus a support van
and a recovery unit. Active feeder buses use separately routed neighborhood
segments and staggered departures. Maintenance and reserve units remain
parked. The Fleet tab can filter the map by school and highlight an individual
feeder route. The school drill uses the same vehicle IDs and shows its feeder
bus on a separate route from the main school bus.

Use **Open parking and returns** on the opening screen, or
**School day → Jump to 08:30 parking**, to load the post-morning checkpoint.
This is a simulation shortcut. You can still run the full morning sequence.
In Live Desk, **New run & alerts** takes you directly to the real assignment
form after private management setup.

### Streamlit dispatch storage

Set `DATABASE_URL` in Streamlit Secrets or the environment. Python creates `fr_fleet_units` (22 initial units), `fr_dispatch_events` (versioned dispatch and school drill snapshots) and `fr_handover_logs` (aggregate custody events). The same browser resumes the last saved checkpoint via a private random key. Clearing browser storage loses access. If storage is blocked, the key lasts only for the Streamlit session. The simulator is for fictional data only. It does not authenticate drivers or provide a certified custody record.

Without PostgreSQL, startup uses local `fleet.db` or memory. Local changes are temporary on Cloud and are not synchronised to PostgreSQL. Restart after restoring connectivity. The standalone HTML and separate Worker pilot are independent.
