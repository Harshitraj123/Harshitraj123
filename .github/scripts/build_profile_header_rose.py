#!/usr/bin/env python3
"""
build_profile_header.py  --  Harshit Raj / Harshitraj123
Generates the animated burgundy and rose profile header and its four README slices.

  python build_profile_header.py [--out DIR] [--pretty]

Outputs (in DIR, default ./out):
  profile-header-animated.svg      complete 1080x674 header
  profile-header-portfolio.svg     slice 0   (viewBox x=0)
  profile-header-linkedin.svg      slice 1   (viewBox x=270)
  profile-header-email.svg         slice 2   (viewBox x=540)
  profile-header-github.svg        slice 3   (viewBox x=810)
  preview.html                     animated preview page (README-style layout)

Design rules
  * One scene, one timeline. Every slice embeds the SAME full-canvas scene and only
    changes the viewBox, so artwork that crosses a seam (the HR logo, light sweeps,
    border light, dust) is pixel-aligned by construction.
  * Pure SVG: SMIL + one small <style>. No JavaScript, no external resources.
  * Reduced motion: `.motion` layers are hidden, `.still` layers (complete static
    content) are shown instead.
  * All terminal output is clearly simulated demo output, not project statistics.
"""
import argparse
import math
import base64
import random
import re
import sys
from pathlib import Path
from xml.dom import minidom

W, H = 1080, 674
SLICES = [("portfolio", 0), ("linkedin", 270), ("email", 540), ("github", 810)]
LOOP = 32.0          # master loop (seconds)
SLOT = 3.2           # one terminal command slot
S0 = 4.2             # first command slot starts (after boot + identity reveal)
PH4 = S0 + 7 * SLOT  # phase 4: developer mission
RESET = 30.4         # phase 5: seamless reset begins
CW_CMD = 9.0         # char width of the 15px terminal font (0.6em)

# --------------------------------------------------------------------------- helpers
def f(x):
    s = ("%.2f" % x).rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def A(attr, vals, times=None, dur=LOOP, calc="linear", begin=0, tag="animate",
      typ=None, rep="indefinite", extra=""):
    """SMIL helper. `times` are absolute seconds inside `dur`."""
    vals = [v if isinstance(v, str) else f(v) for v in vals]
    if times is None:
        k = len(vals)
        times = [dur * i / (k - 1) for i in range(k)]
    times = list(times)
    if times[0] > 1e-9:
        times, vals = [0] + times, [vals[0]] + vals
    if times[-1] < dur - 1e-9:
        times, vals = times + [dur], vals + [vals[-1]]
    kt = ";".join((("%.4f" % (t / dur)).rstrip("0").rstrip(".") or "0") for t in times)
    s = '<%s attributeName="%s"' % (tag, attr)
    if typ:
        s += ' type="%s"' % typ
    s += ' values="%s" keyTimes="%s" dur="%ss"' % (";".join(vals), kt, f(dur))
    if calc != "linear":
        s += ' calcMode="%s"' % calc
    if calc == "spline":
        s += ' keySplines="%s"' % ";".join([".4 0 .2 1"] * (len(times) - 1))
    if begin:
        s += ' begin="%ss"' % f(begin)
    s += ' repeatCount="%s"%s/>' % (rep, extra)
    return s


def simple(attr, frm, to, dur, begin=0, tag="animate", typ=None):
    s = '<%s attributeName="%s"' % (tag, attr)
    if typ:
        s += ' type="%s"' % typ
    s += ' from="%s" to="%s" dur="%ss"' % (frm, to, f(dur))
    if begin:
        s += ' begin="%ss"' % f(begin)
    return s + ' repeatCount="indefinite"/>'


def blink(dur=1.0):
    return '<animate attributeName="opacity" values="1;0" dur="%ss" calcMode="discrete" repeatCount="indefinite"/>' % f(dur)


def both(fn):
    """Animated layer + static layer (reduced-motion)."""
    return '<g class="motion">%s</g><g class="still">%s</g>' % (fn(True), fn(False))


DEFS = []


def comet(dur, phase=0.0, closed=True, href=None, shape=None, levels=None,
          color="#dc3656", gap=0.0):
    """Head-aligned dash comet. Levels share one head so they form a tapering trail."""
    levels = levels or ((260, 1.1, .16), (130, 1.7, .38), (55, 2.5, .95))
    Lmax = max(l for l, _, _ in levels)
    out = []
    for L, sw, op in levels:
        if closed:
            da, frm, to = "%d %d" % (L, 1000 - L), L, L - 1000
        else:
            da, frm, to = "%d 3000" % L, L, L - (1000 + Lmax)
        total = dur * (1 + gap)
        an = A("stroke-dashoffset", [frm, to, to], [0, dur, total], dur=total, begin=-phase)
        common = ('fill="none" stroke="%s" stroke-width="%s" stroke-opacity="%s" '
                  'stroke-linecap="round" stroke-dasharray="%s"' % (color, f(sw), f(op), da))
        if href:
            out.append('<use href="#%s" %s>%s</use>' % (href, common, an))
        else:
            tag, attrs = shape
            out.append('<%s %s pathLength="1000" %s>%s</%s>' % (tag, attrs, common, an, tag))
    return "".join(out)


def typing(cid, x, y, h, n, cw, t0, t1, erase=None, dur=LOOP):
    """Register a clipPath whose rect widens in discrete steps (typing) and optionally erases."""
    full = n * cw + 6
    times, vals = [0.0], [0]
    step = (t1 - t0) / n
    for i in range(1, n + 1):
        times.append(t0 + (i - 1) * step)
        vals.append(i * cw if i < n else full)
    if erase:
        e0, e1 = erase
        es = (e1 - e0) / n
        for j in range(1, n + 1):
            times.append(e0 + (j - 1) * es)
            vals.append((n - j) * cw)
    DEFS.append('<clipPath id="%s"><rect x="%s" y="%s" width="0" height="%s">%s</rect></clipPath>'
                % (cid, f(x), f(y), f(h), A("width", vals, times, dur=dur, calc="discrete")))
    return times, vals


# --------------------------------------------------------------------------- defs
CSS = (
    ".mono{font-family:ui-monospace,SFMono-Regular,Consolas,Liberation Mono,monospace}"
    ".small{font-size:11px;letter-spacing:2px;fill:#d5b2ba}"
    ".label{font-size:12px;letter-spacing:1.2px;fill:#d5b2ba}"
    ".value{font-size:16px;fill:#f5e8e5}"
    ".accent{fill:#ed8796}"
    ".still{display:none}"
    "@media(prefers-reduced-motion:reduce){.motion{display:none}.still{display:inline}}"
)


def base_defs():
    d = []
    d.append('<linearGradient id="bg" x1="0" y1="1" x2="1" y2="0"><stop stop-color="#302536"/>'
             '<stop offset=".5" stop-color="#201c2b"/><stop offset="1" stop-color="#711c36"/></linearGradient>')
    d.append('<linearGradient id="panel" x1="0" y1="1" x2="1" y2="0"><stop stop-color="#211c29"/>'
             '<stop offset=".55" stop-color="#3e2636"/><stop offset="1" stop-color="#791e38"/></linearGradient>')
    d.append('<linearGradient id="gold" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#f5d7d5"/>'
             '<stop offset=".4" stop-color="#dc3656"/><stop offset="1" stop-color="#8d2339"/></linearGradient>')
    d.append('<linearGradient id="metal" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#fff2eb"/>'
             '<stop offset=".22" stop-color="#f3b5b6"/><stop offset=".47" stop-color="#c6435b"/>'
             '<stop offset=".52" stop-color="#742438"/><stop offset=".64" stop-color="#e995a1"/>'
             '<stop offset="1" stop-color="#9b2c43"/></linearGradient>')
    d.append('<linearGradient id="edge"><stop stop-color="#965065"/><stop offset=".5" stop-color="#713b4e"/>'
             '<stop offset="1" stop-color="#b85d70"/></linearGradient>')
    d.append('<radialGradient id="halo"><stop stop-color="#dc3656" stop-opacity=".22"/>'
             '<stop offset="1" stop-color="#dc3656" stop-opacity="0"/></radialGradient>')
    d.append('<radialGradient id="spark"><stop stop-color="#ffe5df"/><stop offset=".24" stop-color="#dc3656"/>'
             '<stop offset="1" stop-color="#dc3656" stop-opacity="0"/></radialGradient>')
    d.append('<linearGradient id="beam"><stop stop-color="#ffe7df" stop-opacity="0"/>'
             '<stop offset=".5" stop-color="#ffe7df" stop-opacity=".95"/>'
             '<stop offset="1" stop-color="#ffe7df" stop-opacity="0"/></linearGradient>')
    d.append('<linearGradient id="sweep"><stop stop-color="#e6a2ab" stop-opacity="0"/>'
             '<stop offset=".5" stop-color="#f1c1c0" stop-opacity=".16"/>'
             '<stop offset="1" stop-color="#e6a2ab" stop-opacity="0"/></linearGradient>')
    d.append('<linearGradient id="hband"><stop stop-color="#dc3656" stop-opacity="0"/>'
             '<stop offset=".5" stop-color="#dc3656" stop-opacity=".2"/>'
             '<stop offset="1" stop-color="#dc3656" stop-opacity="0"/></linearGradient>')
    d.append('<linearGradient id="scan" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#dc3656" stop-opacity="0"/>'
             '<stop offset=".85" stop-color="#dc3656" stop-opacity=".1"/>'
             '<stop offset="1" stop-color="#f1c1c0" stop-opacity=".32"/></linearGradient>')
    d.append('<pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse">'
             '<path d="M32 0H0V32" fill="none" stroke="#965065" stroke-opacity=".07"/></pattern>')
    d.append('<pattern id="lines" width="4" height="4" patternUnits="userSpaceOnUse">'
             '<rect width="4" height="1" fill="#dc3656" opacity=".045"/></pattern>')
    # twinkling grid intersections: two co-prime tiles so the pattern never looks periodic
    def tile(pid, w, h, pts):
        c = "".join('<circle cx="%d" cy="%d" r="1.7" fill="#dc3656" opacity="0">%s</circle>'
                    % (x, y, A("opacity", [0, 0, .9, 0, 0], [0, b, b + .6, min(b + 1.8, p - .1), p], dur=p))
                    for (x, y, b, p) in pts)
        return '<pattern id="%s" width="%d" height="%d" patternUnits="userSpaceOnUse">%s</pattern>' % (pid, w, h, c)
    d.append(tile("nodesA", 160, 128, [(32, 32, 0.4, 6.3), (96, 64, 2.1, 7.1), (128, 96, 4.0, 5.6), (64, 96, 1.3, 8.2)]))
    d.append(tile("nodesB", 224, 192, [(64, 32, 3.3, 9.0), (160, 96, 0.8, 7.7), (96, 160, 5.2, 6.1), (192, 32, 2.6, 8.8)]))
    d.append('<clipPath id="cpO"><rect x="1" y="1" width="1078" height="672" rx="22"/></clipPath>')
    d.append('<clipPath id="cpL"><rect x="34" y="49" width="461" height="350" rx="15"/></clipPath>')
    d.append('<clipPath id="cpR"><rect x="519" y="49" width="527" height="350" rx="15"/></clipPath>')
    d.append('<clipPath id="cpE"><rect x="34" y="411" width="1012" height="85" rx="12"/></clipPath>')
    d.append('<clipPath id="cpP"><rect x="34" y="49" width="461" height="350" rx="15"/>'
             '<rect x="519" y="49" width="527" height="350" rx="15"/>'
             '<rect x="34" y="411" width="1012" height="85" rx="12"/></clipPath>')
    d.append('<clipPath id="track"><rect x="582" y="324" width="433" height="4" rx="2"/></clipPath>')
    d.append('<text id="hr" x="0" y="36" text-anchor="middle" font-family="Georgia,Times New Roman,serif" '
             'font-size="126" font-weight="700" letter-spacing="-8">HR</text>')
    d.append('<clipPath id="cpHR"><use href="#hr"/></clipPath>')
    return d


