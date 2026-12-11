"""Builds Current Focus + Let's Connect. Edit CONTENT and LINKS, then run: python build_profile_sections.py"""
from xml.etree import ElementTree
from xml.sax.saxutils import escape

# Exact profile content and existing verified profile links.
CONTENT = [("Learning", ["Generative AI & LLM Engineering", "RAG · Agentic AI · MCP", "LangGraph · FastAPI"], "#3b82f6"),
           ("Building", ["AI-powered applications", "Full-stack AI products · ML projects", "Multi-agent workflows"], "#bae6fd"),
           ("Exploring", ["AI engineering · retrieval systems", "Agent architecture · AI + full-stack", "Scalable backend systems"], "#22d3ee"),
           ("Open To", ["Data Science · AI/ML", "GenAI / AI Engineering", "Full-Stack Development"], "#818cf8")]
LINKS = [("Email", "mailto:harshitraj13579@gmail.com"), ("LinkedIn", "https://www.linkedin.com/in/harshitraj010204"),
         ("GitHub", "https://github.com/Harshitraj123"), ("Portfolio", "https://github.com/Harshitraj123/Portfolio-")]
MESSAGE = "Build with purpose. Engineer with depth. Ship what matters."

CSS = """text{font-family:"Segoe UI",Helvetica,Arial,sans-serif}.h{font-weight:900;letter-spacing:2px}
.in{animation:in .9s ease-out backwards}@keyframes in{from{opacity:0;transform:translateY(28px)}}
.run{stroke-dasharray:90 910;animation:run 5s linear infinite}@keyframes run{to{stroke-dashoffset:-1000}}
.spin{transform-box:fill-box;transform-origin:center;animation:spin 9s linear infinite}.rev{transform-box:fill-box;transform-origin:center;animation:spin 6s linear infinite reverse}@keyframes spin{to{transform:rotate(360deg)}}
.pulse{animation:pulse 2.6s ease-in-out infinite}@keyframes pulse{50%{opacity:.3}}
.bob{animation:bob 4s ease-in-out infinite}@keyframes bob{50%{transform:translateY(-8px)}}
.sweep{animation:sweep 7s linear infinite}@keyframes sweep{from{transform:translateX(-400px)}to{transform:translateX(1500px)}}
.lit{opacity:0;animation:lit 8s ease-in-out infinite}@keyframes lit{12%{opacity:.22}28%,100%{opacity:0}}
.aur{animation:aur 14s ease-in-out infinite alternate}@keyframes aur{to{transform:translate(180px,40px)}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}.m,.sweep,.run{display:none}}"""

def T(x, y, s, size, fill, extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="middle" {extra}>{escape(s)}</text>'

def delay(s): return f'style="animation-delay:{s}s"'

def particle(path, color, dur, begin):
    return f'<circle class="m" r="4" fill="{color}"><animateMotion dur="{dur}s" begin="-{begin}s" repeatCount="indefinite" path="{path}"/></circle>'

def wrap(body, view, w, h, label, a, b):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" width="{w}" height="{h}" role="img" aria-label="{escape(label)}"><style>{CSS}</style>'
            f'<defs><linearGradient id="g" x1="0" x2="1"><stop stop-color="{a}"/><stop offset=".5" stop-color="#fff"/><stop offset="1" stop-color="{b}"/></linearGradient>'
            f'<linearGradient id="s"><stop stop-color="{a}" stop-opacity="0"/><stop offset=".5" stop-color="{a}" stop-opacity=".16"/><stop offset="1" stop-color="{a}" stop-opacity="0"/></linearGradient>'
            f'<radialGradient id="a"><stop stop-color="{b}" stop-opacity=".5"/><stop offset="1" stop-color="{b}" stop-opacity="0"/></radialGradient></defs>{body}</svg>')

def heading(x, y, s, size):
    return (T(x, y, s, size, "url(#g)", 'class="h"') + f'<clipPath id="c">{T(x, y, s, size, "#000", chr(99)+"lass=\"h\"")}</clipPath>'
            f'<g clip-path="url(#c)"><rect class="sweep" y="{y-size}" width="90" height="{size+20}" fill="#fff" opacity=".8"/></g>')

