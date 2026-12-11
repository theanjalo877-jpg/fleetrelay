"""Road-snapped routing: roundabout continuity, junction behaviour, speed profile."""
import json
import math

import pytest

import fleetroutes as F

DATA = json.loads((F.ROOT / "data" / "uae_routes.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def dense():
    """Rebuild every route without decimation so continuity is checked at 3 m resolution."""
    original = F.decimate
    F.decimate = lambda pts, **_: list(range(len(pts)))
    try:
        return F.build(write=False)
    finally:
        F.decimate = original


def headings(pts):
    return [F.heading(a, b) for a, b in zip(pts, pts[1:])]


def test_committed_routes_match_builder():
    fresh = F.build(write=False)
    assert [r["points"] for r in fresh["routes"]] == [r["points"] for r in DATA["routes"]], \
        "data/uae_routes.json is stale: run python fleetroutes.py"


def test_roundabouts_detected_and_used():
    assert len(DATA["roundabouts"]) >= 50
    passes = [ring for r in DATA["routes"] for ring in r["roundabouts"] if ring["arc"]]
    assert len(passes) >= 20


def test_dense_paths_have_no_gaps(dense):
    for r in dense["routes"]:
        pts = [F.to_xy(p) for p in r["points"]]
        assert max(F.dist(a, b) for a, b in zip(pts, pts[1:])) <= F.STEP + 0.3, r["id"]  # 3 m resampling, plus coordinate rounding


def test_roundabout_entry_arc_exit_is_continuous(dense):
    """Entry tangent -> arc -> exit tangent: no heading kink anywhere near a ring."""
    checked = 0
    for r in dense["routes"]:
        pts = [F.to_xy(p) for p in r["points"]]
        hs = headings(pts)
        for ring in r["roundabouts"]:
            if not ring["arc"]:
                continue
            a, b = ring["arc"]
            lo, hi = max(1, a - 25), min(len(hs) - 1, b + 25)
            worst = max(abs(math.degrees(F.wrap(hs[i] - hs[i - 1]))) for i in range(lo, hi))
            # a 12 m bus on a 15-60 m ring at 3 m steps turns well under 30 degrees per step
            assert worst < 30, f"{r['id']} kink {worst:.1f} deg near roundabout"
            checked += 1
    assert checked >= 20


def test_arc_lies_on_ring_and_sweeps_counter_clockwise(dense):
    for r in dense["routes"]:
        pts = [F.to_xy(p) for p in r["points"]]
        for ring in r["roundabouts"]:
            if not ring["arc"]:
                continue
            a, b = ring["arc"]
            c = F.to_xy(ring["center"])
            angles = []
            for p in pts[a:b + 1]:
                assert abs(F.dist(p, c) - ring["radius"]) < 0.8  # 0.6 m band + rounding
                angles.append(math.atan2(p[1] - c[1], p[0] - c[0]))
            steps = [F.wrap(y - x) for x, y in zip(angles, angles[1:])]
            assert all(s > -1e-6 for s in steps), f"{r['id']} clockwise on a UAE roundabout"
            assert ring["sweep_deg"] > 0


def test_speed_profile_respects_curvature_and_limits(dense):
    for r in dense["routes"]:
        v = r["v"]
        assert v[0] == 0 and v[-1] == 0, "start and end at rest"
        assert max(v) <= F.V_MAX + 0.06
        pts = [F.to_xy(p) for p in r["points"]]
        hs = headings(pts)
        for i in range(1, len(hs)):
            if abs(F.wrap(hs[i] - hs[i - 1])) > math.radians(30):
                assert v[i] <= 15 / 3.6, f"{r['id']} takes a sharp corner at {v[i] * 3.6:.0f} km/h"
        s = [0.0]
        for a, b in zip(pts, pts[1:]):
            s.append(s[-1] + F.dist(a, b))
        for i in range(1, len(v)):
            ds = s[i] - s[i - 1]
            # accelerate no harder than A_ACC, brake no harder than A_DEC (speeds are stored to 0.1 m/s)
            assert v[i] <= math.sqrt(v[i - 1] ** 2 + 2 * F.A_ACC * ds) + 0.11, r["id"]
            assert v[i - 1] <= math.sqrt(v[i] ** 2 + 2 * F.A_DEC * ds) + 0.11, r["id"]


def test_school_gate_zone_speed(dense):
    gates = [F.to_xy(s["gate"]) for s in dense["schools"]]
    for r in dense["routes"]:
        for p, v in zip(r["points"], r["v"]):
            xy = F.to_xy(p)
            if any(F.dist(xy, g) < 250 for g in gates):
                assert v <= F.V_SCHOOL + 0.06


def test_routes_stay_on_road_network():
    """Every vertex stays within a few metres of the precomputed OSRM centreline it came from."""
    source = {r["id"]: r for r in json.loads((F.ROOT / "data" / "routes_source.json").read_text())["routes"]}
    for r in DATA["routes"]:
        src = [F.to_xy(p) for p in source[r["id"]]["path"]]
        rings = [(F.to_xy(x["center"]), x["radius"]) for x in r["roundabouts"]]
        for p in r["points"]:
            xy = F.to_xy(p)
            near = min(_seg_dist(xy, a, b) for a, b in zip(src, src[1:]))
            on_ring = any(abs(F.dist(xy, c) - rad) < rad * 0.45 + 6 for c, rad in rings)
            assert near < 9 or on_ring, f"{r['id']} leaves the road by {near:.1f} m"


def test_reversal_stops_vehicle():
    pts = [(0, 0), (3, 0), (6, 0), (9, 0), (6, 0.01), (3, 0.01), (0, 0.01)]
    _, v, _ = F.speed_profile(pts, [F.V_MAX] * len(pts))
    assert v[3] == 0


def test_tangent_join_meets_ring_tangentially():
    rb = F.Roundabout(0.0, 0.0, 20.0)
    angle = math.radians(200)
    pts = F.tangent_join((-60.0, -30.0), (1.0, 0.0), rb, angle, entering=True)
    end = F.heading(pts[-2], pts[-1])
    ccw_tangent = math.atan2(math.cos(angle), -math.sin(angle))
    assert abs(F.wrap(end - ccw_tangent)) < math.radians(8)


def _seg_dist(p, a, b):
    ax, ay = b[0] - a[0], b[1] - a[1]
    L = ax * ax + ay * ay
    t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / L))
    return math.hypot(p[0] - a[0] - t * ax, p[1] - a[1] - t * ay)
