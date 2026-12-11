"""Render and validate all three contribution visuals from one GitHub snapshot."""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import contribution_data as data
import build_3d_contribution_graph as graph
import build_contribution_hunter as hunter
import build_cyber_serpent as serpent

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--out-dir", required=True)
    a = p.parse_args()
    snap = json.loads(Path(a.data).read_text(encoding="utf-8"))
    data.validate(snap)
    assert snap["source"] == "github-graphql"
    stats = data.stats(snap)
    sid = data.snapshot_id(snap)
    days = snap["days"]
    assert len({(d["week"], d["weekday"]) for d in days}) == len(days)
    weeks = [{"contributionDays": []} for _ in range(max(d["week"] for d in days) + 1)]
    for d in days:
        weeks[d["week"]]["contributionDays"].append({
            "date": d["date"], "weekday": d["weekday"],
            "contributionCount": d["count"], "contributionLevel": data.LEVELS[d["level"]]
        })
    payload = {"data": {"user": {"contributionsCollection": {"contributionCalendar": {
        "totalContributions": snap["total"], "weeks": weeks
    }}}}}
    cal = hunter.parse_calendar(payload, snap["login"])
    hunter.validate_calendar(cal)
    hs = hunter.calendar_stats(cal)
    assert (hs["total"], hs["active"], hs["streak"], hs["best"]) == (
        stats["total"], stats["active"], stats["longest"], stats["best"])
    hsvg, meta = hunter.build_svg(cal, demo=False)
    hunter.validate_svg(hsvg, cal, meta)
    sdays = [dict(d, row=d["weekday"]) for d in days]
    ss = serpent.statistics(sdays, snap["total"])
    assert (ss["total"], ss["active"], ss["streak"], ss["peak"]) == (
        stats["total"], stats["active"], stats["longest"], stats["best"])
    arena = serpent.Arena(len(weeks))
    targets = {(d["week"], d["row"]) for d in sdays if d["count"] > 0}
    route = serpent.plan_smart(arena, targets)
    if route is not None:
        try:
            meals = serpent.validate_route(route, targets, arena)
        except AssertionError:
            route = None
    if route is None:
        route = serpent.plan_hamiltonian(arena, targets)
        meals = serpent.validate_route(route, targets, arena)
    ssvg, _ = serpent.render(sdays, ss, route, meals, arena, snap["login"],
        "Live data: GitHub GraphQL API, " + days[-1]["date"], False)
    serpent.validate_svg(ssvg)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for filename, svg in [
        ("3d-contribution-graph.svg", graph.render(snap)),
        ("contribution-hunter.svg", hsvg),
        ("cyber-serpent.svg", ssvg),
    ]:
        root = ET.fromstring(svg)
        assert root.get("data-snapshot") in (None, sid)
        if root.get("data-snapshot") is None:
            svg = svg.replace("<svg ", '<svg data-snapshot="' + sid + '" ', 1)
        svg = svg.replace("<svg ", '<svg data-shared-total="' + str(stats["total"])
            + '" data-shared-active-days="' + str(stats["active"]) + '" ', 1)
        path = out / filename
        path.write_text(svg, encoding="utf-8")
        graph.check_svg(path, sid)
        print(f"Validated {filename} snapshot={sid} total={stats['total']} active={stats['active']}")
    print(f"Shared calendar {days[0]['date']} to {days[-1]['date']}; snapshot {sid}")

if __name__ == "__main__":
    main()