# --------------------------------------------------------------------------- geometry helpers
def path_len(pts):
    import math
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def ellipse_d(rx, ry, sweep=1):
    return "M%d 0A%d %d 0 1 %d %d 0A%d %d 0 1 %d %d 0Z" % (rx, rx, ry, sweep, -rx, rx, ry, sweep, rx)


CIRCUITS = {
    # name: (points, opacity, dur-seconds scaling, phase)
    "t1": [(0, 12), (250, 12), (262, 24), (420, 24), (432, 12), (640, 12), (652, 24), (800, 24), (812, 12), (1080, 12)],
    "t2": [(0, 405), (1080, 405)],
    "t3": [(236, 558), (248, 546), (500, 546), (512, 558), (1080, 558)],
    "t4": [(0, 664), (380, 664), (392, 658), (700, 658), (712, 664), (1080, 664)],
    "t5": [(17, 12), (17, 240), (26, 249), (26, 420), (17, 429), (17, 664)],
    "t6": [(1063, 12), (1063, 160), (1054, 169), (1054, 430), (1063, 439), (1063, 664)],
    "l1": [(34, 140), (110, 140), (122, 152), (122, 200)],
    "l2": [(495, 300), (420, 300), (408, 312), (408, 330)],
    "l3": [(34, 330), (100, 330), (112, 342), (150, 342)],
    "r2": [(541, 388), (1040, 388)],
}
INNER = {"l1", "l2", "l3", "r2"}


def circuit_layers():
    """Return (base_under_panels, inner_on_panels, pulses_under, pulses_inner)."""
    base_u, base_i, pulse_u, pulse_i = [], [], [], []
    rnd = random.Random(11)
    for name, pts in CIRCUITS.items():
        d = "M" + "L".join("%d %d" % p for p in pts)
        DEFS.append('<path id="%s" d="%s" pathLength="1000"/>' % (name, d))
        inner = name in INNER
        op = ".11" if inner else ".2"
        base = '<use href="#%s" fill="none" stroke="#965065" stroke-opacity="%s"/>' % (name, op)
        pads = ""
        for i, (x, y) in enumerate(pts):
            if i in (0, len(pts) - 1) or i % 2 == 0:
                pads += '<circle cx="%d" cy="%d" r="2.2" fill="#201c2b" stroke="#965065" stroke-opacity="%s"/>' % (x, y, ".42" if not inner else ".3")
        ln = path_len(pts)
        Lpx = 70.0
        dur = (ln + Lpx) / 95.0
        lv = ((int(Lpx / ln * 1000 * 1.6), 1.0, .2), (int(Lpx / ln * 1000), 1.7, .85))
        pulse = comet(dur, phase=rnd.uniform(0, dur), closed=False, href=name, levels=lv, gap=.55)
        (base_i if inner else base_u).append(base + pads)
        (pulse_i if inner else pulse_u).append(pulse)
    return "".join(base_u), "".join(base_i), "".join(pulse_u), "".join(pulse_i)


def dust(seed, count, rmin, rmax, dmin, dmax, travel, opmax):
    rnd = random.Random(seed)
    out = []
    for _ in range(count):
        x, y = rnd.uniform(6, W - 6), rnd.uniform(6, H - 6)
        dx, dy = rnd.uniform(-travel, travel), rnd.uniform(-travel * .8, travel * .8)
        dur = rnd.uniform(dmin, dmax)
        ph = rnd.uniform(0, dur)
        r = rnd.uniform(rmin, rmax)
        out.append('<circle r="%s" fill="#eaa0aa" opacity="0">'
                   '<animateMotion path="M%d %dl%d %d" dur="%ss" begin="%ss" repeatCount="indefinite"/>%s</circle>'
                   % (f(r), x, y, dx, dy, f(dur), f(-ph),
                      A("opacity", [0, opmax, opmax * .55, opmax, 0], [0, dur * .2, dur * .5, dur * .8, dur], dur=dur, begin=-ph)))
    return "".join(out)


# --------------------------------------------------------------------------- scene parts
def bumps(events, rise=.3, fall=.9, base=0.0):
    """events: [(time, amplitude)] -> (times, values) pulse train."""
    t, v = [0.0], [base]
    for e, a in sorted(events):
        t += [e, e + rise, e + rise + fall]
        v += [base, a, base]
    return t, v


def passes(starts, lo, hi, d):
    t, v = [0.0], [lo]
    for s in starts:
        t += [s, s + d, s + d]
        v += [lo, hi, lo]
    return t, v


ENERGY_T = [0, 2.4, 3.8, RESET, LOOP]


def energy():
    return A("opacity", [.28, .28, 1, 1, .28], ENERGY_T)


NODES = [(-205, -95), (-172, -32), (-202, 34), (-168, 100), (-196, 142),
         (205, -100), (174, -36), (200, 30), (170, 98), (194, 140)]
CHAIN = [(0, 1), (1, 2), (2, 3), (3, 4), (5, 6), (6, 7), (7, 8), (8, 9)]


def mesh():
    links, chain_d = [], []
    for (x, y) in NODES:
        a = math.atan2(y, x)
        links.append((x, y, round(96 * math.cos(a)), round(96 * math.sin(a))))
    for i, j in CHAIN:
        chain_d.append((NODES[i][0], NODES[i][1], NODES[j][0], NODES[j][1]))
    d = "".join("M%d %dL%d %d" % l for l in links + chain_d)
    out = ['<path d="%s" fill="none" stroke="#965065" stroke-opacity=".3" stroke-width=".9"/>' % d]
    for k, (x, y) in enumerate(NODES):
        out.append('<circle cx="%d" cy="%d" r="2.6" fill="#201c2b" stroke="#dc3656" stroke-opacity=".85">%s</circle>'
                   % (x, y, A("opacity", [.5, 1, .5], dur=2.2 + (k % 4) * .5, begin=-k * .37)))
    allp = links + chain_d
    for k, (x1, y1, x2, y2) in enumerate(allp):
        if k % 2:
            x1, y1, x2, y2 = x2, y2, x1, y1
        dur = 2.1 + (k % 4) * .55
        out.append('<circle r="1.9" fill="#ffe7df" opacity="0"><animateMotion path="M%d %dL%d %d" dur="%ss" begin="%ss" repeatCount="indefinite"/>%s</circle>'
                   % (x1, y1, x2, y2, f(dur), f(-k * .53), A("opacity", [0, 1, 1, 0], [0, dur * .15, dur * .85, dur], dur=dur, begin=-k * .53)))
    return "".join(out)


def geometry():
    st = 'fill="none" stroke="#b85d70" stroke-width="1.1" stroke-linejoin="round" stroke-opacity=".7"'
    g = []
    g.append('<g transform="translate(-212 -12)" %s><g>%s<path d="M0-11L9.5-5.5V5.5L0 11-9.5 5.5V-5.5Z"/><circle r="2" fill="#b85d70" stroke="none"/></g></g>'
             % (st, simple("transform", 0, 360, 24, tag="animateTransform", typ="rotate")))
    g.append('<g transform="translate(212 -62)" %s><g>%s<path d="M0-11L9.5 5.5H-9.5Z"/><path d="M0-4L3.4 2H-3.4Z"/></g></g>'
             % (st, simple("transform", 360, 0, 18, tag="animateTransform", typ="rotate")))
    g.append('<g transform="translate(-208 72)" %s><g>%s<path d="M0-10L8.7-5V5L0 10-8.7 5V-5ZM0 0V10M0 0L-8.7-5M0 0L8.7-5"/></g></g>'
             % (st, A("transform", ["0 0", "0 -4", "0 0"], dur=5, tag="animateTransform", typ="translate")))
    g.append('<g transform="translate(209 68)" %s><g>%s<path d="M0-10L10 0 0 10-10 0ZM-5 0H5M0-5V5"/></g></g>'
             % (st, A("transform", ["1 1", ".15 1", "1 1"], dur=4, tag="animateTransform", typ="scale")))
    return "".join(g)


