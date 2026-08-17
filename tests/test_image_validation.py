from __future__ import annotations

import unittest
from io import BytesIO

from PIL import Image, ImageDraw

from image_validation import validate_image_bytes


def make_test_image(
    size: tuple[int, int] = (720, 960),
    background: tuple[int, int, int] = (220, 230, 235),
) -> bytes:
    image = Image.new("RGB", size, background)
    draw = ImageDraw.Draw(image)
    for x in range(0, size[0], 24):
        color = (30 + (x % 180), 80, 130)
        draw.line((x, 0, size[0] - x // 2, size[1]), fill=color, width=5)
    output = BytesIO()
    image.save(output, format="JPEG", quality=92)
    return output.getvalue()


class ImageValidationTests(unittest.TestCase):
    def test_accepts_decodable_detailed_image(self) -> None:
        result = validate_image_bytes(make_test_image(), "postura.jpg")
        self.assertTrue(result.accepted)
        self.assertIsNotNone(result.preview_bytes)
        self.assertIsNotNone(result.quality)

    def test_rejects_fake_image_bytes(self) -> None:
        result = validate_image_bytes(b"esto no es una imagen", "postura.jpg")
        self.assertFalse(result.accepted)
        self.assertIn("imagen válida", result.reasons[0])

    def test_rejects_low_resolution_image(self) -> None:
        result = validate_image_bytes(make_test_image((160, 220)), "pequena.jpg")
        self.assertFalse(result.accepted)
        self.assertTrue(any("resolución" in reason for reason in result.reasons))

    def test_rejects_extremely_dark_image(self) -> None:
        dark = Image.new("RGB", (720, 960), (2, 2, 2))
        output = BytesIO()
        dark.save(output, format="PNG")
        result = validate_image_bytes(output.getvalue(), "oscura.png")
        self.assertFalse(result.accepted)
        self.assertTrue(any("oscura" in reason for reason in result.reasons))


if __name__ == "__main__":
    unittest.main()
