"""Road-snapped vehicle paths for the FleetRelay 3D command view.

The source tracks are precomputed OSRM car routes over OpenStreetMap road
centrelines (``data/routes_source.json``). This module makes them drive like a
heavy bus without leaving the road network:

* Roundabouts are detected from closed, near-circular rings in the bundled road
  extract (``al_ain_map.json``). Where a route rides a ring, the ring section is
  replaced by a true circular arc on the ring centreline, swept
  counter-clockwise (UAE right-hand traffic), and blended into the approach and
  exit legs with tangent fillets: entry tangent -> roundabout arc -> exit tangent.
* Sharp corners at junctions get a small tangent fillet (bus turning radius),
  limited to a fraction of each adjoining segment so the path stays in the
  junction mouth instead of cutting across a plot.
* A speed profile caps speed by curvature (v = sqrt(a_lat * R)), slows for
  junctions, roundabout entries and school gates, then applies acceleration and
  braking limits with forward and backward passes.

Run ``python fleetroutes.py`` to rebuild ``data/uae_routes.json``.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parent
LAT0, LNG0 = 24.2, 55.72
KY = 110_540.0
KX = math.cos(math.radians(LAT0)) * 111_320.0

V_MAX = 60 / 3.6          # urban arterial cap for a loaded school bus
V_SCHOOL = 25 / 3.6       # within 250 m of a school gate
V_JUNCTION_TURN = 18 / 3.6
V_ROUNDABOUT_ENTRY = 15 / 3.6
A_LAT = 1.4               # comfortable lateral acceleration, m/s^2
A_ACC = 0.9               # bus acceleration, m/s^2
A_DEC = 1.5               # comfortable braking, m/s^2
STEP = 3.0                # resampling interval, m
TURN_RADIUS = 12.0        # junction fillet radius for a 12 m bus


def to_xy(p):
    return ((p[1] - LNG0) * KX, (p[0] - LAT0) * KY)


def to_ll(x, y):
    return [round(LAT0 + y / KY, 7), round(LNG0 + x / KX, 7)]


def dist(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def heading(a, b):
    return math.atan2(b[1] - a[1], b[0] - a[0])


def wrap(angle):
    return (angle + math.pi) % (2 * math.pi) - math.pi


@dataclass
class Roundabout:
    cx: float
    cy: float
    r: float

    def as_dict(self):
        lat, lng = to_ll(self.cx, self.cy)
        return {"center": [lat, lng], "radius": round(self.r, 2)}


# ---------------------------------------------------------------- detection
def detect_roundabouts(roads: dict) -> list[Roundabout]:
    """Closed, near-circular rings with a bus-scale radius."""
    found: list[Roundabout] = []
    for kind, lines in roads.items():
        if kind == "local":
            continue  # closed local loops are mostly cul-de-sacs and car parks
        for line in lines:
            if len(line) < 7 or line[0] != line[-1]:
                continue
            pts = [to_xy(p) for p in line[:-1]]
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            radii = [math.hypot(x - cx, y - cy) for x, y in pts]
            r = sum(radii) / len(radii)
            if not 10 <= r <= 90:
                continue
            if max(abs(v - r) for v in radii) / r > 0.18:
                continue
            # the ring must wind once around its centre
            turn = sum(wrap(math.atan2(pts[(i + 1) % len(pts)][1] - cy, pts[(i + 1) % len(pts)][0] - cx)
                            - math.atan2(pts[i][1] - cy, pts[i][0] - cx)) for i in range(len(pts)))
            if abs(abs(turn) - 2 * math.pi) > 0.3:
                continue
            if any(math.hypot(o.cx - cx, o.cy - cy) < 8 for o in found):
                continue
            found.append(Roundabout(cx, cy, r))
    return found


def junction_nodes(roads: dict) -> set[tuple[int, int]]:
    """Grid cells (about 1 m) where three or more road ends or crossings meet."""
    degree: dict[tuple[int, int], int] = {}
    for kind, lines in roads.items():
        for line in lines:
            for i, p in enumerate(line):
                key = (round(p[0] * 1e5), round(p[1] * 1e5))
                degree[key] = degree.get(key, 0) + (1 if i in (0, len(line) - 1) else 2)
    return {k for k, v in degree.items() if v >= 3}


# ------------------------------------------------------------- geometry ops
def dedupe(pts, eps=0.5):
    out = [pts[0]]
    for p in pts[1:]:
        if dist(out[-1], p) > eps:
            out.append(p)
    return out


def resample(pts, step=STEP):
    out = [pts[0]]
    carry = 0.0
    for a, b in zip(pts, pts[1:]):
        seg = dist(a, b)
        pos = step - carry
        while pos < seg:
            t = pos / seg
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            pos += step
        carry = seg - (pos - step)
    if dist(out[-1], pts[-1]) > 0.3:
        out.append(pts[-1])
    return out


def arc_points(rb: Roundabout, a0: float, sweep: float, step=STEP):
    n = max(2, int(abs(sweep) * rb.r / step) + 1)
    return [(rb.cx + rb.r * math.cos(a0 + sweep * i / n), rb.cy + rb.r * math.sin(a0 + sweep * i / n))
            for i in range(n + 1)]


def tangent_join(p_far, direction, rb: Roundabout, angle: float, entering: bool):
    """Cubic blend between a straight leg and the ring, tangent at both ends.

    ``p_far`` is a point on the approach (or exit) leg and ``direction`` the
    leg heading there (unit vector, direction of travel). The curve meets the
    ring at ``angle`` with the counter-clockwise ring tangent, so the vehicle
    path is entry tangent -> roundabout arc -> exit tangent with no kink.
    """
    ring = (rb.cx + rb.r * math.cos(angle), rb.cy + rb.r * math.sin(angle))
    tangent = (-math.sin(angle), math.cos(angle))  # CCW direction of travel
    span = dist(p_far, ring) * 0.42
    if entering:
        a, b = p_far, (p_far[0] + direction[0] * span, p_far[1] + direction[1] * span)
        c, d = (ring[0] - tangent[0] * span, ring[1] - tangent[1] * span), ring
    else:
        a, b = ring, (ring[0] + tangent[0] * span, ring[1] + tangent[1] * span)
        c, d = (p_far[0] - direction[0] * span, p_far[1] - direction[1] * span), p_far
    n = max(6, int(dist(a, d) / 1.5))
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u ** 3 * a[0] + 3 * u * u * t * b[0] + 3 * u * t * t * c[0] + t ** 3 * d[0],
                    u ** 3 * a[1] + 3 * u * u * t * b[1] + 3 * u * t * t * c[1] + t ** 3 * d[1]))
    return pts


def _unit(a, b):
    m = dist(a, b) or 1.0
    return ((b[0] - a[0]) / m, (b[1] - a[1]) / m)


def snap_roundabouts(pts, roundabouts):
    """Replace ring-riding stretches with entry tangent -> CCW arc -> exit tangent."""
    events = []
    out = []
    i = 0
    n = len(pts)
    while i < n:
        hit = None
        for rb in roundabouts:
            if abs(math.hypot(pts[i][0] - rb.cx, pts[i][1] - rb.cy) - rb.r) <= max(5.0, rb.r * 0.3):
                hit = rb
                break
        if not hit:
            out.append(pts[i])
            i += 1
            continue
        zone = hit.r * 1.3 + 6
        inside = lambda p: math.hypot(p[0] - hit.cx, p[1] - hit.cy) <= zone  # noqa: E731
        j = i
        while j + 1 < n and inside(pts[j + 1]):
            j += 1
        k0 = i
        while k0 - 1 >= 0 and inside(pts[k0 - 1]):
            k0 -= 1
        angles = [math.atan2(p[1] - hit.cy, p[0] - hit.cx) for p in pts[k0:j + 1]]
        travelled = sum(wrap(b - a) for a, b in zip(angles, angles[1:]))
        if j - k0 < 1 or travelled < 0.35 or k0 == 0 or j >= n - 1:
            out.append(pts[i])
            i += 1
            continue
        while out and inside(out[-1]):
            out.pop()
        reach = max(14.0, hit.r * 0.9)
        # walk back along the approach leg so the blend has room to turn in
        far_in = out.pop() if out else pts[k0 - 1]
        while out and dist(out[-1], (hit.cx, hit.cy)) - hit.r < reach and len(out) > 1:
            far_in = out.pop()
        dir_in = _unit(out[-1], far_in) if out else _unit(far_in, pts[k0])
        e = j + 1
        while e + 1 < n and dist(pts[e], (hit.cx, hit.cy)) - hit.r < reach:
            e += 1
        far_out = pts[e]
        dir_out = _unit(far_out, pts[e + 1]) if e + 1 < n else _unit(pts[j], far_out)
        a_in = math.atan2(pts[k0][1] - hit.cy, pts[k0][0] - hit.cx)
        a_out = math.atan2(pts[j][1] - hit.cy, pts[j][0] - hit.cx)
        # merge slightly downstream of the approach and diverge slightly upstream of the exit
        shift = min(0.35, 6.0 / hit.r)
        a_in += shift
        a_out -= shift
        sweep = (a_out - a_in) % (2 * math.pi)
        if sweep < 0.2:
            sweep += 2 * math.pi
        start = len(out)
        out.extend(tangent_join(far_in, dir_in, hit, a_in, entering=True))
        arc_start = len(out) - 1
        out.extend(arc_points(hit, a_in, sweep)[1:])
        arc_end = len(out) - 1
        out.extend(tangent_join(far_out, dir_out, hit, a_out, entering=False)[1:])
        events.append({**hit.as_dict(), "sweep_deg": round(math.degrees(sweep), 1),
                       "_raw": (start, arc_start, arc_end, len(out) - 1)})
        i = e + 1
    return dedupe(out), events


def fillet_corners(pts, radius=TURN_RADIUS, protect=()):
    """Round sharp junction corners with tangent arcs (bounded to the junction)."""
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = out[-1], pts[i], pts[i + 1]
        if any(lo <= i <= hi for lo, hi in protect):
            out.append(b)
            continue
        h1, h2 = heading(a, b), heading(b, c)
        turn = wrap(h2 - h1)
        if abs(turn) < math.radians(12) or abs(turn) > math.radians(170):
            out.append(b)
            continue
        la, lc = dist(a, b), dist(b, c)
        d = min(radius * math.tan(abs(turn) / 2), la * 0.45, lc * 0.45)
        if d < 0.8:
            out.append(b)
            continue
        r = d / math.tan(abs(turn) / 2)
        p1 = (b[0] - math.cos(h1) * d, b[1] - math.sin(h1) * d)
        side = 1 if turn > 0 else -1
        cx, cy = p1[0] - side * math.sin(h1) * r, p1[1] + side * math.cos(h1) * r
        a0 = math.atan2(p1[1] - cy, p1[0] - cx)
        steps = max(2, int(abs(turn) * r / 2.0))
        for s in range(steps + 1):
            ang = a0 + turn * s / steps
            out.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    out.append(pts[-1])
    return dedupe(out)


def relax(pts, fixed, iterations=12, cap=2.4):
    """Capped Laplacian smoothing: rounds leftover corners while every point
    stays within ``cap`` metres (inside the carriageway) of the road-snapped path."""
    base = list(pts)
    cur = list(pts)
    for _ in range(iterations):
        nxt = list(cur)
        for i in range(1, len(cur) - 1):
            if i in fixed:
                continue
            x = (cur[i - 1][0] + 2 * cur[i][0] + cur[i + 1][0]) / 4
            y = (cur[i - 1][1] + 2 * cur[i][1] + cur[i + 1][1]) / 4
            dx, dy = x - base[i][0], y - base[i][1]
            m = math.hypot(dx, dy)
            if m > cap:
                x, y = base[i][0] + dx * cap / m, base[i][1] + dy * cap / m
            nxt[i] = (x, y)
        cur = nxt
    return cur


def decimate(idx_pts, tol_deg=2.0, max_gap=24.0):
    """Indices to keep: direction changes, every ``max_gap`` metres, ends."""
    keep = [0]
    for i in range(1, len(idx_pts) - 1):
        a, b, c = idx_pts[keep[-1]], idx_pts[i], idx_pts[i + 1]
        if (abs(math.degrees(wrap(heading(b, c) - heading(a, b)))) > tol_deg
                or dist(a, c) > max_gap):
            keep.append(i)
    keep.append(len(idx_pts) - 1)
    return keep


# ----------------------------------------------------------- speed profile
def curvature_radius(a, b, c):
    ab, bc, ca = dist(a, b), dist(b, c), dist(c, a)
    cross = abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
    if cross < 1e-6:
        return math.inf
    return ab * bc * ca / (2 * cross)


def speed_profile(pts, caps):
    n = len(pts)
    s = [0.0]
    for a, b in zip(pts, pts[1:]):
        s.append(s[-1] + dist(a, b))
    v = list(caps)
    k = 3  # ~9 m chord for curvature
    for i in range(n):
        lo, hi = max(0, i - k), min(n - 1, i + k)
        if hi - lo >= 2:
            r = curvature_radius(pts[lo], pts[i], pts[hi])
            v[i] = min(v[i], math.sqrt(A_LAT * r) if r < math.inf else v[i])
        if 0 < i < n - 1 and abs(wrap(heading(pts[i], pts[i + 1]) - heading(pts[i - 1], pts[i]))) > math.radians(100):
            v[i] = 0.0  # dead-end reversal: stop, then turn round
    v[0] = v[-1] = 0.0
    for i in range(1, n):
        v[i] = min(v[i], math.sqrt(v[i - 1] ** 2 + 2 * A_ACC * (s[i] - s[i - 1])))
    for i in range(n - 2, -1, -1):
        v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 2 * A_DEC * (s[i + 1] - s[i])))
    t = [0.0]
    for i in range(1, n):
        avg = max((v[i] + v[i - 1]) / 2, 0.6)
        t.append(t[-1] + (s[i] - s[i - 1]) / avg)
    return s, v, t


# ------------------------------------------------------------------ build
def build_route(route, roundabouts, junctions, gates):
    raw = dedupe([to_xy(p) for p in route["path"]])
    junction_xy = [to_xy(p) for p in route["path"]
                   if (round(p[0] * 1e5), round(p[1] * 1e5)) in junctions]
    # 1) round leftover junction corners on the source line (bounded to the carriageway)
    relaxed = relax(resample(raw), set())
    # 2) ring-riding stretches become entry tangent -> CCW arc -> exit tangent
    snapped, events = snap_roundabouts(relaxed, roundabouts)
    protect = [(e["_raw"][0], e["_raw"][3]) for e in events]
    # 3) any corner still sharper than a bus can take gets a tangent fillet
    pts = resample(fillet_corners(snapped, protect=protect))
    caps = [V_MAX] * len(pts)
    for i, p in enumerate(pts):
        if any(dist(p, g) < 250 for g in gates):
            caps[i] = min(caps[i], V_SCHOOL)
        for j in junction_xy:
            if dist(p, j) < 6:
                caps[i] = min(caps[i], V_JUNCTION_TURN)
    # roundabout entries: give way at the yield line
    for e in events:
        c = to_xy(e["center"])
        ring_cap = math.sqrt(A_LAT * e["radius"])
        for i, p in enumerate(pts):
            if abs(dist(p, c) - e["radius"]) < 0.6:
                caps[i] = min(caps[i], ring_cap)  # constant lateral acceleration on the arc
        for i, p in enumerate(pts):
            if abs(dist(p, c) - e["radius"]) < 2.5:
                caps[i] = min(caps[i], V_ROUNDABOUT_ENTRY)
                break
    s, v, t = speed_profile(pts, caps)
    keep = decimate(pts)
    remap = {old: new for new, old in enumerate(keep)}
    ring_index = []
    for e in events:
        c = to_xy(e["center"])
        on = [remap[i] for i in keep if abs(dist(pts[i], c) - e["radius"]) < 0.6]
        ring_index.append({k: e[k] for k in ("center", "radius", "sweep_deg")} |
                          {"arc": [on[0], on[-1]] if on else None})
    return {
        "id": route["id"], "kind": route["kind"], "school": route["school"], "name": route["name"],
        "points": [[round(a, 6) for a in to_ll(*pts[i])] for i in keep],
        "v": [round(v[i], 1) for i in keep], "t": [round(t[i], 1) for i in keep],
        "length_m": round(s[-1], 1),
        "roundabouts": ring_index,
    }


def build(write=True):
    source = json.loads((ROOT / "data" / "routes_source.json").read_text(encoding="utf-8"))
    roads = json.loads((ROOT / "al_ain_map.json").read_text(encoding="utf-8"))["roads"]
    roundabouts = detect_roundabouts(roads)
    junctions = junction_nodes(roads)
    gates = [to_xy(s["gate"]) for s in source["schools"]]
    routes = [build_route(r, roundabouts, junctions, gates) for r in source["routes"]]
    result = {
        "note": "Road-snapped demo paths. Source: precomputed OSRM car routes over OpenStreetMap "
                "(© OpenStreetMap contributors, ODbL). Roundabout arcs, junction fillets and speeds are "
                "modelled, not measured.",
        "params": {"v_max_kmh": 60, "v_school_kmh": 25, "a_lat": A_LAT, "a_acc": A_ACC, "a_dec": A_DEC,
                   "step_m": STEP, "turn_radius_m": TURN_RADIUS},
        "incident": source["incident"],
        "schools": source["schools"],
        "roundabouts": [r.as_dict() for r in roundabouts],
        "routes": routes,
    }
    if write:
        (ROOT / "data" / "uae_routes.json").write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    return result


if __name__ == "__main__":
    data = build()
    used = sum(len(r["roundabouts"]) for r in data["routes"])
    print(f"{len(data['routes'])} routes · {len(data['roundabouts'])} roundabouts detected · {used} roundabout passes")
