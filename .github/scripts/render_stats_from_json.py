#!/usr/bin/env python3
"""Render branded stats SVGs from a GraphQL JSON payload (no token required)."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_stats import language_svg, stats_svg  # noqa: E402

OUTPUT_DIR = Path("assets")


def stats_from_payload(payload: dict) -> dict:
    profile = payload["data"]["user"]
    collection = profile["contributionsCollection"]
    stars = 0
    languages = {}
    nodes = profile["repositories"]["nodes"]
    for repository in nodes:
        permission = repository.get("viewerPermission")
        if permission in ("ADMIN", "MAINTAIN", None):
            stars += repository["stargazerCount"]
        for edge in repository["languages"]["edges"]:
            language = edge["node"]["name"]
            current = languages.setdefault(
                language, {"size": 0, "color": edge["node"]["color"] or "#8b949e"}
            )
            current["size"] += edge["size"]

    public_commits = collection["totalCommitContributions"]
    private_extra = collection.get("restrictedContributionsCount") or 0
    return {
        "name": profile["name"] or "ashmax77",
        "stars": stars,
        "commits": public_commits + private_extra,
        "pull_requests": collection["totalPullRequestContributions"],
        "issues": collection["totalIssueContributions"],
        "repositories": collection["totalRepositoriesWithContributedCommits"],
        "contributions": collection["contributionCalendar"]["totalContributions"],
        "languages": languages,
        "repo_samples": len(nodes),
    }


def main():
    raw = Path(sys.argv[1]).read_text(encoding="utf-8-sig")
    stats = stats_from_payload(json.loads(raw))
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
