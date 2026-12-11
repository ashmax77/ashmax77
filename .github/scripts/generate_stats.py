#!/usr/bin/env python3
"""Generate branded GitHub profile stats cards from the GitHub GraphQL API.

Uses a total-scope approach:
- Commits include public counted commits plus restricted (private) contributions
- Languages aggregate owned, organization, and collaborator repos (public + private)
"""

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

# Brand palette (matches capsule-render header)
BG = "#0F172A"
BG_PANEL = "#111827"
BORDER = "#1E293B"
TITLE = "#06B6D4"
LABEL = "#94A3B8"
VALUE = "#E2E8F0"
ACCENT = "#2563EB"
MUTED = "#64748B"
RING_TRACK = "#1E3A5F"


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
      restrictedContributionsCount
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoriesWithContributedCommits
      contributionCalendar { totalContributions }
    }
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: [OWNER, ORGANIZATION_MEMBER, COLLABORATOR]
      isFork: false
      orderBy: { field: UPDATED_AT, direction: DESC }
    ) {
      nodes {
        stargazerCount
        isPrivate
        viewerPermission
        languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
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
    seen = 0

    while True:
        profile = graphql(QUERY, variables)["user"]
        if profile is None:
            raise RuntimeError(f"GitHub user {LOGIN} was not found")
        repositories = profile["repositories"]
        for repository in repositories["nodes"]:
            seen += 1
            # Stars: only count once per owned-visible repo; GitHub cards traditionally
            # use stars on repositories the user owns. Prefer ADMIN/MAINTAIN permission.
            permission = repository.get("viewerPermission")
            if permission in ("ADMIN", "MAINTAIN", "WRITE", "TRIAGE", "READ", None):
                if permission in ("ADMIN", "MAINTAIN"):
                    stars += repository["stargazerCount"]
                elif permission is None:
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

    collection = profile["contributionsCollection"]
    public_commits = collection["totalCommitContributions"]
    private_extra = collection.get("restrictedContributionsCount") or 0
    return {
        "name": profile["name"] or LOGIN,
        "stars": stars,
        # Total approach: public counted commits + restricted (private) contributions
        "commits": public_commits + private_extra,
        "pull_requests": collection["totalPullRequestContributions"],
        "issues": collection["totalIssueContributions"],
        "repositories": collection["totalRepositoriesWithContributedCommits"],
        "contributions": collection["contributionCalendar"]["totalContributions"],
        "languages": languages,
        "repo_samples": seen,
    }


def text(x, y, value, *, size=14, fill=VALUE, weight="400", anchor="start"):
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" '
        f'font-family="Segoe UI, Ubuntu, Sans-Serif" font-weight="{weight}" '
        f'text-anchor="{anchor}">{html.escape(str(value))}</text>'
    )


def stats_svg(stats):
    metrics = [
        ("Total stars earned", stats["stars"]),
        ("Commits (incl. private)", stats["commits"]),
        ("Pull requests", stats["pull_requests"]),
        ("Issues", stats["issues"]),
        ("Repos contributed to", stats["repositories"]),
    ]
    rows = []
    for index, (label, value) in enumerate(metrics):
        y = 78 + index * 28
        rows.append(text(28, y, label, size=13, fill=LABEL, weight="600"))
        rows.append(text(290, y, f"{value:,}", size=13, fill=VALUE, weight="700"))

    contribution_count = f"{stats['contributions']:,}"
    circumference = 2 * 3.14159 * 46
    ratio = min(stats["contributions"] / 2000, 1.0)
    dash = f"{circumference * ratio:.1f} {circumference:.1f}"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="620" height="230" viewBox="0 0 620 230" role="img" aria-labelledby="title desc">
<title id="title">GitHub statistics for {html.escape(stats['name'])}</title>
<desc id="desc">Total stars, commits including private activity, pull requests, issues, repositories contributed to, and contribution calendar total for the last year.</desc>
<defs>
  <linearGradient id="cardGrad" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{BG}"/>
    <stop offset="100%" stop-color="{BG_PANEL}"/>
  </linearGradient>
</defs>
<rect width="620" height="230" rx="14" fill="url(#cardGrad)" stroke="{BORDER}" stroke-width="1"/>
<rect x="0" y="0" width="6" height="230" rx="3" fill="{ACCENT}"/>
{ text(28, 36, f"{stats['name']}'s GitHub Stats", size=18, fill=TITLE, weight="700") }
{ text(28, 54, "Total · public + private + organization", size=11, fill=MUTED, weight="500") }
{ ''.join(rows) }
<circle cx="510" cy="128" r="46" fill="none" stroke="{RING_TRACK}" stroke-width="9"/>
<circle cx="510" cy="128" r="46" fill="none" stroke="{ACCENT}" stroke-width="9" stroke-dasharray="{dash}" stroke-linecap="round" transform="rotate(-90 510 128)"/>
{ text(510, 124, contribution_count, size=20, fill=VALUE, weight="700", anchor="middle") }
{ text(510, 146, "contributions", size=11, fill=LABEL, anchor="middle") }
{ text(510, 198, "last 365 days", size=11, fill=MUTED, anchor="middle") }
</svg>
'''


def language_svg(language_data):
    sorted_languages = sorted(language_data.items(), key=lambda item: item[1]["size"], reverse=True)
    if not sorted_languages:
        sorted_languages = [("No language data", {"size": 1, "color": MUTED})]
    top = sorted_languages[:7]
    remainder = sum(item[1]["size"] for item in sorted_languages[7:])
    if remainder:
        top.append(("Other", {"size": remainder, "color": MUTED}))
    total = sum(item[1]["size"] for item in top) or 1

    bar_x, bar_y, bar_width = 24, 72, 382
    segments = []
    x = bar_x
    for name, info in top:
        width = bar_width * info["size"] / total
        segments.append(
            f'<rect x="{x:.2f}" y="{bar_y}" width="{width:.2f}" height="10" '
            f'fill="{html.escape(info["color"], quote=True)}"/>'
        )
        x += width

    legend = []
    for index, (name, info) in enumerate(top):
        col = index % 2
        row = index // 2
        lx = 25 + col * 198
        y = 118 + row * 26
        percent = info["size"] * 100 / total
        label = name if len(name) <= 16 else name[:15] + "…"
        legend.append(
            f'<circle cx="{lx}" cy="{y - 4}" r="5" fill="{html.escape(info["color"], quote=True)}"/>'
        )
        legend.append(text(lx + 13, y, f"{label} {percent:.1f}%", size=11, fill=LABEL))

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="430" height="230" viewBox="0 0 430 230" role="img" aria-labelledby="title desc">
<title id="title">Most-used programming languages for {LOGIN}</title>
<desc id="desc">Language distribution across owned, organization, and collaborator repositories (public and private).</desc>
<defs>
  <linearGradient id="langGrad" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{BG}"/>
    <stop offset="100%" stop-color="{BG_PANEL}"/>
  </linearGradient>
</defs>
<rect width="430" height="230" rx="14" fill="url(#langGrad)" stroke="{BORDER}" stroke-width="1"/>
<rect x="0" y="0" width="6" height="230" rx="3" fill="{TITLE}"/>
{ text(24, 36, "Most Used Languages", size=18, fill=TITLE, weight="700") }
{ text(24, 54, "Total · owned + org + collaborator", size=11, fill=MUTED, weight="500") }
<clipPath id="bar"><rect x="24" y="72" width="382" height="10" rx="5"/></clipPath>
<g clip-path="url(#bar)">{''.join(segments)}</g>
{ ''.join(legend) }
</svg>
'''


def main():
    stats = fetch_stats()
    OUTPUT_DIR.mkdir(exist_ok=True)
    (OUTPUT_DIR / "github-stats.svg").write_text(stats_svg(stats), encoding="utf-8")
    (OUTPUT_DIR / "top-languages.svg").write_text(language_svg(stats["languages"]), encoding="utf-8")
    print(
        f"Updated stats: {stats['contributions']} contributions, "
        f"{stats['commits']} commits (incl. private), {stats['repositories']} repos, "
        f"{len(stats['languages'])} languages across {stats['repo_samples']} repos"
    )


if __name__ == "__main__":
    main()
