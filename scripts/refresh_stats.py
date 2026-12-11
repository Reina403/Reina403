"""Refresh the account figures and 28-day activity chart using Python 3.10+.

Use GitHub's GraphQL calendar with GITHUB_TOKEN, or its public profile
calendar when running anonymously. Received stars exclude forks.
"""

import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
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
WINDOW = 28
SANS = "Arial,Helvetica,sans-serif"
MONO = "Consolas,'Liberation Mono',monospace"
INK, PAPER, RED, MUTED = "#171716", "#f2ecdf", "#ae382c", "#64594e"
CALENDAR_QUERY = """
query ProfileCalendar($owner: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $owner) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def format_day(day, year=False):
    return f"{day:%b} {day.day}" + (f", {day.year}" if year else "")


def counted(number, singular, plural=None):
    unit = singular if number == 1 else (plural or singular + "s")
    return f"{number:,} {unit}"


@dataclass(frozen=True)
class Stats:
    repositories: int
    stars: int
    followers: int
    joined: date
    days: tuple[tuple[date, int], ...]

    @property
    def total(self):
        return sum(count for _, count in self.days)

    @property
    def description(self):
        first, last = self.days[0][0], self.days[-1][0]
        repos = counted(self.repositories, "public repository", "public repositories")
        period = f"{format_day(first, first.year != last.year)} to {format_day(last, True)}"
        return (
            f"{OWNER} recorded {counted(self.total, 'contribution')} from {period}. "
            f"{repos}, {counted(self.stars, 'star')} received and "
            f"{counted(self.followers, 'follower')}. Joined {self.joined:%B %Y}."
        )


def api_json(path, payload=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{OWNER}-profile-stats",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token := os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    with urlopen(Request(API + path, data=data, headers=headers), timeout=30) as response:
        return json.load(response)


class PublicCalendar(HTMLParser):
    """Read exact counts from GitHub's accessible labels and tooltips."""

    def __init__(self):
        super().__init__()
        self.by_id = {}
        self.counts = {}
        self.tip_for = None
        self.tip_parts = []

    def record(self, day, label):
        match = re.match(r"\s*(No|[\d,]+) contributions?\b", label, re.I)
        if match:
            value = match[1].lower()
            self.counts[day] = 0 if value == "no" else int(value.replace(",", ""))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and attrs.get("data-date"):
            day = date.fromisoformat(attrs["data-date"])
            if cell := attrs.get("id"):
                self.by_id[cell] = day
            self.record(day, attrs.get("aria-label", ""))
        if tag == "tool-tip":
            self.tip_for = attrs.get("for")
            self.tip_parts = []

    def handle_data(self, data):
        if self.tip_for:
            self.tip_parts.append(data)

    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.tip_for:
            if self.tip_for in self.by_id:
                self.record(self.by_id[self.tip_for], "".join(self.tip_parts))
            self.tip_for = None


def public_calendar():
    req = Request(f"https://github.com/users/{OWNER}/contributions",
                  headers={"User-Agent": f"{OWNER}-profile-stats", "Accept": "text/html"})
    parser = PublicCalendar()
    with urlopen(req, timeout=30) as response:
        parser.feed(response.read().decode("utf-8"))
    parser.close()
    return parser.counts


def calendar_counts(now):
    if os.getenv("GITHUB_TOKEN"):
        start = (now - timedelta(days=WINDOW)).replace(hour=0, minute=0, second=0, microsecond=0)
        variables = {"owner": OWNER, "from": start.isoformat(), "to": now.isoformat()}
        try:
            result = api_json("/graphql", {"query": CALENDAR_QUERY, "variables": variables})
        except HTTPError as error:
            if error.code not in (401, 403):
                raise
        else:
            if not result.get("errors"):
                weeks = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
                return {date.fromisoformat(d["date"]): d["contributionCount"]
                        for week in weeks for d in week["contributionDays"]}
    return public_calendar()


def recent_days(counts, joined, today):
    available = [day for day in counts if day <= today]
    if not available or max(available) < today - timedelta(days=1):
        raise ValueError("GitHub returned a stale or empty contribution calendar")
    end = max(available)
    start = end - timedelta(days=WINDOW-1)
    days = []
    for offset in range(WINDOW):
        day = start + timedelta(days=offset)
        count = counts.get(day, 0 if day < joined else None)
        if type(count) is not int or count < 0:
            raise ValueError(f"No valid contribution count for {day.isoformat()}")
        days.append((day, count))
    return tuple(days)


def fetch_stats():
    now = datetime.now(timezone.utc)
    profile = api_json(f"/users/{OWNER}")
    joined = date.fromisoformat(profile["created_at"][:10])
    stars_by_id = {}
    page = 1
    while True:
        query = urlencode({"type": "owner", "sort": "full_name", "per_page": 100, "page": page})
        repositories = api_json(f"/users/{OWNER}/repos?{query}")
        for repo in repositories:
            if not repo["fork"] and not repo["private"]:
                stars_by_id[repo["id"]] = repo["stargazers_count"]
        if len(repositories) < 100:
            break
        page += 1
    return Stats(profile["public_repos"], sum(stars_by_id.values()), profile["followers"],
                 joined, recent_days(calendar_counts(now), joined, now.date()))


