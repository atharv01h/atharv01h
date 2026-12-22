"""Refresh the profile with public GitHub data using Python 3.10+ and authenticated gh."""

from collections import Counter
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
      nodes { id stargazerCount primaryLanguage { name } }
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
    languages = Counter(r["primaryLanguage"]["name"] for r in repos if r["primaryLanguage"])
    ranked = sorted(languages.items(), key=lambda pair: (-pair[1], pair[0]))
    if not ranked:
        raise ValueError("Missing language data")
    top = ranked[:3]
    if len(ranked) > 3:
        top.append(("Other", sum(n for _, n in ranked[3:])))
    period = f"{start:%d %b %Y} – {end:%d %b %Y}"
    peak = max(weekly)
    summary = (f"{total:,} contributions on {active} active days, peaking at {peak:,} "
               f"in one week. {stars:,} stars across {len(repos)} public non-fork repositories.")
    distribution = ", ".join(f"{name} {n}" for name, n in top)
    alt = f"{summary} Repositories by primary language — {distribution}."
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="476" '
        'viewBox="0 0 720 476" role="img" font-family="Arial,Helvetica,sans-serif">',
        f'<title>{escape(alt)}</title>',
        '<defs><linearGradient id="lit" x2="0" y2="1">'
        '<stop stop-color="#ffbd83"/><stop offset="1" stop-color="#e4749e"/>'
        '</linearGradient><linearGradient id="sky" x2="0" y2="1">'
        '<stop stop-color="#15122e"/><stop offset="1" stop-color="#463367"/>'
        '</linearGradient></defs>',
        '<style>@media (prefers-reduced-motion:no-preference){'
        '@keyframes glint{50%{opacity:.35}}.light{animation:glint 3s infinite}}</style>',
        '<rect width="720" height="476" rx="16" fill="#15122e"/>',
    ]
    for i, (value, label) in enumerate([(total, "Contributions"), (active, "Active days"),
                                         (stars, "Repo stars")]):
        x = 32 + i * 231
        svg += [text(x, 67, f"{value:,}", 48, "#fff1df", True), text(x, 102, label, 25)]
    svg += [text(32, 159, "Weekly contributions", 27, "#fff1df", True),
            text(510, 159, f"Peak   {peak:,}", 24, "#ffb08b")]
    svg.append('<rect x="32" y="172" width="656" height="128" fill="url(#sky)"/>')
    for i in range(45):
        x, y = 36 + (i * 103) % 645, 181 + (i ** 3 * 19) % 106
        svg.append(f'<circle cx="{x}" cy="{y}" r="1.1" fill="#a399c7"/>')
    svg += ['<circle cx="110" cy="222" r="20" fill="#ffbc93"/>',
            '<circle cx="118" cy="215" r="18" fill="#251e43"/>']
    for y in (190, 245, 300):
        svg.append(f'<path d="M32 {y}H688" stroke="#746999" opacity=".4" stroke-dasharray="4 4"/>')
    # Each building has a linear height. The tiny lights above the roofs are decorative.
    for i, n in enumerate(weekly):
        x = round(32 + i * 12.65, 2)
        if not n:
            svg.append(f'<rect x="{x}" y="299" width="10" height="1" fill="#756894"/>')
            continue
        h = round(110 * n / peak, 2)
        y = round(300 - h, 2)
        svg.append(f'<rect x="{x}" y="{y}" width="10" height="{h}" fill="url(#lit)"/>')
        for j in range(6, int(h), 7):
            svg.append(f'<path d="M{x+2:.2f} {300-j}h2m2 0h2" stroke="#703553" stroke-width="3"/>')
        if n == peak:
            svg.append(f'<circle class="light" cx="{x+5:.2f}" cy="182" r="3" fill="#ffe1aa"/>')
    svg += [text(32, 332, start.strftime("%b %Y")), text(583, 332, end.strftime("%b %Y")),
            text(32, 384, "Repos by primary language", 27, "#fff1df", True)]
    left = 32
    for i, (name, n) in enumerate(top):
        color = ("#ffae82", "#b99bff", "#7cdae0", "#f78bb0")[i]
        width = 656 * n / sum(languages.values())
        svg.append(f'<rect x="{left:.2f}" y="403" width="{width:.2f}" height="10" fill="{color}"/>')
        left += width
        label = name if len(name) <= 10 else name[:9] + "…"
        svg.append(text([32, 223, 412, 566][i], 451, f"{label} {n}", 23, color))
    svg.append("</svg>")
    image = "\n".join(svg) + "\n"
    ET.fromstring(image)
    caption = (f'<img src="assets/activity.svg" width="100%" alt="{escape(alt, quote=True)}">\n\n'
               f'<sub>{period} · 52 full weeks, one tower per week. Stars cover {len(repos)} '
               f'public non-fork repos. GitHub identifies a primary language for {sum(languages.values())}.</sub>')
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
