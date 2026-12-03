"""Generate red/black GitHub stat cards as SVGs, using only the GitHub API.

Writes stats.svg, langs.svg and streak.svg into the output directory (default: dist).
Needs the GITHUB_TOKEN environment variable and the profile username as argv[1].
"""
import json
import os
import sys
import urllib.request
from datetime import date, timedelta
from xml.sax.saxutils import escape

RED = "#B80000"
INK = "#0A0A0A"
MUTED = "#555555"
BORDER = "#E4E4E4"
BAR_COLORS = ["#B80000", "#0A0A0A", "#E06666", "#555555", "#7A0000", "#BDBDBD"]
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"

QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100,
                 orderBy: {field: STARGAZERS, direction: DESC}) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if "errors" in payload or not payload.get("data", {}).get("user"):
        raise SystemExit(f"GitHub API error: {payload.get('errors') or payload}")
    return payload["data"]["user"]


def card(width, height, title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">
  <rect x="0.5" y="0.5" rx="8" width="{width - 1}" height="{height - 1}" fill="#FFFFFF" stroke="{BORDER}"/>
  <text x="25" y="35" font-family="{FONT}" font-size="18" font-weight="700" fill="{RED}">{escape(title)}</text>
{body}
</svg>
"""


def stats_svg(user):
    repos = user["repositories"]
    stars = sum(r["stargazerCount"] for r in repos["nodes"])
    rows = [
        ("Total Stars", stars),
        ("Commits (past year)", user["contributionsCollection"]["totalCommitContributions"]),
        ("Pull Requests", user["pullRequests"]["totalCount"]),
        ("Issues", user["issues"]["totalCount"]),
        ("Public Repos", repos["totalCount"]),
        ("Followers", user["followers"]["totalCount"]),
    ]
    body = ""
    for i, (label, value) in enumerate(rows):
        y = 70 + i * 26
        body += (
            f'  <rect x="25" y="{y - 11}" width="8" height="8" fill="{RED}"/>\n'
            f'  <text x="45" y="{y - 3}" font-family="{FONT}" font-size="14" fill="{INK}">{escape(label)}:</text>\n'
            f'  <text x="300" y="{y - 3}" font-family="{FONT}" font-size="14" font-weight="700" fill="{INK}">{value}</text>\n'
        )
    return card(400, 70 + len(rows) * 26 + 6, "GitHub Stats", body)


def langs_svg(user):
    totals = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            totals[name] = totals.get(name, 0) + edge["size"]
    top = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:6]
    total = sum(size for _, size in top) or 1
    if not top:
        body = f'  <text x="25" y="80" font-family="{FONT}" font-size="14" fill="{MUTED}">No language data yet.</text>'
        return card(400, 120, "Top Languages", body)
    body = ""
    for i, (name, size) in enumerate(top):
        y = 62 + i * 30
        pct = size / total * 100
        color = BAR_COLORS[i % len(BAR_COLORS)]
        body += (
            f'  <text x="25" y="{y}" font-family="{FONT}" font-size="13" fill="{INK}">{escape(name)}</text>\n'
            f'  <text x="350" y="{y}" text-anchor="end" font-family="{FONT}" font-size="13" fill="{MUTED}">{pct:.1f}%</text>\n'
            f'  <rect x="25" y="{y + 6}" width="325" height="6" rx="3" fill="#F0F0F0"/>\n'
            f'  <rect x="25" y="{y + 6}" width="{max(325 * pct / 100, 4):.1f}" height="6" rx="3" fill="{color}"/>\n'
        )
    return card(400, 62 + len(top) * 30 + 10, "Top Languages", body)


def streaks(days):
    counts = {date.fromisoformat(d["date"]): d["contributionCount"] for d in days}
    if not counts:
        return 0, 0
    ordered = sorted(counts)
    longest = run = 0
    for d in ordered:
        run = run + 1 if counts[d] > 0 else 0
        longest = max(longest, run)
    # Current streak: today may still be empty, so start from yesterday in that case.
    cursor = ordered[-1]
    if counts[cursor] == 0:
        cursor -= timedelta(days=1)
    current = 0
    while counts.get(cursor, 0) > 0:
        current += 1
        cursor -= timedelta(days=1)
    return current, longest


def streak_svg(user):
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    current, longest = streaks(days)
    cols = [
        (cal["totalContributions"], "Contributions", "past year", INK),
        (current, "Current Streak", "days", RED),
        (longest, "Longest Streak", "days", INK),
    ]
    body = ""
    for i, (value, label, sub, color) in enumerate(cols):
        cx = 70 + i * 130
        body += (
            f'  <text x="{cx}" y="90" text-anchor="middle" font-family="{FONT}" font-size="30" font-weight="700" fill="{color}">{value}</text>\n'
            f'  <text x="{cx}" y="114" text-anchor="middle" font-family="{FONT}" font-size="13" font-weight="600" fill="{INK}">{label}</text>\n'
            f'  <text x="{cx}" y="132" text-anchor="middle" font-family="{FONT}" font-size="11" fill="{MUTED}">{sub}</text>\n'
        )
        if i:
            body += f'  <line x1="{cx - 65}" y1="65" x2="{cx - 65}" y2="135" stroke="{BORDER}"/>\n'
    return card(400, 160, "Contribution Streak", body)


def main():
    login = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "dist"
    token = os.environ["GITHUB_TOKEN"]
    user = fetch(login, token)
    os.makedirs(out, exist_ok=True)
    for name, svg in (
        ("stats.svg", stats_svg(user)),
        ("langs.svg", langs_svg(user)),
        ("streak.svg", streak_svg(user)),
    ):
        with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
            fh.write(svg)
    print("Wrote stats.svg, langs.svg, streak.svg to", out)


if __name__ == "__main__":
    main()
