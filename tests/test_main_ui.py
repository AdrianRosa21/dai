from __future__ import annotations

import unittest
from io import BytesIO

import flet as ft
from PIL import Image

from analysis_service import (
    DetectionCode,
    ModelResponse,
    ViewPrediction,
    present_model_response,
)
from main import PostureApp
from models import ImageQuality, SelectedImage, ViewKind


class FakePage:
    def __init__(self) -> None:
        self.services: list[object] = []


def image_bytes() -> bytes:
    image = Image.new("RGB", (720, 960), (180, 195, 205))
    output = BytesIO()
    image.save(output, format="JPEG", quality=90)
    return output.getvalue()


def selected_image(view: ViewKind, data: bytes) -> SelectedImage:
    return SelectedImage(
        view=view,
        name=f"{view.value}.jpg",
        source="Prueba",
        image_bytes=data,
        preview_bytes=data,
        quality=ImageQuality(
            width=720,
            height=960,
            file_size_bytes=len(data),
            image_format="JPEG",
            lighting="Adecuada",
            sharpness="Adecuada",
            orientation="Vertical",
            overall="Buena",
        ),
    )


class ResultScreenTests(unittest.TestCase):
    def test_real_result_screen_builds_with_predictions_and_visualization(self) -> None:
        data = image_bytes()
        app = PostureApp(FakePage())  # type: ignore[arg-type]
        app.images = {
            ViewKind.POSTERIOR: selected_image(ViewKind.POSTERIOR, data),
            ViewKind.LATERAL: selected_image(ViewKind.LATERAL, data),
        }
        response = ModelResponse(
            status="ok",
            detection=DetectionCode.POSSIBLE_POSTURAL_SIGNS,
            annotated_image=data,
            view_predictions=(
                ViewPrediction(
                    view="posterior",
                    display_label="posible asimetría posterior",
                    model_score=0.82,
                    flagged=True,
                ),
                ViewPrediction(
                    view="lateral",
                    display_label="sin patrón lateral destacado",
                    model_score=0.71,
                    flagged=False,
                ),
            ),
            engine="mediapipe-random-forest",
        )
        app.model_response = response
        app.presentation = present_model_response(response)

        control = app._result_screen()

        self.assertIsInstance(control, ft.Control)
        self.assertFalse(response.is_simulated)


if __name__ == "__main__":
    unittest.main()
