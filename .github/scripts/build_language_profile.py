"""Render source-byte language usage across original public repositories."""
import json
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from html import escape
from pathlib import Path

OWNER = "Harshitraj123"

def api(endpoint):
    return json.loads(subprocess.check_output(["gh", "api", endpoint], text=True))

repos = []
page = 1
while True:
    batch = api(f"users/{OWNER}/repos?type=owner&per_page=100&page={page}")
    repos.extend(r for r in batch if not r["fork"] and not r["private"])
    if len(batch) < 100:
        break
    page += 1

totals = Counter()
for repo in repos:
    totals.update(api(f'repos/{OWNER}/{repo["name"]}/languages'))
total = sum(totals.values())
assert total > 0, "No language bytes returned"
ranked = totals.most_common(8)
remaining = total - sum(v for _, v in ranked)
if remaining:
    ranked.append(("Other", remaining))

logos = json.loads(Path("assets/language-logos.json").read_text(encoding="utf-8"))
colors = {
    "Jupyter Notebook": "#F37626", "Python": "#3572A5",
    "JavaScript": "#f1e05a", "CSS": "#563d7c", "Java": "#b07219",
    "TypeScript": "#3178c6", "HTML": "#e34c26", "Dockerfile": "#2496ed",
    "C++": "#f34b7d", "C": "#a8b9cc", "Shell": "#89e051", "SCSS": "#c6538c",
    "SQL": "#e38c00", "Other": "#9ca3af",
}
fallback_colors = ["#d8a84b", "#56c1a8", "#b99ad8", "#e89d8b"]
base = Path("assets/gold-coding-profile.svg").read_text(encoding="utf-8")
rows = (len(ranked) + 1) // 2
height = 282 + rows * 52 + 40
base = base.replace('height="180" viewBox="0 0 1080 180"', f'height="{height}" viewBox="0 0 1080 {height}"', 1)
base = base.replace('width="1078" height="178"', f'width="1078" height="{height-2}"', 1)
base = base.replace('width="1076" height="176"', f'width="1076" height="{height-4}"', 1)
base = base.replace("</svg>", "", 1)
base += '<g font-family="Arial,sans-serif">'
base += '<path d="M32 175H1048" stroke="#9e762b"/>'
base += '<text x="32" y="211" font-size="26" font-weight="800" fill="#fff0c4">MOST USED LANGUAGES</text>'
base += '<text x="1048" y="208" font-size="13" text-anchor="end" font-weight="600" fill="#d8b76c">ORIGINAL PUBLIC REPOSITORIES</text>'
base += '<defs><clipPath id="usage-bar"><rect x="32" y="232" width="1016" height="18" rx="9"/></clipPath></defs>'
base += '<g clip-path="url(#usage-bar)"><rect x="32" y="232" width="1016" height="18" fill="#241a0a"/>'
x = 32.0
for index, (name, value) in enumerate(ranked):
    width = 1016 * value / total
    color = colors.get(name, fallback_colors[index % len(fallback_colors)])
    base += f'<rect x="{x:.4f}" y="232" width="{width:.4f}" height="18" fill="{color}"/>'
    x += width
base += '</g>'
for index, (name, value) in enumerate(ranked):
    col, row = divmod(index, rows)
    x, y = 32 + col * 518, 267 + row * 52
    label = escape(name)
    share = 100 * value / total
    pct = f"{share:.1f}%" if share >= 0.05 else "<0.1%"
    logo = logos.get(name)
    base += f'<rect x="{x}" y="{y}" width="498" height="44" rx="9" fill="#241a0a" stroke="#79591e"/>'
    base += f'<g transform="translate({x+10} {y+6})">'
    if logo:
        base += logo
    else:
        # A text tile rather than a fabricated logo for unrecognized languages.
        mark = escape(name[:3].upper())
        base += f'<rect width="32" height="32" rx="6" fill="#60451b"/><text x="16" y="20" text-anchor="middle" font-size="11" font-weight="800" fill="#ffe7a5">{mark}</text>'
    base += '</g>'
    base += f'<text x="{x+54}" y="{y+28}" font-size="18" font-weight="700" fill="#f8eed7">{label}</text>'
    base += f'<text x="{x+482}" y="{y+28}" font-size="18" font-weight="800" fill="#ffd96c" text-anchor="end">{escape(pct)}</text>'
base += f'<text x="32" y="{height-17}" font-size="12" fill="#e4cc98">GitHub-reported source bytes · excludes forks and private repositories · {len(repos)} original public repositories</text></g></svg>'
root = ET.fromstring(base)
assert root.get("viewBox") == f"0 0 1080 {height}"
out = Path("assets/gold-coding-language-profile.svg")
out.write_text(base, encoding="utf-8")
print("Verified language totals:", dict(ranked), "Total bytes:", total)
