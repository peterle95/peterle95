"""Refresh both SVGs using `gh auth login` as peterle95 with repo access."""

import json
import subprocess
import sys
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

USER = "peterle95"
API = "https://api.github.com/graphql"
ASSETS = Path(__file__).resolve().parent / "assets"

REPOSITORIES = """
query($cursor: String) {
  viewer {
    login id followers { totalCount }
    repositories(first: 100, after: $cursor, ownerAffiliations: [OWNER]) {
      totalCount pageInfo { hasNextPage endCursor }
      nodes { defaultBranchRef { target { id } } }
    }
  }
}
"""

HISTORIES = """
query($head: ID!, $author: ID!, $cursor: String, $size: Int!) {
  node(id: $head) {
    ... on Commit {
      history(first: $size, after: $cursor, author: {id: $author}) {
        pageInfo { hasNextPage endCursor }
        nodes { oid additions deletions }
      }
    }
  }
}
"""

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


def github_token():
    result = subprocess.run(
        ["gh", "auth", "token", "--hostname", "github.com"], capture_output=True,
        text=True, timeout=15,
    )
    if result.returncode or not result.stdout.strip():
        raise ValueError(f"Run `gh auth login` as {USER} with repo access")
    return result.stdout.strip()


def graphql(token, query, **variables):
    request = Request(API, data=json.dumps({"query": query, "variables": variables}).encode(), headers={
        "Content-Type": "application/json",
        "User-Agent": f"{USER}-profile",
    })
    request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urlopen(request, timeout=30) as response:
        if "repo" not in response.headers.get("X-OAuth-Scopes", "").replace(" ", "").split(","):
            raise ValueError("GitHub authentication needs repo scope for private repository totals")
        payload = json.load(response)
    if payload.get("errors"):
        # GitHub errors may contain private repository names.
        raise ValueError("GitHub could not return complete profile stats")
    return payload["data"]


def count(payload, key):
    value = payload[key]
    if type(value) is not int or value < 0:
        raise ValueError(f"Invalid GitHub count: {key}")
    return value


def next_cursor(connection):
    page = connection["pageInfo"]
    if not page["hasNextPage"]:
        return None
    if not page["endCursor"]:
        raise ValueError("GitHub returned an incomplete page")
    return page["endCursor"]


def fetch_stats():
    token = github_token()
    cursor = None
    heads = set()
    repo_count = 0
    while True:
        viewer = graphql(token, REPOSITORIES, cursor=cursor)["viewer"]
        if viewer["login"].lower() != USER:
            raise ValueError(f"Sign in to GitHub CLI as {USER} before refreshing")
        repos = viewer["repositories"]
        for repo in repos["nodes"]:
            ref = repo["defaultBranchRef"]
            if ref:
                heads.add(ref["target"]["id"])
        repo_count += len(repos["nodes"])
        cursor = next_cursor(repos)
        if cursor is None:
            break
    if repo_count != count(repos, "totalCount"):
        raise ValueError("GitHub returned an incomplete repository list")

    commits = set()
    additions = deletions = 0

    for head in sorted(heads):
        cursor, size = None, 100
        while True:
            try:
                data = graphql(token, HISTORIES, head=head, author=viewer["id"], cursor=cursor, size=size)
            except HTTPError as error:
                # Large history pages can time out on GitHub's side. Retry the same cursor.
                if error.code not in (502, 504) or size <= 5:
                    raise
                size = 25 if size == 100 else 5
                continue
            history = data["node"]["history"]
            for commit in history["nodes"]:
                if commit["oid"] not in commits:
                    commits.add(commit["oid"])
                    additions += count(commit, "additions")
                    deletions += count(commit, "deletions")
            cursor = next_cursor(history)
            if cursor is None:
                break

    return {"repos": repo_count, "followers": count(viewer["followers"], "totalCount"),
            "commits": len(commits), "additions": additions, "deletions": deletions}


def render(theme, stats):
    bg, border, fg, muted, portrait, prompt, accent = PALETTES[theme]
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="390" viewBox="0 0 800 390" '
        'role="img" aria-labelledby="title desc" xml:space="preserve" '
        'font-family="Consolas, Menlo, monospace" font-size="15">',
        '  <title id="title">Peter Mölzer | GitHub profile</title>',
        '  <desc id="desc">Shellfolio ASCII portrait and software engineering profile. Stats include owned public '
        'and private repos. Commits and net lines changed count unique authored commits on their default branches.</desc>',
        f'  <rect x="0.5" y="0.5" width="799" height="389" rx="12" fill="{bg}" stroke="{border}"/>',
        f'  <path d="M354 24v342" stroke="{border}"/>',
        f'  <g fill="{portrait}" aria-hidden="true" style="white-space: pre">',
    ]
    for i, row in enumerate(PORTRAIT.splitlines()):
        # Position the indent explicitly: SVG image renderers can trim leading spaces.
        glyphs = row.lstrip(" ")
        x = 28 + (len(row) - len(glyphs)) * 9
        lines.append(f'    <text x="{x}" y="{74 + i * 14}">{escape(glyphs)}</text>')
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
    lines.append(f'  <text x="380" y="240" fill="{prompt}" font-weight="bold">── GitHub Stats</text>')
    lines.append(f'  <path d="M529 235h241" stroke="{border}"/>')
    row(266, "Repos", f"{stats['repos']:,}")
    row(289, "Followers", f"{stats['followers']:,}")
    row(312, "Commits", f"{stats['commits']:,}")
    added, removed = stats["additions"], stats["deletions"]
    row(335, "Lines of code", f"{added - removed:,}")
    lines.append(f'  <text x="524" y="356" fill="{muted}" font-size="13">+{added:,} / −{removed:,}</text>')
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
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired,
            ElementTree.ParseError) as error:
        sys.exit(f"Could not refresh profile: {error}")
