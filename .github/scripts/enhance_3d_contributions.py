"""Enhance the generated contribution SVG using GitHub calendar data."""
import json
import math
import re
import subprocess
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

GRAPH = Path("profile-3d-contrib/profile-night-animated.svg")
QUERY = """query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""

response = json.loads(subprocess.check_output(
    ["gh", "api", "graphql", "-f", "query=" + QUERY, "-f", "login=Harshitraj123"],
    text=True,
))
if response.get("errors"):
    raise RuntimeError("GitHub calendar query returned errors")
calendar = response["data"]["user"]["contributionsCollection"]["contributionCalendar"]
days = sorted(
    (date.fromisoformat(d["date"]), int(d["contributionCount"]))
    for week in calendar["weeks"] for d in week["contributionDays"]
)
if not days:
    raise RuntimeError("Empty contribution calendar")
if len({d for d, _ in days}) != len(days):
    raise RuntimeError("Duplicate calendar days")
assert all(b[0] - a[0] == timedelta(days=1) for a, b in zip(days, days[1:]))
assert sum(n for _, n in days) == calendar["totalContributions"]

longest = run = 0
for _, count in days:
    run = run + 1 if count > 0 else 0
    longest = max(longest, run)
# Today can still receive contributions, so a zero today does not
# break a streak that was active through yesterday.
current = 0
tail = days[:-1] if days[-1][1] == 0 else days
for _, count in reversed(tail):
    if not count:
        break
    current += 1

svg = GRAPH.read_text(encoding="utf-8")
assert 'viewBox="0 0 1280 850"' in svg
assert "<animate" in svg

# Preserve the original growth, radar and language animations. Replay
# them with a long pause in the fully drawn state for readability.
def loop_animation(match):
    tag = match.group(0)
    values = re.search(r'values="([^"]+)"', tag)
    if not values or 'repeatCount="1"' not in tag:
        return tag
    frames = values.group(1).split(";")
    if len(frames) < 2:
        return tag
    times = [0.2 * i / (len(frames) - 1) for i in range(len(frames))]
    frames.extend([frames[-1], frames[0]])
    times.extend([0.94, 1.0])
    tag = re.sub(r'values="[^"]+"', 'values="' + ";".join(frames) + '"', tag)
    tag = re.sub(r'\s+keyTimes="[^"]+"', "", tag)
    tag = re.sub(r'dur="[^"]+"', 'dur="15s"', tag)
    tag = tag.replace('repeatCount="1"', 'repeatCount="indefinite"')
    return tag[:-1] + ' keyTimes="' + ";".join(f"{t:.4f}" for t in times) + '">'

svg = re.sub(r'<animate(?:Transform)?\b[^>]*>', loop_animation, svg)

# Pure black canvas, including the separators between the language slices.
svg = svg.replace("#00000f", "#000000")

# User-selected language focus, not measured repository usage.
# The actual source-byte language statistics remain in Coding Profiles.
pie_start = svg.index('<g transform="translate(40, 520)">')
pie_end = svg.index('<g><text style="font-size: 32px; font-weight: bold;"', pie_start)
segments = [
    ("Jupyter Notebook", 52.31, "#DA5B0B"),
    ("Python", 27.18, "#3572A5"),
    ("JavaScript", 12.24, "#f1e05a"),
    ("TypeScript", 3.17, "#3178c6"),
    ("HTML", 2.08, "#e34c26"),
    ("Other", 3.02, "#737373"),
]
assert math.isclose(sum(pct for _, pct, _ in segments), 100.0, abs_tol=1e-9)
label_count = len(segments)
pie = ['<g transform="translate(40, 520)" aria-label="Custom language focus, not measured GitHub usage">']
pie.append('<g transform="translate(273, 0)">')
for index, (label, pct, color) in enumerate(segments):
    y = 48.75 + index * 32.5
    phase = index * 0.65
    pie.append(f'<rect x="0" y="{y-10.5:.2f}" width="21" height="21" fill="{color}"/>'
               f'<text dominant-baseline="middle" x="26" y="{y:.2f}" fill="#f4f4f4" font-weight="700" font-size="19">{label} · {pct:.2f}%'
               f'<animate attributeName="fill" values="#f4f4f4;#ffd35a;#f4f4f4;#f4f4f4" keyTimes="0;.18;.38;1" dur="5s" begin="{phase:.2f}s" repeatCount="indefinite"/>'
               f'<animateTransform attributeName="transform" type="translate" values="0 0;4 0;0 0;0 0" keyTimes="0;.18;.38;1" dur="5s" begin="{phase:.2f}s" repeatCount="indefinite"/></text>')
pie.append('</g><g transform="translate(130, 130)" aria-label="Complete static custom language focus donut">')
pie.append('<circle cx="0" cy="0" r="91" fill="none" stroke="#737373" stroke-width="52"><title>Other 3.02%</title></circle>')
circumference = 2 * math.pi * 91
offset = 0.0
for label, pct, color in segments[:-1]:
    length = circumference * pct / 100
    pie.append(f'<circle cx="0" cy="0" r="91" fill="none" stroke="{color}" stroke-width="52" stroke-linecap="butt" transform="rotate(-90)" '
               f'stroke-dasharray="{length:.6f} {circumference-length:.6f}" stroke-dashoffset="{-offset:.6f}"><title>{label} {pct:.2f}%</title></circle>')
    offset += length
pie.append('</g><text x="13" y="273" fill="#bcbcbc" font-size="13" font-weight="600">CUSTOM LANGUAGE FOCUS · NOT MEASURED USAGE</text></g>')
svg = svg[:pie_start] + "".join(pie) + svg[pie_end:]

svg = svg.replace('height="850" viewBox="0 0 1280 850"', 'height="1010" viewBox="0 0 1280 1010"', 1)
svg = svg.replace('width="1280" height="850" class="fill-bg"', 'width="1280" height="1010" class="fill-bg"', 1)
cards = []
for index, (label, value, detail) in enumerate([
    ("TOTAL CONTRIBUTIONS", f'{calendar["totalContributions"]:,}', "Past year"),
    ("CURRENT STREAK", f"{current:,}", "Consecutive active days"),
    ("LONGEST STREAK", f"{longest:,}", "Within past year"),
]):
    x = 24 + index * 414
    cards.append(f'''<g>
      <defs><clipPath id="metric-clip-{index}"><rect x="{x}" y="865" width="404" height="115" rx="14"/></clipPath></defs>
      <rect x="{x}" y="865" width="404" height="115" rx="14" fill="url(#metric-gold)" stroke="#e0aa2c" stroke-width="1.5"/>
      <g clip-path="url(#metric-clip-{index})">
        <path d="M{x-125} 865H{x-65}L{x-125} 980H{x-185}Z" fill="#ffffff" opacity=".18">
          <animateTransform attributeName="transform" type="translate" values="0 0;620 0;620 0" keyTimes="0;.60;1" dur="6s" begin="{index * .6}s" repeatCount="indefinite"/>
        </path>
      </g>
      <rect x="{x+1}" y="866" width="402" height="113" rx="13" fill="none" stroke="#fff5bd" stroke-width="2" stroke-opacity=".25">
        <animate attributeName="stroke-opacity" values=".25;1;.25" dur="4s" begin="{index * .5}s" repeatCount="indefinite"/>
      </rect>
      <text x="{x+202}" y="890" text-anchor="middle" font-size="15" font-weight="800" letter-spacing="1" fill="#382600">{label}</text>
      <text x="{x+202}" y="937" text-anchor="middle" font-size="43" font-weight="800" fill="#211600">{value}
        <animate attributeName="opacity" values=".88;1;1;.88" dur="4s" begin="{index * .5}s" repeatCount="indefinite"/>
      </text>
      <text x="{x+202}" y="962" text-anchor="middle" font-size="14" font-weight="600" fill="#503500">{detail}</text>
    </g>''')
footer = '<defs><linearGradient id="metric-gold" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#f3be35"/><stop offset=".5" stop-color="#ffe58a"/><stop offset="1" stop-color="#dba229"/></linearGradient></defs>'
footer += '<g font-family="Arial,sans-serif">' + "".join(cards) + '</g>'
footer += '<text x="640" y="1000" text-anchor="middle" font-size="12" fill="#aab5ca">Contribution calendar: ' + str(days[0][0]) + ' / ' + str(days[-1][0]) + ' · Visible GitHub activity</text>'
svg = svg.replace("</svg>", footer + "</svg>", 1)
root = ET.fromstring(svg)
assert root.get("viewBox") == "0 0 1280 1010"
assert svg.count('repeatCount="indefinite"') > 6
assert "fill: #000000" in svg and "metric-gold" in svg
assert label_count > 0
Path("profile-3d-contrib/profile-night-complete.svg").write_text(svg, encoding="utf-8")
print(f"Calendar verified: total={calendar['totalContributions']}, current={current}, longest={longest}")