def energy_layer():
    g = []
    g.append('<circle r="96" fill="none" stroke="#dc3656" stroke-opacity=".34" stroke-dasharray="1.5 7" stroke-linecap="round">'
             + simple("stroke-dashoffset", 0, -170, 14) + '</circle>')
    g.append('<circle r="108" fill="none" stroke="#e6a2ab" stroke-opacity=".22" stroke-dasharray="16 9 3 9">'
             + simple("stroke-dashoffset", 0, 37, 9) + '</circle>')
    for ph in (0, -1.7, -3.4):
        g.append('<circle r="60" fill="none" stroke="#dc3656" stroke-width="1.2" opacity="0">'
                 + A("r", [30, 118], [0, 5.1], dur=5.1, begin=ph)
                 + A("opacity", [0, .55, 0], [0, .4, 5.1], dur=5.1, begin=ph) + '</circle>')
    g.append('<g><ellipse rx="124" ry="20" fill="none" stroke="#b85d70" stroke-opacity=".34" stroke-dasharray="2 6">'
             + A("ry", [14, 66, 14], dur=11) + '</ellipse>' + simple("transform", 0, 360, 38, tag="animateTransform", typ="rotate") + '</g>')
    g.append('<g><ellipse rx="116" ry="20" fill="none" stroke="#e6a2ab" stroke-opacity=".22">'
             + A("ry", [60, 12, 60], dur=15) + '</ellipse>' + simple("transform", 360, 0, 52, tag="animateTransform", typ="rotate") + '</g>')
    g.append(mesh())
    g.append('<g transform="rotate(-26)">' + comet(9, 0, href="oA") + comet(9, 4.5, href="oA")
             + head("oA", 9, 0, True) + head("oA", 9, 4.5, True) + '</g>')
    g.append('<g transform="rotate(36)">' + comet(13, 2, href="oB") + comet(13, 8.5, href="oB")
             + head("oB", 13, 2, False) + head("oB", 13, 8.5, False) + '</g>')
    g.append(comet(7, 1, href="oC") + head("oC", 7, 1, True))
    g.append(geometry())
    return "".join(g)


def identity(animated):
    g = ['<g transform="translate(264 222)">']
    g.append('<circle r="102" fill="url(#halo)"/>')
    g.append('<circle r="89" fill="none" stroke="#95465b" stroke-opacity=".2"/>')
    g.append('<ellipse rx="121" ry="57" transform="rotate(-26)" fill="none" stroke="#965065" stroke-opacity=".44"/>')
    g.append('<ellipse rx="112" ry="72" transform="rotate(36)" fill="none" stroke="#965065" stroke-opacity=".27"/>')
    if animated:
        g.append('<g>' + energy() + energy_layer() + '</g>')
        g.append('<ellipse rx="112" ry="15" fill="none" stroke="#f1c1c0" stroke-width="1.2" stroke-opacity=".5">'
                 + A("cy", [-104, 104, -104], dur=6.4) + '</ellipse>')
        g.append('<circle r="34" fill="url(#spark)" opacity=".5">' + A("r", [30, 48, 30], dur=3.4)
                 + A("opacity", [.35, .7, .35], dur=3.4) + '</circle>')
    else:
        g.append('<circle cx="89" cy="0" r="13" fill="url(#spark)"/><circle cx="89" cy="0" r="3" fill="#f3c7c4"/>')
        g.append('<circle cx="-99" cy="-40" r="3" fill="#965065" opacity=".8"/><circle cx="70" cy="75" r="3" fill="#965065" opacity=".75"/>')
    g.append(logo(animated))
    g.append('</g>')
    return "".join(g)


def head(href, dur, phase, near_first):
    vals = "1;1.3;1;.7;1" if near_first else "1;.7;1;1.3;1"
    return ('<g><g><circle r="9" fill="url(#spark)"/><circle r="2.1" fill="#ffe7df"/>'
            '<animateTransform attributeName="transform" type="scale" values="%s" keyTimes="0;.25;.5;.75;1" dur="%ss" begin="%ss" repeatCount="indefinite"/></g>'
            '<animateMotion dur="%ss" begin="%ss" repeatCount="indefinite"><mpath href="#%s"/></animateMotion></g>'
            % (vals, f(dur), f(-phase), f(dur), f(-phase), href))


def logo_stack(animated):
    cols = ["#c04459", "#ae394e", "#933246", "#7c293d", "#642438", "#512334", "#402232"]
    ext = "".join('<use href="#hr" x="%s" y="%s" fill="%s"/>' % (f(k * .85), f(k * 1.05), cols[k - 1]) for k in range(7, 0, -1))
    if animated:
        ext = '<g>' + A("transform", ["0 0", "-2.2 1.2", "0 0", "2.2 -1.2", "0 0"], dur=9, tag="animateTransform", typ="translate") + ext + '</g>'
    face = ('<use href="#hr" fill="none" stroke="#321d2b" stroke-width="2.4" stroke-linejoin="round"/>'
            '<use href="#hr" fill="url(#metal)"/>'
            '<use href="#hr" fill="none" stroke="#ffe7df" stroke-width=".9" stroke-opacity=".7" transform="translate(-.7 -.7)"/>')
    return '<ellipse cx="14" cy="50" rx="92" ry="9" fill="#000" opacity=".28"/>' + ext + face


def logo(animated):
    if not animated:
        return logo_stack(False)
    DEFS.append('<clipPath id="cH"><rect x="-130" y="-90" width="131" height="180"/></clipPath>')
    DEFS.append('<clipPath id="cR"><rect x="-1" y="-90" width="131" height="180"/></clipPath>')
    T = [0, .2, 2.4, RESET, LOOP]

    def half(cid, tx):
        a = "%d 0" % tx
        return ('<g>' + A("opacity", [.68, .68, 1, 1, .68], T, calc="spline")
                + '<g>' + A("transform", [a, a, "0 0", "0 0", a], T, calc="spline", tag="animateTransform", typ="translate")
                + '<g clip-path="url(#%s)">%s</g></g></g>' % (cid, logo_stack(True)))
    split = ('<g>' + A("opacity", [1, 0, 1], [0, 2.5, RESET - .1], calc="discrete")
             + half("cH", -34) + half("cR", 34) + '</g>')
    refl = ('<g clip-path="url(#cpHR)">'
            '<rect x="-210" y="-70" width="70" height="140" fill="url(#beam)" transform="skewX(-18)">'
            + A("x", [-210, -210, 160, 160], [0, 1.2, 3.0, 6.3], dur=6.3) + '</rect>'
            '<rect x="-210" y="-70" width="26" height="140" fill="url(#beam)" opacity=".6" transform="skewX(-18)">'
            + A("x", [-210, -210, 160, 160], [0, 4.2, 5.3, 6.3], dur=6.3) + '</rect></g>')
    glints = "".join(
        '<g transform="translate(%d %d)"><path d="M0-10L1.6-1.6 10 0 1.6 1.6 0 10-1.6 1.6-10 0-1.6-1.6Z" fill="#fff0e8" opacity="0">%s%s</path></g>'
        % (x, y, A("opacity", [0, 0, 1, 0, 0], [0, t, t + .35, t + .9, 6.3], dur=6.3),
           A("transform", ["0", "0", "1", "0", "0"], [0, t, t + .35, t + .9, 6.3], dur=6.3, tag="animateTransform", typ="scale"))
        for (x, y, t) in ((-84, -47, 1.9), (52, -48, 2.4), (74, 32, 2.9), (-82, 33, 4.5)))
    unified = ('<g opacity="0">' + A("opacity", [0, 1, 0], [0, 2.5, RESET - .1], calc="discrete")
               + logo_stack(True) + refl + glints + '</g>')
    return ('<g>' + A("transform", ["0 0", "0 -2.5", "0 0"], dur=7, tag="animateTransform", typ="translate")
            + '<g transform="translate(0 -7)"><g>'
            + A("transform", ["1.1", "1.1", "1", "1", "1.1"], T, calc="spline", tag="animateTransform", typ="scale")
            + '<g>' + '<animateTransform attributeName="transform" type="scale" values="1;1.024;1" dur="7s" repeatCount="indefinite"/>'
            + '<g transform="translate(0 7)">' + split + unified + '</g></g></g></g></g>')


