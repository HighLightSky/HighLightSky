"""Generate a contribution SVG from real public GitHub activity."""
import datetime as dt
import html
import json
import os
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

LOGIN = "HighLightSky"
URL = "https://api.github.com/graphql"
QUERY = """query ($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}"""
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
          "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
PALETTE = ["#1c2b40", "#23536a", "#23869d", "#36b7cb", "#67e8f9"]

def request(url, data=None, headers=None):
    common = {"User-Agent": "HighLightSky-profile-calendar"}
    common.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=common), timeout=30) as response:
        return response.read().decode("utf-8")

def graphql():
    payload = json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode()
    response = json.loads(request(URL, payload, {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                                                  "Content-Type": "application/json"}))
    if response.get("errors"):
        raise ValueError("GitHub GraphQL refused the calendar query")
    calendar = response["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [(day["date"], LEVELS.get(day["contributionLevel"], 0))
            for week in calendar["weeks"] for day in week["contributionDays"]]
    return days, calendar["totalContributions"]

class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        date, level = values.get("data-date"), values.get("data-level")
        if date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) and level in {"0", "1", "2", "3", "4"}:
            self.days[date] = int(level)

def public_calendar():
    parser = CalendarParser()
    parser.feed(request("https://github.com/users/" + LOGIN + "/contributions"))
    if len(parser.days) < 300:
        raise ValueError("Public calendar did not return a full year of data")
    return sorted(parser.days.items()), None

def render(days, total=None):
    dates = [(dt.date.fromisoformat(date), level) for date, level in days]
    if not dates or len(dates) < 300:
        raise ValueError("Contribution data is incomplete")
    start = min(date for date, _ in dates)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)
    pieces = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="315" viewBox="0 0 960 315" role="img">',
        '<title>Real GitHub contribution activity</title>',
        '<rect x="1" y="1" width="958" height="313" rx="14" fill="#101824" stroke="#304052"/>',
        '<text x="26" y="36" font-family="Arial, sans-serif" font-size="18" font-weight="700" letter-spacing="2" fill="#dceaf7">CONTRIBUTION ACTIVITY</text>',
        '<text x="26" y="61" font-family="monospace" font-size="12" fill="#a7bad0">LAST 12 MONTHS  /  LIVE GITHUB DATA</text>',
    ]
    if total is not None:
        pieces.append(f'<text x="934" y="36" text-anchor="end" font-family="monospace" font-size="22" fill="#67e8f9">{total:,}</text>')
        pieces.append('<text x="934" y="57" text-anchor="end" font-family="Arial, sans-serif" font-size="11" fill="#9fb3ce">CONTRIBUTIONS</text>')
    # Draw rear cells first so nearer bars overlap correctly.
    entries = []
    for date, level in dates:
        offset = (date - start).days
        week, day = divmod(offset, 7)
        if 0 <= week <= 53:
            entries.append((week, day, date, level))
    for week, day, date, level in sorted(entries, key=lambda e: (e[0] * 2 + e[1] * 5, e[0])):
        x = 116 + week * 14 - day * 10
        y = 108 + week * 1.9 + day * 6.1
        height = [0, 10, 20, 32, 45][level]
        t = y - height
        color = PALETTE[level]
        pieces.append(f'<g><title>{html.escape(date.isoformat())}: activity level {level} of 4</title>')
        pieces.append(f'<path d="M{x:.1f} {t:.1f}l11 1.5 -8 5 -11 -1.5z" fill="{color}" stroke="#101824" stroke-width=".6"/>')
        if height:
            pieces.append(f'<path d="M{x-8:.1f} {t+5:.1f}l11 1.5v{height}l-11 -1.5z" fill="{color}" fill-opacity=".67"/>')
            pieces.append(f'<path d="M{x+3:.1f} {t+6.5:.1f}l8 -5v{height}l-8 5z" fill="{color}" fill-opacity=".40"/>')
        pieces.append('</g>')
    pieces.append('<g font-family="Arial, sans-serif" font-size="12" fill="#9fb3ce"><text x="26" y="283">Less</text>')
    for i, color in enumerate(PALETTE):
        pieces.append(f'<rect x="{61+i*19}" y="271" width="14" height="14" rx="3" fill="{color}"/>')
    pieces.append('<text x="160" y="283">More</text>')
    last = max(date for date, _ in dates).isoformat()
    pieces.append(f'<text x="934" y="283" text-anchor="end">Through {last} · GitHub public contribution calendar</text></g></svg>')
    return "\n".join(pieces) + "\n"

def main():
    try:
        days, total = graphql()
    except (KeyError, TypeError, ValueError, OSError):
        # No personal token or private permissions are required for this fallback.
        days, total = public_calendar()
    output = render(days, total)
    Path("assets/contributions.svg").write_text(output, encoding="utf-8")

if __name__ == "__main__":
    main()
