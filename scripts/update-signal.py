#!/usr/bin/env python3
"""Update the live parts of the profile README.

Images on GitHub cannot contain links, so every item that leads somewhere is its own small
picture wrapped in a link: each repository, each star and each recent event. The languages are
one plain picture. The links are written between the signal markers in README.md.

Standard library only. Reads public GitHub data through the `gh` CLI, which uses an
existing login locally or GH_TOKEN in a workflow.

    python scripts/update-signal.py                    # fetch and draw
    python scripts/update-signal.py --save data.json   # also keep the fetched data
    python scripts/update-signal.py --data data.json   # draw from saved data, no API calls

Layout inspired by https://github.com/megasanjay/metrics and
https://github.com/lowlighter/metrics.
"""
import argparse
import json
import re
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGIN = "slugb0t"
WEEKS = 13  # period for languages and commits: about three months
FILE_CAP = 1000  # most lines one file in one commit can add, so a bulk import cannot take over
START, END = "<!-- signal:start -->", "<!-- signal:end -->"

# Night Signal, sampled from the header and the toolkit badges, and its daylight version.
THEMES = {
    "dark": dict(BG="#111722", BORDER="#45455f", CARD="#1b2133",
                 CREAM="#f1e9dc", MUTED="#a5a3b8", LAVENDER="#a79bd6", PEACH="#e6b899"),
    "light": dict(BG="#f5f2fb", BORDER="#cbc3e0", CARD="#faf8fe",
                  CREAM="#211c36", MUTED="#5f5a75", LAVENDER="#7d6cba", PEACH="#c2662f"),
}


def use_theme(name):
    """Point the color names below at one theme. Everything drawn after this uses it."""
    globals().update(THEMES[name], THEME=name)


use_theme("dark")
SANS = "'Segoe UI',-apple-system,BlinkMacSystemFont,'Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'Cascadia Mono',Consolas,'Liberation Mono',monospace"

LANGUAGES = {
    "TypeScript": ("#3178c6", "ts tsx mts cts"), "JavaScript": ("#f1e05a", "js jsx mjs cjs"),
    "Vue": ("#41b883", "vue"), "Python": ("#5a8fc4", "py pyi"), "CSS": ("#8a63c7", "css scss"),
    "HTML": ("#e34c26", "html htm"), "Shell": ("#89e051", "sh bash"), "PowerShell": ("#4f86c6", "ps1 psm1"),
    "Prisma": ("#8f9bb3", "prisma"), "SQL": ("#e38c00", "sql"), "C++": ("#f34b7d", "cpp cc hpp h"),
    "Rust": ("#dea584", "rs"), "Go": ("#00add8", "go"),
}
BY_EXTENSION = {ext: name for name, (_, exts) in LANGUAGES.items() for ext in exts.split()}
GENERATED = re.compile(r"(^|/)(node_modules|dist|build|vendor|generated|\.nuxt|\.output)/|\.min\.|\.d\.ts$|\.lock$")


# ---------------------------------------------------------------- data

def language_color(name):
    # JavaScript yellow washes out on a pale background.
    return "#cfae12" if THEME == "light" and name == "JavaScript" else LANGUAGES[name][0]


