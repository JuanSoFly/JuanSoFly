import json
import os
import re
import time
import urllib.error
import urllib.request

USERNAME = os.environ["GH_USERNAME"]
TOKEN = os.environ["GH_TOKEN"]
USE_PAT = os.environ.get("USE_PAT", "false").lower() == "true"

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "User-Agent": "profile-stats-updater",
}


def github_get(url):
    # GitHub returns 202 while computing uncached repo stats; retry up to 5 times
    for _ in range(5):
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(req) as resp:
                if resp.status == 202:
                    time.sleep(3)
                    continue
                if resp.status == 204:
                    return None
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 422):
                return None
            raise
    return None


def get_repos():
    repos = []
    page = 1
    while True:
        if USE_PAT:
            url = f"https://api.github.com/user/repos?affiliation=owner&per_page=100&page={page}"
        else:
            url = f"https://api.github.com/users/{USERNAME}/repos?type=owner&per_page=100&page={page}"
        batch = github_get(url)
        if not batch:
            break
        repos.extend(r for r in batch if not r.get("fork"))
        page += 1
    return repos


def main():
    commits = additions = deletions = 0

    for repo in get_repos():
        stats = github_get(
            f"https://api.github.com/repos/{repo['full_name']}/stats/contributors"
        )
        if not isinstance(stats, list):
            continue
        for entry in stats:
            author = (entry.get("author") or {}).get("login", "")
            if author.lower() == USERNAME.lower():
                for week in entry.get("weeks", []):
                    commits += week.get("c", 0)
                    additions += week.get("a", 0)
                    deletions += week.get("d", 0)

    deleted_ratio = (deletions / additions * 100) if additions > 0 else 0.0
    net_lines = additions - deletions

    table = (
        "<!-- STATS:START -->\n"
        "| Metric | Value |\n"
        "| :--- | ---: |\n"
        f"| **Commits** | `{commits:,}` |\n"
        f"| **Lines of Code** | `+{additions:,}` / `-{deletions:,}` (Net: `{net_lines:,}`) |\n"
        f"| **Deleted Ratio** | `{deleted_ratio:.1f}%` |\n"
        "<!-- STATS:END -->"
    )

    with open("README.md", "r", encoding="utf-8") as f:
        content = f.read()

    updated = re.sub(
        r"<!-- STATS:START -->.*?<!-- STATS:END -->",
        table,
        content,
        flags=re.DOTALL,
    )

    with open("README.md", "w", encoding="utf-8") as f:
        f.write(updated)


if __name__ == "__main__":
    main()