def name_block(animated):
    if not animated:
        return ('<text x="264" y="350" font-size="22" font-weight="700" letter-spacing="5" fill="#fff2eb" text-anchor="middle">HARSHIT RAJ</text>'
                '<text x="264" y="373" class="small" text-anchor="middle">CSE STUDENT / AI &amp; SOFTWARE</text>')
    s = ['<text x="264" y="350" font-size="22" font-weight="700" letter-spacing="5" fill="#fff2eb" text-anchor="middle" opacity=".84">HARSHIT RAJ</text>',
         '<text x="264" y="373" class="small" text-anchor="middle" opacity=".78">CSE STUDENT / AI &amp; SOFTWARE</text>']
    for cid, x, w, y, h, t0, t1 in (("cN", 150, 228, 328, 28, 2.8, 4.4), ("cS", 138, 252, 362, 16, 3.4, 4.8)):
        DEFS.append('<clipPath id="%s"><rect y="%d" height="%d" x="264" width="0">%s%s</rect></clipPath>'
                    % (cid, y, h, A("x", [264, 264, x, x, 264], [0, t0, t1, RESET, LOOP], calc="spline"),
                       A("width", [0, 0, w, w, 0], [0, t0, t1, RESET, LOOP], calc="spline")))
    s.append('<text x="264" y="350" font-size="22" font-weight="700" fill="#fff2eb" text-anchor="middle" letter-spacing="5" clip-path="url(#cN)">HARSHIT RAJ'
             + A("letter-spacing", [16, 16, 5, 5, 16], [0, 2.8, 4.4, RESET, LOOP], calc="spline") + '</text>')
    s.append('<text x="264" y="373" class="small" text-anchor="middle" clip-path="url(#cS)" style="fill:#f4d9d5">CSE STUDENT / AI &amp; SOFTWARE</text>')
    for off, (x, w, t0, t1) in ((0, (150, 228, 2.8, 4.4)),):
        s.append('<rect y="326" width="1.6" height="32" fill="#f1c1c0" opacity="0">'
                 + A("x", [264, 264, 150, 150, 264], [0, t0, t1, RESET, LOOP], calc="spline")
                 + A("opacity", [0, 0, 1, 0, 0], [0, t0, t0 + .1, t1, LOOP]) + '</rect>')
        s.append('<rect y="326" width="1.6" height="32" fill="#f1c1c0" opacity="0">'
                 + A("x", [264, 264, 378, 378, 264], [0, t0, t1, RESET, LOOP], calc="spline")
                 + A("opacity", [0, 0, 1, 0, 0], [0, t0, t0 + .1, t1, LOOP]) + '</rect>')
    return "".join(s)


ROWS = [("ROLE", "CSE Student / AI &amp; Full-Stack", "value", 175),
        ("FOCUS", "Data Science / AI-ML / GenAI / RAG", "value accent", 201),
        ("STACK", "Python / Java / C++ / React / FastAPI", "value", 227),
        ("BUILDING", "AI applications &amp; agentic systems", "value accent", 253)]
ROW_T = [3.5, 3.85, 4.2, 4.55]

CMDS = [
    ("initialize_system", ["[ok] python runtime loaded · workspace mounted", "[ok] core services online · agents on standby"]),
    ("train_ml_model", ["[sim] fitting model · tracking metrics per epoch", "[ok] checkpoint saved · evaluation queued"]),
    ("build_rag_pipeline", ["[ok] ingest → chunk → embed → index", "[ok] retriever + LLM chain connected"]),
    ("orchestrate_ai_agents", ["[ok] planner · tool-user · critic agents linked", "[ok] shared memory attached · task graph live"]),
    ("optimize_algorithm", ["[ok] profiling hot paths · refactoring loops", "[ok] complexity target: O(n log n)"]),
    ("deploy_application", ["[ok] image built · health checks green (demo)", "[ok] release candidate ready for review"]),
    ("ship_project", ["[ok] tests green · build packaged", "[ok] shipped · learn → build → ship → improve"]),
]
BOOT = [("golden bus", "online"), ("neural core", "ready"), ("radar + signal link", "calibrated")]


def slot(i):
    s = S0 + i * SLOT
    return dict(s=s, a=s + 1.05, b=s + 1.45, c=s + 1.9, d=s + 2.45, e=s + 3.0)


def out_line(txt, y):
    tag, rest = txt.split("] ", 1)
    return ('<text x="541" y="%d" font-size="11.5" fill="#d5b2ba"><tspan fill="#dc3656">%s]</tspan> %s</text>' % (y, tag, rest))


def terminal_dots():
    s = []
    slots = [slot(i) for i in range(7)]
    run_on = [(q["a"], q["d"]) for q in slots] + [(.4, 3.8), (PH4 + .2, RESET - .4)]
    done_on = [(q["d"], q["e"]) for q in slots] + [(PH4 + 1.7, RESET - .2)]

    def toggle(win, base, on):
        t, v = [0], [base]
        for a, b in sorted(win):
            t += [a, b]
            v += [on, base]
        return A("fill", v, t, calc="discrete")
    s.append('<circle cx="541" cy="74" r="4" fill="#dc3656">' + A("r", [4, 5.2, 4], dur=2.4) + A("opacity", [1, .6, 1], dur=2.4) + '</circle>')
    s.append('<circle cx="541" cy="74" r="4" fill="none" stroke="#dc3656" opacity="0">' + A("r", [4, 10], [0, 2.4], dur=2.4)
             + A("opacity", [.6, 0], [0, 2.4], dur=2.4) + '</circle>')
    s.append('<circle cx="555" cy="74" r="4" fill="#613340">' + toggle(run_on, "#613340", "#dc3656") + '</circle>')
    s.append('<circle cx="569" cy="74" r="4" fill="#382834">' + toggle(done_on, "#382834", "#f1c1c0") + '</circle>')
    return "".join(s)


def wave_d(phase, amp):
    pts = []
    for i in range(35):
        env = math.sin(math.pi * i / 34)
        y = 117 + amp * env * (.6 * math.sin(i * .55 + phase) + .4 * math.sin(i * 1.3 + phase * 1.7))
        pts.append("%d %s" % (790 + 5 * i, f(y)))
    return "M" + "L".join(pts)


def widgets(animated):
    an = (lambda x: x) if animated else (lambda x: "")
    s = []
    # --- holographic radar -------------------------------------------------------
    s.append('<text x="1000" y="101" font-size="8" fill="#c58b96" text-anchor="middle" letter-spacing="1.5">SCAN</text>')
    s.append('<g transform="translate(1000 130)"><circle r="24" fill="#211b27" stroke="#dc3656" stroke-opacity=".4"/>'
             '<circle r="16" fill="none" stroke="#dc3656" stroke-opacity=".25"/><circle r="8" fill="none" stroke="#dc3656" stroke-opacity=".2"/>'
             '<path d="M-24 0H24M0-24V24" stroke="#dc3656" stroke-opacity=".2"/>')
    if animated:
        s.append('<g>' + simple("transform", 0, 360, 3.6, tag="animateTransform", typ="rotate")
                 + '<path d="M0 0L24 0A24 24 0 0 0 20.8-12Z" fill="#dc3656" fill-opacity=".28"/><path d="M0 0H24" stroke="#f1c1c0" stroke-width="1.2"/></g>')
        for (bx, by) in ((8, -10), (-12, 6), (15, 12)):
            t0 = (math.degrees(math.atan2(by, bx)) % 360) / 360 * 3.6
            s.append('<circle cx="%d" cy="%d" r="1.8" fill="#ffe7df" opacity=".15">%s</circle>'
                     % (bx, by, A("opacity", [1, .15, .15], [0, 2.2, 3.6], dur=3.6, begin=t0)))
    else:
        s.append('<circle cx="8" cy="-10" r="1.8" fill="#ffe7df"/><circle cx="-12" cy="6" r="1.8" fill="#ffe7df" opacity=".6"/>')
    s.append('</g>')
    # --- signal waveform ---------------------------------------------------------
    s.append('<text x="790" y="102" font-size="8" fill="#c58b96" letter-spacing="1.5">SIGNAL</text>')
    s.append('<path d="M790 117H960" stroke="#dc3656" stroke-opacity=".15"/>')
    frames = [wave_d(k * 0.8, 8 + (k % 3) * 1.5) for k in range(8)]
    s.append('<path d="%s" fill="none" stroke="#dc3656" stroke-width="1.3" stroke-linejoin="round" stroke-opacity=".9">%s</path>'
             % (frames[0], an(A("d", frames + [frames[0]], dur=3.2))))
    # --- processor cores -------------------------------------------------------------
    s.append('<text x="790" y="134" font-size="8" fill="#c58b96" letter-spacing="1.5">CORES</text>')
    for i in range(8):
        x = 790 + i * 21
        if animated:
            s.append('<g transform="translate(%d 154)"><rect y="-15" width="12" height="15" rx="1.5" fill="url(#gold)" opacity=".85">'
                     '<animateTransform attributeName="transform" type="scale" values="1 .25;1 1;1 .5;1 .85;1 .25" dur="%ss" begin="%ss" repeatCount="indefinite"/></rect></g>'
                     % (x, f(2.2 + i * .37), f(-i * .31)))
        else:
            s.append('<g transform="translate(%d 154) scale(1 %s)"><rect y="-15" width="12" height="15" rx="1.5" fill="url(#gold)" opacity=".85"/></g>' % (x, f(.35 + (i % 4) * .17)))
    # --- data streams ----------------------------------------------------------------
    if animated:
        DEFS.append('<clipPath id="cStream"><rect x="986" y="160" width="48" height="102"/></clipPath>')
        rnd = random.Random(3)
        cols = []
        for ci, x in enumerate((996, 1006, 1016, 1026)):
            chars = [rnd.choice("01ABCDEF3579") for _ in range(12)] * 2
            tsp = "".join('<tspan x="%d" dy="8">%s</tspan>' % (x, c) for c in chars)
            cols.append('<g>' + A("transform", ["0 0", "0 -96"], [0, 1], dur=5.5 + ci * 1.7, tag="animateTransform", typ="translate")
                        + '<text x="%d" y="160" font-size="8" fill="#dc3656" fill-opacity=".34" text-anchor="middle">%s</text></g>' % (x, tsp))
        s.append('<g clip-path="url(#cStream)">' + "".join(cols) + '</g>')
    # --- mini neural network ---------------------------------------------------------
    L = [(912, [338, 349, 360]), (962, [335, 345, 355, 365]), (1012, [341, 354])]
    lines = ""
    segs = []
    for (xa, ya), (xb, yb) in zip(L, L[1:]):
        for y1 in ya:
            for y2 in yb:
                lines += "M%d %dL%d %d" % (xa, y1, xb, y2)
                segs.append((xa, y1, xb, y2))
    s.append('<path d="%s" stroke="#965065" stroke-opacity=".28" stroke-width=".7" fill="none"/>' % lines)
    for k in range(7 if animated else 0):
        x1, y1, x2, y2 = segs[(k * 3) % len(segs)]
        dur = 1.6 + (k % 3) * .4
        s.append('<circle r="1.5" fill="#ffe7df" opacity="0"><animateMotion path="M%d %dL%d %d" dur="%ss" begin="%ss" repeatCount="indefinite"/>%s</circle>'
                 % (x1, y1, x2, y2, f(dur), f(-k * .45), A("opacity", [0, 1, 1, 0], [0, dur * .2, dur * .8, dur], dur=dur, begin=-k * .45)))
    for (x, ys) in L:
        for j, y in enumerate(ys):
            s.append('<circle cx="%d" cy="%d" r="2" fill="#201c2b" stroke="#dc3656" stroke-opacity=".9">%s</circle>'
                     % (x, y, an(A("fill", ["#201c2b", "#dc3656", "#201c2b"], dur=2 + (j % 3) * .6, begin=-j * .5 - x * .003))))
    return "".join(s)


