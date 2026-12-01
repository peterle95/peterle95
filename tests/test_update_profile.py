import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from xml.etree import ElementTree

import update_profile as profile

STATS = {"repos": 3, "followers": 1, "commits": 2, "additions": 7, "deletions": 4}


def page(nodes, cursor=None):
    return {"nodes": nodes, "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor}}


class ProfileTest(unittest.TestCase):
    def test_theme_pair_is_deterministic_and_preserves_text(self):
        def contents(root):
            return ["".join(el.itertext()) for el in root.findall(".//{*}text")]

        with patch.object(profile, "PROFILE", (*profile.PROFILE, ("Example", "A & B < C"))):
            dark = profile.render("dark", STATS)
            self.assertEqual(dark, profile.render("dark", STATS))
            light = profile.render("light", STATS)
        self.assertNotEqual(dark, light)
        dark_svg, light_svg = map(ElementTree.fromstring, (dark, light))
        self.assertEqual(dark_svg.get("viewBox"), light_svg.get("viewBox"))
        self.assertEqual(contents(dark_svg), contents(light_svg))
        portrait = dark_svg.findall(".//{*}g/{*}text")
        restored = [" " * ((int(line.get("x")) - 28) // 9) + line.text for line in portrait]
        self.assertEqual(restored, profile.PORTRAIT.splitlines())
        self.assertIn("A & B < C", " ".join(contents(dark_svg)))
        self.assertIn("Peter Mölzer", " ".join(contents(dark_svg)))
        self.assertEqual(contents(dark_svg)[-6:], [
            "── GitHub Stats", "Repos ......... 3", "Followers ..... 1",
            "Commits ....... 2", "Lines of code . 3", "+7 / −4",
        ])
        self.assertNotIn("Stars", dark)

    @patch.object(profile, "github_token", return_value="fixture")
    @patch.object(profile, "graphql")
    def test_counts_all_repos_and_deduplicates_paginated_commits(self, graphql, _token):
        def repos(refs, cursor=None):
            nodes = [{"defaultBranchRef": {"target": {"id": ref}} if ref else None} for ref in refs]
            return {"viewer": {"login": profile.USER, "id": "author", "followers": {"totalCount": 1},
                               "repositories": {**page(nodes, cursor), "totalCount": 3}}}

        one = {"oid": "one", "additions": 5, "deletions": 1}
        two = {"oid": "two", "additions": 2, "deletions": 3}
        graphql.side_effect = [
            repos(["a", None], "next-repo"), repos(["b"]),
            {"node": {"history": page([one], "next-commit")}},
            HTTPError(profile.API, 504, "Timeout", None, None),
            {"node": {"history": page([two])}},
            {"node": {"history": page([one])}},
        ]
        self.assertEqual(profile.fetch_stats(), STATS)
        self.assertEqual(graphql.call_args_list[1].kwargs["cursor"], "next-repo")
        self.assertEqual(graphql.call_args_list[2].kwargs["author"], "author")
        self.assertEqual(graphql.call_args_list[4].kwargs,
                         {"head": "a", "author": "author", "cursor": "next-commit", "size": 25})

    @patch.object(profile, "github_token", return_value="fixture")
    @patch.object(profile, "graphql", return_value={"viewer": {"login": "another-account"}})
    def test_rejects_another_github_account(self, graphql, _token):
        with self.assertRaisesRegex(ValueError, profile.USER):
            profile.fetch_stats()
        graphql.assert_called_once_with("fixture", profile.REPOSITORIES, cursor=None)

    @patch.object(profile, "fetch_stats")
    def test_failed_fetch_leaves_assets_unchanged(self, fetch):
        fetch.side_effect = TimeoutError("GitHub timed out")
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            files = {directory / f"profile-{theme}.svg": b"last good SVG" for theme in profile.PALETTES}
            for path, content in files.items():
                path.write_bytes(content)
            with self.assertRaises(TimeoutError):
                profile.update_profiles(directory)
            self.assertEqual({path: path.read_bytes() for path in files}, files)
