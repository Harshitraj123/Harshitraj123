#!/usr/bin/env python3
"""
AI Contribution Hunter - animated GitHub contribution game generator.

Fetches the real contribution calendar through the GitHub GraphQL API and
renders a self-contained SMIL/CSS animated SVG (no JavaScript, no external
assets) in which a robot flies over the calendar and collects every active
contribution block exactly once per loop.

Standard library only (Python 3.9+).

Usage
    GH_TOKEN=... python build_contribution_hunter.py --username Harshitraj123
    python build_contribution_hunter.py --input calendar.json        # offline
    python build_contribution_hunter.py --demo                       # labelled sample preview

The output file is only replaced after the new SVG passes validation, so a
failed run never overwrites the last working animation.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import random
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
DEFAULT_USERNAME = "Harshitraj123"
DEFAULT_OUTPUT = "assets/contribution-hunter.svg"
API_URL = "https://api.github.com/graphql"
MAX_SVG_BYTES = 1_800_000

W, H = 1000, 430
PITCH, CELL = 16, 13
GRID_Y = 156
LANE_Y = 108
RS = 0.78                      # robot scale
ARM_TIP = 25.5                 # shoulder -> cannon tip, robot-local units
SHOULDER = (16.0, -9.0)        # robot-local shoulder offset (x mirrored)

LEVEL_COLORS = {0: "#161b22", 1: "#0e4429", 2: "#006d32", 3: "#26a641", 4: "#39d353"}
SPARK_COLORS = {1: "#2ea043", 2: "#3fb950", 3: "#56d364", 4: "#9bffb0"}
LEVEL_ENUM = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
              "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

CYAN, VIOLET, BLUE, RED = "#19e3ff", "#a855f7", "#2f7bff", "#ff4d6d"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono','Liberation Mono',monospace"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          firstDay
          contributionDays { date contributionCount contributionLevel weekday }
        }
      }
    }
  }
}
"""


class GeneratorError(Exception):
    """Raised for any condition that must abort without touching the output."""


# --------------------------------------------------------------------------- #
# Data model + GitHub API
# --------------------------------------------------------------------------- #
@dataclass
class Day:
    col: int
    row: int
    date: str
    count: int
    level: int
    x: float = 0.0
    y: float = 0.0


@dataclass
class Calendar:
    total: int
    weeks: int
    days: list
    username: str

    @property
    def active(self):
        return [d for d in self.days if d.count > 0]


def fetch_payload(login: str, token: str, retries: int = 4) -> dict:
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "ai-contribution-hunter",
    }
    last = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            if payload.get("errors"):
                msgs = "; ".join(str(e.get("message")) for e in payload["errors"])
                raise GeneratorError(f"GraphQL error: {msgs}")
            return payload
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403, 404, 422):
                raise GeneratorError(f"GitHub API rejected the request (HTTP {exc.code}).") from exc
            last = exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
        if attempt < retries:
            time.sleep(2 ** attempt)
    raise GeneratorError(f"GitHub API unreachable after {retries} attempts: {last}")


def parse_calendar(payload: dict, username: str) -> Calendar:
    try:
        cal = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        weeks = cal["weeks"]
        total = int(cal["totalContributions"])
    except (KeyError, TypeError) as exc:
        raise GeneratorError("Unexpected API response: contribution calendar missing "
                             "(does the user exist?)") from exc
    days = []
    for col, week in enumerate(weeks):
        for d in week["contributionDays"]:
            count = int(d["contributionCount"])
            level = LEVEL_ENUM.get(d["contributionLevel"], 0)
            if count > 0 and level == 0:
                level = 1
            if count == 0:
                level = 0
            days.append(Day(col, int(d["weekday"]), d["date"], count, level))
    return Calendar(total, len(weeks), days, username)


def validate_calendar(cal: Calendar) -> None:
    if not cal.days or not (40 <= cal.weeks <= 54):
        raise GeneratorError(f"Implausible calendar: {cal.weeks} weeks, {len(cal.days)} days")
    if sum(d.count for d in cal.days) != cal.total:
        raise GeneratorError("Sum of daily counts does not match totalContributions")
    seen = set()
    prev = None
    for d in cal.days:
        if not 0 <= d.row <= 6 or (d.col, d.row) in seen:
            raise GeneratorError(f"Bad cell position at {d.date}")
        seen.add((d.col, d.row))
        cur = dt.date.fromisoformat(d.date)
        if prev is not None and (cur - prev).days != 1:
            raise GeneratorError(f"Calendar dates are not contiguous near {d.date}")
        prev = cur


