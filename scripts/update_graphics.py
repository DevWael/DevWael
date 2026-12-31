#!/usr/bin/env python3
"""Redraws the GitHub graphics in assets/ from live data.

Needs the gh CLI, signed in with access to private repos. Only totals are
written to the images, never repo names.
"""
import collections
import datetime
import json
import math
import pathlib
import re
import subprocess
import sys

ASSETS = pathlib.Path(__file__).resolve().parent.parent / "assets"
PROFILE_REPO = "DevWael"
TAGLINE = "I build WordPress plugins and AI agents"
# Update by hand: Codeable has no public API.
WORK = "Developer at Awesome Motive, Inc. · 127 client projects on Codeable, rated 5.0"

THEMES = {
    "light": dict(bg="#ffffff", ink="#1f2328", mute="#59636e", grid="#d1d9e0", bar="#257de0",
                  ramp=["#e6eaef", "#b6d5f8", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]),
    "dark": dict(bg="#0d1117", ink="#f0f6fc", mute="#9198a1", grid="#3d444d", bar="#338ced",
                 ramp=["#1c2128", "#0e3d7e", "#1757ac", "#257de0", "#6aabf1", "#cce3fd"]),
}
FONT = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"


def query(text):
    run = subprocess.run(["gh", "api", "graphql", "-f", "query=" + text],
                         capture_output=True, text=True, timeout=60)
    if run.returncode:
        sys.exit("GitHub query failed: " + run.stderr.strip())
    return json.loads(run.stdout)["data"]["viewer"]


def fetch():
    calendar = "contributionCalendar{totalContributions weeks{contributionDays{date weekday contributionCount}}}"
    base = query("""{viewer{
      pullRequests(states:MERGED){totalCount}
      repositories(ownerAffiliations:OWNER,privacy:PUBLIC,isFork:false){totalCount}
      contributionsCollection{contributionYears %s}}}""" % calendar)
    first = min(base["contributionsCollection"]["contributionYears"])
    now = datetime.datetime.now(datetime.timezone.utc)
    parts = " ".join(
        f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z"){{{calendar}}}'
        for y in range(first, now.year + 1))
    by_year = query("{viewer{%s}}" % parts)
    years, days = {}, {}
    for y in range(first, now.year + 1):
        cal = by_year[f"y{y}"]["contributionCalendar"]
        years[y] = cal["totalContributions"]
        for week in cal["weeks"]:
            for day in week["contributionDays"]:
                days[day["date"]] = day["contributionCount"]

    since = (now - datetime.timedelta(days=365)).isoformat()
    langs, cursor = collections.Counter(), ""
    while True:
        page = query("""{viewer{repositories(first:100%s,ownerAffiliations:OWNER,isFork:false,
          orderBy:{field:PUSHED_AT,direction:DESC}){pageInfo{hasNextPage endCursor}
          nodes{name pushedAt primaryLanguage{name}}}}}""" % cursor)["repositories"]
        for repo in page["nodes"]:
            if repo["primaryLanguage"] and (repo["pushedAt"] or "") >= since and repo["name"] != PROFILE_REPO:
                langs[repo["primaryLanguage"]["name"]] += 1
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = f',after:"{page["pageInfo"]["endCursor"]}"'

    streak = best = 0
    for date in sorted(days):
        streak = streak + 1 if days[date] else 0
        best = max(best, streak)
    return dict(years=years, first=first, streak=best, langs=langs, total=sum(years.values()),
                merged=base["pullRequests"]["totalCount"], public=base["repositories"]["totalCount"],
                last=base["contributionsCollection"]["contributionCalendar"])


def shade(color, k):
    return "#" + "".join(f"{int(int(color[i:i + 2], 16) * k):02x}" for i in (1, 3, 5))


def text(x, y, size, fill, value, extra=""):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}"{extra}>{value}</text>'


def svg(w, h, title, body, css):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{title}" font-family="{FONT}"><title>{title}</title><style>{css}'
            '@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>' + body + '</svg>\n')


def banner(d, t):
    week_x, week_y, day_x, day_y, k = 14.3, 1.5, -6.2, 5.0, .84
    ax, ay, bx, by = week_x * k, week_y * k, day_x * k, day_y * k
    top = max(day["contributionCount"] for w in d["last"]["weeks"] for day in w["contributionDays"]) or 1
    body = (text(0, 50, 42, t["ink"], "Ahmad Wael", ' font-weight="700"') + text(0, 82, 19, t["ink"], TAGLINE)
            + text(0, 108, 15, t["mute"], WORK)
            + text(0, 312, 13, t["mute"], f'{d["last"]["totalContributions"]:,} contributions in the last 12 months. '
                   'Each tower is one day.'))
    for i, week in enumerate(d["last"]["weeks"]):
        towers = ""
        for day in week["contributionDays"]:
            n = day["contributionCount"]
            color = t["ramp"][0 if not n else 1 + sum(n >= q for q in (10, 30, 80, 200))]
            h = 4 + math.sqrt(n / top) * 118 if n else 2
            x = 40 + i * week_x + day["weekday"] * day_x
            y = 200 + i * week_y + day["weekday"] * day_y
            towers += (
                f'<path fill="{color}" d="M{x:.1f} {y - h:.1f}l{ax:.1f} {ay:.1f}l{bx:.1f} {by:.1f}l{-ax:.1f} {-ay:.1f}z"/>'
                f'<path fill="{shade(color, .8)}" d="M{x + bx:.1f} {y + by - h:.1f}l{ax:.1f} {ay:.1f}v{h:.1f}l{-ax:.1f} {-ay:.1f}z"/>'
                f'<path fill="{shade(color, .62)}" d="M{x + ax:.1f} {y + ay - h:.1f}l{bx:.1f} {by:.1f}v{h:.1f}l{-bx:.1f} {-by:.1f}z"/>')
        body += f'<g class="w" style="animation-delay:{i * 22}ms">{towers}</g>'
    return svg(846, 330, f"Ahmad Wael. {TAGLINE}", body,
               ".w{animation:r .7s cubic-bezier(.2,.8,.2,1) both}@keyframes r{from{opacity:0;transform:translateY(26px)}}")


