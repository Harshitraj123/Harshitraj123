"""Generate a golden isometric city from the visible GitHub contribution calendar."""
import json
import math
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

def render(weeks, total, period):
    counts = [sum(int(d["contributionCount"]) for d in w["contributionDays"]) for w in weeks]
    assert sum(counts) == total
    active = sum(int(d["contributionCount"]) > 0 for w in weeks for d in w["contributionDays"])
    peak = max(counts, default=0)
    s = ['<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="510" viewBox="0 0 1080 510" role="img" aria-labelledby="title desc">',
         '<title id="title">GitHub City</title><desc id="desc">Golden isometric skyline; one building per active contribution week, height scaled by weekly contributions.</desc>',
         '<defs><radialGradient id="sky"><stop stop-color="#382709"/><stop offset="1" stop-color="#000000"/></radialGradient><linearGradient id="gold"><stop stop-color="#fff1b4"/><stop offset=".45" stop-color="#ffc533"/><stop offset="1" stop-color="#af7518"/></linearGradient><style>text{font-family:Arial,sans-serif}@media(prefers-reduced-motion:reduce){.motion{display:none}}</style></defs>',
         '<rect x="1" y="1" width="1078" height="508" rx="17" fill="#000" stroke="#d4af37" stroke-width="1.5"/><ellipse cx="540" cy="270" rx="500" ry="230" fill="url(#sky)"/>',
         '<text x="540" y="45" text-anchor="middle" font-size="32" font-weight="800" letter-spacing="3" fill="url(#gold)">GITHUB CITY<animate attributeName="opacity" values=".8;1;.8" dur="5s" repeatCount="indefinite"/></text>',
         '<text x="540" y="66" text-anchor="middle" font-size="12" letter-spacing="2" fill="#cbb77e">A SKYLINE BUILT FROM WEEKLY CONTRIBUTIONS</text>']
    for i in range(55):
        x=30+(i*193)%1020
        y=82+(i*47)%180
        s.append(f'<circle cx="{x}" cy="{y}" r="{0.8+i%3*.35}" fill="#e4c56e" opacity=".4"/>')
    # Six rows of nine city lots, arranged on an isometric base.
    def pos(c,row):
        return 535+(c-row)*55, 206+(c+row)*15
    def poly(points,fill,stroke="#7b581d"):
        return '<polygon points="'+' '.join(f"{x:.1f},{y:.1f}" for x,y in points)+f'" fill="{fill}" stroke="{stroke}" stroke-width=".65"/>'
    corners=[pos(-.65,-.65),pos(9.0,-.65),pos(9.0,6.0),pos(-.65,6.0)]
    s.append(poly(corners,"#241b0c","#d4af37"))
    for row in range(7):
        a=pos(-.65,row-.65); b=pos(9,row-.65)
        s.append(f'<path d="M{a[0]} {a[1]}L{b[0]} {b[1]}" stroke="#70521e" stroke-width="1"/>')
    for c in range(10):
        a=pos(c-.65,-.65); b=pos(c-.65,6)
        s.append(f'<path d="M{a[0]} {a[1]}L{b[0]} {b[1]}" stroke="#70521e" stroke-width="1"/>')
    lots=[(i%9,i//9,n,i) for i,n in enumerate(counts)]
    for c,row,n,i in sorted(lots,key=lambda t:t[0]+t[1]):
        x,y=pos(c,row)
        w=20; d=10
        if not n:
            s.append(poly([(x,y-d),(x+w,y),(x,y+d),(x-w,y)],"#35280f","#55401b"))
            continue
        h=14+112*math.sqrt(n/max(peak,1))
        s.append(f'<g><title>Week {i+1}: {n} contributions</title>')
        s.append(poly([(x-w,y),(x,y+d),(x,y+d-h),(x-w,y-h)],"#8b611b","#c18c32"))
        s.append(poly([(x,y+d),(x+w,y),(x+w,y-h),(x,y+d-h)],"#4c3410","#a47727"))
        s.append(poly([(x,y-d-h),(x+w,y-h),(x,y+d-h),(x-w,y-h)],"url(#gold)","#ffe28a"))
        for floor in range(int((h-9)//13)):
            for col in range(2):
                wx=x-w+5+col*8; wy=y-h+9+floor*13+col*4
                s.append(f'<path d="M{wx} {wy}l4 2v5l-4 -2Z" fill="#ffe49a" opacity=".8"><animate attributeName="opacity" values=".45;1;.45" dur="{3+i%5}s" begin="{(i+floor+col)%7*.4:.1f}s" repeatCount="indefinite"/></path>')
                wx=x+5+col*8; wy=y+d-h+9+floor*13-col*4
                s.append(f'<path d="M{wx} {wy}l4 -2v5l-4 2Z" fill="#ffc84d" opacity=".65"/>')
        s.append('</g>')
    s.append('<g class="motion" fill="#fff0a0"><circle r="2.5"><animateMotion path="M499 201 L1029 346" dur="9s" repeatCount="indefinite"/></circle><circle r="2"><animateMotion path="M207 300 L535 390" dur="7s" repeatCount="indefinite"/></circle></g>')
    s.append('<path d="M32 435H1048" stroke="#72541c"/>')
    for x,label,value in [(190,"TOTAL CONTRIBUTIONS",f"{total:,}"),(540,"ACTIVE DAYS",str(active)),(890,"BUSIEST WEEK",str(peak))]:
        s.append(f'<text x="{x}" y="455" text-anchor="middle" font-size="12" letter-spacing="1" fill="#d4af70">{label}</text><text x="{x}" y="481" text-anchor="middle" font-size="25" font-weight="800" fill="#ffdc77">{value}</text>')
    s.append(f'<text x="540" y="499" text-anchor="middle" font-size="11" fill="#a99a79">{period} · Visible GitHub activity · One lot per week</text></svg>')
    svg="".join(s)
    ET.fromstring(svg)
    return svg

if __name__ == "__main__":
    query="query { user(login: \"Harshitraj123\") { contributionsCollection { contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } } } } }"
    response=json.loads(subprocess.check_output(["gh","api","graphql","-f","query="+query],text=True))
    if response.get("errors"):
        raise RuntimeError("Calendar query failed")
    cal=response["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    weeks=cal["weeks"]
    dates=[d["date"] for w in weeks for d in w["contributionDays"]]
    Path("assets/github-city-gold.svg").write_text(render(weeks,cal["totalContributions"],min(dates)+" / "+max(dates)),encoding="utf-8")
