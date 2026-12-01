import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

import update_profile as profile

STATS = {"public_repos": 12, "followers": 1}
README = f"Profile\n{profile.STATS_START}\nOld counts\n{profile.STATS_END}\n- [FreiFahren](https://github.com/FreiFahren/FreiFahren)\n"


class ProfileTest(unittest.TestCase):
    def test_theme_pair_is_deterministic_and_preserves_text(self):
        def contents(root):
            return ["".join(el.itertext()) for el in root.findall(".//{*}text")]

        with patch.object(profile, "PROFILE", (*profile.PROFILE, ("Example", "A & B < C"))):
            dark = profile.render("dark")
            self.assertEqual(dark, profile.render("dark"))
            light = profile.render("light")
        self.assertNotEqual(dark, light)
        dark_svg, light_svg = map(ElementTree.fromstring, (dark, light))
        self.assertEqual(dark_svg.get("viewBox"), light_svg.get("viewBox"))
        self.assertEqual(contents(dark_svg), contents(light_svg))
        portrait = dark_svg.findall(".//{*}g/{*}text")
        restored = [" " * ((int(line.get("x")) - 28) // 9) + line.text for line in portrait]
        self.assertEqual(restored, profile.PORTRAIT.splitlines())
        self.assertIn("A & B < C", " ".join(contents(dark_svg)))
        self.assertIn("Peter Mölzer", " ".join(contents(dark_svg)))
        self.assertNotIn("Public GitHub", dark)
        self.assertNotIn("Stars", dark)

    @patch.object(profile, "fetch_json")
    def test_fetches_only_public_profile_counts(self, fetch):
        fetch.return_value = {**STATS, "public_gists": 99}
        self.assertEqual(profile.fetch_stats(), STATS)
        fetch.assert_called_once_with(profile.API)

    def test_updates_counts_without_touching_contributions(self):
        self.assertEqual(
            profile.update_stats_block(README, STATS),
            README.replace("Old counts", "**12** public repositories · **1** follower"),
        )
        with self.assertRaises(ValueError):
            profile.update_stats_block(README + README, STATS)

    @patch.object(profile, "fetch_json")
    def test_failed_fetch_leaves_readme_and_assets_unchanged(self, fetch):
        fetch.side_effect = TimeoutError("GitHub timed out")
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "assets").mkdir()
            files = {root / "assets" / f"profile-{theme}.svg": b"last good SVG" for theme in profile.PALETTES}
            files[root / "README.md"] = README.encode("utf-8")
            for path, content in files.items():
                path.write_bytes(content)
            with self.assertRaises(TimeoutError):
                profile.update_profiles(root)
            self.assertEqual({path: path.read_bytes() for path in files}, files)