def terminal(animated):
    s = []
    s.append('<text x="589" y="78" class="small">HARSHIT / SYSTEM</text>')
    s.append('<text x="1025" y="78" class="small" text-anchor="end">LEARNING / BUILDING</text>')
    s.append('<path d="M539 91H1025" stroke="#4a303c"/><path d="M541 269H1025" stroke="#5b3442"/>')
    s.append('<text x="541" y="374" font-size="12" fill="#d5b2ba" letter-spacing="1.4">CONTINUOUS LEARNING</text>')
    s.append('<text x="1025" y="374" font-size="10" fill="#c58b96" letter-spacing="1.6" text-anchor="end">SIMULATED DEMO OUTPUT</text>')
    s.append('<rect x="582" y="324" width="433" height="4" rx="2" fill="#452b38"/>')
    s.append(widgets(animated))
    if not animated:
        s.append('<text x="541" y="116" font-size="14" class="accent">$ whoami</text>')
        s.append('<text x="541" y="147" font-size="32" font-weight="700" fill="#fff3ec">Harshit Raj</text>')
        for lab, val, cls, y in ROWS:
            s.append('<text x="541" y="%d" class="label">%s</text><text x="628" y="%d" class="%s">%s</text>' % (y, lab, y, cls, val))
        s.append('<text x="541" y="300" font-size="16" class="accent">$</text>')
        s.append('<text x="582" y="300" font-size="15" fill="#fce0db">building the next system...</text>')
        s.append('<g clip-path="url(#track)"><rect x="582" y="324" width="190" height="4" rx="2" fill="url(#gold)"/></g>')
        return "".join(s)

    # ---------------- identity block: dim base (always readable) + bright typed overlay
    ER = (RESET + .2, LOOP - .3)
    s.append('<text x="541" y="116" font-size="14" class="accent" opacity=".8">$ whoami</text>')
    s.append('<text x="541" y="147" font-size="32" font-weight="700" fill="#fff3ec" opacity=".88">Harshit Raj</text>')
    typing("cWho", 541, 104, 18, 8, 8.4, 1.0, 1.8, erase=ER)
    typing("cName", 541, 121, 36, 11, 19.2, 2.0, 3.3, erase=ER)
    s.append('<text x="541" y="116" font-size="14" class="accent" clip-path="url(#cWho)">$ whoami</text>')
    s.append('<text x="541" y="147" font-size="32" font-weight="700" fill="#fff3ec" clip-path="url(#cName)">Harshit Raj</text>')
    cx_t, cx_x, cx_y = [0], [541], [103]
    for i in range(1, 9):
        cx_t.append(1.0 + (i - 1) * (.8 / 8)); cx_x.append(541 + i * 8.4); cx_y.append(103)
    for i in range(1, 12):
        cx_t.append(2.0 + (i - 1) * (1.3 / 11)); cx_x.append(541 + i * 19.2); cx_y.append(125)
    s.append('<rect x="541" y="103" width="8" height="15" rx="1" fill="#dc3656" visibility="hidden">'
             + A("x", cx_x, cx_t, calc="discrete") + A("y", cx_y, cx_t, calc="discrete")
             + A("visibility", ["hidden", "visible", "hidden"], [0, .9, 3.7], calc="discrete") + blink() + '</rect>')
    for (lab, val, cls, y), t in zip(ROWS, ROW_T):
        s.append('<g opacity=".82">' + A("opacity", [.82, .82, 1, 1, .82], [0, t, t + .3, RESET, LOOP])
                 + '<g>' + A("transform", ["-10 0", "-10 0", "0 0", "0 0", "-10 0"], [0, t, t + .3, RESET, LOOP], tag="animateTransform", typ="translate")
                 + '<text x="541" y="%d" class="label">%s</text><text x="628" y="%d" class="%s">%s</text></g></g>' % (y, lab, y, cls, val))
    s.append('<g clip-path="url(#cpR)">')
    for (lab, val, cls, y), t in zip(ROWS, ROW_T):
        s.append('<rect x="400" y="%d" width="110" height="19" fill="url(#hband)">' % (y - 14) + A("x", [400, 400, 1060, 1060], [0, t, t + .8, LOOP]) + '</rect>')
    s.append('</g>')

    # ---------------- boot sequence (phase 1)
    boot = []
    for k, (lab, res) in enumerate(BOOT):
        y = 288 + 14 * k
        dots = "." * max(3, 36 - len(lab) - len(res))
        txt = '<tspan fill="#ed8796">[boot]</tspan> <tspan fill="#d5b2ba">%s</tspan> <tspan fill="#86515f">%s</tspan> <tspan fill="#dc3656" font-weight="700">%s</tspan>' % (lab, dots, res)
        n = len("[boot] %s %s %s" % (lab, dots, res))
        t0 = .35 + k * .95
        typing("cB%d" % k, 541, y - 10, 13, n, 6.6, t0, t0 + .8)
        boot.append('<text x="541" y="%d" font-size="11" clip-path="url(#cB%d)">%s</text>' % (y, k, txt))
    s.append('<g>' + A("opacity", [1, 1, 0], [0, 3.5, 3.9]) + "".join(boot) + '</g>')

    # ---------------- prompt / command execution
    s.append('<text x="541" y="300" font-size="16" class="accent" opacity="0">'
             + A("opacity", [0, 1, 1, 0], [3.9, 4.0, RESET - .3, RESET - .1]) + '$</text>')
    cur_t, cur_x, vis_t, vis_v = [0], [582], [0], ["hidden"]
    prog_t, prog_v, run_t, run_v, done_t, done_v = [0], [0], [0], [0], [0], [0]

    def cmd_text(cid, text, t0, t1, fin, fout):
        n = len(text)
        typing(cid, 582, 287, 19, n, CW_CMD, t0, t1)
        st = (t1 - t0) / n
        for i in range(n + 1):
            cur_t.append(t0 + i * st); cur_x.append(582 + i * CW_CMD)
        return ('<g opacity="0">' + A("opacity", [0, 1, 1, 0], [fin, fin + .1, fout, fout + .22])
                + '<text x="582" y="300" font-size="15" fill="#fce0db" clip-path="url(#%s)">%s</text></g>' % (cid, text))

    for i, (cmd, outs) in enumerate(CMDS):
        q = slot(i)
        s.append(cmd_text("c%d" % i, cmd, q["s"] + .1, q["s"] + .1 + max(.5, len(cmd) * .042), q["s"] + .05, q["e"] - .27))
        vis_t += [q["s"] + .05, q["e"] - .05]; vis_v += ["visible", "hidden"]
        prog_t += [q["a"], q["b"], q["c"], q["d"], q["e"] - .05, q["e"] + .2]
        prog_v += [0, 150 + 14 * i, 190 + 10 * i, 433, 433, 0]
        run_t += [q["a"], q["d"]]; run_v += [1, 0]
        done_t += [q["d"], q["e"]]; done_v += [1, 0]
        for txt, ty, ta in zip(outs, (343, 357), (q["s"] + 1.35, q["s"] + 1.95)):
            s.append('<g opacity="0">' + A("opacity", [0, 1, 1, 0], [ta, ta + .22, q["e"] - .27, q["e"] - .05])
                     + '<g>' + A("transform", ["-8 0", "0 0", "0 0"], [ta, ta + .22, ta + 1], tag="animateTransform", typ="translate")
                     + out_line(txt, ty) + '</g></g>')
    # phase 4 -- the original "building the next system..." line + mission message
    s.append(cmd_text("cB4", "building the next system...", PH4 + .2, PH4 + 1.6, PH4 + .15, RESET - .5))
    vis_t += [PH4 + .1, RESET - .2]; vis_v += ["visible", "hidden"]
    s.append('<g clip-path="url(#track)"><rect x="476" y="324" width="106" height="4" rx="2" fill="url(#gold)" opacity="0">'
             + A("x", [476, 476, 1015, 476, 1015, 476], [0, PH4 + .2, PH4 + 2.0, PH4 + 2.0, PH4 + 3.8, PH4 + 3.8])
             + A("opacity", [0, 1, 1, 0], [PH4, PH4 + .3, RESET - .6, RESET - .3]) + '</rect></g>')
    tsp, t = "", PH4 + 1.7
    for k, w in enumerate(["LEARN.", "BUILD.", "ENGINEER.", "INNOVATE."]):
        tk = t + k * .55
        tsp += '<tspan fill="#86515f">%s%s</tspan> ' % (w, A("fill", ["#86515f", "#ffe7df", "#dc3656"], [0, tk, tk + .35], calc="discrete"))
    s.append('<g opacity="0">' + A("opacity", [0, 1, 1, 0], [PH4 + 1.6, PH4 + 1.75, RESET - .1, RESET + .3])
             + '<text x="541" y="352" font-size="13" font-weight="700" letter-spacing="2.6">%s</text></g>' % tsp)
    s.append('<rect x="582" y="286" width="8" height="17" rx="1" fill="#dc3656" visibility="hidden">'
             + A("x", cur_x, cur_t, calc="discrete") + A("visibility", vis_v, vis_t, calc="discrete") + blink() + '</rect>')
    s.append('<g clip-path="url(#track)"><rect x="582" y="324" width="0" height="4" rx="2" fill="url(#gold)">' + A("width", prog_v, prog_t) + '</rect></g>')
    s.append('<path d="%s" stroke="#271e2b" stroke-width="2" opacity=".85"/>' % "".join("M%d 324V328" % (582 + 27 * k) for k in range(1, 16)))
    hv = [582 + v for v in prog_v]
    s.append('<circle cy="326" r="6" fill="url(#spark)" cx="582" opacity="0">' + A("cx", hv, prog_t)
             + A("opacity", [1 if 0 < v < 433 else 0 for v in prog_v], prog_t, calc="discrete") + '</circle>')
    s.append('<text x="1025" y="300" font-size="11" letter-spacing="2" fill="#dc3656" text-anchor="end" opacity="0">RUNNING'
             + A("opacity", run_v, run_t, calc="discrete") + '</text>')
    s.append('<text x="1025" y="300" font-size="11" letter-spacing="2" fill="#fce0db" text-anchor="end" opacity="0">DONE'
             + A("opacity", done_v, done_t, calc="discrete") + '</text>')
    s.append('<g clip-path="url(#cpR)"><rect x="519" y="30" width="527" height="46" fill="url(#scan)">'
             + A("y", [30, 30, 400, 400], [0, 1.5, 6.5, 8], dur=8) + '</rect></g>')
    return "".join(s)


