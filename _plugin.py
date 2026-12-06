"""Verse-of-the-day overlay for epiframe 2.0 (Plugin API v2)."""

from importlib.resources import files
from urllib.parse import quote

import requests
from PIL import Image, ImageColor, ImageDraw, ImageFont

from epiframe.config.property import ConfigError, ConfigProperty, PropertyType
from epiframe.plugins.base import PhotoFile, Plugin as PluginBase


class Plugin(PluginBase):
    name = "Bible epiframe"
    author = "motoxcrazy"
    description = "Displays the Bible verse of the day when the frame changes."
    site = "https://github.com/motoxcrazy/Bible_ePiframe"
    info = "Uses the free OurManna verse-of-the-day API. Requires epiframe 2.0."

    MARGIN = 30
    STROKE = 2
    TIMEOUT = 10
    VERSE_URL = "https://beta.ourmanna.com/api/v1/get?format=json&order=daily"
    TRANSLATION_URL = "https://bible-api.com/"
    TRANSLATIONS = {
        "Original (OurManna)": None,
        "English - King James Version (KJV)": "kjv",
        "English - Berean Standard Bible (BSB)": "bsb",
        "English - World English Bible (WEB)": "web",
        "English - World English Bible, British (WEBBE)": "webbe",
        "English - American Standard Version (ASV)": "asv",
        "English - Bible in Basic English (BBE)": "bbe",
        "English - Douay-Rheims (DRA)": "dra",
        "Spanish - Reina Valera 1909": "rv1909",
        "German - Luther Bible 1912": "luther1912",
        "Italian - Riveduta": "riveduta",
        "Dutch - Statenvertaling": "statenvertaling",
        "Portuguese - Almeida 1911": "arc1911",
        "Swedish - Swedish Bible": "swedish",
        "Finnish - Finnish Bible": "biblia",
    }

    def settings(self) -> list[ConfigProperty]:
        return [
            *super().settings(),
            ConfigProperty("position", PropertyType.INTEGER,
                           dependency="is_enabled", possible=[0, 1, 2, 3]),
            ConfigProperty("font", PropertyType.INTEGER,
                           dependency="is_enabled", min_value=8),
            ConfigProperty("font_color", dependency="is_enabled",
                           possible=["white", "black"]),
            ConfigProperty("shadow_style", dependency="is_enabled",
                           possible=["classic", "thick", "block"]),
            ConfigProperty("translation", dependency="is_enabled",
                           possible=list(self.TRANSLATIONS)),
        ]

    def _verse(self) -> tuple[str, str, str] | None:
        try:
            response = requests.get(
                self.VERSE_URL, timeout=self.TIMEOUT,
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
            details = response.json()["verse"]["details"]
            values = tuple(details[key] for key in ("text", "reference", "version"))
            if not all(isinstance(value, str) and value.strip() for value in values):
                raise ValueError("missing verse text, reference or version")
            verse = tuple(" ".join(value.split()) for value in values)
            return self._translate(verse)
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            self.logger.warning("Bible verse unavailable; keeping the photo: %s", error)
            return None

    def _translate(self, verse: tuple[str, str, str]) -> tuple[str, str, str]:
        """Look up the same passage in a selected freely available translation."""
        translation = self.TRANSLATIONS[self.config.get("translation")]
        if translation is None:
            return verse
        try:
            response = requests.get(
                self.TRANSLATION_URL + quote(verse[1], safe=""),
                params={"translation": translation},
                timeout=self.TIMEOUT,
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or data.get("translation_id") != translation:
                raise ValueError("unexpected Bible translation")
            text = data["text"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError("missing translated verse")
            return " ".join(text.split()), verse[1], translation.upper()
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            self.logger.warning("Bible translation %s unavailable; using original verse: %s",
                                translation, error)
            return verse

    @staticmethod
    def _font(size: int) -> ImageFont.FreeTypeFont:
        # In 2.0 the existing font lives inside the Python package.
        font = files("epiframe.weather") / "fonts" / "NotoSans-SemiCondensed.ttf"
        return ImageFont.truetype(str(font), size)

    @staticmethod
    def _wrap(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> str:
        """Wrap words, splitting an unusually long word instead of clipping it."""
        lines = []
        line = ""
        for word in text.split():
            candidate = f"{line} {word}" if line else word
            if draw.textlength(candidate, font=font) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
                line = ""
            for letter in word:
                if line and draw.textlength(line + letter, font=font) > width:
                    lines.append(line)
                    line = ""
                line += letter
        if line:
            lines.append(line)
        return "\n".join(lines)

    def _draw_block(self, image, text, font, position, padding, fill, background):
        """Draw joined, rounded strips if the entire verse and reference fit."""
        draw = ImageDraw.Draw(image)
        lines = text.splitlines()
        boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
        widths = [right - left + 2 * padding for left, _, right, _ in boxes]
        top = min(box[1] for box in boxes)
        radius = padding // 2
        step = max(box[3] for box in boxes) - top + padding
        height = len(lines) * step + 2 * radius
        if max(widths) > image.width - 2 * self.MARGIN or height > image.height - 2 * self.MARGIN:
            return False

        y = image.height - self.MARGIN - height if position in (2, 3) else self.MARGIN
        for line, box, width in zip(lines, boxes, widths):
            x = image.width - self.MARGIN - width if position in (1, 3) else self.MARGIN
            # Overlap the rounded ends so neighbouring lines share a solid background.
            draw.rounded_rectangle((x, y, x + width - 1, y + step + 2 * radius - 1),
                                   radius=radius, fill=background)
            draw.text((x + padding - box[0], y + padding - top), line, font=font, fill=fill)
            y += step
        return True

    def _safe_bounds(self, image):
        # Older ePiframe 2.x releases do not declare the optional global settings.
        try:
            left, top, right, bottom = (
                self.global_config.getint(f"safe_margin_{edge}")
                for edge in ("left", "top", "right", "bottom")
            )
        except (ConfigError, KeyError):
            left = top = right = bottom = 0
        return left, top, image.width - right, image.height - bottom

    def postprocess_photo(self, photo: PhotoFile) -> None:
        verse = self._verse()
        if verse is None:
            return
        with Image.open(photo.path) as source:
            image = source.copy()
        if image.mode == "P":
            image = image.convert("RGB")
        if not photo.horizontal:
            image = image.transpose(
                Image.Transpose.ROTATE_90 if photo.rotation == 90
                else Image.Transpose.ROTATE_270
            )
        full_image = image
        safe_bounds = self._safe_bounds(image)
        if safe_bounds[2] <= safe_bounds[0] or safe_bounds[3] <= safe_bounds[1]:
            self.logger.warning("Bible overlay skipped: safe margins leave no visible area.")
            return
        image = image.crop(safe_bounds)
        draw = ImageDraw.Draw(image)
        width, height = image.size
        available_width = width - 2 * self.MARGIN
        available_height = height - 2 * self.MARGIN
        if available_width <= 0 or available_height <= 0:
            self.logger.warning("Bible overlay skipped: display is too small.")
            return
        verse_text, reference, version = verse
        style = self.config.get("shadow_style")
        stroke = 2 * self.STROKE if style == "thick" else self.STROKE
        color = self.config.get("font_color")
        fill = ImageColor.getcolor(color, image.mode)
        contrast = ImageColor.getcolor("black" if color == "white" else "white", image.mode)
        position = self.config.getint("position")
        for size in range(min(self.config.getint("font"), height), 7, -1):
            padding = max(4, size // 3) if style == "block" else stroke
            wrap_width = available_width - 2 * padding
            if wrap_width <= 0:
                continue
            font = self._font(size)
            text = (self._wrap(draw, verse_text, font, wrap_width) + "\n"
                    + self._wrap(draw, f"{reference} ({version})", font, wrap_width))
            if style == "block":
                if self._draw_block(image, text, font, position, padding, fill, contrast):
                    break
                continue
            bounds = draw.multiline_textbbox(
                (0, 0), text, font=font, spacing=4, stroke_width=stroke,
            )
            if bounds[2] - bounds[0] > available_width or bounds[3] - bounds[1] > available_height:
                continue
            x = width - self.MARGIN - bounds[2] if position in (1, 3) else self.MARGIN - bounds[0]
            y = height - self.MARGIN - bounds[3] if position in (2, 3) else self.MARGIN - bounds[1]
            draw.multiline_text(
                (x, y), text, font=font, spacing=4,
                align="right" if position in (1, 3) else "left",
                fill=fill, stroke_width=stroke, stroke_fill=contrast,
            )
            break
        else:
            self.logger.warning("Bible overlay skipped: verse does not fit the display.")
            return
        full_image.paste(image, safe_bounds[:2])
        image = full_image
        if not photo.horizontal:
            image = image.transpose(
                Image.Transpose.ROTATE_270 if photo.rotation == 90
                else Image.Transpose.ROTATE_90
            )
        image.save(photo.path)
        self.logger.info("Bible verse added: %s (%s)", reference, version)
