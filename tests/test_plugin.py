"""Run with python -m unittest discover -s tests -v in an epiframe 2.0 environment."""

import importlib.util
import logging
import shutil
import tempfile
import unittest
from itertools import product
from pathlib import Path
from unittest.mock import Mock, patch

import requests
from PIL import Image, ImageChops
from epiframe.plugins.base import PhotoFile, PluginContext

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("bible_plugin", ROOT / "_plugin.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class PluginTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        (self.path / "default").mkdir()
        shutil.copy(ROOT / "default/config.default", self.path / "default/config.default")

    def plugin(self, position=0, font=20, color="white"):
        # Existing 1.x keys and values must survive loading through the real v2 base.
        (self.path / "config.cfg").write_text(
            f"[General]\nis_enabled=1\nposition={position}\nfont={font}\nfont_color={color}\n"
        )
        global_config = Mock()
        global_config.getint.side_effect = KeyError
        return MODULE.Plugin(PluginContext(self.path, logging.getLogger("bible-test"), global_config))

    def photo(self, mode="RGB", horizontal=True, rotation=90, mono_background=1):
        path = self.path / "photo.bmp"
        Image.new(mode, (800, 480), mono_background if mode == "1" else 128).save(path)
        return PhotoFile(path, None, 800, 480, horizontal, rotation, Mock())

    def test_v1_settings_and_v2_hook(self):
        plugin = self.plugin(3, 28, "black")
        self.assertTrue(plugin.enabled)
        self.assertTrue(plugin.implements("postprocess_photo"))
        self.assertEqual(plugin.config.getint("position"), 3)
        self.assertEqual(plugin.config.getint("font"), 28)
        self.assertEqual(plugin.config.get("font_color"), "black")
        self.assertEqual(plugin.config.get("shadow_style"), "classic")
        self.assertEqual(plugin.config.get_possible_values("shadow_style"),
                         ["classic", "thick", "block"])
        self.assertEqual({setting.name for setting in plugin.settings()},
                         {"is_enabled", "position", "font", "font_color", "shadow_style", "translation"})

    def test_all_corners_modes_and_portrait_rotations_stay_inside_margins(self):
        for style, position in product(("classic", "thick", "block"), range(4)):
            for mode in ("RGB", "L", "1", "P"):
                for horizontal, rotation in ((True, 90), (False, 90), (False, 270)):
                    with self.subTest(style=style, position=position, mode=mode, rotation=rotation,
                                      horizontal=horizontal):
                        plugin = self.plugin(position, color="black" if position in (1, 2) else "white")
                        plugin.config.set("shadow_style", style)
                        # On a one-bit image the outline must contrast with the test
                        # background for the outer edge to be visible in the diff.
                        photo = self.photo(mode, horizontal, rotation,
                                           mono_background=plugin.config.get("font_color") == "white")
                        before = Image.open(photo.path).convert("RGB")
                        with patch.object(plugin, "_verse", return_value=(
                            "A long verse with enough words to need several lines " * 5,
                            "Psalm 119:105", "KJV",
                        )):
                            plugin.postprocess_photo(photo)
                        with Image.open(photo.path) as source:
                            after = source.convert("RGB")
                        self.assertEqual(after.size, (800, 480))
                        diff = ImageChops.difference(before, after)
                        if not horizontal:
                            diff = diff.transpose(Image.Transpose.ROTATE_90 if rotation == 90
                                                  else Image.Transpose.ROTATE_270)
                        box = diff.getbbox()
                        self.assertIsNotNone(box)
                        width, height = diff.size
                        self.assertGreaterEqual(box[0], plugin.MARGIN)
                        self.assertGreaterEqual(box[1], plugin.MARGIN)
                        self.assertLessEqual(box[2], width - plugin.MARGIN)
                        self.assertLessEqual(box[3], height - plugin.MARGIN)
                        if position in (1, 3):
                            self.assertAlmostEqual(box[2], width-plugin.MARGIN, delta=3)
                        else:
                            self.assertAlmostEqual(box[0], plugin.MARGIN, delta=3)
                        if position in (2, 3):
                            self.assertAlmostEqual(box[3], height-plugin.MARGIN, delta=3)
                        else:
                            self.assertAlmostEqual(box[1], plugin.MARGIN, delta=3)

    def test_shadow_coverage_and_colors(self):
        verse = ("Be still, and know that I am God.", "Psalm 46:10", "KJV")
        for color in ("black", "white"):
            plugin = self.plugin(color=color)
            coverage = []
            for style in ("classic", "thick", "block"):
                with self.subTest(color=color, style=style):
                    plugin.config.set("shadow_style", style)
                    photo = self.photo("L")
                    with patch.object(plugin, "_verse", return_value=verse):
                        plugin.postprocess_photo(photo)
                    with Image.open(photo.path) as image:
                        histogram = image.histogram()
                        self.assertGreater(histogram[0], 0)
                        self.assertGreater(histogram[255], 0)
                        coverage.append(histogram[255 if color == "black" else 0])
                        if style == "block":
                            # The first strip is wider than the reference strip.
                            box = ImageChops.difference(image, Image.new("L", image.size, 128)).getbbox()
                            x = box[2] - 10
                            self.assertEqual(image.getpixel((x, box[1] + 2)),
                                             255 if color == "black" else 0)
                            self.assertEqual(image.getpixel((x, box[3] - 3)), 128)
            self.assertLess(coverage[0], coverage[1])
            self.assertLess(coverage[1], coverage[2])

    def test_global_safe_margins(self):
        margins = dict(safe_margin_left=40, safe_margin_top=50,
                       safe_margin_right=60, safe_margin_bottom=70)
        for style, position, horizontal, rotation in product(
            ("classic", "thick", "block"), range(4), (True, False), (90, 270)
        ):
            plugin = self.plugin(position)
            plugin.global_config.getint.side_effect = margins.__getitem__
            plugin.config.set("shadow_style", style)
            photo = self.photo(horizontal=horizontal, rotation=rotation)
            before = Image.open(photo.path).convert("RGB")
            with patch.object(plugin, "_verse", return_value=("A verse", "Psalm 1:1", "KJV")):
                plugin.postprocess_photo(photo)
            with Image.open(photo.path) as after:
                diff = ImageChops.difference(before, after.convert("RGB"))
            if not horizontal:
                diff = diff.transpose(Image.Transpose.ROTATE_90 if rotation == 90
                                      else Image.Transpose.ROTATE_270)
            box = diff.getbbox()
            self.assertIsNotNone(box)
            self.assertGreaterEqual(box[0], 40 + plugin.MARGIN)
            self.assertGreaterEqual(box[1], 50 + plugin.MARGIN)
            self.assertLessEqual(box[2], diff.width - 60 - plugin.MARGIN)
            self.assertLessEqual(box[3], diff.height - 70 - plugin.MARGIN)

    def test_no_partial_overlay_when_verse_does_not_fit(self):
        plugin = self.plugin()
        photo = self.photo()
        Image.new("RGB", (90, 75), "grey").save(photo.path)
        original = photo.path.read_bytes()
        for style in ("classic", "thick", "block"):
            plugin.config.set("shadow_style", style)
            with self.subTest(style=style), patch.object(
                plugin, "_verse", return_value=("An entire verse " * 10, "Psalm 1:1", "KJV")
            ):
                plugin.postprocess_photo(photo)
                self.assertEqual(photo.path.read_bytes(), original)

    def test_api_failures_leave_original_file_unchanged(self):
        plugin = self.plugin()
        photo = self.photo()
        original = photo.path.read_bytes()
        for error in (requests.Timeout("offline"), requests.HTTPError("503"), ValueError("json")):
            with self.subTest(error=error), patch.object(MODULE.requests, "get", side_effect=error):
                plugin.postprocess_photo(photo)
                self.assertEqual(photo.path.read_bytes(), original)
        for payload in ({}, {"verse": None}, {"verse": {"details": {"text": 123}}}):
            response = Mock()
            response.json.return_value = payload
            with self.subTest(payload=payload), patch.object(MODULE.requests, "get", return_value=response):
                plugin.postprocess_photo(photo)
                self.assertEqual(photo.path.read_bytes(), original)

    def test_api_response_and_timeout(self):
        plugin = self.plugin()
        response = Mock()
        response.json.return_value = {"verse": {"details": {
            "text": "  A   verse  ", "reference": "John 1:1", "version": "KJV"}}}
        with patch.object(MODULE.requests, "get", return_value=response) as get:
            self.assertEqual(plugin._verse(), ("A verse", "John 1:1", "KJV"))
            self.assertEqual(get.call_args.kwargs["timeout"], 10)
            response.raise_for_status.assert_called_once()

    def test_translation_uses_same_passage(self):
        plugin = self.plugin()
        plugin.config.set("translation", "English - King James Version (KJV)")
        response = Mock()
        response.json.return_value = {"translation_id": "kjv", "text": " A translated verse. "}
        with patch.object(MODULE.requests, "get", return_value=response) as get:
            self.assertEqual(plugin._translate(("Original", "John 3:16", "NIV")),
                             ("A translated verse.", "John 3:16", "KJV"))
            get.assert_called_once_with("https://bible-api.com/John%203%3A16",
                                        params={"translation": "kjv"}, timeout=10)

    def test_translation_failure_keeps_correct_original_label(self):
        plugin = self.plugin()
        plugin.config.set("translation", "Spanish - Reina Valera 1909")
        original = ("Original", "John 3:16", "NIV")
        with patch.object(MODULE.requests, "get", side_effect=requests.Timeout):
            self.assertEqual(plugin._translate(original), original)

    def test_long_words_wrap_without_losing_characters(self):
        plugin = self.plugin()
        draw = MODULE.ImageDraw.Draw(Image.new("RGB", (800, 480)))
        word = "abcdefghij" * 30
        wrapped = plugin._wrap(draw, word, plugin._font(20), 100)
        self.assertEqual(wrapped.replace("\n", ""), word)
        for line in wrapped.splitlines():
            self.assertLessEqual(draw.textlength(line, font=plugin._font(20)), 100)


if __name__ == "__main__":
    unittest.main()