def left_panel_static():
    return ('<text x="54" y="79" class="small accent">// IDENTITY</text>'
            '<text x="475" y="79" class="small" text-anchor="end">HR / 01</text>'
            '<path d="M54 91H475" stroke="#4a303c"/>')


def bridges(animated):
    s = ['<path d="M507 60V386" stroke="#995062" stroke-opacity=".5"/>',
         '<circle cx="507" cy="166" r="11" fill="url(#spark)" opacity=".8"/><circle cx="507" cy="166" r="2.5" fill="#f1a4aa"/>']
    for k, y in enumerate((130, 190, 250, 310, 366)):
        s.append('<path d="M495 %d H519" stroke="#965065" stroke-opacity=".45"/>'
                 '<circle cx="495" cy="%d" r="1.8" fill="#201c2b" stroke="#965065" stroke-opacity=".6"/>'
                 '<circle cx="519" cy="%d" r="1.8" fill="#201c2b" stroke="#965065" stroke-opacity=".6"/>' % (y, y, y))
        if animated:
            dur = 1.5 + (k % 3) * .35
            s.append('<circle r="2" fill="#ffe7df" opacity="0"><animateMotion path="M492 %d H522" dur="%ss" begin="%ss" repeatCount="indefinite"/>%s</circle>'
                     % (y, f(dur), f(-k * .6), A("opacity", [0, 1, 1, 0], [0, dur * .2, dur * .8, dur], dur=dur, begin=-k * .6)))
    if animated:
        s.append('<circle r="3" fill="#ffe7df" cx="507" opacity="0">' + A("cy", [66, 380, 380], [0, 4.2, 6.5], dur=6.5)
                 + A("opacity", [0, 1, 1, 0], [0, .3, 3.9, 4.2], dur=6.5) + '</circle>')
        s.append('<circle cx="507" cy="166" r="11" fill="none" stroke="#dc3656" opacity="0">' + A("r", [4, 18], dur=3) + A("opacity", [.7, 0], dur=3) + '</circle>')
    return "".join(s)


def edu_icons(animated):
    st = 'fill="none" stroke="#e9a2a8" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"'
    def an(x):
        return x if animated else ""
    cap = ('<g transform="translate(430 438)" %s>' % st
           + '<g>' + an(A("transform", ["0 0", "0 -1.5", "0 0"], dur=3.2, tag="animateTransform", typ="translate"))
           + '<path d="M-9 -2L0 -7 9 -2 0 3Z"/><path d="M-5 0.5V4.5Q0 8 5 4.5V0.5"/>'
           + '<g transform="translate(9 -2)"><g>' + an(A("transform", [-9, 9, -9], dur=2.4, tag="animateTransform", typ="rotate"))
           + '<path d="M0 0V6"/></g></g></g></g>')
    cal = ('<g transform="translate(622 438)" %s>' % st
           + '<rect x="-8" y="-7" width="16" height="15" rx="2"/><path d="M-8 -2H8M-4 -9V-5M4 -9V-5"/>'
           + '<rect x="-4" y="1.5" width="3" height="3" fill="#e9a2a8" stroke="none">' + an(A("opacity", [1, .15, 1], dur=2.8)) + '</rect>'
           + '<rect x="1.5" y="1.5" width="3" height="3" fill="#e9a2a8" stroke="none">' + an(A("opacity", [.15, 1, .15], dur=2.8)) + '</rect></g>')
    bars = []
    for j, (bx, h0, h1) in enumerate(((-7, 5, 11), (-1, 9, 5), (5, 6, 12))):
        if animated:
            bars.append('<rect x="%d" y="%s" width="4" height="%s" fill="#e9a2a8" stroke="none">%s%s</rect>'
                        % (bx, f(7 - h0), h0, A("height", [h0, h1, h0], dur=3 + j * .5, begin=-j),
                           A("y", [7 - h0, 7 - h1, 7 - h0], dur=3 + j * .5, begin=-j)))
        else:
            bars.append('<rect x="%d" y="%s" width="4" height="%s" fill="#e9a2a8" stroke="none"/>' % (bx, f(7 - h0), h0))
    cg = '<g transform="translate(797 438)">' + "".join(bars) + '</g>'
    pin = ('<g transform="translate(1022 438)" %s>' % st
           + ('<ellipse cy="9" rx="3" ry="1" opacity="0">' + A("rx", [2, 9], dur=1.8) + A("opacity", [.8, 0], dur=1.8) + '</ellipse>' if animated else '')
           + '<g>' + an(A("transform", ["0 0", "0 -2.2", "0 0"], [0, .9, 1.8], dur=1.8, tag="animateTransform", typ="translate"))
           + '<path d="M0 7C-5 1-7 -1-7 -4A7 7 0 1 1 7 -4C7 -1 5 1 0 7Z"/><circle cy="-4" r="2.2"/></g></g>')
    return cap + cal + cg + pin


def education(animated):
    s = []
    s.append('<path d="M452 423V484 M641 423V484 M817 423V484" stroke="#9a4c60" stroke-opacity=".65"/>')
    if animated:
        s.append('<g clip-path="url(#cpE)">')
        for (x0, w, ct) in ((34, 418, 1.18), (452, 189, 2.53), (641, 176, 3.34), (817, 229, 4.24)):
            s.append('<rect x="%d" y="411" width="%d" height="85" fill="#dc3656" opacity="0">' % (x0, w)
                     + A("opacity", [0, .13, 0], [ct - .7, ct, ct + .8], dur=8) + '</rect>')
        s.append('<rect x="-80" y="411" width="110" height="85" fill="url(#hband)">' + A("x", [-80, 1070, 1070], [0, 5, 8], dur=8) + '</rect>')
        s.append('</g>')
    s.append('<text x="54" y="436" class="small accent">EDUCATION / BMSIT&amp;M</text>')
    s.append('<text x="54" y="466" font-size="16" font-weight="700" fill="#fcedea">B.E. Computer Science &amp; Engineering</text>')
    s.append('<text x="472" y="436" class="small accent">BATCH</text>')
    s.append('<text x="472" y="466" font-size="23" font-weight="700" fill="#fcedea">2024 – 2028</text>')
    s.append('<text x="661" y="436" class="small accent">CGPA</text>')
    s.append('<text x="661" y="466" font-size="23" font-weight="700" fill="#fcedea">9.06</text>')
    s.append('<text x="837" y="436" class="small accent">LOCATION</text>')
    s.append('<text x="837" y="466" font-size="17" font-weight="700" fill="#fcedea">Bengaluru, India</text>')
    s.append(edu_icons(animated))
    return "".join(s)


BTN = [  # x, w, label, title, arrow-x, icon-x
    (34, 226, "01 / PROJECTS", "Portfolio", 236, 198),
    (280, 250, "02 / NETWORK", "LinkedIn", 506, 468),
    (550, 250, "03 / CONTACT", "Email", 776, 738),
    (820, 226, "04 / SOURCE", "GitHub", 1022, 984),
]


