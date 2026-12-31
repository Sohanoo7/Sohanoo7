"""Build accessible, theme-aware profile cards from public GitHub data."""
import collections
import datetime as dt
import html
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

LOGIN = "Sohanoo7"
OUT = Path(__file__).resolve().parents[1] / "assets"
NOW = dt.datetime.now(dt.timezone.utc).date()

def github(path, payload=None):
    url = "https://api.github.com" + path
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Sohanoo7-profile-stats",
               "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GITHUB_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
    with urlopen(Request(url, data=data, headers=headers), timeout=30) as response:
        return json.load(response)

def paginated(path, limit=10):
    for page in range(1, limit + 1):
        rows = github(path + ("&" if "?" in path else "?") + f"per_page=100&page={page}")
        yield from rows
        if len(rows) < 100:
            break

profile = github("/users/" + LOGIN)
repos = [r for r in paginated(f"/users/{LOGIN}/repos?type=owner") if not r["fork"] and not r["private"]]
languages = collections.Counter()
for repo in repos:
    if repo["name"].lower() == LOGIN.lower():
        continue
    for label, size in github(f"/repos/{LOGIN}/{repo['name']}/languages").items():
        languages[label] += size
stars = sum(r["stargazers_count"] for r in repos)
forks = sum(r["forks_count"] for r in repos)

calendar = None
try:
    data = github("/graphql", {"query": """query($login:String!) {
      user(login:$login) { contributionsCollection { contributionCalendar {
        totalContributions weeks { contributionDays { date contributionCount } }
      } } } }""", "variables": {"login": LOGIN}})
    if not data.get("errors"):
        calendar = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
except Exception as exc:
    print("Contribution calendar unavailable:", type(exc).__name__)

# GitHub's public-events fallback is not a contribution count. Label it explicitly.
events = None
if calendar is None:
    events = collections.Counter()
    try:
        for event in paginated(f"/users/{LOGIN}/events/public", limit=3):
            events[event["created_at"][:10]] += 1
    except Exception as exc:
        print("Public event fallback unavailable:", type(exc).__name__)
        events = None

def esc(value):
    return html.escape(str(value), quote=True)

def palette(theme):
    return dict(bg="#ffffff", line="#d0d7de", text="#172b40", sub="#57606a",
                accent="#0969da", track="#eaeef2", colors=["#ebedf0","#aceebb","#4ac26b","#2da44e","#116329"]) if theme == "light" else dict(
                bg="#0d1117", line="#30363d", text="#e6edf3", sub="#8b949e", accent="#58a6ff",
                track="#21262d", colors=["#161b22","#0e4429","#006d32","#26a641","#39d353"])

def card(w, h, title, body, p):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}"><title>{esc(title)}</title><rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="10" fill="{p["bg"]}" stroke="{p["line"]}"/><g font-family="system-ui,Segoe UI,Arial,sans-serif">{body}</g></svg>'

def text(x, y, val, p, size=13, weight=400, color="text"):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{p[color]}">{esc(val)}</text>'

OUT.mkdir(exist_ok=True)
for theme in ("light", "dark"):
    p = palette(theme)
    title = "GitHub at a glance"
    rows = [("Public original repositories", len(repos)), ("Stars earned across those repos", stars),
            ("Forks across those repos", forks), ("Followers", profile["followers"])]
    body = text(20, 30, title, p, 19, 650, "accent")
    for i, (label, value) in enumerate(rows):
        y = 65 + i * 34
        body += text(20, y, label, p, 13, 400, "sub")
        body += f'<text x="382" y="{y}" font-size="17" font-weight="650" text-anchor="end" fill="{p["text"]}">{value:,}</text>'
    body += text(20, 204, "Public repository API · " + NOW.isoformat(), p, 10, 400, "sub")
    (OUT / f"overview-{theme}.svg").write_text(card(400, 218, title, body, p), encoding="utf-8")

    title = "Languages by repository code"
    body = text(20, 30, title, p, 19, 650, "accent")
    total = sum(languages.values()) or 1
    for i, (label, amount) in enumerate(languages.most_common(5)):
        y = 55 + i * 29
        pct = amount / total * 100
        body += text(20, y, label, p, 12, 600)
        body += f'<text x="380" y="{y}" text-anchor="end" font-size="12" fill="{p["sub"]}">{pct:.1f}%</text>'
        body += f'<rect x="20" y="{y+6}" width="360" height="5" rx="2.5" fill="{p["track"]}"/><rect x="20" y="{y+6}" width="{360*pct/100:.1f}" height="5" rx="2.5" fill="{p["accent"]}"/>'
    if not languages:
        body += text(20, 75, "No public language data.", p, 13, 400, "sub")
    body += text(20, 204, "File bytes · public original repositories, profile excluded", p, 10, 400, "sub")
    (OUT / f"languages-{theme}.svg").write_text(card(400, 218, title, body, p), encoding="utf-8")

    title = "Contribution activity"
    body = ""
    if calendar:
        body += text(20, 29, title + " · last year", p, 19, 650, "accent")
        body += text(20, 50, f"{calendar['totalContributions']:,} GitHub-visible contributions", p, 13, 400, "sub")
        weeks = calendar["weeks"]
        n = len(weeks)
        for i, week in enumerate(weeks):
            for day in week["contributionDays"]:
                count = day["contributionCount"]
                level = 0 if count == 0 else 1 if count <= 2 else 2 if count <= 5 else 3 if count <= 9 else 4
                weekday = (dt.date.fromisoformat(day["date"]).weekday()+1)%7
                x = 20 + i * 14
                y = 66 + weekday * 14
                body += f'<rect x="{x}" y="{y}" width="11" height="11" rx="2" fill="{p["colors"][level]}"><title>{day["date"]}: {count} contributions</title></rect>'
        body += text(20, 184, "GitHub contribution calendar · " + NOW.isoformat(), p, 10, 400, "sub")
    elif events is not None:
        title = "Recent public GitHub events"
        body += text(20, 29, title, p, 19, 650, "accent")
        body += text(20, 50, "Public events returned by the API (up to 90 days; not contribution totals)", p, 13, 400, "sub")
        for i in range(90):
            day = NOW - dt.timedelta(days=89-i)
            count = events[day.isoformat()]
            level = 0 if not count else 1 if count < 3 else 2 if count < 6 else 3 if count < 10 else 4
            x = 20 + (i//7)*14
            y = 66 + (i%7)*14
            body += f'<rect x="{x}" y="{y}" width="11" height="11" rx="2" fill="{p["colors"][level]}"><title>{day}: {count} public events</title></rect>'
        body += text(240, 100, f"{sum(events.values()):,} recent public events", p, 19, 600)
        body += text(240, 126, "See the GitHub profile for the full contribution graph.", p, 12, 400, "sub")
        body += text(20, 184, "Public Events API · " + NOW.isoformat(), p, 10, 400, "sub")
    else:
        body += text(20, 29, title, p, 19, 650, "accent")
        body += text(20, 66, "Activity data is unavailable to the workflow token.", p, 13, 400, "sub")
        body += text(20, 92, "See github.com/Sohanoo7 for the contribution graph.", p, 13, 400, "sub")
    (OUT / f"activity-{theme}.svg").write_text(card(816, 198, title, body, p), encoding="utf-8")
