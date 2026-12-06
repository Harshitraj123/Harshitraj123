"""Enhance the generated contribution SVG using GitHub calendar data."""
import json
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
      <rect x="{x}" y="865" width="404" height="115" rx="13" fill="#0d1120" stroke="#263e66"/>
      <rect x="{x}" y="865" width="404" height="115" rx="13" fill="none" stroke="#f5c85e" stroke-opacity=".18">
        <animate attributeName="stroke-opacity" values=".18;.85;.18" dur="5s" begin="{index * .5}s" repeatCount="indefinite"/>
      </rect>
      <text x="{x+202}" y="891" text-anchor="middle" font-size="15" font-weight="700" letter-spacing="1" fill="#d3d9eb">{label}</text>
      <text x="{x+202}" y="934" text-anchor="middle" font-size="38" font-weight="800" fill="#ffc837">{value}
        <animate attributeName="opacity" values=".8;1;1;.8" dur="5s" begin="{index * .5}s" repeatCount="indefinite"/>
      </text>
      <text x="{x+202}" y="961" text-anchor="middle" font-size="13" fill="#aab5ca">{detail}</text>
    </g>''')
footer = '<g font-family="Arial,sans-serif">' + "".join(cards) + '</g>'
footer += '<text x="640" y="1000" text-anchor="middle" font-size="12" fill="#aab5ca">Contribution calendar: ' + str(days[0][0]) + ' / ' + str(days[-1][0]) + ' · Visible GitHub activity</text>'
svg = svg.replace("</svg>", footer + "</svg>", 1)
root = ET.fromstring(svg)
assert root.get("viewBox") == "0 0 1280 1010"
assert svg.count('repeatCount="indefinite"') > 6
GRAPH.write_text(svg, encoding="utf-8")
print(f"Calendar verified: total={calendar['totalContributions']}, current={current}, longest={longest}")
