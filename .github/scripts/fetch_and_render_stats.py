#!/usr/bin/env python3
"""Fetch profile stats with the gh CLI (keyring auth) and render SVG cards."""

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_stats import language_svg, stats_svg  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "assets"
QUERY_FILE = Path(__file__).resolve().parent / "stats_query.graphql"
LOGIN = "ashmax77"


def gh_graphql(variables: dict) -> dict:
    cmd = [
        "gh",
        "api",
        "graphql",
        "-F",
        f"query=@{QUERY_FILE}",
        "-f",
        f"login={variables['login']}",
        "-f",
        f"from={variables['from']}",
        "-f",
        f"to={variables['to']}",
    ]
    if variables.get("cursor"):
        cmd.extend(["-f", f"cursor={variables['cursor']}"])
    else:
        cmd.extend(["-F", "cursor=null"])

    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout or "gh api failed")
    payload = json.loads(result.stdout)
    if "errors" in payload:
        raise SystemExit(payload["errors"])
    return payload["data"]


def fetch_stats():
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=365)
    variables = {
        "login": LOGIN,
        "from": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "to": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cursor": None,
    }
    profile = None
    stars = 0
    languages = {}
    seen = 0

    while True:
        profile = gh_graphql(variables)["user"]
        repositories = profile["repositories"]
        for repository in repositories["nodes"]:
            seen += 1
            permission = repository.get("viewerPermission")
            if permission in ("ADMIN", "MAINTAIN", None):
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
        "commits": public_commits + private_extra,
        "pull_requests": collection["totalPullRequestContributions"],
        "issues": collection["totalIssueContributions"],
        "repositories": collection["totalRepositoriesWithContributedCommits"],
        "contributions": collection["contributionCalendar"]["totalContributions"],
        "languages": languages,
        "repo_samples": seen,
    }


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