def lettering(x, y, label, size, *, fill=INK, weight=400, mono=False, anchor="start", italic=False):
    family = MONO if mono else SANS
    style = ' font-style="italic"' if italic else ""
    return (f'<text x="{x:g}" y="{y:g}" font-family="{family}" font-size="{size:g}" '
            f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{style}>{escape(label)}</text>')


def render_card(stats, compact=False):
    width, height = (440, 291) if compact else (960, 251)
    pad = 19 if compact else 32
    top, base = (118, 191) if compact else (76, 150)
    left, right = (43 if compact else 278), width-pad-3
    separator = 224 if compact else 192
    total_y = 91 if compact else 123
    total_label = "contribution in 28 days" if stats.total == 1 else "contributions in 28 days"
    total_text = f"{stats.total:,}"
    total_size = min(44 if compact else 56, 208/max(3, len(total_text)))
    elements = [
        f'<rect width="{width}" height="{height}" fill="{PAPER}"/>',
        lettering(pad, 41 if compact else 46, "Activity", 31 if compact else 38, weight=800, italic=True),
        f'<path d="M{137 if compact else 181} {32 if compact else 35}H{width-pad-(125 if compact else 145)}" stroke="#a99b89"/>',
        lettering(width-pad, 36 if compact else 40, f"Joined {stats.joined:%b %Y}",
                  12 if compact else 14, mono=True, anchor="end", fill=MUTED),
        lettering(pad, total_y, total_text, total_size, weight=750),
        lettering(pad+len(total_text)*total_size*.59+13 if compact else pad,
                  86 if compact else 151, total_label, 15 if compact else 18),
    ]
    maximum = max(1, max(count for _, count in stats.days))
    elements.extend([
        f'<path d="M{left} {top}H{right}" stroke="#c6b9a9" stroke-dasharray="3 5"/>',
        f'<path d="M{left} {base}H{right}" stroke="#887b6b"/>',
        lettering(left-8, top+4, f"{maximum:,}", 10.5 if compact else 12, mono=True, anchor="end", fill=MUTED),
        lettering(left-8, base+3, "0", 10.5 if compact else 12, mono=True, anchor="end", fill=MUTED),
    ])
    step = (right-left)/len(stats.days)
    bar_width = step*(.63 if compact else .58)
    for index, (day, count) in enumerate(stats.days):
        center = left + (index+.5)*step
        if count:
            bar_height = max(1, (base-top)*count/maximum)
            mark = (f'<rect class="bar" x="{center-bar_width/2:.2f}" y="{base-bar_height:.2f}" '
                    f'width="{bar_width:.2f}" height="{bar_height:.2f}" fill="{RED}"/>')
        else:
            mark = f'<circle cx="{center:.2f}" cy="{base}" r="1.5" fill="#857765"/>'
        elements.append(f'<g><title>{day.isoformat()} · {counted(count, "contribution")}</title>{mark}</g>')
    first, last = stats.days[0][0], stats.days[-1][0]
    elements.extend([
        lettering(left, base+22, format_day(first, first.year != last.year), 12 if compact else 14, mono=True, fill=MUTED),
        lettering(right, base+22, format_day(last, True), 12 if compact else 14, mono=True, fill=MUTED, anchor="end"),
        f'<path d="M{pad} {separator}H{width-pad}" stroke="#b3a693"/>',
    ])
    metrics = (("Public repos", stats.repositories), ("Stars received", stats.stars), ("Followers", stats.followers))
    col = (width-2*pad)/len(metrics)
    for i, (label, value) in enumerate(metrics):
        x = pad+i*col
        if i:
            elements.append(f'<path d="M{x-9:.2f} {separator+13}v{39 if compact else 30}" stroke="#c4b7a6"/>')
        number = f"{value:,}"
        size = min(24 if compact else 32, (col-19)/max(1, len(number)) * 1.35)
        elements.append(lettering(x, separator+(29 if compact else 40), number, size, weight=700))
        elements.append(lettering(x if compact else x+len(number)*size*.62+13, separator+(48 if compact else 38),
                                  label, 13 if compact else 17, fill=MUTED))
    artwork = "\n".join(elements)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">
<title id="title">GitHub activity over 28 days</title>
<desc id="description">{escape(stats.description)}</desc>
<style>
@keyframes rise {{from {{transform:scaleY(.05)}} to {{transform:scaleY(1)}}}}
.bar {{transform-box:fill-box;transform-origin:center bottom;animation:rise .8s ease-out both}}
@media (prefers-reduced-motion:reduce) {{.bar {{animation:none}}}}
</style>
{artwork}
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
  <source media="(max-width: 700px)" srcset="./assets/stats-mobile.svg">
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
