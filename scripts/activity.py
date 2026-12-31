"""Refresh the profile with public GitHub data using Python 3.10+ and authenticated gh."""

from datetime import date, datetime, timedelta, timezone
from html import escape
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
QUERY = """
query($after: String, $start: DateTime!, $end: DateTime!) {
  user(login: "atharv01h") {
    contributionsCollection(from: $start, to: $end) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, after: $after, privacy: PUBLIC, isFork: false,
                 ownerAffiliations: OWNER) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { id stargazerCount  }
    }
  }
}
"""


def fetch():
    # Match GitHub's Sunday columns and exclude the current partial week.
    now = datetime.now(timezone.utc)
    end = now.date() - timedelta(days=(now.weekday() + 1) % 7 + 1)
    start = end - timedelta(days=363)
    repos = {}
    cursor = None
    while True:
        cmd = ["gh", "api", "graphql", "-f", "query=" + QUERY,
               "-f", f"start={start}T00:00:00Z", "-f", f"end={end}T23:59:59Z"]
        if cursor:
            cmd += ["-f", "after=" + cursor]
        result = json.loads(subprocess.check_output(cmd, timeout=45))
        if result.get("errors"):
            raise RuntimeError("GitHub returned partial data")
        user = result["data"]["user"]
        page = user["repositories"]
        repos.update((r["id"], r) for r in page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
        if not cursor or len(repos) >= page["totalCount"]:
            raise ValueError("Inconsistent pagination")
    if not repos or len(repos) != page["totalCount"]:
        raise ValueError("Incomplete repository list")
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = {date.fromisoformat(d["date"]): d["contributionCount"]
            for week in weeks for d in week["contributionDays"]}
    return {d: n for d, n in days.items() if start <= d <= end}, list(repos.values())


def text(x, y, label, size=23, color="#e3defb", bold=False):
    weight = 700 if bold else 400
    return (f'<text x="{x}" y="{y}" fill="{color}" font-weight="{weight}" '
            f'font-size="{size}">{escape(str(label))}</text>')


def render(days, repos):
    if len(days) != 364:
        raise ValueError("Incomplete contribution calendar")
    end = max(days)
    start = end - timedelta(days=363)
    counts = [days[start + timedelta(days=i)] for i in range(364)]
    if any(type(n) is not int or n < 0 for n in counts):
        raise ValueError("Invalid contribution count")
    weekly = [sum(counts[i:i + 7]) for i in range(0, 364, 7)]
    total = sum(weekly)
    active = sum(n > 0 for n in counts)
    stars = sum(r["stargazerCount"] for r in repos)
    peak = max(weekly)
    period = f"{start:%d %b %Y} – {end:%d %b %Y}"
    alt = (f"{total:,} contributions on {active} active days, with up to {peak} in one week. "
           f"{stars:,} stars across {len(repos)} public non-fork repositories.")
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="258" '
        'viewBox="0 0 960 258" font-family="Arial,Helvetica,sans-serif">',
        f'<title>{escape(alt)}</title>',
        """<style>@media(prefers-reduced-motion:no-preference){
        @keyframes roll{to{transform:rotate(360deg)}}.hub{animation:roll 10s linear infinite}}</style>
        <defs><linearGradient id="night" x2="1" y2=".5"><stop stop-color="#413451"/>
        <stop offset="1" stop-color="#1b203a"/></linearGradient></defs>
        <rect width="960" height="258" rx="16" fill="url(#night)"/>
        <g transform="translate(35 42) rotate(-5 142 86)">
        <rect y="7" width="284" height="175" rx="12" fill="#151527"/>
        <rect width="284" height="175" rx="12" fill="#a77874"/>
        <rect x="5" y="5" width="274" height="165" rx="9" fill="#473446"/>
        <rect x="13" y="13" width="258" height="125" rx="7" fill="#ffdfbb"/>
        <text x="142" y="43" font-family="Georgia,serif" font-size="26" text-anchor="middle" font-style="italic" fill="#4d3344">Pune after rain</text>
        <path d="M13 61H271" stroke="#f09a67" stroke-width="15"/>
        <path d="M13 76H271" stroke="#d66657" stroke-width="15"/>
        <path d="M13 91H271" stroke="#905371" stroke-width="15"/>
        <rect x="35" y="56" width="214" height="66" rx="33" fill="#221e32"/>
        <rect x="111" y="74" width="62" height="30" rx="4" fill="#867393"/>
        <path d="M120 98h44" stroke="#ffdfbb" stroke-width="3" stroke-dasharray="2 5"/>
        <path d="M40 173l11-29h182l11 29" fill="#2d263a"/>""",
    ]
    for x in (70,214):
        svg.append(f'<g transform="translate({x} 89)"><g class="hub">'
                   '<circle r="22" fill="#ffdfbb"/><circle r="14" fill="#252037" '
                   'stroke="#252037" stroke-width="7" stroke-dasharray="7.33 7.33"/></g></g>')
    svg.append("</g>")
    for i, (n, label) in enumerate([(total,"Contributions"),(active,"Active days"),(stars,"Repo stars")]):
        x = 362 + i*198
        svg += [text(x,73,f"{n:,}",48,"#ffdfbb",True),text(x,105,label,24,"#e1d6f1")]
    for i,n in enumerate(weekly):
        x = 366 + i*10.8
        h = 42*n/max(1,peak)
        color = "#ffac73" if n == peak else "#bcaada"
        svg.append(f'<path d="M{x:.1f} {175-h:.1f}v{2*h:.1f}" stroke="{color}" stroke-width="6" stroke-linecap="round"/>')
    svg.append("</svg>")
    image = "\n".join(svg) + "\n"
    ET.fromstring(image)
    caption = (f'<img src="assets/activity.svg" width="100%" alt="{escape(alt, quote=True)}">\n\n'
               f'<sub>{period} · Each bar shows one week of contributions. Orange marks the peak. '
               f'Stars cover {len(repos)} public repositories, excluding forks.</sub>')
    return image, caption


def main():
    image, caption = render(*fetch())
    readme = ROOT / "README.md"
    source = readme.read_text(encoding="utf-8")
    before, after = "<!-- activity:start -->", "<!-- activity:end -->"
    if source.count(before) != 1 or source.count(after) != 1 or source.index(before) >= source.index(after):
        raise ValueError("Expected one marked activity section")
    updated = source.split(before)[0] + before + "\n" + caption + "\n" + after + source.split(after)[1]
    (ROOT / "assets/activity.svg").write_text(image, encoding="utf-8", newline="\n")
    readme.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
