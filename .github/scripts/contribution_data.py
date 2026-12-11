"""Single source of truth: fetch, validate and derive stats for all profile animations."""
import argparse, datetime as dt, hashlib, json, os, urllib.request

LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
QUERY = """query($login:String!,$after:String){user(login:$login){
 contributionsCollection{contributionCalendar{totalContributions
  weeks{contributionDays{date weekday contributionCount contributionLevel}}}}
 repositories(first:100,after:$after,ownerAffiliations:OWNER,privacy:PUBLIC){
  totalCount pageInfo{hasNextPage endCursor} nodes{stargazerCount forkCount}}}}"""

def gql(login, after, token):
    req = urllib.request.Request("https://api.github.com/graphql",
        json.dumps({"query": QUERY, "variables": {"login": login, "after": after}}).encode(),
        {"Authorization": f"bearer {token}", "User-Agent": "profile-dashboard"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors") or not body.get("data", {}).get("user"):
        raise SystemExit(f"GraphQL failed: {body.get('errors')}")
    return body["data"]["user"]

def fetch(login, token):
    after, stars, forks, cal = None, 0, 0, None
    while True:
        user = gql(login, after, token)
        cal = cal or user["contributionsCollection"]["contributionCalendar"]
        repos = user["repositories"]
        stars += sum(n["stargazerCount"] for n in repos["nodes"])
        forks += sum(n["forkCount"] for n in repos["nodes"])
        if not repos["pageInfo"]["hasNextPage"]:
            break
        after = repos["pageInfo"]["endCursor"]
    days = [{"date": d["date"], "weekday": d["weekday"], "week": w,
             "count": d["contributionCount"], "level": LEVELS.index(d["contributionLevel"])}
            for w, wk in enumerate(cal["weeks"]) for d in wk["contributionDays"]]
    return {"login": login, "source": "github-graphql", "total": cal["totalContributions"],
            "repos": repos["totalCount"], "stars": stars, "forks": forks, "days": days}

def validate(s):
    d = s["days"]
    dates = [dt.date.fromisoformat(x["date"]) for x in d]
    assert 364 <= len(d) <= 372, "unexpected calendar length"
    assert all((b - a).days == 1 for a, b in zip(dates, dates[1:])), "calendar gap"
    assert sum(x["count"] for x in d) == s["total"], "total mismatch"
    assert all(x["count"] >= 0 and 0 <= x["level"] <= 4 for x in d), "bad day"
    assert all((x["count"] == 0) == (x["level"] == 0) for x in d), "level mismatch"

def stats(s):
    longest = run = 0
    months = {}
    for x in s["days"]:
        run = run + 1 if x["count"] else 0
        longest = max(longest, run)
        months[x["date"][:7]] = months.get(x["date"][:7], 0) + x["count"]
    tail = s["days"][:]
    if tail and not tail[-1]["count"]:   # today may still be in progress
        tail.pop()
    current = 0
    while tail and tail.pop()["count"]:
        current += 1
    return {"total": s["total"], "active": sum(x["count"] > 0 for x in s["days"]),
            "current": current, "longest": longest,
            "best": max(x["count"] for x in s["days"]), "months": months}

def snapshot_id(s):
    return hashlib.sha256(json.dumps(s, sort_keys=True).encode()).hexdigest()[:16]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="Harshitraj123")
    ap.add_argument("--out", default="contribution-snapshot.json")
    a = ap.parse_args()
    snap = fetch(a.user, os.environ["GITHUB_TOKEN"])
    validate(snap)
    snap["stats"] = stats(snap)          # other generators should read these, not recompute
    with open(a.out, "w") as f:
        json.dump(snap, f, indent=1)
    print(snapshot_id(snap))
