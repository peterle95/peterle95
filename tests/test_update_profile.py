import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

import update_profile as profile

STATS = {"public_repos": 12, "stars": 34, "followers": 56}
NEXT = f"{profile.API}/repos?type=owner&per_page=100&page=2"
PAGES = (
    (STATS, ""),
    ([{"private": False, "fork": False, "stargazers_count": 8},
      {"private": False, "fork": True, "stargazers_count": 999}], f'<{NEXT}>; rel="next"'),
)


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

    @patch.object(profile, "fetch_json")
    def test_paginates_and_excludes_forks(self, fetch):
        fetch.side_effect = (*PAGES, ([{"private": False, "fork": False, "stargazers_count": 26}], ""))
        self.assertEqual(profile.fetch_stats(), STATS)
        fetch.assert_called_with(NEXT)

    @patch.object(profile, "fetch_json")
    def test_failed_page_leaves_both_assets_unchanged(self, fetch):
        fetch.side_effect = (*PAGES, TimeoutError("GitHub timed out"))
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            files = [directory / f"profile-{theme}.svg" for theme in profile.PALETTES]
            for path in files:
                path.write_bytes(b"last good SVG")
            with self.assertRaises(TimeoutError):
                profile.update_profiles(directory)
            self.assertEqual([path.read_bytes() for path in files], [b"last good SVG"] * 2)