def icon(i, c):
    s = f'fill="none" stroke="{c}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"'
    shapes = ["M-24-12L0-24L24-12L0 0ZM-14-4V13Q0 24 14 13V-4M24-12V10",   # learning
              "M-12-18L-28 0L-12 18M12-18L28 0L12 18M6-24L-6 24",           # building
              "M0-26A26 26 0 1 0 .1-26M10-10L4 4L-10 10L-4-4Z",             # exploring
              "M-24-8H24V20H-24ZM-9-8V-18H9V-8M-24 4H24"]                   # open to
    return f'<path d="{shapes[i]}" {s}/>'

def focus(cols):
    # Compact layout: exact original desktop aspect ratio, not squashed artwork.
    W, cw, ch = (1080, 510, 157) if cols == 2 else (540, 492, 157)
    H = 88 + (4 // cols) * 169 + 3
    o = [f'<rect width="{W}" height="{H}" rx="16" fill="#01040d"/>']
    for k, y in enumerate(range(28, H, 86)):
        d = f"M0 {y}H{W*.3:.0f}l25 25H{W*.65:.0f}l20-20H{W}"
        o.append(f'<path d="{d}" fill="none" stroke="#0d2552"/><path class="run" pathLength="1000" d="{d}" fill="none" stroke="#3b82f6" opacity=".5" {delay(-k*.9)}/>')
    o.append('<g transform="translate(54 43) scale(.72)" fill="none" stroke="#7dd3fc" stroke-width="3"><circle r="30" class="spin" stroke-dasharray="35 12"/><circle r="18" class="rev" stroke-dasharray="20 8"/><circle r="5" class="pulse" fill="#bae6fd"/><path d="M-40 0H-24M24 0H40M0-40V-24M0 24V40"/></g>')
    o.append(heading(W/2, 54, "CURRENT FOCUS", 36 if cols == 2 else 30))
    for i, (name, lines, c) in enumerate(CONTENT):
        x, y = 24 + (i % cols)*(cw+12), 88 + (i//cols)*169
        frame = f'x="{x}" y="{y}" width="{cw}" height="{ch}" rx="14"'
        o.append(f'<g class="in" {delay(i*.25)}><rect {frame} fill="#06132e" fill-opacity=".92" stroke="#1e407c"/><rect class="lit" {frame} fill="{c}" {delay(i*2)}/>'
                 f'<rect class="run" pathLength="1000" {frame} fill="none" stroke="{c}" stroke-width="2.5" {delay(-i*1.2)}/>'
                 f'<g transform="translate({x+38} {y+37}) scale(.58)"><g class="bob" {delay(-i)}>{icon(i, c)}</g></g>'
                 + T(x+cw-35, y+40, f"0{i+1}", 27, c, 'class="h pulse"')
                 + T(x+cw/2, y+40, name.upper(), 24, "#fff", 'font-weight="800"')
                 + "".join(T(x+cw/2, y+77+j*26, l, 19, "#dbeafe") for j, l in enumerate(lines))
                 + f'<circle class="pulse" cx="{x+66}" cy="{y+37}" r="4" fill="{c}" {delay(i*.4)}/></g>')
    gaps = [f"M{W/2} 88V{H-15}", f"M24 251H{W-24}"] if cols == 2 else [f"M{W/2} {88+ch+i*169}v12" for i in range(3)]
    for i, p in enumerate(gaps):
        o += [particle(p, "#bae6fd", 4 if cols == 2 else 1.5, k*1.3+i*.4) for k in range(3)]
    o.append(f'<rect class="sweep" width="120" height="{H}" fill="url(#s)" opacity=".55"/>')
    label = "Current focus. " + " ".join(f"{n}: {' '.join(l)}." for n, l, _ in CONTENT)
    return wrap("".join(o), f"0 0 {W} {H}", W, H, label, "#3b82f6", "#1d4ed8")

def connect_scene():
    # Original Connect size: 1080 x 264, with a compact clickable card row.
    o = ['<rect width="1080" height="264" fill="#05020d"/>']
    for k, (x, y, rx) in enumerate([(135, 48, 342), (675, 124, 414), (315, 235, 378)]):
        o.append(f'<ellipse class="aur" cx="{x}" cy="{y}" rx="{rx}" ry="85" fill="url(#a)" {delay(-k*5)}/>')
    o.append(heading(540, 48, "LET’S CONNECT", 39))
    o.append(T(540, 81, MESSAGE, 21, "#e2e8f0", 'font-weight="600"'))
    net = "M135 109Q270 91 405 109T675 109T945 109"
    o.append(f'<path d="{net}M135 109V134M405 109V134M675 109V134M945 109V134" fill="none" stroke="#6d28d9" stroke-width="2"/>')
    o += [particle(net, "#f0abfc", 6, k*2) for k in range(3)]
    for i, (name, _) in enumerate(LINKS):
        x = i*270
        frame = f'x="{x+12}" y="134" width="246" height="116" rx="14"'
        stroke = 'fill="none" stroke="#f5f3ff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"'
        d = ["M-40-26H40V26H-40ZM-40-26L0 6L40-26", "M0-30a13 13 0 1 0 .1 0M-30 30Q-30 4 0 4T30 30",
             "M-22-18V18M-22 6Q22 6 22-12M-22-30a6 6 0 1 0 .1 0M-22 20a6 6 0 1 0 .1 0M22-24a6 6 0 1 0 .1 0",
             "M0-34a34 34 0 1 0 .1 0M-34 0H34M0-34Q-34 0 0 34Q34 0 0-34"][i]
        o.append(f'<g class="in" {delay(.3+i*.3)}><rect {frame} fill="#10062a" fill-opacity=".88" stroke="#4c1d95"/><rect class="lit" {frame} fill="#c084fc" {delay(i*2)}/>'
                 f'<rect class="run" pathLength="1000" {frame} fill="none" stroke="{"#f472b6" if i % 2 else "#c084fc"}" stroke-width="2.5" {delay(-i*1.2)}/>'
                 f'<g transform="translate({x+135} 173) scale(.57)"><circle class="pulse" r="58" fill="url(#a)"/><g class="bob" {delay(-i)}><path d="{d}" {stroke}/></g></g>'
                 + T(x+135, 231, name, 23, "#fff", 'font-weight="800"') + '</g>'
                 + f'<circle class="pulse" cx="{x+135}" cy="109" r="4" fill="#f0abfc" {delay(i*.5)}/>')
    for k in range(14):
        o.append(particle(f"M{30+k*76} {257-(k%3)*28}q15-55 0-110", "#cbd5e1", 9+k%4, k))
    o.append('<rect class="sweep" width="120" height="264" fill="url(#s)" opacity=".55"/>')
    return "".join(o)

def save(name, data):
    ElementTree.fromstring(data)
    open(name, "w", encoding="utf-8").write(data)

save("current-focus-animated.svg", focus(2))
save("current-focus-mobile.svg", focus(1))
scene = connect_scene()
def crop(x, y, w, h, label): return wrap(scene, f"{x} {y} {w} {h}", w, h, label, "#c084fc", "#7c3aed")
save("lets-connect-animated.svg", crop(0, 0, 1080, 264, "Let's connect. " + MESSAGE))
save("connect-header.svg", crop(0, 0, 1080, 122, "Let's connect. " + MESSAGE))
row = ""
for i, (name, url) in enumerate(LINKS):
    f = f"connect-{name.lower()}.svg"
    save(f, crop(i*270, 122, 270, 142, name))
    row += f'<a href="{url}"><img src="./assets/{f}" width="25%" align="top" alt="{name}"></a>'
open("README-snippet.md", "w").write(
    '<picture><source media="(max-width: 600px)" srcset="./assets/current-focus-mobile.svg">'
    '<img src="./assets/current-focus-animated.svg" width="100%" alt="Current focus: learning, building, exploring and open to"></picture>\n\n'
    f'<p><img src="./assets/connect-header.svg" width="100%" align="top" alt="Let\'s connect. {MESSAGE}"><br>{row}</p>\n')
