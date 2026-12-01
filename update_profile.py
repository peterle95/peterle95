"""Refresh both profile SVGs with `python update_profile.py` (no token needed)."""

import json
import re
import sys
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

USER = "peterle95"
API = f"https://api.github.com/users/{USER}"
ASSETS = Path(__file__).resolve().parent / "assets"

# Adapted from Shellfolio's src/components/shellfolio/terminal/TerminalWelcome.tsx.
PORTRAIT = """\
               ...
          .:*%@@%@%*=:.
       ..:#%%%#%%%%####:.
     ..:=%%%=----=----#%=..
    .:::#@@*--:::::::-+%*-:..
  ..:::-#@@#=-::::::--=%+::::..
 ..:::::-=*====+=:-=++=*-:::::.
 .:::::::-+=-:::::-----+:::::::.
.:::::::::-=-:::----:---:::::::..
.:::::::::++=--=++++--=:::::::::.
.:::::::::-=+=--=====+-:::::::::.
.:::::::::=-=++=---=+=:::::::::..
..::::::-#%=:-=*####:::::::::::..
 .::-+%%%@%%*-::--=*@@%*=:::::..
 ..#%%@@%%@%%%%=--=#@@%%@%=::..
   .=%@@%@@@@@%@@%@@@@@%%%=..
     .*%%%%%%%%%@@@@%%%%%#=.
       .:*%%%%%%%%@@%%%=..
           ..:====-:.."""

PROFILE = (
    ("Name", "Peter Mölzer"),
    ("Role", "Software engineer"),
    ("Base", "Berlin, Germany"),
    ("Education", "42 Berlin · B.Sc. Economics"),
    ("Web", "TypeScript · React · Next.js"),
    ("Systems", "C/C++ · Linux · Docker"),
    ("Projects", "Shellfolio · FermentStation"),
)

# Background, border, foreground, muted, portrait, prompt, accent.
PALETTES = {
    "dark": ("#0d1117", "#30363d", "#e6edf3", "#8b949e", "#c79eeb", "#f0a8e5", "#79d7e8"),
    "light": ("#ffffff", "#d0d7de", "#1f2328", "#57606a", "#65448d", "#8b246c", "#145d74"),
}


def fetch_json(url):
    request = Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USER}-profile",
    })
    with urlopen(request, timeout=15) as response:
        return json.load(response), response.headers.get("Link", "")


def count(payload, key):
    value = payload[key]
    if type(value) is not int or value < 0:
        raise ValueError(f"Invalid GitHub count: {key}")
    return value


def fetch_stats():
    user, _ = fetch_json(API)
    stats = {"public_repos": count(user, "public_repos"), "followers": count(user, "followers")}
    stars = 0
    url = f"{API}/repos?type=owner&per_page=100"
    seen = set()
    while url:
        parts = urlsplit(url)
        if (parts.scheme, parts.netloc) != ("https", "api.github.com") or url in seen:
            raise ValueError("Invalid GitHub pagination link")
        seen.add(url)
        repos, links = fetch_json(url)
        if not isinstance(repos, list):
            raise ValueError("Expected a list of public repositories")
        for repo in repos:
            if repo["private"] is not False or type(repo["fork"]) is not bool:
                raise ValueError("Invalid public repository data")
            if not repo["fork"]:
                stars += count(repo, "stargazers_count")
        next_page = re.search(r'<([^>]+)>;\s*rel="next"', links)
        url = next_page[1] if next_page else None
    return {**stats, "stars": stars}


def render(theme, stats):
    bg, border, fg, muted, portrait, prompt, accent = PALETTES[theme]
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="336" viewBox="0 0 800 336" '
        'role="img" aria-labelledby="title desc" xml:space="preserve" '
        'font-family="Consolas, Menlo, monospace" font-size="15">',
        '  <title id="title">Peter Mölzer | GitHub profile</title>',
        '  <desc id="desc">Shellfolio ASCII portrait, software engineering profile, and public GitHub stats.</desc>',
        f'  <rect x="0.5" y="0.5" width="799" height="335" rx="12" fill="{bg}" stroke="{border}"/>',
        f'  <path d="M354 24v288" stroke="{border}"/>',
        f'  <g fill="{portrait}" aria-hidden="true" style="white-space: pre">',
    ]
    for i, row in enumerate(PORTRAIT.splitlines()):
        # Position the indent explicitly: SVG image renderers can trim leading spaces.
        glyphs = row.lstrip(" ")
        x = 28 + (len(row) - len(glyphs)) * 9
        lines.append(f'    <text x="{x}" y="{47 + i * 14}">{escape(glyphs)}</text>')
    lines.append('  </g>')
    lines.append(
        f'  <text x="380" y="39" fill="{prompt}" font-weight="bold">'
        f'{USER}@github:~$ <tspan fill="{accent}">whoami</tspan></text>'
    )

    def row(y, label, value):
        dots = "." * (14 - len(label))
        lines.append(
            f'  <text x="380" y="{y}" fill="{fg}"><tspan fill="{accent}">{escape(label)}</tspan>'
            f'<tspan fill="{muted}"> {dots} </tspan>{escape(value)}</text>'
        )

    for i, (label, value) in enumerate(PROFILE):
        row(72 + i * 21, label, value)
    lines.append(f'  <text x="380" y="234" fill="{prompt}" font-weight="bold">── Public GitHub</text>')
    lines.append(f'  <path d="M534 229h236" stroke="{border}"/>')
    for i, (label, key) in enumerate((
        ("Public repos", "public_repos"), ("Stars", "stars"), ("Followers", "followers"),
    )):
        row(262 + i * 22, label, f"{stats[key]:,}")
    return "\n".join([*lines, "</svg>", ""])


def update_profiles(directory=ASSETS):
    stats = fetch_stats()
    outputs = {f"profile-{theme}.svg": render(theme, stats) for theme in PALETTES}
    for svg in outputs.values():
        ElementTree.fromstring(svg)
    with TemporaryDirectory(dir=directory) as temp:
        for name, svg in outputs.items():
            (Path(temp) / name).write_text(svg, encoding="utf-8", newline="\n")
        for name in outputs:
            (Path(temp) / name).replace(directory / name)


if __name__ == "__main__":
    try:
        update_profiles()
    except (OSError, ValueError, TypeError, KeyError, ElementTree.ParseError) as error:
        sys.exit(f"Could not refresh profile SVGs: {error}")