def demo_calendar(username: str) -> Calendar:
    """Deterministic SAMPLE calendar - only used for --demo previews."""
    rnd = random.Random(7)
    end = dt.date(2026, 12, 11)
    start = end - dt.timedelta(days=52 * 7 + (end.weekday() + 1) % 7)
    raw, d = [], start
    while d <= end:
        heat = 0.55 + 0.4 * math.sin(d.toordinal() / 23.0)
        busy = rnd.random() < heat * (0.35 if d.weekday() >= 5 else 0.8)
        raw.append((d, rnd.choice([1, 1, 2, 3, 4, 6, 9, 14]) if busy else 0))
        d += dt.timedelta(days=1)
    nz = sorted(c for _, c in raw if c)
    q = [nz[len(nz) * k // 4] for k in (1, 2, 3)]
    weeks, week = [], []
    for d, c in raw:
        lvl = 0 if c == 0 else 1 + sum(c > t for t in q)
        name = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"][min(lvl, 4)]
        week.append({"date": d.isoformat(), "contributionCount": c, "contributionLevel": name,
                     "weekday": (d.weekday() + 1) % 7})
        if (d.weekday() + 1) % 7 == 6:
            weeks.append({"contributionDays": week})
            week = []
    if week:
        weeks.append({"contributionDays": week})
    payload = {"data": {"user": {"contributionsCollection": {"contributionCalendar": {
        "totalContributions": sum(c for _, c in raw), "weeks": weeks}}}}}
    return parse_calendar(payload, username)


# --------------------------------------------------------------------------- #
# SMIL helpers
# --------------------------------------------------------------------------- #
EPS = 1e-3
EASES = {"L": None, "S": ".42 0 .58 1", "O": ".15 .8 .3 1", "I": ".6 0 .9 .5", "M": ".5 0 .15 1"}


def num(v: float, nd: int = 1) -> str:
    s = f"{v:.{nd}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def xy(x: float, y: float) -> str:
    return f"{num(x)} {num(y)}"


def _norm_times(times, T):
    out = []
    for t in times:
        t = min(max(t, 0.0), T)
        if out and t < out[-1] + EPS:
            t = out[-1] + EPS
        out.append(t)
    if out[-1] > T:
        out[-1] = T
        for i in range(len(out) - 2, -1, -1):
            if out[i] > out[i + 1] - EPS:
                out[i] = out[i + 1] - EPS
    out[0] = 0.0
    return out


def kf(attr, frames, T, tag="animate", ttype=None, discrete=False):
    """Build one keyframed SMIL element. frames: (t, value[, ease]); ease applies
    to the interval *after* the frame. The timeline always spans 0..T."""
    fr = []
    for f in frames:
        fr.append((f[0], str(f[1]), f[2] if len(f) > 2 else "L"))
    fr.sort(key=lambda f: f[0])
    if not fr:
        raise GeneratorError(f"empty timeline for {attr}")
    if fr[0][0] > 1e-9:
        fr.insert(0, (0.0, fr[0][1], "L"))
    if fr[-1][0] < T - 1e-9:
        fr.append((T, fr[-1][1], "L"))
    times = _norm_times([f[0] for f in fr], T)
    kt = ";".join(num(t / T, 6) for t in times)
    vals = ";".join(f[1] for f in fr)
    a = f'<{tag} attributeName="{attr}"'
    if ttype:
        a += f' type="{ttype}"'
    a += f' dur="{num(T, 3)}s" repeatCount="indefinite" keyTimes="{kt}" values="{vals}"'
    if discrete:
        a += ' calcMode="discrete"'
    elif any(f[2] != "L" for f in fr[:-1]):
        sp = ";".join(EASES[f[2]] or "0 0 1 1" for f in fr[:-1])
        a += f' calcMode="spline" keySplines="{sp}"'
    return a + "/>"


def loop(attr, values, dur, tag="animate", ttype=None, begin=None, times=None, ease=None):
    """Free-running (non cycle-locked) looping animation."""
    vals = values if isinstance(values, str) else ";".join(str(v) for v in values)
    n = vals.count(";") + 1
    a = f'<{tag} attributeName="{attr}"'
    if ttype:
        a += f' type="{ttype}"'
    a += f' dur="{dur}s" repeatCount="indefinite" values="{vals}"'
    if times:
        a += f' keyTimes="{times}"'
    if ease and n > 1:
        a += f' calcMode="spline" keySplines="{";".join([EASES[ease]] * (n - 1))}"'
    if begin is not None:
        a += f' begin="{begin}s"'
    return a + "/>"


def window(t_on, t_off, fade=0.2):
    return [(0, 0), (t_on, 0), (t_on + fade, 1), (t_off, 1), (t_off + fade, 0)]


def pool_channels(events, life, kmax=14):
    """Round-robin a shared effect over k channels so lifetimes never overlap."""
    n = len(events)
    if n == 0:
        return [], life
    k = kmax
    for cand in range(1, kmax + 1):
        if all(events[j + cand]["t"] - events[j]["t"] >= life for j in range(n - cand)):
            k = cand
            break
    else:
        gap = min(events[j + kmax]["t"] - events[j]["t"] for j in range(n - kmax)) if n > kmax else life
        life = min(life, gap * 0.95)
    return [[e for j, e in enumerate(events) if j % k == c] for c in range(k)], life


def ss(t, a, b):
    u = min(max((t - a) / (b - a), 0.0), 1.0) if b > a else 1.0
    return u * u * (3 - 2 * u)


# --------------------------------------------------------------------------- #
# Static art: defs, robot
# --------------------------------------------------------------------------- #
def make_defs() -> str:
    return f"""
<linearGradient id="metal" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f1f5fb"/><stop offset=".45" stop-color="#b4c0d3"/><stop offset="1" stop-color="#6c7b95"/></linearGradient>
<linearGradient id="metalDark" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#46536b"/><stop offset="1" stop-color="#171f30"/></linearGradient>
<linearGradient id="blueArmor" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5ea2ff"/><stop offset="1" stop-color="#1237a8"/></linearGradient>
<linearGradient id="packGrad" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#1b2540"/><stop offset=".5" stop-color="#34456b"/><stop offset="1" stop-color="#1b2540"/></linearGradient>
<radialGradient id="coreGrad"><stop offset="0" stop-color="#fff"/><stop offset=".35" stop-color="#8ff4ff"/><stop offset="1" stop-color="#0aa6d6"/></radialGradient>
<radialGradient id="halo"><stop offset="0" stop-color="{CYAN}" stop-opacity=".9"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></radialGradient>
<radialGradient id="eyeGrad"><stop offset="0" stop-color="#fff"/><stop offset=".4" stop-color="#8ff4ff"/><stop offset="1" stop-color="#18c5f2"/></radialGradient>
<radialGradient id="muzzle"><stop offset="0" stop-color="#fff"/><stop offset=".4" stop-color="#9ff"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></radialGradient>
<radialGradient id="hit"><stop offset="0" stop-color="#fff"/><stop offset=".35" stop-color="#b6fff0" stop-opacity=".9"/><stop offset="1" stop-color="#39d353" stop-opacity="0"/></radialGradient>
<radialGradient id="bgA" cx=".15" cy=".1" r=".7"><stop offset="0" stop-color="#2a1050" stop-opacity=".45"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
<radialGradient id="bgB" cx=".9" cy=".95" r=".7"><stop offset="0" stop-color="#06306b" stop-opacity=".5"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
<linearGradient id="titleGrad" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#f1f5fb"/><stop offset=".6" stop-color="#8ff4ff"/><stop offset="1" stop-color="#7aa7ff"/></linearGradient>
<linearGradient id="barGrad" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#2f7bff"/><stop offset=".6" stop-color="{CYAN}"/><stop offset="1" stop-color="#39d353"/></linearGradient>
<linearGradient id="enGrad" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{VIOLET}"/><stop offset="1" stop-color="{CYAN}"/></linearGradient>
<linearGradient id="sweepC" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset=".85" stop-color="{CYAN}" stop-opacity=".28"/><stop offset="1" stop-color="#fff" stop-opacity=".5"/></linearGradient>
<linearGradient id="sweepG" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#39d353" stop-opacity="0"/><stop offset=".85" stop-color="#39d353" stop-opacity=".3"/><stop offset="1" stop-color="#d6ffe0" stop-opacity=".6"/></linearGradient>
<linearGradient id="stream" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset=".7" stop-color="{CYAN}" stop-opacity=".35"/><stop offset="1" stop-color="#fff" stop-opacity=".6"/></linearGradient>
<linearGradient id="panel" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0b1426"/><stop offset="1" stop-color="#05080f"/></linearGradient>
<filter id="glow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="1.3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<filter id="glowS" x="-30%" y="-60%" width="160%" height="220%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<rect id="b" x="-6.5" y="-6.5" width="13" height="13" rx="2.5"/>
<rect id="c" width="13" height="13" rx="2.5" fill="{LEVEL_COLORS[0]}"/>
"""


def robot_markup(A: dict | None) -> str:
    """Robot in local coordinates (origin = torso centre). A=None -> static victory pose."""
    st = A is None
    A = A or {}
    g = A.get
    p = []
    # --- jetpack exhaust + flames (behind everything)
    for i, sx in enumerate((-8.5, 8.5)):
        beg = 0.0 if i == 0 else 0.09
        flame = "" if st else loop("transform", "1 1;1 1.4;1 .85;1 1.25;1 1", 0.26, "animateTransform", "scale", begin=beg)
        p.append(f'<g transform="translate({sx} 18)"><ellipse cx="0" cy="9" rx="6" ry="13" fill="{BLUE}" opacity=".22"/>'
                 f'<g>{flame}<path d="M-3.8 0Q-2.6 14 0 25Q2.6 14 3.8 0Z" fill="{BLUE}"/>'
                 f'<path d="M-2.1 0Q-1.2 8 0 15Q1.2 8 2.1 0Z" fill="#c7f3ff"/></g></g>')
        if not st:
            for k in range(3):
                dx = (k - 1) * 1.6
                b = round(k * 0.27 + beg, 2)
                p.append(f'<circle cx="{num(sx + dx)}" cy="22" r="2" fill="#7fb6ff" opacity="0">'
                         + loop("cy", "22;58", 0.8, begin=b) + loop("opacity", "0;.8;0", 0.8, begin=b)
                         + loop("r", "2.2;.4", 0.8, begin=b) + "</circle>")
    # --- jetpack body
    p.append('<rect x="-17" y="-13" width="34" height="27" rx="5" fill="url(#packGrad)" stroke="#27324a" stroke-width=".8"/>')
    for sx in (-8.5, 8.5):
        p.append(f'<path d="M{num(sx - 4.5)} 13L{num(sx + 4.5)} 13L{num(sx + 3.3)} 19L{num(sx - 3.3)} 19Z" fill="url(#metalDark)" stroke="#8fa0bd" stroke-width=".6"/>'
                 f'<rect x="{num(sx - 3.3)}" y="18" width="6.6" height="1.2" fill="{CYAN}"/>')
    # --- torso
    p.append('<path d="M-13-13Q0-16 13-13L16 3L10 17Q0 20-10 17L-16 3Z" fill="url(#metal)" stroke="#5b6b86" stroke-width=".8"/>'
             '<path d="M-13-13L-9-9L-11 3L-16 3Z" fill="url(#blueArmor)"/><path d="M13-13L9-9L11 3L16 3Z" fill="url(#blueArmor)"/>'
             '<path d="M-9-9L9-9L11 3L6 13L-6 13L-11 3Z" fill="#0d1628" stroke="#4a5a78" stroke-width=".7"/>'
             '<rect x="-6" y="14.5" width="12" height="4" rx="1.5" fill="url(#metalDark)"/>'
             '<rect x="-3.5" y="-17" width="7" height="5" fill="url(#metalDark)"/>')
    for k, vx in enumerate((-6, -1.5, 3)):
        led = "" if st else loop("opacity", "1;.25;1", 1.2, begin=round(k * 0.3, 2))
        p.append(f'<rect x="{vx}" y="9.4" width="3" height="1.5" rx=".6" fill="{CYAN}">{led}</rect>')
    # --- energy core
    ring = "" if st else loop("transform", "0;360", 4, "animateTransform", "rotate")
    pulse = "" if st else loop("r", "4.2;5.3;4.2", 1.1)
    halo = f'<circle r="11" fill="url(#halo)" opacity=".55">{g("halo", "")}</circle>'
    p.append(f'<g filter="url(#glow)">{halo}<circle r="7.6" fill="#050b16" stroke="#6c7b95" stroke-width="1.2"/>'
             f'<circle r="6.9" fill="none" stroke="{CYAN}" stroke-width="1" stroke-dasharray="3 2.3">{ring}</circle>'
             f'<circle r="4.6" fill="url(#coreGrad)">{pulse}</circle></g>')
    # --- shoulders + arms
    for side, tip in ((1, CYAN), (-1, VIOLET)):
        sx, sy = SHOULDER[0] * side, SHOULDER[1]
        key = "R" if side == 1 else "L"
        arm_anim = g("arm" + key, "")
        arm_open = (f'<g transform="rotate({-165 * side})">' if st else "<g>" + arm_anim)
        rec = g("rec" + key, "")
        muz = g("muz" + key, "")
        p.append(f'<circle cx="{sx}" cy="{sy}" r="6" fill="url(#metal)" stroke="#5b6b86" stroke-width=".8"/>'
                 f'<circle cx="{sx}" cy="{sy}" r="3" fill="#0b1220" stroke="{tip}" stroke-width=".6"/>'
                 f'<g transform="translate({sx} {sy})">{arm_open}'
                 f'<rect x="-2.8" y="1" width="5.6" height="9" rx="2.4" fill="url(#metal)" stroke="#5b6b86" stroke-width=".6"/>'
                 f'<circle cy="10.5" r="3.2" fill="#0b1220" stroke="#8fa0bd" stroke-width=".7"/>'
                 f'<g transform="translate(0 10.5)"><g>{rec}'
                 f'<rect x="-2.4" y="0" width="4.8" height="8" rx="2" fill="url(#blueArmor)"/>'
                 f'<rect x="-3.4" y="7" width="6.8" height="7" rx="1.6" fill="url(#metalDark)" stroke="{tip}" stroke-width=".5"/>'
                 f'<circle cy="14.2" r="1.7" fill="{tip}"/>'
                 f'<circle cy="15.5" r="6" fill="url(#muzzle)" opacity="0">{muz}</circle></g></g></g></g>')
    # --- head
    blink = "" if st else loop("transform", "1 1;1 1;1 .08;1 1;1 1;1 .08;1 1;1 1", 5.3, "animateTransform", "scale",
                               times="0;.78;.81;.84;.9;.93;.96;1")
    eye_ry = g("eye_ry", "")
    n_attr = ' opacity="0"' if st else ""
    eyes_n = f'<g{n_attr}>{g("eyesN", "")}' \
             f'<ellipse cx="-4.4" rx="2.7" ry="2.7" fill="url(#eyeGrad)">{eye_ry}</ellipse>' \
             f'<ellipse cx="4.4" rx="2.7" ry="2.7" fill="url(#eyeGrad)">{eye_ry}</ellipse></g>'
    eyes_h = f'<g opacity="{1 if st else 0}">{g("eyesH", "")}' \
             f'<path d="M-7 1.2Q-4.4-3 -1.8 1.2M1.8 1.2Q4.4-3 7 1.2" stroke="#8ff4ff" stroke-width="1.8" fill="none" stroke-linecap="round"/></g>'
    mouth_n = f'<path d="M-3-15.6H3" stroke="{CYAN}" stroke-width="1" stroke-linecap="round" opacity="{0 if st else .8}">{g("mouthN", "")}</path>'
    mouth_h = f'<path d="M-3.6-16.4Q0-13.4 3.6-16.4" stroke="{CYAN}" stroke-width="1.1" fill="none" stroke-linecap="round" opacity="{1 if st else 0}">{g("mouthH", "")}</path>'
    ant = "" if st else loop("opacity", "1;.2;1", 1.3)
    glint = "" if st else loop("x", "-12;22", 3.2, ease="S")
    p.append('<rect x="-15.5" y="-27" width="3" height="9" rx="1.2" fill="url(#metalDark)"/><rect x="12.5" y="-27" width="3" height="9" rx="1.2" fill="url(#metalDark)"/>'
             f'<circle cx="-14" cy="-24" r=".9" fill="{CYAN}"/><circle cx="14" cy="-24" r=".9" fill="{CYAN}"/>'
             '<path d="M8-32L9.6-39" stroke="#8fa0bd" stroke-width="1"/>'
             f'<circle cx="9.7" cy="-40" r="1.7" fill="{VIOLET}">{ant}</circle>'
             '<rect x="-12.5" y="-32" width="25" height="18" rx="6.5" fill="url(#metal)" stroke="#5b6b86" stroke-width=".8"/>'
             '<path d="M-9-32Q0-36 9-32L8-30L-8-30Z" fill="url(#blueArmor)"/>'
             f'<rect x="-10" y="-28" width="20" height="10.5" rx="4.5" fill="#050b14" stroke="{CYAN}" stroke-opacity=".6" stroke-width=".7"/>'
             f'<clipPath id="visorClip{"S" if st else "A"}"><rect x="-10" y="-28" width="20" height="10.5" rx="4.5"/></clipPath>'
             f'<g clip-path="url(#visorClip{"S" if st else "A"})"><rect x="-12" y="-28" width="4" height="10.5" fill="#fff" opacity=".13">{glint}</rect></g>'
             f'<g transform="translate(0 -23.4)" filter="url(#glow)"><g>{blink}{eyes_n}{eyes_h}</g></g>{mouth_n}{mouth_h}')
    return "".join(p)


# --------------------------------------------------------------------------- #
# Calendar helpers
# --------------------------------------------------------------------------- #
def order_targets(active):
    """Left-to-right, column by column, flipping vertical direction to stay adjacent."""
    cols: dict = {}
    for d in active:
        cols.setdefault(d.col, []).append(d)
    order, prev_row = [], None
    for c in sorted(cols):
        ds = sorted(cols[c], key=lambda d: d.row)
        if prev_row is not None and abs(ds[0].row - prev_row) > abs(ds[-1].row - prev_row):
            ds.reverse()
        order += ds
        prev_row = ds[-1].row
    return order


def calendar_stats(cal: Calendar) -> dict:
    act = sorted(d.date for d in cal.active)
    best = max((d.count for d in cal.days), default=0)
    longest = run = 0
    prev = None
    for s in act:
        cur = dt.date.fromisoformat(s)
        run = run + 1 if prev and (cur - prev).days == 1 else 1
        longest = max(longest, run)
        prev = cur
    return {"total": cal.total, "active": len(act), "best": best, "streak": longest,
            "first": cal.days[0].date, "last": cal.days[-1].date}


# --------------------------------------------------------------------------- #
# SVG assembly
# --------------------------------------------------------------------------- #
def build_svg(cal: Calendar, demo: bool = False) -> tuple[str, dict]:
    rnd = random.Random(2026)
    stats = calendar_stats(cal)
    weeks = cal.weeks
    grid_w = weeks * PITCH - (PITCH - CELL)
    grid_h = 7 * PITCH - (PITCH - CELL)
    x0 = round((W - grid_w) / 2)

    def cx(col): return x0 + col * PITCH + CELL / 2
    def cy(row): return GRID_Y + row * PITCH + CELL / 2

    for d in cal.days:
        d.x, d.y = cx(d.col), cy(d.row)
    targets = order_targets(cal.active)
    n = len(targets)
    tpos = [(d.x, d.y) for d in targets]

    # ----- mission planning -------------------------------------------------
    rob = [(tx + 20 * math.sin(i * 0.55), LANE_Y + 6 * math.sin(i * 0.37)) for i, (tx, ty) in enumerate(tpos)]
    land = (min(max((rob[0][0] if n else W / 2) - 70, 40), W - 40), float(LANE_Y))
    park = (land[0], -70.0)
    T0 = 3.6
    raw_tr, prev_r, prev_t = [], land, (land[0], LANE_Y + 30)
    for i in range(n):
        dist = math.dist(rob[i], prev_r)
        ret = math.dist(tpos[i], prev_t)
        raw_tr.append(0.07 + max(dist, ret * 0.5) / 800)
        prev_r, prev_t = rob[i], tpos[i]
    raw_dw = 0.09
    raw_total = sum(raw_tr) + n * raw_dw
    k = (min(max(raw_total, 14.0), 55.0) / raw_total) if n else 1.0
    s, a, dw, c = [], [], [], []
    t = T0
    for i in range(n):
        tr, d = raw_tr[i] * k, raw_dw * k
        s.append(t); a.append(t + tr); dw.append(d); c.append(t + tr + 0.3 * d)
        t += tr + d
    tH = t if n else T0 + 4.0
    V = (W / 2, 86.0)
    tV = tH + 1.2
    tX = tV + 3.6
    T = tX + 2.2
    tag_T = num(T, 3)

    def K(attr, frames, **kw):
        return kf(attr, frames, T, **kw)

    # flights: (t_start, t_end, from, to, ease)
    flights = [(0.9, 2.5, park, land, "M")]
    pp = land
    for i in range(n):
        flights.append((s[i], a[i], pp, rob[i], "M"))
        pp = rob[i]
    flights.append((tH, tV, pp, V, "S"))
    flights.append((tX, tX + 1.3, V, (V[0], -80.0), "I"))

    def robot_at(tt):
        pos = park
        for ts, te, pa, pb, _ in flights:
            if tt < ts:
                break
            u = ss(tt, ts, te)
            pos = (pa[0] + (pb[0] - pa[0]) * u, pa[1] + (pb[1] - pa[1]) * u)
        return pos

    pos_frames = [(0, xy(*park), "L")]
    for ts, te, pa, pb, ez in flights:
        pos_frames += [(ts, xy(*pa), ez), (te, xy(*pb), "L")]
    pos_frames.append((T, xy(*park), "L"))
    pos_anim = K("transform", pos_frames, tag="animateTransform", ttype="translate")

    tilt_frames = [(0, 0, "L")]
    for ts, te, pa, pb, _ in flights:
        dx = pb[0] - pa[0]
        if abs(dx) > 0.6:
            tilt_frames += [(ts, 0, "S"), (ts + 0.35 * (te - ts), num(max(-16, min(16, dx * 0.8))), "S"), (te, 0, "L")]
    tilt_anim = K("transform", tilt_frames, tag="animateTransform", ttype="rotate")

    # aiming geometry
    sh = (SHOULDER[0] * RS, SHOULDER[1] * RS)
    aim = {"R": [], "L": []}
    laser_d = {"R": [], "L": []}
    for i in range(n):
        for key, sgn in (("R", 1), ("L", -1)):
            sxw, syw = rob[i][0] + sh[0] * sgn, rob[i][1] + sh[1]
            vx, vy = tpos[i][0] - sxw, tpos[i][1] - syw
            ln = math.hypot(vx, vy) or 1.0
            aim[key].append(math.degrees(math.atan2(-vx, vy)))
            ox, oy = sxw + vx / ln * ARM_TIP * RS, syw + vy / ln * ARM_TIP * RS
            laser_d[key].append(f"M{num(ox)} {num(oy)}L{num(tpos[i][0])} {num(tpos[i][1])}")

    arm_anims = {}
    for key, sgn in (("R", 1), ("L", -1)):
        fr = [(0, 0, "L")]
        prev = 0.0
        for i in range(n):
            fr += [(s[i], num(prev), "S"), (a[i], num(aim[key][i]), "L")]
            prev = aim[key][i]
        vic = -165 * sgn
        fr += [(tH, num(prev), "S"), (tV, vic, "L"), (tX, vic, "S"), (tX + 0.7, 0, "L")]
        arm_anims["arm" + key] = K("transform", fr, tag="animateTransform", ttype="rotate")

    def pulse_frames(peak=1.0, hold=0.7):
        fr = []
        for i in range(n):
            fr += [(a[i], 0, "L"), (a[i] + 0.12 * dw[i], peak, "L"),
                   (a[i] + 0.7 * dw[i], num(peak * hold, 2), "L"), (a[i] + 0.96 * dw[i], 0, "L")]
        return fr or [(0, 0)]

    def recoil_frames():
        fr = []
        for i in range(n):
            fr += [(a[i], "0 0", "L"), (a[i] + 0.15 * dw[i], "0 -2.4", "L"), (a[i] + 0.9 * dw[i], "0 0", "L")]
        return fr or [(0, "0 0")]

    A = dict(arm_anims)
    for key in ("R", "L"):
        A["rec" + key] = K("transform", recoil_frames(), tag="animateTransform", ttype="translate")
        A["muz" + key] = K("opacity", pulse_frames(1.0, 0.8))

    # core halo
    halo_fr = [(0, .08, "L"), (2.0, .08, "S"), (2.8, .55, "L")]
    for i in range(n):
        gap = (c[i + 1] - c[i]) if i + 1 < n else 0.3
        halo_fr += [(c[i], 1, "O"), (c[i] + min(0.2, 0.85 * gap), .55, "L")]
    halo_fr += [(tV, 1, "S"), (tV + 0.6, .8, "L"), (tX, .8, "S"), (tX + 1.0, .55, "L"), (T - 0.4, .55, "S"), (T - 0.15, .08, "L")]
    A["halo"] = K("opacity", halo_fr)

    # expressions (cycle-locked)
    eyes_boot = [(0, .2, "L"), (2.3, .2, "S"), (2.75, 2.7, "L"), (T - 0.5, 2.7, "S"), (T - 0.2, .2, "L")]
    A["eye_ry"] = K("ry", eyes_boot)
    happy_on, happy_off = tV + 0.1, tX + 0.5
    A["eyesN"] = K("opacity", [(0, 1), (happy_on, 1), (happy_on + 0.1, 0), (happy_off, 0), (happy_off + 0.1, 1)])
    A["eyesH"] = K("opacity", [(0, 0), (happy_on, 0), (happy_on + 0.1, 1), (happy_off, 1), (happy_off + 0.1, 0)])
    A["mouthN"] = K("opacity", [(0, .8), (happy_on, .8), (happy_on + 0.1, 0), (happy_off, 0), (happy_off + 0.1, .8)])
    A["mouthH"] = K("opacity", [(0, 0), (happy_on, 0), (happy_on + 0.1, 1), (happy_off, 1), (happy_off + 0.1, 0)])
    robot_live = robot_markup(A)
    robot_static = robot_markup(None)

    # ----- combo / progress series -----------------------------------------
    streak, cum, cum_c = [], [], []
    run, tot = 0, 0
    for i in range(n):
        run = run + 1 if i and math.dist(tpos[i], tpos[i - 1]) <= 24 else 1
        streak.append(run)
        tot += targets[i].count
        cum_c.append(tot)
    prog = [(i + 1) / n for i in range(n)]
    reset_t = tX + 0.5

    # ----- reels --------------------------------------------------------------
    defs_extra = []

    def reel(uid, x, y, fs, digits, series, fill, extra_attr=""):
        adv, lh = fs * 0.62, fs * 1.25
        defs_extra.append(f'<clipPath id="{uid}"><rect x="-1" y="{num(-fs * .82)}" width="{num(adv * digits + 2)}" height="{num(fs * 1.06)}"/></clipPath>')
        cols = []
        for dgt in range(digits):
            div = 10 ** (digits - 1 - dgt)
            fr, last = [], None
            for tt, v in series:
                dv = (int(v) // div) % 10
                if dv != last:
                    fr.append((tt, f"0 {num(-dv * lh)}"))
                    last = dv
            strip = "".join(f'<text y="{num(q * lh)}" font-size="{fs}" fill="{fill}">{q}</text>' for q in range(10))
            an = K("transform", fr, tag="animateTransform", ttype="translate", discrete=True) if fr else ""
            cols.append(f'<g transform="translate({num(dgt * adv)} 0)"><g>{an}{strip}</g></g>')
        return (f'<g transform="translate({x} {y})" clip-path="url(#{uid})" font-family="{MONO}" font-weight="700" {extra_attr}>'
                + "".join(cols) + "</g>")

    contrib_series = [(0, 0)] + [(c[i], cum_c[i]) for i in range(n)] + [(reset_t, 0)]
    block_series = [(0, 0)] + [(c[i], i + 1) for i in range(n)] + [(reset_t, 0)]
    combo_series = [(0, 0)] + [(c[i], min(streak[i], 99)) for i in range(n)] + [(reset_t, 0)]
    d_total = max(3, len(str(cal.total)))
    d_blocks = max(2, len(str(n)))

    # ----- static chrome ------------------------------------------------------
    def tx(x, y, text, fs, fill, anchor="start", weight="400", ls=0, extra=""):
        return (f'<text x="{x}" y="{y}" font-size="{fs}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}" '
                f'letter-spacing="{ls}" font-family="{MONO}" {extra}>{text}</text>')

    def panel(x, y, w, h, title):
        return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="url(#panel)" fill-opacity=".92" stroke="{CYAN}" stroke-opacity=".28"/>'
                f'<path d="M{x + 10} {y}H{x + w - 10}" stroke="{CYAN}" stroke-width="1.4" stroke-dasharray="6 10" opacity=".8">'
                + loop("stroke-dashoffset", "0;-32", 1.4) + "</path>"
                + tx(x + 14, y + 14, title, 7.5, "#6c7b95", ls=1.5))

    months = []
    last_m = None
    col_dates = {}
    for d in cal.days:
        col_dates.setdefault(d.col, d.date)
    for col in range(weeks):
        dtm = dt.date.fromisoformat(col_dates[col])
        if (dtm.month != last_m) and (not months or col - months[-1][0] >= 3):
            months.append((col, dtm.strftime("%b").upper()))
        last_m = dtm.month

    def chrome_top():
        out = [tx(40, 36, "AI CONTRIBUTION HUNTER", 20, "url(#titleGrad)", weight="700", ls=4),
               tx(40, 54, f"@{cal.username} // AUTONOMOUS COMMIT RETRIEVAL UNIT // {stats['first']} → {stats['last']}", 8.5, "#6c7b95", ls=1)]
        boxes = [("TOTAL", f"{stats['total']:,}"), ("ACTIVE DAYS", f"{stats['active']:,}"),
                 ("BEST DAY", f"{stats['best']:,}"), ("LONGEST STREAK", f"{stats['streak']:,}")]
        for i, (lab, val) in enumerate(boxes):
            bx = 536 + i * 110
            out.append(f'<rect x="{bx}" y="16" width="104" height="44" rx="6" fill="url(#panel)" stroke="{CYAN}" stroke-opacity=".25"/>')
            out.append(tx(bx + 10, 30, lab, 7, "#6c7b95", ls=1.2))
            out.append(tx(bx + 10, 51, val, 17, "#e6f1ff", weight="700"))
        if demo:
            out.append(tx(W - 40, 76, "SAMPLE DATA PREVIEW", 7.5, RED, "end", ls=1.5))
        return "".join(out)

    def chrome_grid():
        out = [f'<path d="M{x0 - 8} {GRID_Y - 6}V{GRID_Y - 12}H{x0 - 2}M{x0 + grid_w + 8} {GRID_Y - 6}V{GRID_Y - 12}H{x0 + grid_w + 2}'
               f'M{x0 - 8} {GRID_Y + grid_h + 6}V{GRID_Y + grid_h + 12}H{x0 - 2}M{x0 + grid_w + 8} {GRID_Y + grid_h + 6}V{GRID_Y + grid_h + 12}H{x0 + grid_w + 2}" '
               f'stroke="{CYAN}" stroke-opacity=".5" fill="none"/>']
        out.append("".join(f'<use href="#c" x="{x0 + d.col * PITCH}" y="{GRID_Y + d.row * PITCH}"/>' for d in cal.days))
        for col, label in months:
            out.append(tx(x0 + col * PITCH, GRID_Y + grid_h + 25, label, 8, "#6c7b95"))
        for row, label in ((1, "MON"), (3, "WED"), (5, "FRI")):
            out.append(tx(x0 - 14, GRID_Y + row * PITCH + 10, label, 6.5, "#55627a", "end"))
        return "".join(out)

    def chrome_bottom(final: bool):
        out = [panel(40, 300, 300, 112, "CONTRIBUTIONS COLLECTED"), panel(360, 300, 280, 112, "CORE ENERGY // STATUS"),
               panel(660, 300, 300, 112, "RADAR // SECTOR SCAN")]
        out.append(tx(56, 374, "TARGETS", 8, "#6c7b95", ls=1.2))
        out.append(f'<rect x="56" y="388" width="268" height="7" rx="3.5" fill="#0b1220" stroke="#25324d" stroke-width=".6"/>')
        out.append(f'<rect x="376" y="322" width="248" height="9" rx="4.5" fill="#0b1220" stroke="#25324d" stroke-width=".6"/>')
        out.append(tx(56 + d_total * 18.6 + 8, 351, f"/ {cal.total:,}", 12, "#6c7b95", weight="700"))
        out.append(tx(110 + d_blocks * 8.1 + 6, 374, f"/ {n}", 10, "#6c7b95", weight="700"))
        for i, lv in enumerate(range(5)):
            out.append(f'<rect x="{800 + i * 15}" y="348" width="11" height="11" rx="2.5" fill="{LEVEL_COLORS[lv]}"/>')
        out.append(tx(790, 343, "LESS", 7, "#6c7b95")); out.append(tx(884, 343, "MORE", 7, "#6c7b95", "end"))
        out.append(tx(790, 380, "UNIT HUNTER-01", 8, "#8fa0bd", ls=1))
        out.append(f'<circle cx="794" cy="393" r="2.4" fill="#39d353">{"" if final else loop("opacity", "1;.2;1", 1.6)}</circle>')
        out.append(tx(802, 396, "SYSTEMS NOMINAL", 7.5, "#39d353", ls=1))
        return "".join(out)

    # ----- background ---------------------------------------------------------
    bg = [f'<rect width="{W}" height="{H}" fill="#000"/><rect width="{W}" height="{H}" fill="url(#bgA)"/><rect width="{W}" height="{H}" fill="url(#bgB)"/>']
    stars = []
    for _ in range(46):
        stars.append(f'<circle class="st" cx="{rnd.randint(4, W - 4)}" cy="{rnd.randint(4, H - 4)}" r="{num(rnd.uniform(.4, 1.1), 2)}" '
                     f'fill="{rnd.choice(["#fff", "#bfe9ff", "#d9c2ff"])}" style="animation-duration:{num(rnd.uniform(2.5, 6), 1)}s;animation-delay:-{num(rnd.uniform(0, 6), 1)}s"/>')
    drift = []
    for _ in range(18):
        x, y = rnd.randint(10, W - 10), rnd.randint(120, H)
        d = rnd.uniform(9, 17)
        col = rnd.choice([CYAN, VIOLET, "#7aa7ff"])
        drift.append(f'<circle cx="{x}" cy="{y}" r="{num(rnd.uniform(.8, 1.7), 1)}" fill="{col}" opacity="0">'
                     + loop("transform", "0 0;0 -90", num(d, 1), "animateTransform", "translate", begin=-round(rnd.uniform(0, d), 1))
                     + loop("opacity", "0;.55;0", num(d, 1), begin=-round(rnd.uniform(0, d), 1)) + "</circle>")
    # (opacity/transform use different negative begins on purpose: gives organic drift)
    streams = []
    for _ in range(7):
        x = rnd.randint(8, W - 8)
        d = rnd.uniform(6, 11)
        streams.append(f'<rect x="{x}" y="-50" width="1" height="46" fill="url(#stream)" opacity=".5">'
                       + loop("transform", f"0 0;0 {H + 60}", num(d, 1), "animateTransform", "translate", begin=-round(rnd.uniform(0, d), 1)) + "</rect>")

    # ----- grid blocks --------------------------------------------------------
    rebuild_span = 1.25
    blocks = []
    for i, d in enumerate(targets):
        r_t = tX - 0.1 + rebuild_span * (d.col / max(1, weeks - 1)) + 0.012 * d.row
        fr = [(0, 1, "L"), (c[i] - 0.08, 1, "L"), (c[i], 1.35, "L"), (c[i] + 0.14, 0, "L"), (r_t, 0, "L"), (r_t + 0.45, 1, "L")]
        an = K("transform", fr, tag="animateTransform", ttype="scale")
        stroke = ' stroke="#b8ffc7" stroke-width=".9"' if d.level == 4 else ""
        blocks.append(f'<g class="k" data-c="{d.count}" transform="translate({num(d.x)} {num(d.y)})"><g>{an}'
                      f'<use href="#b" fill="{LEVEL_COLORS[d.level]}"{stroke}/></g></g>')

    # ----- shared effects -----------------------------------------------------
    def burst_channels():
        evs = [{"t": c[i], "x": tpos[i][0], "y": tpos[i][1], "color": SPARK_COLORS[targets[i].level]} for i in range(n)]
        chans, life = pool_channels(evs, 0.34)
        shards = "".join(
            f"M{num(math.cos(q * 0.628) * (5 + q % 3 * 2.2), 1)} {num(math.sin(q * 0.628) * (5 + q % 3 * 2.2), 1)}h1.8v1.8h-1.8z" for q in range(10))
        lines = "".join(
            f"M{num(math.cos(q * 1.047 + .3) * 3, 1)} {num(math.sin(q * 1.047 + .3) * 3, 1)}L{num(math.cos(q * 1.047 + .3) * 8.5, 1)} {num(math.sin(q * 1.047 + .3) * 8.5, 1)}" for q in range(6))
        out = []
        for ch in chans:
            posf = [(e["t"] - 0.01, xy(e["x"], e["y"])) for e in ch]
            scf, opf, colf = [], [], []
            for e in ch:
                t0 = e["t"]
                scf += [(t0, .2, "O"), (t0 + life, 2.6, "L"), (t0 + life + 0.005, .2, "L")]
                opf += [(t0, 1, "L"), (t0 + life * .25, .9, "L"), (t0 + life, 0, "L"), (t0 + life + 0.005, 0, "L")]
                colf.append((t0 - 0.01, e["color"]))
            out.append(f'<g>{K("transform", posf, tag="animateTransform", ttype="translate", discrete=True)}'
                       f'<g opacity="0">{K("transform", scf, tag="animateTransform", ttype="scale")}{K("opacity", opf)}'
                       f'<circle r="5" fill="url(#hit)"/><circle r="4" fill="none" stroke="#fff" stroke-width=".9"/>'
                       f'<path d="{lines}" stroke="#fff" stroke-width=".8" stroke-linecap="round" fill="none"/>'
                       f'<path d="{shards}" fill="#39d353">{K("fill", colf, discrete=True)}</path></g></g>')
        return "".join(out)

    def nova_channels():
        evs = [{"t": c[i], "x": tpos[i][0], "y": tpos[i][1]} for i in range(n) if targets[i].level >= 3]
        chans, life = pool_channels(evs, 0.55)
        flare = "M0-9L1.6-1.6L9 0L1.6 1.6L0 9L-1.6 1.6L-9 0L-1.6-1.6Z"
        out = []
        for ch in chans:
            posf = [(e["t"] - 0.01, xy(e["x"], e["y"])) for e in ch]
            scf, opf = [], []
            for e in ch:
                t0 = e["t"]
                scf += [(t0, .3, "O"), (t0 + life, 2.6, "L"), (t0 + life + 0.005, .3, "L")]
                opf += [(t0, 1, "L"), (t0 + life * .3, .7, "L"), (t0 + life, 0, "L"), (t0 + life + 0.005, 0, "L")]
            out.append(f'<g>{K("transform", posf, tag="animateTransform", ttype="translate", discrete=True)}'
                       f'<g opacity="0">{K("transform", scf, tag="animateTransform", ttype="scale")}{K("opacity", opf)}'
                       f'<circle r="6" fill="none" stroke="#39d353" stroke-width="1.5"/><circle r="3.4" fill="none" stroke="#fff" stroke-width=".8"/>'
                       f'<path d="{flare}" fill="#d9ffe3"/></g></g>')
        return "".join(out)

    def orb_channels():
        fl = 0.24
        evs = [{"t": c[i], "x": tpos[i][0], "y": tpos[i][1]} for i in range(n)]
        chans, fl = pool_channels(evs, fl)
        out = []
        for ch in chans:
            trf, opf = [], []
            for e in ch:
                t0 = e["t"]
                cp = robot_at(t0 + fl)
                trf += [(t0, xy(e["x"], e["y"]), "I"), (t0 + fl, xy(*cp), "L")]
                opf += [(t0, 0, "L"), (t0 + 0.02, 1, "L"), (t0 + fl - 0.03, 1, "L"), (t0 + fl, 0, "L")]
            out.append(f'<g opacity="0">{K("transform", trf, tag="animateTransform", ttype="translate")}{K("opacity", opf)}'
                       f'<circle r="5.5" fill="{CYAN}" opacity=".3"/><circle r="2.3" fill="#fff"/>'
                       f'<circle cx="-3" cy="2" r="1.3" fill="{VIOLET}"/><circle cx="2.5" cy="-2.5" r="1.1" fill="#8ff4ff"/></g>')
        return "".join(out)

    def combo_popups():
        evs = [{"t": c[i], "x": rob[i][0], "y": rob[i][1] - 44} for i in range(n) if streak[i] % 5 == 0 and streak[i] >= 5]
        chans, life = pool_channels(evs, 0.9, kmax=4)
        out = []
        for ch in chans:
            trf, opf = [], []
            for e in ch:
                t0 = e["t"]
                trf += [(t0, xy(e["x"], e["y"]), "O"), (t0 + life, xy(e["x"], e["y"] - 20), "L"), (t0 + life + 0.005, xy(e["x"], e["y"]), "L")]
                opf += [(t0, 0, "L"), (t0 + 0.1, 1, "L"), (t0 + life * .7, 1, "L"), (t0 + life, 0, "L")]
            out.append(f'<g opacity="0">{K("transform", trf, tag="animateTransform", ttype="translate")}{K("opacity", opf)}'
                       + tx(0, 0, "COMBO!", 11, "#f1e4ff", "middle", "700", 2, f'stroke="{VIOLET}" stroke-width=".6" filter="url(#glow)"') + "</g>")
        return "".join(out)

    # lasers, crosshair, impact
    laser_parts = []
    for key, col in (("R", CYAN), ("L", VIOLET)):
        fr = [(0, "M0 0L0 0")] + [(s[i], laser_d[key][i]) for i in range(n)]
        dan = K("d", fr, discrete=True)
        op = K("opacity", pulse_frames(1.0, 0.75))
        laser_parts.append(f'<path fill="none" stroke="{col}" stroke-width="4.2" stroke-linecap="round" opacity="0">{dan}{op}</path>'
                           f'<path fill="none" stroke="#fff" stroke-width="1.2" stroke-linecap="round" opacity="0">{dan}{op}</path>')
    hit_pos = K("transform", [(0, "0 0")] + [(s[i], xy(*tpos[i])) for i in range(n)], tag="animateTransform", ttype="translate", discrete=True)
    impact = f'<g>{hit_pos}<circle r="9" fill="url(#hit)" opacity="0">{K("opacity", pulse_frames(1.0, 0.8))}</circle></g>'

    ch_pos = K("transform", [(0, "0 0")] + [(s[i], xy(*tpos[i])) for i in range(n)], tag="animateTransform", ttype="translate", discrete=True)
    ch_sc = []
    for i in range(n):
        ch_sc += [(s[i] - 0.002, 1, "L"), (s[i], 1.9, "O"), (s[i] + 0.7 * (a[i] - s[i]) + 0.01, 1, "L")]
    ch_sc = ch_sc or [(0, 1)]
    ch_op = K("opacity", [(0, 0), (T0 - 0.3, 0), (T0, 1), (max(tH, T0), 1), (max(tH, T0) + 0.15, 0)])
    crosshair = (f'<g opacity="0">{ch_op}<g>{ch_pos}<g>{K("transform", ch_sc, tag="animateTransform", ttype="scale")}'
                 f'<g>{loop("transform", "0;360", 3, "animateTransform", "rotate")}'
                 f'<circle r="10.5" fill="none" stroke="{RED}" stroke-width="1" stroke-dasharray="4 3.4"/></g>'
                 f'<path d="M-13-6V-13H-6M13-6V-13H6M-13 6V13H-6M13 6V13H6" stroke="{RED}" stroke-width="1.3" fill="none"/>'
                 f'<circle r="1.3" fill="#fff"/></g></g></g>')

    # robot ghosts (after-image trail)
    ghosts = "".join(
        f'<g>{pos_anim.replace("<animateTransform ", "<animateTransform begin=" + chr(34) + "-" + str(b) + "s" + chr(34) + " ", 1)}'
        f'<ellipse cy="14" rx="{num(7 - gi * 1.5)}" ry="{num(9 - gi * 2)}" fill="{CYAN}" opacity="{num(.2 - gi * .05, 2)}"/></g>'
        for gi, b in enumerate((0.07, 0.14, 0.21)))

    # sweeps
    clip_grid = f'<clipPath id="gridClip"><rect x="{x0 - 4}" y="{GRID_Y - 4}" width="{grid_w + 8}" height="{grid_h + 8}"/></clipPath>'
    xa, xb = x0 - 100, x0 + grid_w + 10

    def sweep(t_a, t_b, grad):
        fr = [(0, xy(xa, 0)), (t_a, xy(xa, 0)), (t_b, xy(xb, 0))]
        return (f'<rect x="0" y="{GRID_Y - 4}" width="90" height="{grid_h + 8}" fill="url(#{grad})">'
                f'{K("transform", fr, tag="animateTransform", ttype="translate")}</rect>')

    ambient = (f'<rect x="0" y="{GRID_Y - 4}" width="70" height="{grid_h + 8}" fill="url(#sweepC)" opacity=".4">'
               + loop("transform", f"{x0 - 80} 0;{x0 + grid_w + 10} 0", 6.5, "animateTransform", "translate", begin=3.0) + "</rect>")
    sweeps = (f'<g clip-path="url(#gridClip)">{sweep(0.6, 2.6, "sweepC")}{sweep(tV - 0.2, tV + 1.8, "sweepG")}{ambient}</g>')

    # radar
    R_R = 42
    kx, ky = 0.0837, 0.2

    def rmap(x, y): return ((x - W / 2) * kx, (y - (GRID_Y + grid_h / 2)) * ky)

    rb = {lv: "" for lv in (1, 2, 3, 4)}
    for d in targets:
        rx_, ry_ = rmap(d.x, d.y)
        rb[d.level] += f"M{num(rx_ - .8)} {num(ry_ - .8)}h1.6v1.6h-1.6z"
    blip_paths = "".join(f'<path d="{rb[lv]}" fill="{SPARK_COLORS[lv]}"/>' for lv in (1, 2, 3, 4) if rb[lv])
    rem_fr = [(0, -60, "L")] + [(c[i], num(rmap(tpos[i][0], 0)[0] + 0.7), "L") for i in range(n)] + [(tH + 0.1, 60, "L"), (tX + 0.2, 60, "L"), (tX + 0.21, -60, "L")]
    rem_clip = f'<clipPath id="radarRemain"><rect x="-60" y="-60" width="200" height="120">{K("x", rem_fr, discrete=False)}</rect></clipPath>'
    rfr = [(0, xy(*rmap(*park)), "L")]
    for ts, te, pa, pb, ez in flights:
        rfr += [(ts, xy(*rmap(*pa)), ez), (te, xy(*rmap(*pb)), "L")]
    rfr.append((T, xy(*rmap(*park)), "L"))
    r_robot = K("transform", rfr, tag="animateTransform", ttype="translate")
    r_lock = K("transform", [(0, "0 0")] + [(s[i], xy(*rmap(*tpos[i]))) for i in range(n)], tag="animateTransform", ttype="translate", discrete=True)
    circ = 2 * math.pi * (R_R + 5)
    ring_fr = [(0, num(circ)), (T0, num(circ))] + [(c[i], num(circ * (1 - prog[i]))) for i in range(n)] + [(tX + 0.2, 0), (tX + 1.4, num(circ))]
    sweep_w = "".join(
        f'<path d="M0 0L{R_R} 0A{R_R} {R_R} 0 0 0 {num(R_R * math.cos(math.radians(12 * (q + 1))))} {num(-R_R * math.sin(math.radians(12 * (q + 1))))}Z" '
        f'fill="{CYAN}" opacity="{num(.34 - q * .11, 2)}" transform="rotate({-12 * q})"/>' for q in range(3))
    radar = (f'<g transform="translate(722 358)"><circle r="{R_R + 1}" fill="#04101c" stroke="{CYAN}" stroke-opacity=".5"/>'
             f'<circle r="{R_R + 5}" fill="none" stroke="#10243a" stroke-width="2.4"/>'
             f'<circle r="{R_R + 5}" fill="none" stroke="{CYAN}" stroke-width="2.4" stroke-linecap="round" stroke-dasharray="{num(circ)}" '
             f'stroke-dashoffset="{num(circ)}" transform="rotate(-90)">{K("stroke-dashoffset", ring_fr)}</circle>'
             f'<circle r="28" fill="none" stroke="{CYAN}" stroke-opacity=".25"/><circle r="14" fill="none" stroke="{CYAN}" stroke-opacity=".25"/>'
             f'<path d="M-{R_R} 0H{R_R}M0-{R_R}V{R_R}" stroke="{CYAN}" stroke-opacity=".2"/>{rem_clip}'
             f'<g clip-path="url(#radarClip)"><g clip-path="url(#radarRemain)">{blip_paths}</g>'
             f'<g>{loop("transform", "0;360", 3.4, "animateTransform", "rotate")}{sweep_w}<path d="M0 0H{R_R}" stroke="#bff" stroke-width="1"/></g>'
             f'<circle r="3" fill="none" stroke="{CYAN}" opacity="0">{loop("r", f"3;{R_R}", 2.4)}{loop("opacity", ".6;0", 2.4)}</circle>'
             f'<g>{r_lock}<circle r="2" fill="none" stroke="{RED}" stroke-width="1"><animate attributeName="r" values="2;4;2" dur=".8s" repeatCount="indefinite"/></circle></g>'
             f'<g>{r_robot}<circle r="2.2" fill="#fff"/><circle r="4.5" fill="{CYAN}" opacity=".35"/></g></g></g>')
    defs_extra.append(f'<clipPath id="radarClip"><circle r="{R_R}"/></clipPath>')

    # HUD dynamic bits
    prog_fr = [(0, 0), (T0 - 0.2, 0)] + [(c[i], num(268 * prog[i], 2)) for i in range(n)] + [(tH + 0.05, 268), (tX + 0.2, 268), (tX + 1.3, 0)]
    en_fr = [(0, 0), (1.6, 0, "S"), (2.8, num(248 * .15, 1), "L")] + [(c[i], num(248 * (.15 + .85 * prog[i]), 1)) for i in range(n)]
    en_fr += [(tH + 0.05, 248), (tX + 0.2, 248, "S"), (tX + 1.6, 0, "L")]
    combo_vis, lastv = [], None
    for tt, v in [(0, 0)] + [(c[i], streak[i]) for i in range(n)] + [(reset_t, 0)]:
        vis = 1 if v >= 2 else 0
        if vis != lastv:
            combo_vis.append((tt, vis)); lastv = vis
    shimmer = (f'<rect x="376" y="322" width="40" height="9" rx="4.5" fill="#fff" opacity=".22" clip-path="url(#enClip)">'
               + loop("transform", "-40 0;250 0", 1.8, "animateTransform", "translate") + "</rect>")
    defs_extra.append('<clipPath id="enClip"><rect x="376" y="322" width="248" height="9" rx="4.5"/></clipPath>')
    status_mid = 500
    GLOWS_ATTR = 'filter="url(#glowS)"'
    status = (
        f'<g opacity="0">{K("opacity", window(0.4, T0 - 0.1))}{tx(status_mid, 362, "SYSTEM BOOT", 15, CYAN, "middle", "700", 3)}</g>'
        f'<g opacity="0">{K("opacity", window(T0, tH))}{tx(status_mid, 362, "HUNTING", 15, "#e6f1ff", "middle", "700", 4)}</g>'
        f'<g opacity="0">{K("opacity", window(tV - 0.4, tX + 0.2, 0.3))}{tx(status_mid, 362, "MISSION COMPLETE", 17, "#8fffb0", "middle", "700", 3, GLOWS_ATTR)}'
        f'{tx(status_mid, 378, f"SECTOR CLEARED // {n}/{n} TARGETS // 100%", 7.5, "#8fa0bd", "middle", ls=1)}</g>'
        f'<g opacity="0">{K("opacity", window(tX + 0.5, T - 0.3))}{tx(status_mid, 362, "REBOOTING", 15, VIOLET, "middle", "700", 4)}</g>')
    boot = "".join(
        f'<g opacity="0">{K("opacity", window(t_on, T0 - 0.1, 0.25))}{tx(400, y, text, 8.5, CYAN, ls=1)}</g>'
        for t_on, y, text in ((0.9, 72, "> INIT CORE REACTOR ........ OK"), (1.3, 84, "> LINK GITHUB GRAPHQL ....... OK"),
                              (1.7, 96, f"> CALENDAR {weeks} WEEKS x 7 DAYS ... OK"), (2.1, 108, f"> {n} TARGETS ACQUIRED")))
    combo_hud = (f'<g opacity="0">{K("opacity", combo_vis, discrete=True)}{tx(376, 396, "COMBO ×", 10, VIOLET, ls=1.5, weight="700")}'
                 + reel("rcC", 436, 397, 15, 2, combo_series, "#e9d5ff") + "</g>")

    # victory
    fire = []
    pal = [CYAN, VIOLET, "#39d353", "#fff", BLUE, "#ff7ad9", "#ffd166"]
    jj = 0
    ft = tV + 0.2
    while ft < tX - 0.3 and jj < 9:
        fx, fy = rnd.randint(120, 880), rnd.randint(40, 125)
        col = pal[jj % len(pal)]
        rays = "".join(f"M{num(math.cos(q * .449) * 5)} {num(math.sin(q * .449) * 5)}L{num(math.cos(q * .449) * (11 + q % 2 * 5))} {num(math.sin(q * .449) * (11 + q % 2 * 5))}" for q in range(14))
        fire.append(f'<g transform="translate({fx} {fy})"><g opacity="0">'
                    f'{K("transform", [(0, .1), (ft, .1, "O"), (ft + .9, 1.5, "L")], tag="animateTransform", ttype="scale")}'
                    f'{K("opacity", [(0, 0), (ft, 0), (ft + .05, 1), (ft + .9, 0)])}'
                    f'<path d="{rays}" stroke="{col}" stroke-width="1.6" stroke-linecap="round" fill="none"/><circle r="2.4" fill="{col}"/></g></g>')
        ft += 0.38
        jj += 1
    vic_rings = "".join(
        f'<g transform="translate({xy(*V)})"><circle r="10" fill="none" stroke="{CYAN}" stroke-width="2" opacity="0">'
        f'{K("transform", [(0, .2), (tV + o, .2, "O"), (tV + o + 1.1, 7, "L")], tag="animateTransform", ttype="scale")}'
        f'{K("opacity", [(0, 0), (tV + o, 0), (tV + o + .05, .8), (tV + o + 1.1, 0)])}</circle></g>' for o in (0.0, 0.5))
    land_ring = (f'<g transform="translate({xy(*land)})"><circle r="10" fill="none" stroke="{CYAN}" stroke-width="2" opacity="0">'
                 f'{K("transform", [(0, .2), (2.4, .2, "O"), (3.1, 6, "L")], tag="animateTransform", ttype="scale")}'
                 f'{K("opacity", [(0, 0), (2.4, 0), (2.45, .8), (3.1, 0)])}</circle></g>')

    # fades
    top_fade = K("opacity", [(0, 0), (0.6, 0), (1.6, 1)])
    bot_fade = K("opacity", [(0, 0), (1.2, 0), (2.4, 1)])
    blackout = K("opacity", [(0, 1, "S"), (0.9, 0), (T - 0.45, 0, "S"), (T, 1)])

    # ----- static poster for prefers-reduced-motion --------------------------------
    poster_blocks = "".join(f'<use href="#b" x="{num(d.x)}" y="{num(d.y)}" fill="{LEVEL_COLORS[d.level]}"/>' for d in targets)
    poster = (f'<g class="poster"><rect width="{W}" height="{H}" fill="#000"/><rect width="{W}" height="{H}" fill="url(#bgA)"/><rect width="{W}" height="{H}" fill="url(#bgB)"/>'
              f'{chrome_top()}{chrome_grid()}{poster_blocks}{chrome_bottom(True)}'
              f'<g transform="translate({xy(*V)}) scale({RS})">{robot_static}</g>'
              + tx(56, 351, f"{cal.total:,}", 30, CYAN, weight="700")
              + tx(110, 374, f"{n}", 13, CYAN, weight="700")
              + f'<rect x="56" y="388" width="268" height="7" rx="3.5" fill="url(#barGrad)"/><rect x="376" y="322" width="248" height="9" rx="4.5" fill="url(#enGrad)"/>'
              + tx(status_mid, 362, "MISSION COMPLETE", 17, "#8fffb0", "middle", "700", 3)
              + tx(status_mid, 378, f"SECTOR CLEARED // {n}/{n} TARGETS // 100%", 7.5, "#8fa0bd", "middle", ls=1)
              + f'<g transform="translate(722 358)"><circle r="{R_R + 1}" fill="#04101c" stroke="{CYAN}" stroke-opacity=".5"/><circle r="{R_R + 5}" fill="none" stroke="{CYAN}" stroke-width="2.4"/></g></g>')

    # ----- assemble -----------------------------------------------------------------
    style = (f"text{{font-family:{MONO}}}.st{{animation:tw 4s ease-in-out infinite}}"
             "@keyframes tw{0%,100%{opacity:.12}50%{opacity:1}}.poster{display:none}"
             "@media (prefers-reduced-motion:reduce){.live{display:none}.poster{display:inline}}")
    live = (
        f'<g class="live">{"".join(bg)}<g>{"".join(stars)}</g><g>{"".join(drift)}</g><g>{"".join(streams)}</g>'
        f'<g opacity="0">{top_fade}{chrome_top()}</g>'
        f'{chrome_grid()}<g>{"".join(blocks)}</g>{sweeps}{boot}'
        f'<g opacity="0">{bot_fade}{chrome_bottom(False)}'
        + reel("rcA", 56, 351, 30, d_total, contrib_series, CYAN)
        + reel("rcB", 110, 375, 13, d_blocks, block_series, "#e6f1ff")
        + f'<rect x="56" y="388" width="0" height="7" rx="3.5" fill="url(#barGrad)">{K("width", prog_fr)}</rect>'
        + f'<rect x="376" y="322" width="0" height="9" rx="4.5" fill="url(#enGrad)">{K("width", en_fr)}</rect>{shimmer}'
        + f'{status}{combo_hud}{radar}</g>'
        f'{burst_channels()}{nova_channels()}{orb_channels()}{"".join(fire)}'
        f'{"".join(laser_parts)}{impact}{crosshair}{land_ring}{vic_rings}'
        f'{ghosts}<g>{pos_anim}<g transform="scale({RS})"><g>'
        + loop("transform", "0 0;0 -2.2;0 0", 1.7, "animateTransform", "translate", ease="S")
        + f'<g>{tilt_anim}{robot_live}</g></g></g></g>'
        f'{combo_popups()}<rect width="{W}" height="{H}" fill="#000" opacity="1">{blackout}</rect></g>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
           f'aria-label="Animated robot collecting {n} active days from the GitHub contribution calendar of {cal.username}" '
           f'data-total="{cal.total}" data-active-days="{n}" data-duration="{tag_T}">'
           f'<title>AI Contribution Hunter - {cal.username}</title>'
           f'<desc>{cal.total} contributions across {n} active days between {stats["first"]} and {stats["last"]}.</desc>'
           f'<style>{style}</style><defs>{make_defs()}{clip_grid}{"".join(defs_extra)}</defs>'
           f'{live}{poster}</svg>')
    meta = {"duration": T, "targets": n, "total": cal.total, "hunt": (T0, tH), "stats": stats}
    return svg, meta


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def validate_svg(svg: str, cal: Calendar, meta: dict) -> None:
    if len(svg.encode()) > MAX_SVG_BYTES:
        raise GeneratorError(f"SVG too large: {len(svg.encode())} bytes")
    if re.search(r"<script|foreignObject|<iframe|javascript:|\bon[a-z]+\s*=", svg, re.I):
        raise GeneratorError("Forbidden active content in SVG")
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as exc:
        raise GeneratorError(f"SVG is not well-formed XML: {exc}") from exc
    ns = "{http://www.w3.org/2000/svg}"
    ids, refs = set(), set()
    blocks = 0
    count_sum = 0
    for el in root.iter():
        tag = el.tag.replace(ns, "")
        if "id" in el.attrib:
            if el.attrib["id"] in ids:
                raise GeneratorError(f"Duplicate id {el.attrib['id']}")
            ids.add(el.attrib["id"])
        for k, v in el.attrib.items():
            for m in re.finditer(r"url\(#([^)]+)\)", v):
                refs.add(m.group(1))
            if k == "href":
                if not v.startswith("#"):
                    raise GeneratorError(f"External reference: {v}")
                refs.add(v[1:])
        if tag == "g" and el.attrib.get("class") == "k":
            blocks += 1
            count_sum += int(el.attrib["data-c"])
        if tag in ("animate", "animateTransform") and "keyTimes" in el.attrib:
            kt = [float(x) for x in el.attrib["keyTimes"].split(";")]
            vals = el.attrib["values"].split(";")
            mode = el.attrib.get("calcMode", "linear")
            if len(kt) != len(vals):
                raise GeneratorError(f"keyTimes/values mismatch on {el.attrib.get('attributeName')}: {len(kt)} vs {len(vals)}")
            if kt[0] != 0 or any(b < a for a, b in zip(kt, kt[1:])):
                raise GeneratorError(f"keyTimes not monotonic on {el.attrib.get('attributeName')}")
            if mode != "discrete" and kt[-1] != 1:
                raise GeneratorError(f"keyTimes must end at 1 on {el.attrib.get('attributeName')}")
            if mode == "spline" and len(el.attrib["keySplines"].split(";")) != len(vals) - 1:
                raise GeneratorError(f"keySplines count mismatch on {el.attrib.get('attributeName')}")
    missing = refs - ids
    if missing:
        raise GeneratorError(f"Unresolved references: {sorted(missing)[:5]}")
    if blocks != len(cal.active) or blocks != meta["targets"]:
        raise GeneratorError(f"Block count {blocks} != active days {len(cal.active)}")
    if count_sum != cal.total:
        raise GeneratorError(f"Block contribution sum {count_sum} != total {cal.total}")
    if int(root.attrib.get("data-total", -1)) != cal.total:
        raise GeneratorError("data-total mismatch")


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--username", default=os.environ.get("PROFILE_LOGIN", DEFAULT_USERNAME))
    ap.add_argument("--output", default=DEFAULT_OUTPUT)
    ap.add_argument("--input", help="Read a saved GraphQL JSON response instead of calling the API")
    ap.add_argument("--demo", action="store_true", help="Render a clearly labelled SAMPLE calendar (preview only)")
    args = ap.parse_args(argv)
    try:
        if args.demo:
            cal = demo_calendar(args.username)
        else:
            if args.input:
                payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
            else:
                token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
                if not token:
                    raise GeneratorError("No GH_TOKEN / GITHUB_TOKEN in the environment")
                payload = fetch_payload(args.username, token)
            cal = parse_calendar(payload, args.username)
        validate_calendar(cal)
        svg, meta = build_svg(cal, demo=args.demo)
        validate_svg(svg, cal, meta)
    except GeneratorError as exc:
        print(f"ERROR: {exc}\nExisting output left untouched.", file=sys.stderr)
        return 1
    except Exception as exc:  # never overwrite on unexpected failure
        print(f"UNEXPECTED ERROR: {type(exc).__name__}: {exc}\nExisting output left untouched.", file=sys.stderr)
        return 1
    write_atomic(Path(args.output), svg)
    print(f"OK: {args.output} | {len(svg.encode()) / 1024:.0f} KiB | {meta['targets']} targets | "
          f"{cal.total} contributions | loop {meta['duration']:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
