#!/usr/bin/env python3
"""Generate self-contained GitHub profile stats cards from GitHub's GraphQL API."""

import html
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOGIN = "ashmax77"
API_URL = "https://api.github.com/graphql"
OUTPUT_DIR = Path("assets")


def graphql(query, variables):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required to fetch profile statistics")

    request = urllib.request.Request(
        API_URL,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "ashmax77-profile-stats",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API request failed ({error.code}): {detail}") from error

    if result.get("errors"):
        raise RuntimeError(f"GitHub GraphQL returned errors: {result['errors']}")
    return result["data"]


QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!, $cursor: String) {
  user(login: $login) {
    name
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
      contributionCalendar { totalContributions }
    }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""


def fetch_stats():
    now = datetime.now(timezone.utc)
    variables = {
        "login": LOGIN,
        "from": (now - timedelta(days=365)).isoformat(),
        "to": now.isoformat(),
        "cursor": None,
    }
    profile = None
    stars = 0
    languages = {}

    while True:
        profile = graphql(QUERY, variables)["user"]
        if profile is None:
            raise RuntimeError(f"GitHub user {LOGIN} was not found")
        repositories = profile["repositories"]
        for repository in repositories["nodes"]:
            stars += repository["stargazerCount"]
            for edge in repository["languages"]["edges"]:
                language = edge["node"]["name"]
                current = languages.setdefault(
                    language, {"size": 0, "color": edge["node"]["color"] or "#8b949e"}
                )
                current["size"] += edge["size"]
        page = repositories["pageInfo"]
        if not page["hasNextPage"]:
            break
        variables["cursor"] = page["endCursor"]

    return {
        "name": profile["name"] or LOGIN,
        "stars": stars,
        "commits": profile["contributionsCollection"]["totalCommitContributions"],
        "pull_requests": profile["contributionsCollection"]["totalPullRequestContributions"],
        "issues": profile["contributionsCollection"]["totalIssueContributions"],
        "repositories": profile["contributionsCollection"]["totalRepositoryContributions"],
        "contributions": profile["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "languages": languages,
    }


def text(x, y, value, *, size=14, fill="#c9d1d9", weight="400", anchor="start"):
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{html.escape(str(value))}</text>'
    )


def stats_svg(stats):
    metrics = [
        ("Total stars earned", stats["stars"]),
        ("Commits (last 365 days)", stats["commits"]),
        ("Pull requests", stats["pull_requests"]),
        ("Issues", stats["issues"]),
        ("Repositories contributed to", stats["repositories"]),
    ]
    rows = []
    for index, (label, value) in enumerate(metrics):
        y = 81 + index * 29
        rows.append(text(30, y, label, size=14, fill="#aeb7c2", weight="600"))
        rows.append(text(265, y, f"{value:,}", size=14, weight="700"))

    contribution_count = f"{stats['contributions']:,}"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="620" height="230" viewBox="0 0 620 230" role="img" aria-labelledby="title desc">
<title id="title">GitHub statistics for {html.escape(stats['name'])}</title>
<desc id="desc">Stars, commits, pull requests, issues, repositories contributed to, and total contributions in the last year.</desc>
<rect width="620" height="230" rx="12" fill="#161b22"/>
{ text(30, 39, f"{stats['name']}'s GitHub Stats", size=19, fill="#f0f3f6", weight="700") }
{ ''.join(rows) }
<circle cx="515" cy="137" r="47" fill="none" stroke="#30363d" stroke-width="8"/>
<circle cx="515" cy="137" r="47" fill="none" stroke="#58a6ff" stroke-width="8" stroke-dasharray="210 295" stroke-linecap="round" transform="rotate(-90 515 137)"/>
{ text(515, 135, contribution_count, size=19, fill="#f0f3f6", weight="700", anchor="middle") }
{ text(515, 157, "contributions", size=11, fill="#8b949e", anchor="middle") }
{ text(515, 202, "last 365 days", size=11, fill="#8b949e", anchor="middle") }
</svg>
'''


def language_svg(language_data):
    sorted_languages = sorted(language_data.items(), key=lambda item: item[1]["size"], reverse=True)
    if not sorted_languages:
        sorted_languages = [("No public language data", {"size": 1, "color": "#8b949e"})]
    top = sorted_languages[:7]
    remainder = sum(item[1]["size"] for item in sorted_languages[7:])
    if remainder:
        top.append(("Other", {"size": remainder, "color": "#8b949e"}))
    total = sum(item[1]["size"] for item in top)

    bar_x, bar_y, bar_width = 24, 66, 382
    segments = []
    x = bar_x
    for name, info in top:
        width = bar_width * info["size"] / total
        segments.append(f'<rect x="{x:.2f}" y="{bar_y}" width="{width:.2f}" height="10" fill="{html.escape(info["color"], quote=True)}"/>')
        x += width

    legend = []
    for index, (name, info) in enumerate(top):
        col = index % 2
        row = index // 2
        x = 25 + col * 198
        y = 111 + row * 28
        percent = info["size"] * 100 / total
        label = name if len(name) <= 16 else name[:15] + "…"
        legend.append(f'<circle cx="{x}" cy="{y - 4}" r="5" fill="{html.escape(info["color"], quote=True)}"/>')
        legend.append(text(x + 13, y, f"{label} {percent:.1f}%", size=11, fill="#aeb7c2"))

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="430" height="230" viewBox="0 0 430 230" role="img" aria-labelledby="title desc">
<title id="title">Most-used programming languages for {LOGIN}</title>
<desc id="desc">Language distribution across public repositories.</desc>
<rect width="430" height="230" rx="12" fill="#161b22"/>
{ text(24, 39, "Most Used Languages", size=19, fill="#f0f3f6", weight="700") }
<clipPath id="bar"><rect x="24" y="66" width="382" height="10" rx="5"/></clipPath>
<g clip-path="url(#bar)">{''.join(segments)}</g>
{ ''.join(legend) }
</svg>
'''


def main():
    stats = fetch_stats()
    OUTPUT_DIR.mkdir(exist_ok=True)
    (OUTPUT_DIR / "github-stats.svg").write_text(stats_svg(stats), encoding="utf-8")
    (OUTPUT_DIR / "top-languages.svg").write_text(language_svg(stats["languages"]), encoding="utf-8")


if __name__ == "__main__":
    main()
