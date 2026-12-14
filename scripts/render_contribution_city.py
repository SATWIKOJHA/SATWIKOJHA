"""Render a 3D SVG from the public GitHub contribution calendar."""

import argparse
import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen


# Each level has a tile height and colors for its roof and two visible faces.
LEVELS = (
    (0, "#14283b", "", ""),
    (13, "#478ba8", "#284e69", "#204158"),
    (26, "#72c8e1", "#397b99", "#2a5a76"),
    (43, "#a0ecf4", "#4dabb9", "#34778d"),
    (61, "#ffc2a1", "#ca7f6a", "#995b56"),
)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}
        self.reading_summary = False
        self.summary = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "h2" and attrs.get("id") == "js-contribution-activity-description":
            self.reading_summary = True
        if tag == "td" and {"data-date", "data-level"} <= attrs.keys():
            day = date.fromisoformat(attrs["data-date"])
            level = int(attrs["data-level"])
            if not 0 <= level < len(LEVELS):
                raise ValueError(f"Unknown contribution level {level} for {day}")
            self.days[day] = level

    def handle_data(self, data):
        if self.reading_summary:
            self.summary.append(data)

    def handle_endtag(self, tag):
        if tag == "h2":
            self.reading_summary = False


def read_calendar(html):
    calendar = CalendarParser()
    calendar.feed(html)
    calendar.close()
    days = sorted(calendar.days)
    if not 365 <= len(days) <= 367 or (days[-1] - days[0]).days != len(days) - 1:
        raise ValueError("GitHub did not return a complete year of contribution data")
    total = re.search(r"([\d,]+)\s+contributions?\b", "".join(calendar.summary))
    if total is None:
        raise ValueError("Could not read GitHub's total contribution count")
    return calendar.days, int(total[1].replace(",", ""))


def polygon(corners, fill, stroke):
    coords = " ".join(f"{x:g},{y:g}" for x, y in corners)
    return f'<polygon points="{coords}" fill="{fill}" stroke="{stroke}" stroke-width=".6"/>'


def render_city(days, total):
    first, last = min(days), max(days)
    start_weekday = (first.weekday() + 1) % 7
    blocks = []
    for day, level in days.items():
        week, weekday = divmod((day - first).days + start_weekday, 7)
        x = 72 + week * 14 + weekday * 13
        y = 213 + week * 1.5 - weekday * 8
        a, b, c, d = (x, y), (x + 14, y + 1.5), (x + 27, y - 6.5), (x + 13, y - 8)
        height, roof, left, right = LEVELS[level]
        top = tuple((px, py - height) for px, py in (a, b, c, d))
        faces = []
        if height:
            faces.append(polygon((top[0], top[1], b, a), left, "#4a8199"))
            faces.append(polygon((top[1], top[2], c, b), right, "#4a8199"))
        faces.append(polygon(top, roof, "#1e384d" if level == 0 else "#8cd5e5"))
        blocks.append((y, x, "\n".join(faces)))

    skyline = "\n".join(svg for _, _, svg in sorted(blocks))
    active_days = sum(level > 0 for level in days.values())
    active_label = "active day" if active_days == 1 else "active days"
    contribution_label = "contribution" if total == 1 else "contributions"
    period = (
        f"{MONTHS[first.month - 1]} {first.year} – "
        f"{MONTHS[last.month - 1]} {last.year}"
    )
    legend = "\n".join(
        f'<rect x="{764 + index * 22}" y="340" width="15" height="15" rx="3" fill="{level[1]}"/>'
        for index, level in enumerate(LEVELS)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="386" viewBox="0 0 1000 386" role="img" aria-labelledby="title description">
  <title id="title">GitHub contribution city</title>
  <desc id="description">{total:,} {contribution_label} over {active_days} {active_label} from {period}. Block height indicates activity level.</desc>
  <defs>
    <radialGradient id="sky">
      <stop stop-color="#163045"/>
      <stop offset="1" stop-color="#0c1524"/>
    </radialGradient>
  </defs>
  <rect x="1" y="1" width="998" height="384" rx="22" fill="url(#sky)" stroke="#33485d" stroke-width="2"/>
  <path d="M34 111H966M34 321H966" stroke="#263d51"/>
  <g font-family="system-ui, -apple-system, Segoe UI, sans-serif">
    <text x="34" y="53" font-size="31" font-weight="700" fill="#edf6ff">Contribution city</text>
    <text x="34" y="85" font-size="21" fill="#a6bfce">{period}</text>
    <text x="965" y="53" text-anchor="end" font-size="31" font-weight="700" fill="#9bf1f6">{total:,} {contribution_label}</text>
    <text x="965" y="85" text-anchor="end" font-size="21" fill="#a6bfce">{active_days} {active_label}</text>
    <text x="34" y="355" font-size="20" fill="#aec7d7">Public GitHub calendar</text>
    <text x="749" y="354" text-anchor="end" font-size="18" fill="#aec7d7">Less</text>
    <text x="883" y="354" font-size="18" fill="#aec7d7">More</text>
  </g>
  {skyline}
  {legend}
</svg>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    parser.add_argument("--html", type=Path, help="Use a saved public calendar instead of fetching it")
    parser.add_argument("--output", type=Path, default=Path("assets/contribution-city.svg"))
    args = parser.parse_args()
    if args.html:
        html = args.html.read_text(encoding="utf-8")
    else:
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", args.username):
            parser.error("Expected a GitHub username")
        request = Request(
            f"https://github.com/users/{args.username}/contributions",
            headers={"Accept": "text/html", "User-Agent": "GitHub profile contribution renderer"},
        )
        with urlopen(request, timeout=30) as response:
            html = response.read().decode("utf-8")
    days, total = read_calendar(html)
    args.output.write_bytes(render_city(days, total).encode("utf-8"))


if __name__ == "__main__":
    main()
