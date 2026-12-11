#!/usr/bin/env python3
"""CYBER SERPENT - AI Contribution Predator. Standard library only (Python 3.10+).

  live     GITHUB_TOKEN=... python build_cyber_serpent.py
  preview  python build_cyber_serpent.py --source public    (no token, public profile page)
"""
import argparse, datetime as dt, json, math, os, re, sys, tempfile, urllib.request
import xml.etree.ElementTree as ET
from collections import deque
from html import escape

PITCH, CELL = 16, 12                 # grid pitch and contribution block size
BODY_CELLS = 13                      # cells reserved for the body when routing
SEG_GAP, SEG_MIN, SEG_MAX = 8, 8, 23 # armour segments: spacing, start and max count
SPEED, BOOST = 105.0, 200.0          # px per second
INTRO, VICTORY = 1.6, 6.0            # seconds
MAX_BYTES = 1_500_000
GREEN = ["#101a2b", "#0e4429", "#006d32", "#26a641", "#39d353"]
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
          "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


# --------------------------------------------------------------------- data
def http(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "cyber-serpent", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def fetch_graphql(user, token):
    query = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
      totalContributions weeks{contributionDays{date weekday contributionCount contributionLevel}}}}}}"""
    body = json.dumps({"query": query, "variables": {"login": user}}).encode()
    res = json.loads(http("https://api.github.com/graphql", body, {"Authorization": f"bearer {token}"}))
    if res.get("errors") or not (res.get("data") or {}).get("user"):
        raise RuntimeError(f"GraphQL error: {res.get('errors', 'user not found')}")
    cal = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [{"date": d["date"], "week": w, "row": d["weekday"], "count": d["contributionCount"],
             "level": LEVELS[d["contributionLevel"]]}
            for w, week in enumerate(cal["weeks"]) for d in week["contributionDays"]]
    return days, cal["totalContributions"]


def fetch_public(user):
    """Preview only: parses the public calendar fragment. Fails loudly if GitHub changes its markup."""
    page = http(f"https://github.com/users/{user}/contributions", headers={"X-Requested-With": "XMLHttpRequest"})
    cells = re.findall(r'data-date="([\d-]+)" id="([\w-]+)" data-level="(\d)"', page)
    tips = {}
    for cid, text in re.findall(r'<tool-tip[^>]*?for="([\w-]+)"[^>]*>([^<]*)</tool-tip>', page):
        m = re.match(r"\s*([\d,]+) contribution", text)
        tips[cid] = int(m[1].replace(",", "")) if m else 0
    total = re.search(r"<h2[^>]*>\s*([\d,]+)\s+contributions", page)
    if not cells or not total or any(c[1] not in tips for c in cells):
        raise RuntimeError("could not parse the public contribution page")
    cells.sort()
    first = dt.date.fromisoformat(cells[0][0])
    origin = first - dt.timedelta(days=(first.weekday() + 1) % 7)
    days = []
    for date, cid, level in cells:
        offset = (dt.date.fromisoformat(date) - origin).days
        days.append({"date": date, "week": offset // 7, "row": offset % 7,
                     "count": tips[cid], "level": int(level)})
    return days, int(total[1].replace(",", ""))


def statistics(days, total):
    if sum(d["count"] for d in days) != total:
        raise RuntimeError("daily counts do not add up to the calendar total")
    if len({d["date"] for d in days}) != len(days):
        raise RuntimeError("duplicate dates in calendar")
    if any((d["count"] > 0) != (d["level"] > 0) for d in days):
        raise RuntimeError("count and intensity level disagree")
    streak = best = 0
    for d in sorted(days, key=lambda d: d["date"]):
        streak = streak + 1 if d["count"] else 0
        best = max(best, streak)
    return {"total": total, "active": sum(d["count"] > 0 for d in days),
            "streak": best, "peak": max((d["count"] for d in days), default=0)}


# ------------------------------------------------------------------ routing
class Arena:
    def __init__(self, weeks):
        self.right = weeks + 1                       # columns -1 .. right
        if (self.right + 2) % 2:                     # even width guarantees a Hamiltonian cycle
            self.right += 1
        self.start, self.portal = (-1, 3), (-2, 3)
        self.exit, self.out = (self.right, 3), (self.right + 1, 3)

    def neighbours(self, c):
        for dx, dy in ((1, 0), (0, 1), (0, -1), (-1, 0)):
            x, y = c[0] + dx, c[1] + dy
            if -1 <= x <= self.right and -1 <= y <= 7:
                yield x, y

    def bfs(self, route):
        """Time-aware shortest paths: a body cell opens once the tail has left it."""
        age = {c: i for i, c in enumerate(reversed(route[-BODY_CELLS:]))}
        head = route[-1]
        parent, queue = {head: None}, deque([(head, 0)])
        while queue:
            cur, d = queue.popleft()
            for n in self.neighbours(cur):
                if n not in parent and not (n in age and age[n] + d + 1 < BODY_CELLS):
                    parent[n] = cur
                    queue.append((n, d + 1))
        return parent


def trace(parent, goal):
    path = []
    while parent[goal] is not None:
        path.append(goal)
        goal = parent[goal]
    return path[::-1]


def plan_smart(arena, targets):
    route, left = [arena.portal, arena.start], set(targets)
    left.discard(arena.start)
    while left:
        parent = arena.bfs(route)
        west = min(c[0] for c in left)
        ranked = sorted((len(trace(parent, t)) + 0.7 * (t[0] - west), t) for t in left if t in parent)
        for _, goal in ranked:
            path = trace(parent, goal)
            if len(arena.bfs(route + path)) > BODY_CELLS * 3:    # never enter a pocket
                route += path
                left -= set(path)
                break
        else:
            return None
        if len(route) > 12000:
            return None
    parent = arena.bfs(route)
    if arena.exit not in parent:
        return None
    return route + trace(parent, arena.exit) + [arena.out]


def plan_hamiltonian(arena, targets):
    """Guaranteed fallback: follow a fixed cycle, which can never self-collide."""
    cycle = []
    for i, x in enumerate(range(-1, arena.right + 1)):
        cycle += [(x, y) for y in (range(8) if i % 2 == 0 else range(7, -1, -1))]
    cycle += [(x, -1) for x in range(arena.right, -2, -1)]
    route, left, i = [arena.portal, arena.start], set(targets), cycle.index(arena.start)
    while left:
        i = (i + 1) % len(cycle)
        route.append(cycle[i])
        left.discard(cycle[i])
    for _ in range(len(cycle) * 2):
        parent = arena.bfs(route)
        if arena.exit in parent:
            return route + trace(parent, arena.exit) + [arena.out]
        i = (i + 1) % len(cycle)
        route.append(cycle[i])
    raise RuntimeError("no route to exit")


def validate_route(route, targets, arena):
    """Independent replay of the whole game. Returns [(step, cell)] for every meal."""
    eaten, body = {}, deque([route[0]], maxlen=BODY_CELLS)
    for i in range(1, len(route)):
        a, c = route[i - 1], route[i]
        assert abs(a[0] - c[0]) + abs(a[1] - c[1]) == 1, f"teleport at step {i}"
        assert (-1 <= c[0] <= arena.right and -1 <= c[1] <= 7) or c == arena.out, f"out of bounds at {i}"
        occupied = list(body)[1:] if len(body) == BODY_CELLS else list(body)
        assert c not in occupied, f"self-collision at step {i}"
        body.append(c)
        if c in targets and c not in eaten:
            eaten[c] = i
    assert set(eaten) == set(targets), "not every active block was collected"
    return sorted((i, c) for c, i in eaten.items())


# ----------------------------------------------------------------- geometry
def xy(c):
    return 40 + (c[0] + 1) * PITCH, 104 + (c[1] + 1) * PITCH


def build_path(route):
    """Rounded-corner path plus the exact arc length at which the head reaches each cell."""
    pts, r = [xy(c) for c in route], PITCH / 2
    d, dist, length, pen = [f"M{pts[0][0]} {pts[0][1]}"], [0.0], 0.0, pts[0]
    for i in range(1, len(pts)):
        p = pts[i]
        din = ((p[0] - pts[i-1][0]) // PITCH, (p[1] - pts[i-1][1]) // PITCH)
        dout = ((pts[i+1][0] - p[0]) // PITCH, (pts[i+1][1] - p[1]) // PITCH) if i + 1 < len(pts) else din
        if din == dout:
            if i + 1 == len(pts):
                d.append(f"L{p[0]} {p[1]}")
                length += math.dist(pen, p)
                pen = p
            dist.append(length + math.dist(pen, p))
            continue
        a = (p[0] - din[0] * r, p[1] - din[1] * r)
        b = (p[0] + dout[0] * r, p[1] + dout[1] * r)
        sweep = 1 if din[0] * dout[1] - din[1] * dout[0] > 0 else 0
        d.append(f"L{a[0]:g} {a[1]:g}A{r:g} {r:g} 0 0 {sweep} {b[0]:g} {b[1]:g}")
        length += math.dist(pen, a)
        dist.append(length + math.pi * r / 4)
        length += math.pi * r / 2
        pen = b
    return "".join(d), dist, length


class Clock:
    """Piecewise-linear head profile: distance <-> time."""
    def __init__(self, dist, total, meal_steps):
        n = len(dist) - 1
        speed = [SPEED] * n
        marks = [0] + meal_steps + [n]
        for a, b in zip(marks, marks[1:]):
            if b - a >= 9:
                for i in range(a + 2, b - 2):
                    speed[i] = BOOST
        for i in range(min(5, n)):
            speed[i] = SPEED * 0.55                    # cinematic entrance
        self.d, self.t, self.boosts = [0.0], [INTRO], []
        t = INTRO
        for i in range(n):
            step = (dist[i+1] - dist[i]) / speed[i]
            if speed[i] == BOOST:
                if self.boosts and abs(self.boosts[-1][1] - t) < 1e-6:
                    self.boosts[-1][1] = t + step
                else:
                    self.boosts.append([t, t + step])
            t += step
            if i + 1 < n and speed[i+1] == speed[i]:
                continue
            self.d.append(dist[i+1])
            self.t.append(t)
        self.d[-1] = total
        self.end = t

    def at(self, d):
        if d >= self.d[-1]:
            return self.end + (d - self.d[-1]) / SPEED
        for i in range(1, len(self.d)):
            if d <= self.d[i]:
                f = (d - self.d[i-1]) / (self.d[i] - self.d[i-1])
                return self.t[i-1] + f * (self.t[i] - self.t[i-1])
        return self.end


# ---------------------------------------------------------------- animation
class Anim:
    def __init__(self, period):
        self.T = period

    def frames(self, points):
        """[(seconds, value)] -> (values, keyTimes), clamped, monotonic, spanning 0..1."""
        out, last = [], 0.0
        for t, v in points:
            last = max(last, min(1.0, max(0.0, t / self.T)))
            out.append((round(last, 6), v))
        if out[0][0] > 0:
            out.insert(0, (0.0, out[0][1]))
        if out[-1][0] < 1:
            out.append((1.0, out[-1][1]))
        return ";".join(str(v) for _, v in out), ";".join(f"{k:.6f}".rstrip("0").rstrip(".") for k, _ in out)

    def tag(self, attr, points, discrete=False, transform=None):
        values, keys = self.frames(points)
        name = "animateTransform" if transform else "animate"
        extra = f' type="{transform}"' if transform else ""
        mode = ' calcMode="discrete"' if discrete else ""
        return (f'<{name} attributeName="{attr}"{extra}{mode} values="{values}" keyTimes="{keys}" '
                f'dur="{self.T:.3f}s" repeatCount="indefinite"/>')

    def window(self, a, b, hi=1, fade=0.05):
        return self.tag("opacity", [(0, 0), (a, 0), (a + fade, hi), (b, hi), (b + fade, 0)])

    def css_events(self, name, times, rest, peak, lead, tail):
        """One shared @keyframes rule that fires at every event time."""
        frames, last = [f"0%{{{rest}}}"], 0.0
        for t in times:
            if t - lead <= last:
                continue
            for when, style in ((t - lead, rest), (t, peak), (t + tail, rest)):
                frames.append(f"{100 * when / self.T:.3f}%{{{style}}}")
            last = t + tail
        frames.append(f"100%{{{rest}}}")
        return f"@keyframes {name}{{{''.join(frames)}}}"


def odometer(an, x, y, digits, series, color="#e8fbff"):
    """Rolling counter. series = [(seconds, integer)], starting at t=0."""
    out = [f'<g transform="translate({x},{y})" fill="{color}">']
    for pos in range(digits):
        pts, prev = [], None
        for t, v in series:
            digit = v // 10 ** (digits - 1 - pos) % 10
            if digit != prev:
                pts.append((t, f"0 {-24 * digit}"))
                prev = digit
        move = an.tag("transform", pts, True, "translate") if len(pts) > 1 else ""
        out.append(f'<g transform="translate({pos * 13},0)" clip-path="url(#digit)"><use href="#digits">{move}</use></g>')
    return "".join(out) + "</g>"


def text(x, y, s, size=12, fill="#9fefff", extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{escape(str(s))}</text>'


# ------------------------------------------------------------------- render
DEFS = """<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#000"/><stop offset=".55" stop-color="#050a1c"/><stop offset="1" stop-color="#0b0620"/></linearGradient>
<linearGradient id="steel" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#f2f6ff"/><stop offset=".25" stop-color="#9aa6bd"/><stop offset=".55" stop-color="#3b4358"/><stop offset=".8" stop-color="#7c869c"/><stop offset="1" stop-color="#1b2030"/></linearGradient>
<radialGradient id="glowP"><stop stop-color="#d94cff" stop-opacity=".8"/><stop offset="1" stop-color="#6a1bff" stop-opacity="0"/></radialGradient>
<radialGradient id="glowC"><stop stop-color="#eaffff"/><stop offset=".3" stop-color="#22e8ff"/><stop offset="1" stop-color="#22e8ff" stop-opacity="0"/></radialGradient>
<g id="seg"><circle r="12" fill="url(#glowP)" opacity=".35"/>
<path d="M-3-6L-7-10 1-7ZM-3 6L-7 10 1 7Z" fill="#ff2fd0"/>
<path d="M-6-5L-2-8H3L6-4V4L3 8H-2L-6 5-4 0Z" fill="url(#steel)" stroke="#0a0d18" stroke-width=".8"/>
<path d="M-2-6.5L3-4V4L-2 6.5" fill="none" stroke="#a44bff" stroke-width="1.2"/></g>
<g id="head"><circle r="22" fill="url(#glowP)" opacity=".55"/>
<g class="tongue" transform="translate(13,0)"><path d="M0 0H8L13-3M8 0L13 3" fill="none" stroke="#22e8ff" stroke-width="1.3"/></g>
<g transform="translate(2,-4)"><g class="jawU"><path d="M-3-3L7-4 16 0 13 2 11 0 9 3 7 1 5 3 0 2Z" fill="url(#steel)" stroke="#0a0d18"/></g></g>
<g transform="translate(2,4)"><g class="jawL"><path d="M-3 3L7 4 15 1 12-1 10 1 8-2 6 0 4-2 0-1Z" fill="url(#steel)" stroke="#0a0d18"/></g></g>
<path d="M-10-7L-4-11 6-9 10-4 4-2V2L10 4 6 9-4 11-10 7-7 0Z" fill="url(#steel)" stroke="#0a0d18"/>
<path d="M-9-7L-18-13-6-10ZM-9 7L-18 13-6 10Z" fill="#c23bff"/>
<path d="M-8 0H1" stroke="#ff2fd0" stroke-width="2"/>
<g class="eye"><circle cx="2" cy="-6" r="5" fill="url(#glowC)"/><circle cx="2" cy="6" r="5" fill="url(#glowC)"/>
<path d="M0-7L5-5.5 0-5ZM0 7L5 5.5 0 5Z" fill="#fff"/></g></g>
<g id="shards"><path d="M5-1l5 1-5 2z" fill="#fff"/><path d="M-5 1l-5-1 5-2z" fill="#ff9a2e"/><path d="M1 5l-1 5-2-5z" fill="#c23bff"/><path d="M-1-5l1-5 2 5z" fill="#39d353"/><path d="M4 4h3v3H4z" fill="#39d353"/><path d="M-7-7h3v3h-3z" fill="#fff"/><path d="M4-6h2v2H4z" fill="#ff9a2e"/><path d="M-6 4h2v2h-2z" fill="#c23bff"/></g>
<clipPath id="digit"><rect x="-1" y="-17" width="14" height="22"/></clipPath>"""

CSS = """text{font-family:'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-weight:600}
.still{display:none}
.eye{animation:blink 4.2s infinite}@keyframes blink{0%,92%,100%{opacity:1}95%{opacity:.15}}
.tongue{animation:flick 1.1s ease-in-out infinite}@keyframes flick{0%,55%,100%{opacity:0}65%,85%{opacity:1}}
.wave{animation:wave 1.6s ease-in-out infinite}@keyframes wave{0%,100%{opacity:.25}50%{opacity:.9}}"""


def render(days, stats, route, meals, arena, user, source_label, demo):
    d_path, dist, length = build_path(route)
    clock = Clock(dist, length, [i for i, _ in meals])
    eat_t = [clock.at(max(0, dist[i] - 9)) for i, _ in meals]
    tail_in = clock.at(length + SEG_MAX * SEG_GAP)
    T = tail_in + VICTORY
    an = Anim(T)
    info = {(d["week"], d["row"]): d for d in days}
    n = len(meals)
    width = int(xy((arena.right + 1, 0))[0] + 24)
    s = []

    # frame, header, status
    s.append(f'<rect width="{width}" height="470" rx="14" fill="url(#bg)"/>'
             f'<rect x="1" y="1" width="{width-2}" height="468" rx="13" fill="none" stroke="#23306b"/>')
    s.append(text(24, 36, "CYBER SERPENT", 27, "#f2f6ff", 'letter-spacing="3"'))
    s.append(text(25, 56, "AI Contribution Predator  /  @" + user, 13, "#c77dff"))
    label = "DEMO PREVIEW: " + source_label if demo else source_label
    s.append(text(width - 24, 56, label, 11, "#ffb14a" if demo else "#6f86b8", 'text-anchor="end"'))

    # status line: one timeline, so messages never overlap
    events = [(0, "OPENING PORTAL"), (INTRO, "SCANNING TARGETS")]
    if n:
        events.append((eat_t[0], "HUNTING"))
    combo, combos = 0, []
    for k, (i, _) in enumerate(meals):
        combo = combo + 1 if k and i - meals[k-1][0] <= 2 else 1
        combos.append(combo)
    marks = [(t, "SPEED BOOST") for t, b in clock.boosts] + [(b, "HUNTING") for _, b in clock.boosts]
    marks += [(eat_t[k], "COMBO CHAIN") for k in range(n) if combos[k] == 3]
    marks += [(eat_t[k] + 0.7, "HUNTING") for k in range(n) if combos[k] >= 3 and (k + 1 == n or combos[k+1] == 1)]
    if n:
        events += sorted(m for m in marks if eat_t[0] < m[0] < eat_t[-1])
        events.append((eat_t[-1] + 0.3, "EXTRACTING"))
    events.append((tail_in, "MISSION COMPLETE"))
    s.append('<g class="anim">')
    for msg in dict.fromkeys(m for _, m in events):
        pts = [(t, int(m == msg)) for t, m in events]
        s.append(f'<g opacity="0">{an.tag("opacity", pts, True)}'
                 + text(width - 24, 34, msg, 17, "#22e8ff", 'text-anchor="end" letter-spacing="2"') + "</g>")
    s.append("</g>")

    # arena and calendar
    ax, aw = 32, (arena.right + 2) * PITCH
    s.append(f'<rect x="{ax-3}" y="93" width="{aw+6}" height="150" rx="8" fill="#02040c" stroke="#1b2a5e"/>')
    month = None
    for d in days:
        if d["row"] == 0 and d["date"][5:7] != month:
            if month is not None:
                s.append(text(xy((d["week"], 0))[0] - 6, 87,
                              dt.date.fromisoformat(d["date"]).strftime("%b"), 10, "#6f86b8"))
            month = d["date"][5:7]
    for d in days:
        x, y = xy((d["week"], d["row"]))
        s.append(f'<rect x="{x-6}" y="{y-6}" width="{CELL}" height="{CELL}" rx="2.5" fill="{GREEN[0]}"/>')
    restore = T - 0.9
    for k, (_, c) in enumerate(meals):
        x, y = xy(c)
        t = eat_t[k]
        fade = an.tag("opacity", [(0, 1), (t, 1), (t + .05, 0), (restore, 0), (T - .2, 1)])
        s.append(f'<rect x="{x-6}" y="{y-6}" width="{CELL}" height="{CELL}" rx="2.5" '
                 f'fill="{GREEN[info[c]["level"]]}">{fade}</rect>')

    # energy trail, head distance driven
    head_pts = [(0, 0.0)] + list(zip(clock.t, clock.d)) + [(tail_in, length + SEG_MAX * SEG_GAP)]
    trail = 300
    s.append(f'<g class="anim" fill="none" stroke-linecap="round"><defs><path id="route" d="{d_path}"/></defs>')
    for color, w, op, ln in (("#6a1bff", 14, .18, trail), ("#c23bff", 5, .45, trail * .8), ("#22e8ff", 1.6, .9, trail * .55)):
        off = an.tag("stroke-dashoffset", [(t, f"{ln - d:.1f}") for t, d in head_pts])
        s.append(f'<use href="#route" stroke="{color}" stroke-width="{w}" opacity="{op}" '
                 f'stroke-dasharray="{ln:.0f} {length + 2000:.0f}" stroke-dashoffset="{ln:.0f}">{off}</use>')
    s.append("</g>")

    # target lock reticle
    if n:
        pts = [(0, "{} {}".format(*xy(meals[0][1])))]
        pts += [(eat_t[k], "{} {}".format(*xy(meals[k+1][1]))) for k in range(n - 1)]
        s.append(f'<g class="anim"><g opacity="0">{an.window(INTRO, eat_t[-1])}<g>'
                 f'{an.tag("transform", pts, True, "translate")}'
                 '<path d="M-11-5V-11H-5M5-11H11V-5M11 5V11H5M-5 11H-11V5" fill="none" stroke="#ff3b5c" stroke-width="1.5">'
                 '<animateTransform attributeName="transform" type="rotate" values="0;90" dur="1.2s" repeatCount="indefinite"/>'
                 '</path></g></g></g>')

    # entrance scan and portals
    s.append(f'<g class="anim"><rect y="94" width="3" height="148" fill="#22e8ff" opacity="0">'
             f'{an.tag("x", [(0, ax), (.2, ax), (INTRO, ax + aw)])}{an.window(.2, INTRO, .8)}</rect></g>')

    # snake: tail first so the head is on top
    s.append('<g class="anim">')
    visible_from = []
    for k in range(SEG_MAX, -1, -1):
        off = k * SEG_GAP
        pts = [(0, 0.0), (clock.at(off), 0.0)]
        pts += [(clock.at(d), d - off) for d in clock.d if off < d < length + off]
        pts.append((clock.at(length + off), length))
        values, keys = an.frames([(t, f"{p / length:.6f}") for t, p in pts])
        born = clock.at(off)
        if k > SEG_MIN and n:
            born = max(born, eat_t[min(n - 1, math.ceil((k - SEG_MIN) / (SEG_MAX - SEG_MIN) * n * .85) - 1)])
        gone = clock.at(length + off)
        if k:
            visible_from.append((born, k))
            scale = 1.15 - 0.6 * max(0, k - 12) / (SEG_MAX - 12)
            body = (f'<g transform="scale({scale:.2f})"><use href="#seg"/>'
                    f'<circle class="gulp" r="3.2" fill="url(#glowC)" opacity=".2" style="animation-delay:{k*.035:.3f}s"/>'
                    f'<circle class="wave" r="1.5" fill="#ff2fd0" style="animation-delay:{-k*.09:.2f}s"/></g>')
        else:
            boost = [(0, 0)] + [p for a, b in clock.boosts for p in ((a, 1), (b, 0))]
            body = (f'<path d="M-12-5L-34 0-12 5-20 0Z" fill="#22e8ff" opacity="0">{an.tag("opacity", boost, True)}</path>'
                    '<use href="#head" transform="scale(1.3)"/>')
        s.append(f'<g opacity="0">{an.tag("opacity", [(0, 0), (born, 1), (gone, 0)], True)}<g>'
                 f'<animateMotion calcMode="linear" rotate="auto" dur="{T:.3f}s" repeatCount="indefinite" '
                 f'keyPoints="{values}" keyTimes="{keys}"><mpath href="#route"/></animateMotion>{body}</g></g>')
    s.append("</g>")

    # impact effects
    s.append('<g class="anim">')
    for k, (_, c) in enumerate(meals):
        x, y = xy(c)
        t, level = eat_t[k], info[c]["level"]
        grow = an.tag("transform", [(0, .3), (t, .3), (t + .55, 1.6 + level * .35)], False, "scale")
        s.append(f'<g transform="translate({x},{y})"><use href="#shards" opacity="0">{grow}{an.window(t, t + .4)}</use>')
        if level >= 3:
            ring = an.tag("r", [(0, 4), (t, 4), (t + .7, 14 + level * 5)])
            s.append(f'<circle r="4" fill="none" stroke="{"#ff9a2e" if level == 4 else "#c23bff"}" stroke-width="2" '
                     f'opacity="0">{ring}{an.window(t, t + .55, .9)}</circle>')
        if level == 4:
            s.append(f'<path d="M-3-34H3L1 0H-1Z" fill="#eaffff" opacity="0">{an.window(t, t + .22, .75)}</path>')
        if combos[k] >= 3 and (k + 1 == n or combos[k+1] == 1):
            s.append(f'<g opacity="0">{an.window(t, t + .8)}'
                     + text(0, -14, f"COMBO x{combos[k]}", 12, "#ffb14a", 'text-anchor="middle"') + "</g>")
        s.append("</g>")
    for x in (24, width - 24):
        s.append(f'<g transform="translate({x},{xy((0, 3))[1]})"><circle r="17" fill="url(#glowP)"/>'
                 '<ellipse rx="6" ry="17" fill="none" stroke="#c23bff" stroke-width="2" stroke-dasharray="9 5">'
                 '<animate attributeName="stroke-dashoffset" values="0;28" dur="1s" repeatCount="indefinite"/></ellipse></g>')
    # victory
    cx = width / 2
    s.append(f'<g opacity="0">{an.window(tail_in, T - 1.2, 1, .4)}'
             f'<rect x="{cx-210}" y="132" width="420" height="72" rx="10" fill="#030714" stroke="#22e8ff" stroke-width="1.5"/>'
             + text(cx, 166, "MISSION COMPLETE", 29, "#f2fdff", 'text-anchor="middle" letter-spacing="4"')
             + text(cx, 190, f"{stats['total']:,} contributions across {n} days absorbed", 13, "#39d353", 'text-anchor="middle"')
             + "</g>")
    for j in range(10):
        x, y, t = cx - 300 + j * 66, 130 if j % 2 else 208, tail_in + j * .13
        s.append(f'<g transform="translate({x},{y})"><use href="#shards" opacity="0">'
                 f'{an.tag("transform", [(0, .2), (t, .2), (t + .9, 3.2)], False, "scale")}{an.window(t, t + .7)}</use></g>')
    s.append("</g>")

    # ---------- HUD
    def panel(x, w, title, color):
        s.append(f'<rect x="{x}" y="258" width="{w}" height="196" rx="10" fill="#050b1d" stroke="#1d3270"/>'
                 f'<path d="M{x+12} 258h46" stroke="{color}" stroke-width="3"/>' + text(x + 14, 281, title, 13, color))

    panel(24, 245, "GitHub data (real)", "#39d353")
    for j, (name, value) in enumerate((("Total contributions", stats["total"]), ("Active days", stats["active"]),
                                       ("Longest streak (days)", stats["streak"]), ("Best day", stats["peak"]))):
        y = 311 + j * 36
        s.append(text(38, y, name, 12, "#8ea3d0") + text(254, y + 2, f"{value:,}", 20, "#f2fdff", 'text-anchor="end"'))

    hx, hw = 281, width - 281 - 200
    panel(hx, hw, "Game simulation", "#22e8ff")
    consumed, running = [(0, 0)], 0
    for k, (_, c) in enumerate(meals):
        running += info[c]["count"]
        consumed.append((eat_t[k], running))
    assert running == stats["total"]
    remaining = [(0, n)] + [(eat_t[k], n - k - 1) for k in range(n)]
    percent = [(0, 0)] + [(eat_t[k], (k + 1) * 100 // n) for k in range(n)]
    visible_from.sort()
    seg_series = [(0, 1)] + [(t, j + 2) for j, (t, _) in enumerate(visible_from)]
    combo_series = [(0, 0)]
    for k in range(n):
        combo_series.append((eat_t[k], combos[k]))
        if combos[k] > 1 and (k + 1 == n or combos[k+1] == 1):
            combo_series.append((eat_t[k] + .9, 0))
    col = (hw - 28) / 3
    digits = max(4, len(str(stats["total"])))
    s.append('<g class="anim">')
    for j, (name, size, series) in enumerate((("Contributions consumed", digits, consumed),
            ("Days remaining", 3, remaining), ("Progress %", 3, percent),
            ("Targets eaten", 3, [(0, 0)] + [(eat_t[k], k + 1) for k in range(n)]),
            ("Snake length", 2, seg_series), ("Combo", 2, combo_series))):
        x, y = hx + 14 + (j % 3) * col, 303 + (j // 3) * 49
        s.append(text(x, y, name, 11, "#8ea3d0") + odometer(an, x, y + 23, size, series))
    energy, level_now, last = [(0, 30)], 30.0, 0
    for k, (i, c) in enumerate(meals):
        level_now = max(10.0, level_now - (i - last) * 2.6)
        energy.append((eat_t[k] - .05, round(level_now)))
        level_now = min(100.0, level_now + 2 + info[c]["level"] * 2)
        energy.append((eat_t[k] + .12, round(level_now)))
        last = i
    energy.append((tail_in, 100))
    bw = hw - 112
    for y, name, color, series in ((396, "Energy level", "#c23bff", energy), (424, "Collection", "#39d353", percent)):
        w_pts = [(t, f"{bw * v / 100:.1f}") for t, v in series]
        s.append(text(hx + 14, y + 9, name, 11, "#8ea3d0")
                 + f'<rect x="{hx+98}" y="{y}" width="{bw}" height="10" rx="5" fill="#111b3a"/>'
                 + f'<rect x="{hx+98}" y="{y}" width="0" height="10" rx="5" fill="{color}">{an.tag("width", w_pts)}</rect>')
    s.append(f'<g opacity="0">{an.window(tail_in, T - 1)}'
             + text(hx + hw - 14, 281, "100% / MISSION ACCOMPLISHED" if n else "NO TARGETS", 11, "#39d353",
                    'text-anchor="end"') + "</g></g>")

    # radar: blips are real week/day positions mapped onto a dial
    rx, ry = width - 99, 365
    panel(width - 187, 163, "Target radar", "#c23bff")
    s.append(f'<g transform="translate({rx-6},{ry})" fill="none" stroke="#1f4b6e">'
             '<circle r="68"/><circle r="45"/><circle r="22"/><path d="M-68 0H68M0-68V68"/>')
    weeks = max(d["week"] for d in days) + 1
    for k, (_, c) in enumerate(meals):
        ang, rad = 2 * math.pi * c[0] / weeks - math.pi / 2, 16 + c[1] * 8
        fade = an.tag("opacity", [(0, 1), (eat_t[k], 0), (restore, 1)], True)
        s.append(f'<circle cx="{rad*math.cos(ang):.1f}" cy="{rad*math.sin(ang):.1f}" r="2.2" '
                 f'fill="{GREEN[max(2, info[c]["level"])]}" stroke="none">{fade}</circle>')
    s.append('<g class="anim"><path d="M0 0L68 0A68 68 0 0 0 48-48Z" fill="#22e8ff" fill-opacity=".16" stroke="none">'
             '<animateTransform attributeName="transform" type="rotate" values="0;360" dur="3.5s" repeatCount="indefinite"/>'
             '</path></g></g>')

    s.append('<g class="still">' + text(width / 2, 87, "Reduced motion: static contribution calendar", 11,
             "#9fefff", 'text-anchor="middle"'))
    for _, c in meals:
        x, y = xy(c)
        s.append(f'<rect x="{x-6}" y="{y-6}" width="{CELL}" height="{CELL}" rx="2.5" fill="{GREEN[info[c]["level"]]}"/>')
    s.append(text(hx + hw / 2, 366, "Game animation paused", 14, "#9fefff", 'text-anchor="middle"') + "</g>")

    css = (CSS
           + an.css_events("chompU", eat_t, "transform:rotate(-4deg)", "transform:rotate(-30deg)", .09, .09)
           + an.css_events("chompL", eat_t, "transform:rotate(4deg)", "transform:rotate(30deg)", .09, .09)
           + an.css_events("gulp", eat_t, "opacity:.2", "opacity:1", .05, .2)
           + "".join(f".{c}{{animation:{k} {T:.3f}s linear infinite}}"
                     for c, k in (("jawU", "chompU"), ("jawL", "chompL"), ("gulp", "gulp")))
           + "@media (prefers-reduced-motion:reduce){.anim{display:none}.still{display:inline}*{animation:none!important}}")
    desc = (f"Animated robotic serpent collecting {n} active days and {stats['total']} contributions "
            f"from the GitHub calendar of {user}.")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 470" width="{width}" height="470" '
           f'role="img" aria-label="{escape(desc)}"><title>Cyber Serpent - AI Contribution Predator</title>'
           f'<style>{css}</style><defs>{DEFS}<g id="digits" font-size="21">'
           + "".join(f'<text x="6" y="{24*i}" text-anchor="middle">{i}</text>' for i in range(10))
           + "</g></defs>" + "".join(s) + "</svg>\n")
    return svg, T


def validate_svg(svg):
    root = ET.fromstring(svg)
    ids, refs = set(), set()
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        assert tag not in {"script", "foreignObject", "iframe", "image", "canvas"}, f"forbidden <{tag}>"
        if "id" in el.attrib:
            assert el.attrib["id"] not in ids, "duplicate id"
            ids.add(el.attrib["id"])
        for key, val in el.attrib.items():
            assert not key.lower().startswith("on"), "event handler"
            if key.endswith("href"):
                assert val.startswith("#"), "external reference"
                refs.add(val[1:])
            refs.update(re.findall(r"url\(#([\w-]+)\)", val))
        if "keyTimes" in el.attrib:
            k = [float(v) for v in el.attrib["keyTimes"].split(";")]
            v = el.attrib.get("keyPoints") or el.attrib["values"]
            assert k[0] == 0 and k == sorted(k) and len(k) == len(v.split(";")), "bad keyTimes"
            assert el.attrib.get("calcMode") == "discrete" or k[-1] == 1, "keyTimes must end at 1"
    assert refs <= ids, f"dangling references: {refs - ids}"
    assert len(svg.encode()) <= MAX_BYTES, "SVG exceeds size budget"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--user", default=os.getenv("GITHUB_USER") or "Harshitraj123")
    ap.add_argument("--source", choices=["graphql", "public"], default="graphql")
    ap.add_argument("--output", default="assets/cyber-serpent.svg")
    args = ap.parse_args()

    if args.source == "graphql":
        token = os.getenv("GITHUB_TOKEN")
        if not token:
            sys.exit("GITHUB_TOKEN is required (or use --source public for a preview)")
        days, total = fetch_graphql(args.user, token)
        label = "Live data: GitHub GraphQL API, " + dt.date.today().isoformat()
    else:
        days, total = fetch_public(args.user)
        label = "public profile snapshot, " + dt.date.today().isoformat()

    stats = statistics(days, total)
    arena = Arena(max(d["week"] for d in days) + 1)
    targets = {(d["week"], d["row"]) for d in days if d["count"] > 0}
    route, planner = plan_smart(arena, targets), "smart"
    if route is not None:
        try:
            meals = validate_route(route, targets, arena)
        except AssertionError:
            route = None
    if route is None:
        route, planner = plan_hamiltonian(arena, targets), "hamiltonian fallback"
        meals = validate_route(route, targets, arena)
    svg, period = render(days, stats, route, meals, arena, args.user, label, args.source == "public")
    validate_svg(svg)

    folder = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(svg)
    os.chmod(tmp, 0o644)
    os.replace(tmp, args.output)          # atomic: the old SVG survives any earlier failure
    print(f"OK {args.output}: {stats} | planner={planner} steps={len(route)-1} "
          f"meals={len(meals)}/{len(targets)} loop={period:.1f}s size={len(svg)/1024:.0f}KB")


if __name__ == "__main__":
    main()