def btn_icon(i, cx, animated):
    st = 'fill="none" stroke="#e9a2a8" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"'
    an = (lambda x: x) if animated else (lambda x: "")
    g = '<g transform="translate(%d 615)" %s>' % (cx, st)
    if i == 0:      # rotating globe
        g += ('<circle r="8.5"/><path d="M-8.5 0H8.5"/><ellipse rx="4" ry="8.5">' + an(A("rx", [8, 1.5, 8], dur=4)) + '</ellipse>'
              + '<circle cx="0" cy="-8.5" r="1.4" fill="#e9a2a8" stroke="none">' + an(A("opacity", [1, .2, 1], dur=2)) + '</circle>')
    elif i == 1:    # linkedin "in" in a rounded square, travelling light on the frame
        g += ('<rect x="-8.5" y="-8.5" width="17" height="17" rx="3.2"/>'
              + an('<rect x="-8.5" y="-8.5" width="17" height="17" rx="3.2" pathLength="1000" stroke="#ffe7df" stroke-width="2" stroke-dasharray="120 880">'
                   + simple("stroke-dashoffset", 0, -1000, 3.2) + '</rect>')
              + '<circle cx="-4" cy="-3.6" r="1.1" fill="#e9a2a8" stroke="none"/><path d="M-4 -0.8V5.2M-0.8 5.2V-0.8M-0.8 2Q-0.8 -0.8 2.2 -0.8Q4.8 -0.8 4.8 2V5.2"/>')
    elif i == 2:    # envelope with breathing flap + notification pulse
        flap = "M-8.5 -5L0 1.5 8.5 -5"
        g += ('<rect x="-8.5" y="-6.5" width="17" height="13" rx="2.2"/>'
              + ('<path d="%s">%s</path>' % (flap, A("d", [flap, "M-8.5 -5L0 -1 8.5 -5", flap], dur=2.6)) if animated else '<path d="%s"/>' % flap)
              + an('<circle cx="8" cy="-6" r="2.2" fill="#dc3656" stroke="none">' + A("r", [1.6, 3.2, 1.6], dur=1.8) + '</circle>'))
    else:           # commit graph with a flowing branch
        g += ('<circle cx="-5" cy="-6.5" r="2.2"/><circle cx="-5" cy="6.5" r="2.2"/><circle cx="5.5" cy="-3.5" r="2.2"/>'
              '<path d="M-5 -4.3V4.3"/>'
              + ('<path d="M-5 1C-5 -3.2 5.5 -0.8 5.5 -1.3" stroke="#ffe7df" stroke-dasharray="3 3">' + simple("stroke-dashoffset", 0, -12, 1.2) + '</path>'
                 if animated else '<path d="M-5 1C-5 -3.2 5.5 -0.8 5.5 -1.3"/>')
              + an('<circle cx="5.5" cy="-3.5" r="2.2" fill="#e9a2a8" stroke="none">' + A("opacity", [1, .2, 1], dur=1.6) + '</circle>'))
    return g + '</g>'


def buttons(animated):
    s = ['<text x="34" y="558" class="small accent">CONTACT CHANNELS</text>']
    idle = [9.0, 17.0]
    for i, (x, w, lab, title, ax, ix) in enumerate(BTN):
        ev_f = [(t + i * .45, .07) for t in idle] + [(PH4 + .4 + i * .9, .2)]
        ev_e = [(t + i * .45, .4) for t in idle] + [(PH4 + .4 + i * .9, .9)]
        starts = [e for e, _ in ev_e]
        s.append('<rect x="%d" y="576" width="%d" height="76" rx="9" fill="#392431" stroke="#a64e63"/>' % (x, w))
        if animated:
            tf, vf = bumps(ev_f, .25, .9)
            te, ve = bumps(ev_e, .25, .9, .1)
            s.append('<rect x="%d" y="576" width="%d" height="76" rx="9" fill="#dc3656" opacity="0">%s</rect>' % (x, w, A("opacity", vf, tf)))
            s.append('<rect x="%d" y="576" width="%d" height="76" rx="9" fill="none" stroke="#dc3656" stroke-width="1.2" opacity=".1">%s</rect>' % (x, w, A("opacity", ve, te)))
            DEFS.append('<clipPath id="cb%d"><rect x="%d" y="576" width="%d" height="76" rx="9"/></clipPath>' % (i, x, w))
            tt, tv = passes(starts, x - 70, x + w + 20, .9)
            s.append('<g clip-path="url(#cb%d)"><g opacity=".55">%s<path d="M0 576h30l-14 76h-30z" fill="url(#beam)"/></g></g>'
                     % (i, A("transform", ["%d 0" % v for v in tv], tt, tag="animateTransform", typ="translate")))
            s.append(comet(5, i * 1.25, True, shape=("rect", 'x="%d" y="576" width="%d" height="76" rx="9"' % (x, w)),
                           levels=((150, 1.1, .16), (80, 1.7, .4), (34, 2.4, .95))))
        s.append('<text x="%d" y="599" font-size="12" fill="#d5b2ba" letter-spacing="1">%s</text>' % (x + 14, lab))
        s.append('<text x="%d" y="630" font-size="23" font-weight="700" fill="#fcedea">%s</text>' % (x + 14, title))
        s.append(btn_icon(i, ix, animated))
        arrow = '<path d="M-8 -7H7V8M7 -7L-8 8" stroke="#e9a2a8" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
        if animated:
            at, av = [0.0], ["0 0"]
            for e in starts:
                at += [e, e + .35, e + .9]
                av += ["0 0", "3.5 -3.5", "0 0"]
            gl = '<path d="M-8 -7H7V8M7 -7L-8 8" stroke="#dc3656" stroke-width="6" stroke-opacity="0" fill="none" stroke-linecap="round" stroke-linejoin="round">%s</path>' % \
                 A("stroke-opacity", ve_arrow(starts)[1], ve_arrow(starts)[0])
            arrow = '<g>' + A("transform", av, at, tag="animateTransform", typ="translate") + gl + arrow + '</g>'
        s.append('<g transform="translate(%d 615)">%s</g>' % (ax, arrow))
    return "".join(s)


def ve_arrow(starts):
    t, v = [0.0], [0]
    for e in starts:
        t += [e, e + .35, e + .9]
        v += [0, .5, 0]
    return t, v


def footer(animated):
    s = ['<path d="M34 514H1046" stroke="#713b4e"/>',
         '<text x="34" y="532" class="small">LEARN / BUILD / SHIP / IMPROVE</text>',
         '<text x="1046" y="532" class="small" text-anchor="end">BMSIT&amp;M / BENGALURU, INDIA</text>']
    if animated:
        DEFS.append('<path id="ft" d="M34 514H1046" pathLength="1000"/>')
        s.append(comet(5.5, 0, False, href="ft", levels=((220, 1.0, .25), (90, 1.8, .95)), gap=.6))
    return "".join(s)


def global_overlays():
    DEFS.append('<radialGradient id="wave"><stop offset=".74" stop-color="#dc3656" stop-opacity="0"/>'
                '<stop offset=".92" stop-color="#f1c1c0" stop-opacity=".5"/><stop offset="1" stop-color="#dc3656" stop-opacity="0"/></radialGradient>')
    s = ['<g class="motion" clip-path="url(#cpO)">']
    s.append('<rect width="1080" height="674" fill="url(#halo)" opacity="0">' + A("opacity", [.15, .8, .15], dur=8) + '</rect>')
    for starts in ([.3, PH4 + .3], [PH4 + 1.5], [PH4 + 2.7]):
        t, r, o = [0.0], [0], [0]
        for st in starts:
            t += [st, st + 2.6, st + 2.6]
            r += [0, 1000, 0]
            o += [.9, 0, 0]
        s.append('<circle cx="264" cy="222" r="0" fill="url(#wave)" opacity="0">' + A("r", r, t) + A("opacity", o, t) + '</circle>')
    tt, tv = passes([8.8, 21.0, PH4 + .1], -340, 1420, 3.4)
    s.append('<rect x="-340" y="-60" width="300" height="800" fill="url(#sweep)" transform="skewX(-20)">' + A("x", tv, tt) + '</rect>')
    s.append('<rect x="-340" y="-60" width="90" height="800" fill="url(#sweep)" opacity=".7" transform="skewX(-20)">'
             + A("x", passes([9.1, 21.3, PH4 + .4], -340, 1420, 3.4)[1], passes([9.1, 21.3, PH4 + .4], -340, 1420, 3.4)[0]) + '</rect>')
    s.append(comet(11, 0, True, shape=("rect", 'x="1" y="1" width="1078" height="672" rx="22"'), levels=((190, 1.4, .16), (95, 2.0, .42), (38, 2.8, 1))))
    s.append(comet(17, 8, True, shape=("rect", 'x="1" y="1" width="1078" height="672" rx="22"'), levels=((120, 1.2, .12), (50, 1.8, .5)), color="#f1c1c0"))
    s.append(dust(9, 14, 1.2, 2.0, 16, 26, 55, .65))
    s.append('</g>')
    return "".join(s)


def border_glow(x, y, w, h, rx, delay):
    t = [0, .5 + delay, 1.8 + delay, 3.8, 9, 16, 23, PH4, PH4 + 1.5, RESET, LOOP]
    v = [.1, .1, .85, .2, .34, .12, .32, .2, .75, .25, .1]
    return '<rect x="%d" y="%d" width="%d" height="%d" rx="%d" fill="none" stroke="#dc3656" opacity=".1">%s</rect>' % (x, y, w, h, rx, A("opacity", v, t))


TITLE = "Harshit Raj — AI command center profile"
DESC = ("Harshit Raj, computer science engineering student focused on data science, AI, machine learning, "
        "generative AI and full-stack development. Animated burgundy and rose AI command center with an orbital HR monogram and a simulated terminal.")


