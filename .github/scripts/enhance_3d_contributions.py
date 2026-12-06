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

# Keep the language donut and color swatches static; animate only the labels.
pie_start = svg.index('<g transform="translate(40, 520)">')
pie_end = svg.index('<g><text style="font-size: 32px; font-weight: bold;"', pie_start)
pie = svg[pie_start:pie_end]
ring_start = '<g transform="translate(130, 130)">'
assert ring_start in pie

# Animate each legend label with a staggered highlight and gentle movement.
# Remove its old fade so the text never vanishes.
label_count = 0
def animate_label(match):
    global label_count
    tag, label = match.group(1), match.group(2)
    phase = label_count * 0.65
    label_count += 1
    tag = tag.replace('class="fill-fg"', 'fill="#f4f4f4" font-weight="700"')
    return (tag + label
        + f'<animate attributeName="fill" values="#f4f4f4;#ffd35a;#f4f4f4;#f4f4f4" '
          f'keyTimes="0;.18;.38;1" dur="5s" begin="{phase}s" repeatCount="indefinite"/>'
        + f'<animateTransform attributeName="transform" type="translate" '
          f'values="0 0;4 0;0 0;0 0" keyTimes="0;.18;.38;1" dur="5s" '
          f'begin="{phase}s" repeatCount="indefinite"/></text>')
pie = re.sub(
    r'(<text dominant-baseline="middle" x="26"[^>]*>)([^<]+)<animate[^>]*></animate></text>',
    animate_label, pie,
)
assert label_count > 0, "Language legend not found"
# Remove the original opacity animations from the slices and color swatches.
pie = re.sub(r'<animate\b[^>]*attributeName="fill-opacity"[^>]*></animate>', "", pie)
assert "<animate" not in pie[pie.index(ring_start):], "Donut must remain static"
# Draw a solid full ring first, then overlay the other exact data segments.
# This eliminates gaps even when a large arc is rendered inconsistently.
start = pie.index(ring_start)
end = pie.index("</g>", start)
segments = re.findall(
    r'<path\b[^>]*style="fill: (#[0-9a-fA-F]+);"[^>]*><title>([^<]+) (\d+)</title></path>',
    pie[start:end],
)
assert segments, "No language distribution segments found"
total = sum(int(count) for _, _, count in segments)
assert total > 0
def ring_color(color, label):
    return "#737373" if label.lower() == "other" else color
circumference = 2 * math.pi * 91
color, label, count = segments[-1]
ring = [f'<g transform="translate(130, 130)" aria-label="Complete static language distribution donut">'
        f'<circle cx="0" cy="0" r="91" fill="none" stroke="{ring_color(color, label)}" stroke-width="52">'
        f'<title>{label} {count}</title></circle>']
offset = 0.0
for color, label, count in segments[:-1]:
    length = circumference * int(count) / total
    if length:
        ring.append(
            f'<circle cx="0" cy="0" r="91" fill="none" stroke="{ring_color(color, label)}" '
            f'stroke-width="52" stroke-linecap="butt" transform="rotate(-90)" '
            f'stroke-dasharray="{length:.6f} {circumference-length:.6f}" stroke-dashoffset="{-offset:.6f}">'
            f'<title>{label} {count}</title></circle>'
        )
    offset += length
pie = pie[:start].replace('fill="#444444" class="stroke-bg"', 'fill="#737373" class="stroke-bg"') + "".join(ring) + pie[end:]
svg = svg[:pie_start] + pie + svg[pie_end:]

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
