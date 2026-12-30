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


BAR_PATH = ".github/assets/loc-bar.svg"
BAR_SEGMENTS = 20
BAR_SEG_WIDTH = 11
BAR_SEG_HEIGHT = 5
BAR_SEG_GAP = 3
BAR_TOP_PAD = 5
BAR_BOTTOM_PAD = 1
BAR_WIDTH = BAR_SEGMENTS * BAR_SEG_WIDTH + (BAR_SEGMENTS - 1) * BAR_SEG_GAP
BAR_HEIGHT = BAR_TOP_PAD + BAR_SEG_HEIGHT + BAR_BOTTOM_PAD

GREEN_COLOR = "#2ea043"
RED_COLOR = "#e5534b"
EMPTY_COLOR = "#8b949e"


def build_loc_bar_svg(additions, deletions):
    total_changed = additions + deletions
    if total_changed == 0:
        green_count = 0
        red_count = 0
        add_pct = del_pct = 0.0
    else:
        add_pct = additions / total_changed * 100
        del_pct = deletions / total_changed * 100
        if additions == 0:
            green_count, red_count = 0, BAR_SEGMENTS
        elif deletions == 0:
            green_count, red_count = BAR_SEGMENTS, 0
        else:
            green_count = round((additions / total_changed) * BAR_SEGMENTS)
            green_count = max(1, min(BAR_SEGMENTS - 1, green_count))
            red_count = BAR_SEGMENTS - green_count

    rects = []
    for i in range(BAR_SEGMENTS):
        x = i * (BAR_SEG_WIDTH + BAR_SEG_GAP)
        if total_changed == 0:
            fill = f'fill="{EMPTY_COLOR}" fill-opacity="0.35"'
        elif i < green_count:
            fill = f'fill="{GREEN_COLOR}"'
        else:
            fill = f'fill="{RED_COLOR}"'
        rects.append(
            f'  <rect x="{x}" y="{BAR_TOP_PAD}" width="{BAR_SEG_WIDTH}" '
            f'height="{BAR_SEG_HEIGHT}" rx="1.5" {fill}/>'
        )

    label = (
        f"Lines of code: +{additions:,} added ({add_pct:.1f}%), "
        f"-{deletions:,} deleted ({del_pct:.1f}%)"
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{BAR_WIDTH}" '
        f'height="{BAR_HEIGHT}" viewBox="0 0 {BAR_WIDTH} {BAR_HEIGHT}" '
        f'role="img" aria-label="{label}">\n'
        + "\n".join(rects)
        + "\n</svg>\n"
    )
    return svg, add_pct, del_pct


def render_stats(commits, additions, deletions):
    deleted_ratio = (deletions / additions * 100) if additions > 0 else 0.0
    net_lines = additions - deletions

    svg, add_pct, del_pct = build_loc_bar_svg(additions, deletions)
    os.makedirs(os.path.dirname(BAR_PATH), exist_ok=True)
    with open(BAR_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)

    alt = f"+{additions:,} added ({add_pct:.1f}%) / -{deletions:,} deleted ({del_pct:.1f}%)"
    bar_img = (
        f'<img src="{BAR_PATH}" alt="{alt}" '
        f'width="{BAR_WIDTH}" height="{BAR_HEIGHT}">'
    )

    table = (
        "<!-- STATS:START -->\n"
        '<div align="center">\n\n'
        "| Metric | Value |\n"
        "| :--- | ---: |\n"
        f"| **Commits** | `{commits:,}` |\n"
        f"| **Lines of Code** | `+{additions:,}` / `-{deletions:,}` (Net: `{net_lines:,}`)<br>{bar_img} |\n"
        f"| **Deleted Ratio** | `{deleted_ratio:.1f}%` |\n\n"
        "</div>\n"
        "<!-- STATS:END -->"
    )

    with open("README.md", "r", encoding="utf-8") as f:
        content = f.read()

    updated = re.sub(
        r"<!-- STATS:START -->.*?<!-- STATS:END -->",
        lambda _: table,
        content,
        flags=re.DOTALL,
    )

    with open("README.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(updated)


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

    render_stats(commits, additions, deletions)


if __name__ == "__main__":
    main()