def stats(d, t):
    items = [(f'{d["total"]:,}', f'Contributions since {d["first"]}'), (f'{d["merged"]:,}', "Merged pull requests"),
             (f'{d["streak"]} days', "Longest streak"), (f'{d["public"]:,}', "Public repositories")]
    body = ""
    for i, (value, label) in enumerate(items):
        x = i * 211.5 + (16 if i else 0)
        if i:
            body += f'<path d="M{x - 16:.1f} 20v56" stroke="{t["grid"]}"/>'
        body += (f'<g class="s" style="animation-delay:{i * 120}ms">'
                 + text(x, 50, 32, t["ink"], value, ' font-weight="600"') + text(x, 74, 13, t["mute"], label) + "</g>")
    return svg(846, 96, "GitHub numbers: " + ", ".join(f"{label} {value}" for value, label in items), body,
               ".s{animation:f .6s ease-out both}@keyframes f{from{opacity:0;transform:translateY(8px)}}")


def years(d, t):
    base, top, left, right = 232, 62, 50, 388
    data, peak = d["years"], max(d["years"].values()) or 1
    step = next(s for s in (100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000, 100000) if peak / s < 4)
    scale = (base - top) / (peak * 1.1)
    body = text(0, 20, 15, t["ink"], "Contributions per year", ' font-weight="600"')
    for tick in range(0, peak + 1, step):
        y = base - tick * scale
        body += (f'<path d="M{left} {y:.1f}H{right}" stroke="{t["grid"]}"/>'
                 + text(left - 8, y + 4, 11, t["mute"], f"{tick:,}", ' text-anchor="end"'))
    slot, current = (right - left) / len(data), max(data)
    width = min(16, slot * .6)
    for i, (year, n) in enumerate(data.items()):
        x, h = left + i * slot + (slot - width) / 2, n * scale
        if h >= 1:
            r = min(4, h)
            body += (f'<path class="b" style="animation-delay:{i * 60}ms;transform-origin:0 {base}px" fill="{t["bar"]}" '
                     f'd="M{x:.1f} {base}v-{h - r:.1f}q0-{r:.1f} {r:.1f}-{r:.1f}h{width - 2 * r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}v{h - r:.1f}z"/>')
        if (current - year) % 2 == 0:
            body += text(x + width / 2, base + 18, 11, t["mute"], year, ' text-anchor="middle"')
        if n and (n == peak or year == current):
            # A lower current year gets its label to the right, clear of the bar before it.
            at, anchor = ((x + width / 2, "middle") if year != current else
                          (x + width, "end") if n == peak else (x - 1, "start"))
            body += text(at, base - h - 7, 12, t["ink"], f"{n:,}", f' font-weight="600" text-anchor="{anchor}" '
                         f'stroke="{t["bg"]}" stroke-width="4" paint-order="stroke"')
    return svg(415, 270, "Contributions per year: " + ", ".join(f"{y} {n}" for y, n in data.items()), body,
               ".b{animation:g .7s ease-out both}@keyframes g{from{transform:scaleY(0)}}")


def languages(d, t):
    rows = d["langs"].most_common()
    if len(rows) > 11:
        rows = rows[:10] + [("Other", sum(n for _, n in rows[10:]))]
    body = text(0, 20, 15, t["ink"], "Languages of my repositories, last 12 months", ' font-weight="600"')
    peak = max(n for _, n in rows)
    for i, (name, n) in enumerate(rows):
        y, w = 38 + i * 20, 270 * n / peak
        body += (text(74, y + 11, 12, t["ink"], name, ' text-anchor="end"')
                 + f'<path class="h" style="animation-delay:{i * 60}ms;transform-origin:84px 0" fill="{t["bar"]}" '
                 f'd="M84 {y + 1}h{w - 4:.1f}q4 0 4 4v4q0 4-4 4h-{w - 4:.1f}z"/>'
                 + text(84 + w + 8, y + 11, 12, t["mute"], n))
    return svg(415, 270, "Repositories by main language, last 12 months: " + ", ".join(f"{a} {n}" for a, n in rows), body,
               ".h{animation:g .7s ease-out both}@keyframes g{from{transform:scaleX(0)}}")


def check(d):
    """Stop if the totals dropped, which means gh lost access to the private repos."""
    old = ASSETS / "stats-light.svg"
    found = old.exists() and re.search(r"since \d+ ([\d,]+), Merged pull requests ([\d,]+)", old.read_text())
    if found:
        total, merged = (int(v.replace(",", "")) for v in found.groups())
        if d["total"] < total * .9 or d["merged"] < merged * .9:
            sys.exit(f'Totals dropped from {total}/{merged} to {d["total"]}/{d["merged"]}. Check gh auth status.')
    if not d["langs"]:
        sys.exit("No repositories found for the last 12 months.")


if __name__ == "__main__":
    data = fetch()
    check(data)
    drawn = {f"{draw.__name__}-{mode}.svg": draw(data, theme)
             for draw in (banner, stats, years, languages) for mode, theme in THEMES.items()}
    for name, content in drawn.items():
        (ASSETS / name).write_text(content)
    print(f'{data["total"]:,} contributions, {data["merged"]:,} merged pull requests, {data["public"]} public repos')
