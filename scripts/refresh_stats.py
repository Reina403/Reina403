"""Refresh the profile's cards from GitHub's public REST API.

Run with Python 3.10+ from any directory. GITHUB_TOKEN is optional. Public
repositories include forks. Stars received are summed across owned public
repositories that are not forks. Unchanged counts produce no file changes.
"""

import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape

OWNER = "Reina403"
ROOT = Path(__file__).resolve().parents[1]
START = "<!-- profile-stats:start -->"
END = "<!-- profile-stats:end -->"
API = "https://api.github.com"
SANS = "Arial,Helvetica,sans-serif"
MONO = "'SFMono-Regular',Consolas,'Liberation Mono',monospace"


@dataclass(frozen=True)
class Stats:
    repositories: int
    stars: int
    followers: int
    joined: date

    @property
    def description(self):
        repo = "repository" if self.repositories == 1 else "repositories"
        star = "star" if self.stars == 1 else "stars"
        follower = "follower" if self.followers == 1 else "followers"
        return (
            f"{OWNER} has {self.repositories:,} public {repo}, "
            f"{self.stars:,} {star} received and {self.followers:,} {follower}. "
            f"Joined {self.joined:%B %Y}."
        )


def api_get(path):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{OWNER}-profile-stats",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token := os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    request = Request(API + path, headers=headers)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def fetch_stats():
    profile = api_get(f"/users/{OWNER}")
    stars_by_id = {}
    page = 1
    while True:
        query = urlencode({"type": "owner", "sort": "full_name", "per_page": 100, "page": page})
        repositories = api_get(f"/users/{OWNER}/repos?{query}")
        for repo in repositories:
            if not repo["fork"] and not repo["private"]:
                stars_by_id[repo["id"]] = repo["stargazers_count"]
        if len(repositories) < 100:
            break
        page += 1
    return Stats(
        repositories=profile["public_repos"],
        stars=sum(stars_by_id.values()),
        followers=profile["followers"],
        joined=date.fromisoformat(profile["created_at"][:10]),
    )


def render_card(stats, compact=False):
    width, height = (440, 139) if compact else (960, 145)
    padding = 17 if compact else 35
    step = (width - 2 * padding) / 3
    metrics = [
        ("Public repos", stats.repositories, "#cab0f1"),
        ("Stars received", stats.stars, "#efb597"),
        ("Followers", stats.followers, "#a8ced0"),
    ]
    columns = []
    for index, (label, value, accent) in enumerate(metrics):
        x = padding + index * step
        number = f"{value:,}"
        font_size = min(34 if compact else 43, (step - 14) / max(1, len(number)) * 1.45)
        if index:
            columns.append(f'<path d="M{x-9:.2f} 51v68" stroke="#473a50"/>')
        columns.append(f'''<text x="{x:.2f}" y="88" fill="#fff4ed" font-size="{font_size:.2f}" font-weight="600">{number}</text>
  <text x="{x:.2f}" y="113" fill="#e3d5e6" font-size="{14 if compact else 17}">{label}</text>
  <path d="M{x:.2f} 126h21" stroke="{accent}" stroke-width="2" stroke-linecap="round"/>''')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">Reina403 on GitHub</title>
<desc id="desc">{escape(stats.description)}</desc>
<defs><linearGradient id="background"><stop stop-color="#19151f"/><stop offset="1" stop-color="#282030"/></linearGradient></defs>
<rect x=".6" y=".6" width="{width-1.2}" height="{height-1.2}" rx="15" fill="url(#background)" stroke="#4d4055" stroke-width="1.2"/>
<g font-family="{MONO}" font-size="{11 if compact else 12.5}" fill="#d3bddc">
  <circle cx="{padding+3}" cy="27" r="3" fill="#cfafea"/>
  <text x="{padding+13}" y="31" letter-spacing="1.1">GITHUB</text>
  <text x="{width-padding}" y="31" text-anchor="end">Joined {stats.joined:%b %Y}</text>
</g>
<g font-family="{SANS}">
  {chr(10).join(columns)}
</g>
</svg>
'''


def update_readme(original, stats):
    if original.count(START) != 1 or original.count(END) != 1:
        raise ValueError("README.md must contain exactly one pair of profile-stats markers")
    before, middle = original.split(START)
    if END not in middle:
        raise ValueError("The closing profile-stats marker must follow the opening marker")
    _, after = middle.split(END)
    picture = f'''<picture>
  <source media="(max-width: 600px)" srcset="./assets/stats-mobile.svg">
  <img src="./assets/stats.svg" width="100%" alt="{escape(stats.description)}">
</picture>'''
    return f"{before}{START}\n{picture}\n{END}{after}"


def write_if_changed(path, contents):
    if path.exists() and path.read_text(encoding="utf-8") == contents:
        return
    with NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as temp:
        temp.write(contents)
    Path(temp.name).replace(path)


def save_stats(stats, root=ROOT):
    readme = root / "README.md"
    updated = update_readme(readme.read_text(encoding="utf-8"), stats)
    write_if_changed(root / "assets" / "stats.svg", render_card(stats))
    write_if_changed(root / "assets" / "stats-mobile.svg", render_card(stats, compact=True))
    write_if_changed(readme, updated)


if __name__ == "__main__":
    try:
        snapshot = fetch_stats()
        save_stats(snapshot)
    except (HTTPError, URLError, TimeoutError, KeyError, ValueError) as error:
        raise SystemExit(f"Profile refresh failed: {error}") from error
    print(snapshot.description)
