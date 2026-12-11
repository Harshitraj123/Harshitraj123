"""Render the animated isometric dashboard from the shared snapshot (CSS only, no JS)."""
import argparse, datetime as dt, json, math, random, re, sys
import xml.etree.ElementTree as ET
from contribution_data import validate, stats, snapshot_id

LANGS = [("Jupyter Notebook", 52.31, "#8b5cf6", "Jy"), ("Python", 27.18, "#2f7bff", "Py"),
         ("JavaScript", 12.24, "#22d3ee", "JS"), ("TypeScript", 3.17, "#c084fc", "TS"),
         ("HTML", 2.08, "#34d399", "<>"), ("Other", 3.02, "#cbd5e1", "+")]
TOP = ["#10172a", "#173b8f", "#1d5cff", "#2f8cff", "#67e8f9"]
LEFT = ["#090e1b", "#0e2459", "#12389f", "#1b58b8", "#2aa6c4"]
RIGHT = ["#060a14", "#0a1a42", "#0d2a78", "#134189", "#1d7895"]

def text(x, y, s, size=14, fill="#cbd5e1", anchor="start", extra=""):
    s = str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" {extra}>{s}</text>'

def pts(*p):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in p)

def panel(x, y, w, h, title=""):
    return (f'<path d="M{x+14} {y}H{x+w}V{y+h-14}L{x+w-14} {y+h}H{x}V{y+14}Z" fill="#050914" stroke="#1e3a6e"/>'
            + (text(x+20, y+30, title, 15, "#fff") if title else ""))

def counter(x, y, value, delay):
    out, cx = [], x
    for i, ch in enumerate(f"{value:,}"):
        if ch == ",":
            out.append(text(cx, y, ",", 32, "#fff")); cx += 10; continue
        col = "".join(text(10, 31 + (n - int(ch)) * 40, n, 32, "#fff", "middle") for n in range(10))
        out.append(f'<svg x="{cx}" y="{y-31}" width="20" height="40"><g class="r{ch}" style="animation-delay:{delay+i*.08:.2f}s">{col}</g></svg>')
        cx += 20
    return "".join(out)