def body():
    DEFS.clear()
    cu_base, cu_inner, pu, pi = circuit_layers()
    DEFS.append('<path id="oA" d="%s" pathLength="1000"/>' % ellipse_d(121, 57, 1))
    DEFS.append('<path id="oB" d="%s" pathLength="1000"/>' % ellipse_d(112, 72, 0))
    DEFS.append('<path id="oC" d="%s" pathLength="1000"/>' % ellipse_d(89, 89, 1))
    bgs = ['<rect x="1" y="1" width="1078" height="672" rx="22" fill="url(#bg)" stroke="url(#edge)" stroke-width="1.4"/>',
           '<g clip-path="url(#cpO)">',
           '<rect width="1080" height="674" fill="url(#grid)"/>',
           '<circle cx="270" cy="200" r="230" fill="url(#halo)"/>',
           '<path d="M0 166H1080" stroke="#965065" stroke-opacity=".12"/>',
           cu_base,
           '<g class="motion">',
           '<circle r="300" fill="url(#halo)" opacity=".55"><animateMotion dur="42s" repeatCount="indefinite" path="M180 140C420 360 700 40 920 300S420 520 180 140Z"/></circle>',
           '<circle r="240" fill="url(#halo)" opacity=".4"><animateMotion dur="57s" begin="-20s" repeatCount="indefinite" path="M900 520C700 300 400 600 200 360S700 700 900 520Z"/></circle>',
           '<rect width="1080" height="674" fill="url(#nodesA)"/><rect width="1080" height="674" fill="url(#nodesB)"/>',
           pu,
           dust(5, 18, .6, 1.1, 38, 70, 70, .38),
           '<rect x="0" y="0" width="1080" height="1" fill="#dc3656" opacity=".16">' + simple("y", 0, 674, 12) + '</rect>',
           '</g></g>']
    pan = ['<rect x="34" y="49" width="461" height="350" rx="15" fill="url(#panel)" stroke="#854357"/>',
           '<rect x="519" y="49" width="527" height="350" rx="15" fill="url(#panel)" stroke="#854357"/>',
           '<rect x="34" y="411" width="1012" height="85" rx="12" fill="#402532" stroke="#974255"/>',
           cu_inner,
           '<g class="motion">', pi,
           '<g clip-path="url(#cpP)">',
           '<rect width="1080" height="674" fill="url(#grid)" opacity=".55"/>',
           '<rect width="1080" height="674" fill="url(#nodesA)" opacity=".8"/>',
           '<rect x="519" y="49" width="527" height="350" fill="url(#lines)"/>',
           '<rect x="0" y="-80" width="1080" height="80" fill="url(#scan)">' + A("y", [-80, -80, 680, 680], [0, .6, 7.2, 9.5], dur=9.5) + '</rect>',
           '</g>',
           comet(9, 0, True, shape=("rect", 'x="34" y="49" width="461" height="350" rx="15"'), levels=((330, 1.2, .14), (170, 1.8, .35), (70, 2.4, .9))),
           comet(12, 4, True, shape=("rect", 'x="519" y="49" width="527" height="350" rx="15"'), levels=((330, 1.2, .14), (170, 1.8, .35), (70, 2.4, .9))),
           comet(10, 7, True, shape=("rect", 'x="34" y="411" width="1012" height="85" rx="12"'), levels=((260, 1.1, .14), (130, 1.7, .35), (55, 2.3, .9))),
           border_glow(34, 49, 461, 350, 15, 0), border_glow(519, 49, 527, 350, 15, .3), border_glow(34, 411, 1012, 85, 12, .6),
           '</g>',
           '<rect class="still" x="34" y="49" width="461" height="350" rx="15" fill="none" stroke="#dc3656" opacity=".15"/>',
           '<rect class="still" x="519" y="49" width="527" height="350" rx="15" fill="none" stroke="#dc3656" opacity=".15"/>']
    content = ['<g class="mono">',
               '<text x="34" y="32" class="small">01 / PERSONAL PROFILE</text>',
               '<text x="1046" y="32" class="small" text-anchor="end">HARSHITRAJ123 / GITHUB</text>',
               left_panel_static(),
               both(identity),
               both(name_block),
               both(bridges),
               '<g class="motion">' + terminal_dots() + '</g>',
               '<circle class="still" cx="541" cy="74" r="4" fill="#dc3656"/><circle class="still" cx="555" cy="74" r="4" fill="#613340"/><circle class="still" cx="569" cy="74" r="4" fill="#382834"/>',
               both(terminal), both(education), both(footer), both(buttons),
               '</g>']
    return "".join(bgs + pan + content) + global_overlays()


def svg_doc(inner, defs, x0=0, width=W):
    vb = "%d 0 %d %d" % (x0, width, H)
    extra = ' overflow="hidden"' if width != W else ""
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="%s"%s role="img" aria-labelledby="title desc">'
            '<title id="title">%s</title><desc id="desc">%s</desc>'
            '<defs><style>%s</style>%s</defs>%s</svg>'
            % (width, H, vb, extra, TITLE, DESC, CSS, "".join(defs), inner))


# --------------------------------------------------------------------------- validation
def validate(name, svg):
    problems = []
    try:
        dom = minidom.parseString(svg.encode("utf-8"))
    except Exception as e:  # noqa
        return ["XML parse error: %s" % e]
    ids = re.findall(r'\sid="([^"]+)"', svg)
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        problems.append("duplicate ids: %s" % sorted(dup))
    for ref in set(re.findall(r'(?:href|url\()="?#?([A-Za-z0-9_]+)', svg)):
        pass
    for m in re.finditer(r'href="#([^"]+)"|url\(#([^)]+)\)', svg):
        r = m.group(1) or m.group(2)
        if r not in ids:
            problems.append("dangling reference #%s" % r)
    for tag in ("animate", "animateTransform"):
        for el in dom.getElementsByTagName(tag):
            v, k = el.getAttribute("values"), el.getAttribute("keyTimes")
            if v and k:
                nv, nk = len(v.split(";")), len(k.split(";"))
                if nv != nk:
                    problems.append("%s values/keyTimes mismatch (%d vs %d)" % (tag, nv, nk))
                kt = [float(x) for x in k.split(";")]
                if kt[0] != 0 or any(b < a for a, b in zip(kt, kt[1:])):
                    problems.append("%s keyTimes not monotonic" % tag)
                if el.getAttribute("calcMode") != "discrete" and kt[-1] != 1:
                    problems.append("%s keyTimes must end at 1" % tag)
    low = svg.lower()
    for bad in ("<script", "foreignobject", "javascript:", "xlink:href=\"http", "href=\"http", "@import", "<image"):
        if bad in low:
            problems.append("forbidden content: %s" % bad)
    return problems


# --------------------------------------------------------------------------- preview
def preview(svgs):
    def uri(s):
        return "data:image/svg+xml;base64," + base64.b64encode(s.encode()).decode()
    slices = "".join('<a href="#%s" title="%s"><img src="%s" alt="%s slice"></a>' % (n, n, uri(svgs[n]), n)
                     for n, _ in SLICES)
    full = uri(svgs["full"])
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Profile header preview</title>
<meta name="claude:search" content="Animated preview of a burgundy and rose futuristic GitHub profile header with an HR monogram, AI terminal dashboard and four clickable contact slices.">
<style>
:root{--bg:#0d1117;--fg:#e6edf3;--mut:#8b949e;--line:#30363d;--card:#161b22}
@media (prefers-color-scheme:light){:root{--bg:#fff;--fg:#1f2328;--mut:#59636e;--line:#d1d9e0;--card:#f6f8fa}}
:root[data-theme=dark]{--bg:#0d1117;--fg:#e6edf3;--mut:#8b949e;--line:#30363d;--card:#161b22}
:root[data-theme=light]{--bg:#fff;--fg:#1f2328;--mut:#59636e;--line:#d1d9e0;--card:#f6f8fa}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;padding:max(16px,env(safe-area-inset-top)) 16px 40px}
main{max-width:1080px;margin:0 auto}h1{font-size:20px;margin:8px 0 2px}p{color:var(--mut);margin:4px 0 18px}
h2{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--mut);margin:28px 0 10px}
.readme{border:1px solid var(--line);border-radius:10px;background:var(--bg);padding:0;overflow:hidden}
.strip{display:flex;width:100%;line-height:0}.strip a{display:block;width:25%}.strip img{display:block;width:100%;height:auto}
.full img{display:block;width:100%;height:auto;border:1px solid var(--line);border-radius:10px}
.bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:6px}
button{background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:6px 12px;font:inherit;cursor:pointer}
small{color:var(--mut)}
</style></head><body><main>
<h1>Harshit Raj — animated profile header</h1>
<p>Four slices exactly as the README renders them (25% each), then the complete master header.</p>
<div class="bar"><button id="t">Toggle light / dark page</button><small>Hover a slice: each is its own link in the README.</small></div>
<h2>README layout — 4 slices</h2><div class="readme"><div class="strip">""" + slices + """</div></div>
<h2>Complete header</h2><div class="full"><img src=\"""" + full + """\" alt="Complete header"></div>
</main><script>
var r=document.documentElement,b=document.getElementById('t');
b.onclick=function(){var d=getComputedStyle(r).getPropertyValue('--bg').trim()==='#0d1117';r.setAttribute('data-theme',d?'light':'dark')};
</script></body></html>"""


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--pretty", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    inner = body()
    defs = base_defs() + DEFS
    files = {"full": ("profile-header-animated.svg", svg_doc(inner, defs))}
    for name, x0 in SLICES:
        files[name] = ("profile-header-%s.svg" % name, svg_doc(inner, defs, x0, 270))
    ok = True
    for key, (fn, svg) in files.items():
        if a.pretty:
            svg = svg.replace("><", ">\n<")
        probs = validate(fn, svg)
        (out / fn).write_text(svg, encoding="utf-8")
        print("%-34s %6.1f KB  %s" % (fn, len(svg.encode()) / 1024, "OK" if not probs else "PROBLEMS"))
        for p in sorted(set(probs)):
            print("   -", p)
            ok = False
        files[key] = (fn, svg)
    (out / "preview.html").write_text(preview({k: v[1] for k, v in files.items()}), encoding="utf-8")
    print("preview.html written")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