def gh(*args):
    done = subprocess.run(["gh", "api", *args], capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise RuntimeError(f"gh api {args[0]} failed: {done.stderr.strip()[:300]}")
    return json.loads(done.stdout)


def graphql(query, **variables):
    fields = [part for k, v in variables.items() for part in ("-f", f"{k}={v}")]
    return gh("graphql", "-f", f"query={query}", *fields)["data"]


def clean(text):
    """Drop gitmoji shortcodes and emoji."""
    text = re.sub(r":[a-z0-9_+-]+:", "", text or "")
    text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def subject(text):
    """A title without its emoji or its "feat:" style prefix."""
    text = re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", clean(text))
    return text[:1].upper() + text[1:]


def fetch():
    now = datetime.now(timezone.utc)
    since = (now - timedelta(weeks=WEEKS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    user = graphql(
        """query($login:String!,$since:DateTime!){user(login:$login){
          recent:contributionsCollection(from:$since){commitContributionsByRepository(maxRepositories:50){
            repository{nameWithOwner isPrivate} contributions{totalCount}}}
          starredRepositories(first:12,orderBy:{field:STARRED_AT,direction:DESC}){edges{starredAt
            node{nameWithOwner description isPrivate stargazerCount primaryLanguage{name color}}}}}}""",
        login=LOGIN, since=since)["user"]

    names = [r["repository"]["nameWithOwner"] for r in user["recent"]["commitContributionsByRepository"]
             if not r["repository"]["isPrivate"] and r["repository"]["nameWithOwner"] != f"{LOGIN}/{LOGIN}"]

    # My commits on each public repository's default branch, merges left out.
    found, repos = [], []
    for repo in names:
        mine, page = [], 1
        while True:
            batch = gh(f"repos/{repo}/commits?author={LOGIN}&since={since}&per_page=100&page={page}")
            mine += [c for c in batch if len(c["parents"]) < 2]
            if len(batch) < 100:
                break
            page += 1
        weekly = [0] * WEEKS
        for c in mine:
            age = (now - datetime.fromisoformat(c["commit"]["committer"]["date"].replace("Z", "+00:00"))).days // 7
            weekly[max(WEEKS - 1 - age, 0)] += 1
        if mine:
            repos.append((repo, len(mine), weekly))
        found += [(repo, c["sha"]) for c in mine]
    repos.sort(key=lambda r: -r[1])

    # Languages: lines changed in those commits, by file extension.
    lines = Counter()
    with ThreadPoolExecutor(6) as pool:
        for commit in pool.map(lambda c: gh(f"repos/{c[0]}/commits/{c[1]}"), found):
            for f in commit.get("files", []):
                name = BY_EXTENSION.get(f["filename"].rsplit(".", 1)[-1].lower())
                if name and not GENERATED.search(f["filename"]):
                    lines[name] += min(f["changes"], FILE_CAP)

    return {
        "fetched": now.isoformat(),
        "repos": repos,
        "languages": lines.most_common(),
        "starred": [{"name": e["node"]["nameWithOwner"], "about": clean(e["node"]["description"]),
                     "at": e["starredAt"], "stars": e["node"]["stargazerCount"],
                     "language": e["node"]["primaryLanguage"]}
                    for e in user["starredRepositories"]["edges"] if not e["node"]["isPrivate"]][:3],
        "activity": fetch_activity(),
    }


def fetch_activity(limit=5):
    rows, seen = [], set()
    for e in gh(f"users/{LOGIN}/events/public?per_page=100"):
        kind, p, repo = e["type"], e["payload"], e["repo"]["name"]
        if kind in ("PullRequestEvent", "PullRequestReviewEvent"):
            number = p["pull_request"]["number"]
            if (repo, number) in seen:
                continue
            owner, name = repo.split("/")
            try:
                pr = graphql("query($o:String!,$n:String!){repository(owner:$o,name:$n){pullRequest(number:%d)"
                             "{title merged state additions deletions author{login}}}}" % number,
                             o=owner, n=name)["repository"]["pullRequest"]
            except RuntimeError:
                continue
            mine = (pr["author"] or {}).get("login") == LOGIN
            if kind == "PullRequestReviewEvent":
                if mine:  # replying to review comments on my own pull request
                    continue
                verb = "Reviewed"
            else:
                verb = "Merged" if pr["merged"] else "Closed" if pr["state"] == "CLOSED" else "Opened"
            seen.add((repo, number))
            rows.append({"verb": verb, "title": subject(pr["title"]), "at": e["created_at"],
                         "url": f"https://github.com/{repo}/pull/{number}",
                         "detail": f"{repo} #{number}", "diff": [pr["additions"], pr["deletions"]]})
        elif kind == "PushEvent" and (repo, p["ref"]) not in seen:
            seen.add((repo, p["ref"]))
            try:
                message = gh(f"repos/{repo}/commits/{p['head']}")["commit"]["message"].splitlines()[0]
            except RuntimeError:
                continue
            rows.append({"verb": "Pushed", "title": subject(message), "at": e["created_at"],
                         "url": f"https://github.com/{repo}/commit/{p['head']}", "detail": repo, "diff": None})
        elif kind == "ReleaseEvent":
            rows.append({"verb": "Released", "title": clean(p["release"]["name"] or p["release"]["tag_name"]),
                         "at": e["created_at"], "url": p["release"]["html_url"], "detail": repo, "diff": None})
        if len(rows) == limit:
            break
    return rows


# ---------------------------------------------------------------- drawing

def width(text, size, mono=False):
    """Rough text width, on the wide side so nothing overflows with a fallback font."""
    if mono:
        return len(text) * size * 0.61
    units = sum(0.31 if c in "iljtfrI.,:;'|!()[] " else 0.89 if c in "mwMW@%" else 0.69 if c.isupper() else 0.57
                for c in text)
    return units * size


def fit(text, size, room, mono=False):
    if width(text, size, mono) <= room:
        return text
    while text and width(text + "\u2026", size, mono) > room:
        text = text[:-1]
    return text.rstrip(" -,.") + "\u2026"


def wrap(text, size, room, limit=2):
    lines, words = [""], text.split()
    for i, word in enumerate(words):
        trial = f"{lines[-1]} {word}".strip()
        if width(trial, size) <= room or not lines[-1]:
            lines[-1] = trial
        elif len(lines) == limit:
            lines[-1] = fit(" ".join([lines[-1], *words[i:]]), size, room)
            break
        else:
            lines.append(word)
    return [fit(line, size, room) for line in lines]


def ago(stamp, now):
    days = (now.date() - datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(now.tzinfo).date()).days
    if days < 1:
        return "today"
    if days == 1:
        return "yesterday"
    return f"{days} days ago" if days < 14 else f"{days // 7} weeks ago" if days < 60 else f"{days // 30} months ago"


def compact(n):
    return f"{n / 1000:.1f}".rstrip("0").rstrip(".") + "k" if n >= 1000 else str(n)


def small_card(w, h, index, label, body, extra=""):
    """The frame shared by the small linked cards, with a light that runs along its edge."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">
<style>
text {{ font-family: {SANS}; }}
.b {{ font-size: 14px; font-weight: 600; fill: {CREAM}; }}
.s {{ font-size: 11px; fill: {MUTED}; }}
.n {{ font: 600 15px {MONO}; fill: {CREAM}; }}
@media (prefers-reduced-motion: no-preference) {{
.in {{ animation: in .6s ease-out {200 + index * 120}ms backwards; }}
.run {{ animation: run 10s ease-in-out {1500 + index * 500}ms infinite backwards; }}
.grow {{ transform-box: fill-box; transform-origin: left; animation: grow .9s cubic-bezier(.2,.7,.2,1) {400 + index * 120}ms backwards; }}
.bar {{ transform-box: fill-box; transform-origin: bottom; animation: up .6s cubic-bezier(.2,.7,.2,1) backwards; }}
.beat {{ animation: up .6s cubic-bezier(.2,.7,.2,1) backwards, beat 10s ease-in-out infinite; }}
@keyframes in {{ from {{ opacity: 0; transform: translateY(6px); }} }}
@keyframes run {{ from {{ stroke-dashoffset: 16; }} 30%, to {{ stroke-dashoffset: -100; }} }}
@keyframes grow {{ from {{ transform: scaleX(0); }} }}
@keyframes up {{ from {{ transform: scaleY(0); }} }}
@keyframes beat {{ 0%, 7%, 100% {{ transform: scaleY(1); }} 3.5% {{ transform: scaleY(1.15); }} }}
}}
</style>
<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="6" fill="{CARD}" stroke="{BORDER}"/>
<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="6" fill="none" stroke="{LAVENDER}" stroke-width="1.5" pathLength="100" stroke-dasharray="14 102" stroke-dashoffset="16" class="run"/>
{body}
</svg>
"""


def language_graph(shares, mobile):
    """Every language in one bar, with a legend underneath."""
    w, pad, columns = (420, 16, 2) if mobile else (840, 18, len(shares))
    room, rows = w - pad * 2, -(-len(shares) // columns)
    h, slot = 62 + rows * 26, room / columns
    x, bar, legend = pad, [], []
    for i, (name, share) in enumerate(shares):
        color = MUTED if name == "Other" else language_color(name)
        size = room * share
        bar.append(f'<rect x="{x:.1f}" y="20" width="{max(size - 2, 1):.1f}" height="16" fill="{color}"/>')
        x += size
        lx, ly = pad + i % columns * slot, 66 + i // columns * 26
        percent = f"{share * 100:.0f}%" if share >= 0.01 else "<1%"
        legend.append(f'<rect x="{lx:.1f}" y="{ly - 9}" width="10" height="10" rx="2" fill="{color}"/>'
                      f'<text x="{lx + 17:.1f}" y="{ly}" class="b">{escape(name)}'
                      f'<tspan dx="7" class="s">{escape(percent)}</tspan></text>')
    label = ", ".join(f"{name} {share * 100:.0f}%" for name, share in shares)
    return small_card(w, h, 0, label, f'<g class="grow">{"".join(bar)}</g>{"".join(legend)}').replace(
        "font-size: 11px", "font-size: 13px")


def repo_card(name, total, weekly, index):
    w, h, pad, bars_h = 256, 118, 16, 34
    owner, short = name.split("/")
    slot, most = (w - pad * 2 + 4) / WEEKS, max(weekly)
    parts = [f'<g class="in"><text x="{pad}" y="25" class="s">{escape(owner)}</text>'
             f'<text x="{w - pad}" y="25" class="s" text-anchor="end">{total} commit{"s" if total != 1 else ""}</text>'
             f'<text x="{pad}" y="45" class="b">{escape(fit(short, 14, w - pad * 2))}</text></g>']
    for week, count in enumerate(weekly):  # each card has its own scale, the number carries the size
        bar = max(count / most * bars_h, 4) if count else 2
        delays = f"{500 + index * 100 + week * 35}ms" + (f",{3000 + index * 300 + week * 90}ms" if count else "")
        fill = (PEACH if week == WEEKS - 1 else LAVENDER) if count else BORDER
        parts.append(f'<rect x="{pad + week * slot:.1f}" y="{h - 16 - bar:.1f}" width="{slot - 4:.1f}" height="{bar:.1f}" '
                     f'fill="{fill}" class="{"bar beat" if count else "bar"}" style="animation-delay:{delays}"/>')
    return small_card(w, h, index, f"{name}, {total} commits", "".join(parts))


def top_languages(data):
    total = sum(n for _, n in data["languages"])
    shares = [(name, n / total) for name, n in data["languages"][:5]]
    rest = 1 - sum(share for _, share in shares)
    return shares + [("Other", rest)] if rest >= 0.005 else shares


def starred_card(repo, index, now):
    """One starred repository, drawn as a button to match the toolkit badges."""
    w, h, pad = 256, 124, 16
    owner, name = repo["name"].split("/")
    lang = repo["language"]
    about = "".join(f'<text x="{pad}" y="{66 + i * 17}" class="m">{escape(line)}</text>'
                    for i, line in enumerate(wrap(repo["about"], 12, w - pad * 2)))
    dot = f'<rect x="{pad}" y="{h - 24}" width="8" height="8" fill="{lang["color"] or MUTED}"/>' if lang else ""
    facts = "  /  ".join(filter(None, [lang and lang["name"], f"{compact(repo['stars'])} stars"]))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(repo['name'])}">
<title>{escape(repo['name'])}</title>
<style>
text {{ font-family: {SANS}; }}
.b {{ font-size: 14px; font-weight: 600; fill: {CREAM}; }}
.m {{ font-size: 12px; fill: {MUTED}; }}
.s {{ font-size: 11px; fill: {MUTED}; }}
@media (prefers-reduced-motion: no-preference) {{
.in {{ animation: in .6s ease-out {300 + index * 150}ms backwards; }}
.run {{ animation: run 9s ease-in-out {1500 + index * 500}ms infinite backwards; }}
@keyframes in {{ from {{ opacity: 0; transform: translateY(6px); }} }}
@keyframes run {{ from {{ stroke-dashoffset: 16; }} 30%, to {{ stroke-dashoffset: -100; }} }}
}}
</style>
<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="6" fill="{CARD}" stroke="{BORDER}"/>
<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="6" fill="none" stroke="{LAVENDER}" stroke-width="1.5" pathLength="100" stroke-dasharray="14 102" stroke-dashoffset="16" class="run"/>
<g class="in"><text x="{pad}" y="25" class="s">{escape(fit(owner, 11, 130))}</text>
<text x="{w - pad}" y="25" class="s" text-anchor="end">{ago(repo['at'], now)}</text>
<text x="{pad}" y="45" class="b">{escape(fit(name, 14, w - pad * 2))}</text>
{about}{dot}<text x="{pad + (15 if lang else 0)}" y="{h - 16}" class="s">{escape(facts)}</text></g>
</svg>
"""


GLYPHS = {  # drawn on a 16 by 16 grid
    "Merged": '<circle cx="4" cy="3" r="2"/><circle cx="4" cy="13" r="2"/><circle cx="12" cy="9" r="2"/><path d="M4 5v6M4 5c0 3 3 4 6 4"/>',
    "Opened": '<circle cx="4" cy="3" r="2"/><circle cx="4" cy="13" r="2"/><circle cx="12" cy="13" r="2"/><path d="M4 5v6M12 11V6c0-2-1-3-3-3H8M10 1 8 3l2 2"/>',
    "Closed": '<circle cx="4" cy="3" r="2"/><circle cx="4" cy="13" r="2"/><path d="M4 5v6M10 3l4 4M14 3l-4 4"/>',
    "Pushed": '<circle cx="8" cy="8" r="3"/><path d="M0 8h5M11 8h5"/>',
    "Reviewed": '<path d="M1 8s3-5 7-5 7 5 7 5-3 5-7 5-7-5-7-5z"/><circle cx="8" cy="8" r="2"/>',
    "Released": '<path d="M1 2h6l8 7-6 6-8-7zM4.500 5h.1"/>',
}


def activity_card(a, index, now, mobile):
    """One recent event as a wide button: what happened, where, how big and when."""
    w, h, pad = (420, 86, 16) if mobile else (840, 62, 18)
    tx, when = pad + 48, ago(a["at"], now)
    color = PEACH if index == 0 else LAVENDER
    side = 0 if mobile else 190  # room at the right for the size of the change
    room = w - tx - pad - side
    title = wrap(a["title"], 14, room, 2 if mobile else 1)
    first = 37 if mobile and len(title) == 1 else 27
    parts = [f'<text x="{tx}" y="{first + i * 18}" class="b">{escape(t)}</text>' for i, t in enumerate(title)]
    base = first + len(title) * 18 + 1
    if a["diff"]:
        plus, minus = a["diff"]
        size = f"+{plus:,} -{minus:,}"
        # Ten blocks split between lines added and removed.
        green = min(max(round(plus / ((plus + minus) or 1) * 10), 1 if plus else 0), 9 if minus else 10)
        if mobile:
            when = f"{size}  /  {when}"
        else:
            parts.append(f'<text x="{w - pad}" y="27" class="n" text-anchor="end">{size}</text>')
            parts += [f'<rect x="{w - pad - 98 + i * 10}" y="37" width="8" height="8" fill="{LAVENDER if i < green else BORDER}" '
                      f'class="block" style="animation-delay:{700 + index * 150 + i * 50}ms"/>' for i in range(10)]
    if mobile:
        parts.append(f'<text x="{tx}" y="{base}" class="s">{escape(fit(a["detail"], 11.5, room - width(when, 11.5) - 12))}</text>'
                     f'<text x="{w - pad}" y="{base}" class="s" text-anchor="end">{escape(when)}</text>')
    else:
        parts.append(f'<text x="{tx}" y="{base}" class="s">{escape(fit(f"{a['verb']} {when}  /  {a['detail']}", 11.5, room))}</text>')
    cy = h / 2
    ring = f'<circle cx="{pad + 16}" cy="{cy}" r="16" fill="none" stroke="{PEACH}" class="pulse"/>' if index == 0 else ""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(a['verb'] + ' ' + a['title'])}">
<style>
text {{ font-family: {SANS}; }}
.b {{ font-size: 14px; font-weight: 600; fill: {CREAM}; }}
.s {{ font-size: 11.5px; fill: {MUTED}; }}
.n {{ font: 12px {MONO}; fill: {CREAM}; }}
@media (prefers-reduced-motion: no-preference) {{
.pulse, .block {{ transform-box: fill-box; transform-origin: center; }}
.in {{ animation: in .6s ease-out {200 + index * 150}ms backwards; }}
.draw {{ animation: draw 1.2s ease-out {500 + index * 150}ms backwards; }}
.block {{ animation: pop .35s ease-out backwards; }}
.pulse {{ animation: pulse 2.6s ease-out 1.5s infinite backwards; }}
.run {{ animation: run 10s ease-in-out {2000 + index * 600}ms infinite backwards; }}
@keyframes in {{ from {{ opacity: 0; transform: translateX(-8px); }} }}
@keyframes draw {{ from {{ stroke-dasharray: 0 60; }} to {{ stroke-dasharray: 60 0; }} }}
@keyframes pop {{ from {{ opacity: 0; transform: scale(.3); }} }}
@keyframes pulse {{ from {{ opacity: .8; transform: scale(1); }} 70%, to {{ opacity: 0; transform: scale(1.5); }} }}
@keyframes run {{ from {{ stroke-dashoffset: 16; }} 30%, to {{ stroke-dashoffset: -100; }} }}
}}
</style>
<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="6" fill="{CARD}" stroke="{BORDER}"/>
<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="6" fill="none" stroke="{color}" stroke-width="1.5" pathLength="100" stroke-dasharray="14 102" stroke-dashoffset="16" class="run"/>
{ring}<circle cx="{pad + 16}" cy="{cy}" r="16" fill="{BG}" stroke="{color}"/>
<g transform="translate({pad + 8} {cy - 8})" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" class="draw">{GLYPHS[a['verb']]}</g>
<g class="in">{"".join(parts)}</g>
</svg>
"""


def picture(name, alt, width, mobile=True):
    """An image with light and, where the layout differs, phone versions. Dark is the fallback."""
    phone, light = "(max-width: 600px)", "(prefers-color-scheme: light)"
    path = f"./assets/signal/{name}"
    sources = [(f"{phone} and {light}", "-mobile-light"), (phone, "-mobile")] if mobile else []
    sources.append((light, "-light"))
    return ("<picture>" + "".join(f'<source media="{m}" srcset="{path}{end}.svg">' for m, end in sources)
            + f'<img src="{path}.svg" alt="{alt}" width="{width}"></picture>')


def readme_block(data, now):
    lines = [START, ""]
    if data["languages"]:
        alt = "Languages: " + ", ".join(f"{name} {share * 100:.0f}%" for name, share in top_languages(data))
        lines += ["**Languages I use most** · last 3 months", "", "<p>", f'  {picture("languages", alt, "100%")}', "</p>", ""]
    if data["repos"]:
        lines += ["**Commits by week** · last 3 months", "", "<p>"]
        lines += [f'  <a href="https://github.com/{name}/commits?author={LOGIN}">'
                  f'{picture(f"repo-{i}", f"{name}, {total} commits", 256, False)}</a>'
                  for i, (name, total, _) in enumerate(data["repos"][:6], 1)]
        lines += ["</p>", ""]
    if data["starred"]:
        lines += ["**Recently starred**", "", "<p>"]
        lines += [f'  <a href="https://github.com/{r["name"]}">{picture(f"starred-{i}", escape(r["name"]), 256, False)}</a>'
                  for i, r in enumerate(data["starred"], 1)]
        lines += ["</p>", ""]
    if data["activity"]:
        lines += ["**Recent activity**", "", "<p>"]
        for i, a in enumerate(data["activity"], 1):
            # Titles are written by other people too, so they only ever appear as escaped alt text.
            alt = escape(f'{a["verb"]} {a["title"]} in {a["detail"]}')
            lines.append(f'  <a href="{escape(a["url"])}">{picture(f"recent-{i}", alt, "100%")}</a>')
        lines += ["</p>", ""]
    return "\n".join([*lines, END])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "assets" / "signal")
    args = parser.parse_args()
    data = json.loads(args.data.read_text("utf-8")) if args.data else fetch()
    if args.save:
        args.save.write_text(json.dumps(data, indent=1), "utf-8")
    now = datetime.fromisoformat(data["fetched"]).astimezone()
    files = {}
    for theme, end in (("dark", ""), ("light", "-light")):
        use_theme(theme)
        if data["languages"]:
            files[f"languages{end}.svg"] = language_graph(top_languages(data), False)
            files[f"languages-mobile{end}.svg"] = language_graph(top_languages(data), True)
        for i, (name, total, weekly) in enumerate(data["repos"][:6], 1):
            files[f"repo-{i}{end}.svg"] = repo_card(name, total, weekly, i - 1)
        for i, r in enumerate(data["starred"], 1):
            files[f"starred-{i}{end}.svg"] = starred_card(r, i, now)
        for i, a in enumerate(data["activity"], 1):
            files[f"recent-{i}{end}.svg"] = activity_card(a, i - 1, now, False)
            files[f"recent-{i}-mobile{end}.svg"] = activity_card(a, i - 1, now, True)
    args.out.mkdir(parents=True, exist_ok=True)
    for old in args.out.glob("*.svg"):  # fewer items than last time must not leave strays
        if old.name not in files:
            old.unlink()
    for name, svg in files.items():
        (args.out / name).write_text(svg, "utf-8", newline="\n")
    readme = ROOT / "README.md"
    before, _, rest = readme.read_text("utf-8").partition(START)
    _, found, after = rest.partition(END)
    if not found:
        raise SystemExit(f"README.md needs {START} and {END}")
    readme.write_text(before + readme_block(data, now) + after, "utf-8", newline="\n")
    print(f"Wrote {len(files)} images and the README block")


if __name__ == "__main__":
    main()
