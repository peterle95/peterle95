"""Refresh the profile SVGs and README counts (no token needed)."""

import json
import sys
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from xml.etree import ElementTree

USER = "peterle95"
API = f"https://api.github.com/users/{USER}"
ROOT = Path(__file__).resolve().parent
STATS_START = "<!-- github-stats:start -->"
STATS_END = "<!-- github-stats:end -->"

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
        return json.load(response)


def count(payload, key):
    value = payload[key]
    if type(value) is not int or value < 0:
        raise ValueError(f"Invalid GitHub count: {key}")
    return value


def fetch_stats():
    user = fetch_json(API)
    return {key: count(user, key) for key in ("public_repos", "followers")}


def render(theme):
    bg, border, fg, muted, portrait, prompt, accent = PALETTES[theme]
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="336" viewBox="0 0 800 336" '
        'role="img" aria-labelledby="title desc" xml:space="preserve" '
        'font-family="Consolas, Menlo, monospace" font-size="15">',
        '  <title id="title">Peter Mölzer | GitHub profile</title>',
        '  <desc id="desc">Shellfolio ASCII portrait, software engineering background, and toolkit.</desc>',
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
        f'  <text x="380" y="63" fill="{prompt}" font-weight="bold">'
        f'{USER}@github:~$ <tspan fill="{accent}">whoami</tspan></text>'
    )

    def row(y, label, value):
        dots = "." * (14 - len(label))
        lines.append(
            f'  <text x="380" y="{y}" fill="{fg}"><tspan fill="{accent}">{escape(label)}</tspan>'
            f'<tspan fill="{muted}"> {dots} </tspan>{escape(value)}</text>'
        )

    for i, (label, value) in enumerate(PROFILE):
        row(102 + i * 28, label, value)
    return "\n".join([*lines, "</svg>", ""])


def update_stats_block(readme, stats):
    before, _, block = readme.partition(STATS_START)
    _, end, after = block.partition(STATS_END)
    if not end or readme.count(STATS_START) != 1 or readme.count(STATS_END) != 1:
        raise ValueError("Expected one GitHub stats block in README.md")
    repos, followers = stats["public_repos"], stats["followers"]
    repo_label = "repository" if repos == 1 else "repositories"
    follower_label = "follower" if followers == 1 else "followers"
    counts = f"**{repos:,}** public {repo_label} · **{followers:,}** {follower_label}"
    return f"{before}{STATS_START}\n{counts}\n{STATS_END}{after}"


def update_profiles(root=ROOT):
    readme = root / "README.md"
    updated_readme = update_stats_block(readme.read_text(encoding="utf-8"), fetch_stats())
    outputs = {root / "assets" / f"profile-{theme}.svg": render(theme) for theme in PALETTES}
    for svg in outputs.values():
        ElementTree.fromstring(svg)
    outputs[readme] = updated_readme
    with TemporaryDirectory(dir=root) as temp:
        for path, content in outputs.items():
            (Path(temp) / path.name).write_text(content, encoding="utf-8", newline="\n")
        for path in outputs:
            (Path(temp) / path.name).replace(path)


if __name__ == "__main__":
    try:
        update_profiles()
    except (OSError, ValueError, TypeError, KeyError, ElementTree.ParseError) as error:
        sys.exit(f"Could not refresh profile: {error}")