def render(snap):
    s, days, sid = stats(snap), snap["days"], snapshot_id(snap)
    best = max(s["best"], 1)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 1400" width="100%" data-snapshot="{sid}" role="img" aria-label="{snap["login"]}: {s["total"]} contributions in the past year">']
    rolls = "".join(f"@keyframes k{n}{{from{{transform:translateY({n*40}px)}}}}.r{n}{{animation:k{n} 1.8s cubic-bezier(.2,.8,.2,1) backwards}}" for n in range(10))
    o.append('<style>text{font-family:"Segoe UI",Helvetica,Arial,sans-serif;font-variant-numeric:tabular-nums}'
        '.t{transform-box:fill-box;transform-origin:50% 100%;animation:rise 1.1s cubic-bezier(.2,1.3,.4,1) backwards}'
        '@keyframes rise{from{transform:scaleY(.02);opacity:0}}'
        '.w{opacity:0;animation:wave 6s linear infinite}@keyframes wave{0%,14%,100%{opacity:0}6%{opacity:.75}}'
        '.pk{animation:pulse 2.4s ease-in-out infinite}@keyframes pulse{50%{opacity:.2}}'
        '.scan{animation:scan 9s linear infinite}@keyframes scan{from{transform:translateX(-200px)}to{transform:translateX(1300px)}}'
        '.spin{animation:spin 6s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}'
        '.flow{stroke-dasharray:6 90;animation:flow 4s linear infinite}@keyframes flow{to{stroke-dashoffset:-192}}'
        '.p{animation:float 8s ease-in-out infinite}@keyframes float{50%{transform:translateY(-22px);opacity:.1}}'
        '.fade{animation:fade 1s 1.6s backwards}@keyframes fade{from{opacity:0}}'
        '.seg{animation:seg 1.6s ease-out backwards}@keyframes seg{from{stroke-dasharray:0 1000}}'
        + rolls + '@media (prefers-reduced-motion:reduce){*{animation:none!important}.scan,.flow{display:none}}</style>')
    o.append('<defs><linearGradient id="beam"><stop stop-color="#22d3ee" stop-opacity="0"/><stop offset=".5" stop-color="#22d3ee" stop-opacity=".22"/><stop offset="1" stop-color="#a855f7" stop-opacity="0"/></linearGradient>'
             '<radialGradient id="glow"><stop stop-color="#6d28d9" stop-opacity=".35"/><stop offset="1" stop-color="#6d28d9" stop-opacity="0"/></radialGradient></defs>')
    o.append('<rect width="1200" height="1400" fill="#000"/><ellipse cx="600" cy="400" rx="590" ry="270" fill="url(#glow)"/>')
    for path in ("M0 118H300l30 30H470", "M1200 560H940l-30 30H760", "M40 620V520l40-40V430"):
        o.append(f'<path d="{path}" fill="none" stroke="#16213f"/><path class="flow" d="{path}" fill="none" stroke="#a855f7" stroke-width="2"/>')
    rnd = random.Random(7)
    for i in range(36):
        o.append(f'<circle class="p" cx="{rnd.randint(20,1180)}" cy="{rnd.randint(90,620)}" r="{rnd.choice([1,1.5,2])}" fill="{rnd.choice(["#22d3ee","#a855f7","#cbd5e1"])}" style="animation-delay:-{rnd.random()*8:.1f}s"/>')
    o.append(text(40, 55, "Contribution observatory", 34, "#fff", extra='font-weight="600"'))
    o.append(text(40, 84, f'{snap["login"]}   |   {days[0]["date"]} to {days[-1]["date"]}', 15))
    o.append(text(1160, 55, f'{s["total"]:,} contributions', 24, "#34d399", "end"))
    # isometric calendar: week axis (18,6), weekday axis (-12,9)
    ox, oy = 154, 185
    def at(w, d): return ox + w*18 - d*12, oy + w*6 + d*9
    peaks = []
    for day in sorted(days, key=lambda q: q["week"]*6 + q["weekday"]*9):
        w, d, c, lv = day["week"], day["weekday"], day["count"], day["level"]
        x, y = at(w, d)
        h = 3 + (92 * c / best if c else 0)
        a, b, cc, e = (x, y-h), (x+16, y+5.33-h), (x+6, y+12.8-h), (x-10, y+7.5-h)
        down = lambda p: (p[0], p[1]+h)
        o.append(f'<g class="t" style="animation-delay:{w*.035+d*.02:.2f}s"><title>{day["date"]}: {c}</title>'
                 f'<polygon points="{pts(e, cc, down(cc), down(e))}" fill="{LEFT[lv]}"/>'
                 f'<polygon points="{pts(cc, b, down(b), down(cc))}" fill="{RIGHT[lv]}"/>'
                 f'<polygon points="{pts(a, b, cc, e)}" fill="{TOP[lv]}" stroke="{"#67e8f9" if c else "#1b2745"}" stroke-width=".7"/>'
                 + (f'<polygon class="w" points="{pts(a, b, cc, e)}" fill="#c084fc" style="animation-delay:{3+w*.07+d*.04:.2f}s"/>' if c else "") + '</g>')
        if c and c == s["best"]:
            peaks.append((x+3, y-h+6, day))
    for x, y, day in peaks:
        o.append(f'<ellipse class="pk" cx="{x}" cy="{y}" rx="17" ry="9" fill="none" stroke="#34d399" stroke-width="2"/>')
    if peaks:
        x, y, day = peaks[-1]
        lx = min(max(x, 110), 1090)
        o.append(f'<g class="fade"><path d="M{x} {y-10}L{lx} {y-42}" stroke="#34d399"/>' + text(lx, y-49, f'Peak {day["count"]} on {day["date"]}', 13, "#34d399", "middle") + '</g>')
    seen = None
    for day in days:
        if day["weekday"] == 0 and day["date"][5:7] != seen:
            seen = day["date"][5:7]
            x, y = at(day["week"], 7.9)
            if day["week"] < 51:
                o.append(text(x, y+8, dt.date.fromisoformat(day["date"]).strftime("%b"), 12, "#94a3b8", "middle"))
    o.append('<rect class="scan" y="100" width="150" height="510" fill="url(#beam)"/>')
    # stat cards
    cards = [("Total contributions", s["total"]), ("Active days", s["active"]), ("Current streak (days)", s["current"]), ("Longest streak (days)", s["longest"]),
             ("Best single day", s["best"]), ("Public repositories", snap["repos"]), ("Repository stars", snap["stars"]), ("Repository forks", snap["forks"])]
    for i, (label, val) in enumerate(cards):
        x, y = 40 + (i % 4)*284, 630 + (i//4)*106
        o.append(panel(x, y, 268, 92) + text(x+20, y+28, label, 14) + counter(x+20, y+72, val, .3+i*.12))
        o.append(f'<path class="flow" d="M{x+14} {y}H{x+268}" stroke="{"#34d399" if i in (1,2) else "#22d3ee"}" stroke-width="2"/>')
    # monthly bars
    o.append(panel(40, 856, 740, 230, "Monthly activity"))
    months = list(s["months"].items()); top = max(max(v for _, v in months), 1); step = 700/len(months)
    for i, (m, v) in enumerate(months):
        x, h = 60 + i*step, 125*v/top
        o.append(f'<rect class="t" x="{x+8:.1f}" y="{1052-h:.1f}" width="{step-18:.1f}" height="{h:.1f}" fill="#2f7bff" stroke="#67e8f9" style="animation-delay:{1+i*.08:.2f}s"/>')
        o.append(text(x+step/2, 1043-h, v, 12, "#fff", "middle") + text(x+step/2, 1072, dt.date.fromisoformat(m+"-01").strftime("%b"), 12, anchor="middle"))
    # weekday radar
    o.append(panel(796, 856, 364, 230, "Activity radar by weekday"))
    wd = [sum(q["count"] for q in days if q["weekday"] == i) for i in range(7)]
    cx, cy, R, mx = 978, 986, 70, max(max(wd), 1)
    def polar(i, r): return cx + r*math.sin(i*math.tau/7), cy - r*math.cos(i*math.tau/7)
    for k in (1/3, 2/3, 1):
        o.append(f'<polygon points="{pts(*[polar(i, R*k) for i in range(7)])}" fill="none" stroke="#1e3a6e"/>')
    o.append(f'<polygon class="fade" points="{pts(*[polar(i, R*v/mx) for i, v in enumerate(wd)])}" fill="#8b5cf6" fill-opacity=".35" stroke="#22d3ee" stroke-width="2"/>')
    o.append(f'<g class="spin" style="transform-origin:{cx}px {cy}px"><path d="M{cx} {cy}V{cy-R}A{R} {R} 0 0 1 {cx+R*.64:.1f} {cy-R*.77:.1f}Z" fill="#22d3ee" opacity=".2"/></g>')
    for i, n in enumerate("Sun Mon Tue Wed Thu Fri Sat".split()):
        x, y = polar(i, R+16); o.append(text(x, y+4, n, 11, anchor="middle"))
    # language donut (fixed custom values, never API-derived)
    o.append(panel(40, 1102, 1120, 240, "Custom language focus") + text(60, 1152, "Self-described focus, not measured repository usage", 12, "#94a3b8"))
    r, C, acc = 100, math.tau*100, 0
    segs = []
    for i, (_, pct, col, _) in enumerate(LANGS):
        segs.append((col, C*pct/100, C*acc/100, i)); acc += pct
    for depth in range(18, -1, -3):
        o.append(f'<g transform="translate(300 {1235+depth}) scale(1 .55) rotate(-90)" opacity="{1 if depth == 0 else .35}">')
        for col, ln, off, i in segs:
            o.append(f'<circle class="seg" r="{r}" fill="none" stroke="{col}" stroke-width="42" stroke-dasharray="{max(ln-2,1):.1f} {C:.1f}" stroke-dashoffset="{-off:.1f}" style="animation-delay:{.8+i*.25:.2f}s"/>')
        o.append('</g>')
    for i, (name, pct, col, mark) in enumerate(LANGS):
        x, y = 540 + (i % 2)*310, 1160 + (i//2)*58
        o.append(f'<g class="fade" style="animation-delay:{1+i*.2:.1f}s"><rect x="{x}" y="{y}" width="38" height="38" rx="8" fill="#000" stroke="{col}" stroke-width="2"/>'
                 + text(x+19, y+25, mark, 15, col, "middle") + text(x+50, y+16, name, 14) + text(x+50, y+36, f"{pct:.2f}%", 18, "#fff") + '</g>')
    # legend
    o.append(text(40, 1378, "Less", 13))
    for i, col in enumerate(TOP):
        o.append(f'<rect class="pk" x="{78+i*24}" y="1366" width="16" height="16" fill="{col}" stroke="#1e3a6e" style="animation-delay:{i*.3:.1f}s"/>')
    o.append(text(204, 1378, "More", 13))
    if snap.get("source") != "github-graphql":
        o.append('<rect x="330" y="100" width="540" height="38" fill="#7f1d1d"/>' + text(600, 125, "Animated preview: sample data, not real statistics", 18, "#fff", "middle"))
    o.append(text(1160, 1378, f"Snapshot {sid}", 12, "#64748b", "end") + "</svg>")
    return "".join(o)

def check_svg(path, sid):
    raw = open(path, encoding="utf-8").read()
    root = ET.fromstring(raw)
    assert root.tag.endswith("svg"), f"{path}: not SVG"
    assert root.get("data-snapshot") == sid, f"{path}: built from a different snapshot"
    assert not re.search(r"<script|<foreignObject|\son\w+=|href=[\"']https?:|url\([\"']?https?:|@import", raw, re.I), f"{path}: unsafe or external content"
    assert len(raw.encode()) < 1_500_000, f"{path}: too large"

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="contribution-snapshot.json")
    ap.add_argument("--out", default="3d-contribution-graph.svg")
    ap.add_argument("--preview", action="store_true", help="allow non-API sample data")
    ap.add_argument("--check", nargs="*", help="validate SVGs against the snapshot")
    a = ap.parse_args()
    snap = json.load(open(a.data))
    validate(snap)
    sid = snapshot_id(snap)
    if a.check is not None:
        for p in a.check:
            check_svg(p, sid)
        sys.exit(0)
    assert a.preview or snap.get("source") == "github-graphql", "refusing non-API data"
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(render(snap))
    check_svg(a.out, sid)
