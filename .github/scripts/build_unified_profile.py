"""Generate the unified profile panel from real counter sources."""
import datetime
import json
import re
import subprocess
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

def api(endpoint):
    return json.loads(subprocess.check_output(["gh", "api", endpoint], text=True))

owner = "Harshitraj123"
followers = api(f"users/{owner}")["followers"]
stars = 0
page = 1
while True:
    repos = api(f"users/{owner}/repos?type=owner&per_page=100&page={page}")
    stars += sum(repo["stargazers_count"] for repo in repos)
    if len(repos) < 100:
        break
    page += 1

# The external counter measures badge requests, not unique visitors.
# A failed lookup is shown as unavailable, never as an invented number.
views = "N/A"
try:
    url = f"https://komarev.com/ghpvc/?username={owner}&style=flat&label=PROFILE+VIEWS"
    request = urllib.request.Request(url, headers={"User-Agent": "GitHub profile renderer"})
    with urllib.request.urlopen(request, timeout=15) as response:
        root = ET.fromstring(response.read())
    title = " ".join(t.text or "" for t in root.iter() if t.tag.endswith("title"))
    match = re.search(r"PROFILE VIEWS\\s*:\\s*([0-9,]+)", title, re.I)
    if match:
        views = f"{int(match.group(1).replace(',', '')):,}"
    else:
        # Some badge versions expose the count only as SVG text.
        numbers = [t.text.strip() for t in root.iter() if t.tag.endswith("}text")
                   and t.text and re.fullmatch(r"[0-9,]+", t.text.strip())]
        if numbers:
            views = f"{int(numbers[-1].replace(',', '')):,}"
except Exception as exc:
    print("View counter unavailable:", type(exc).__name__)

template = Path("assets/gold-profile-unified.template.svg").read_text(encoding="utf-8")
svg = (template.replace("__VIEWS__", views)
       .replace("__FOLLOWERS__", f"{followers:,}")
       .replace("__STARS__", f"{stars:,}")
       .replace("__UPDATED__", datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d UTC")))
assert "__VIEWS__" not in svg
ET.fromstring(svg)
Path("assets/gold-profile-unified.svg").write_text(svg, encoding="utf-8")
print(f"Counter snapshot: views={views}, followers={followers}, stars={stars}")
