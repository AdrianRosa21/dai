from __future__ import annotations

import asyncio
import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from analysis_service import (
    DetectionCode,
    MockAnalysisService,
    ModelResponse,
    ViewPrediction,
    adapt_single_model_response,
    create_analysis_service,
    present_model_response,
)


def make_model_input() -> bytes:
    image = Image.new("RGB", (720, 960), (190, 205, 215))
    output = BytesIO()
    image.save(output, format="JPEG", quality=90)
    return output.getvalue()


class AnalysisServiceTests(unittest.TestCase):
    def test_mock_is_deterministic(self) -> None:
        service = MockAnalysisService(delay_seconds=0)
        response = asyncio.run(service.analyze(b"posterior", b"lateral"))
        self.assertEqual(response.detection, DetectionCode.POSSIBLE_POSTURAL_SIGNS)
        self.assertTrue(response.is_simulated)

    def test_single_text_response_is_adapted(self) -> None:
        response = adapt_single_model_response(
            "Se identificaron posibles signos de asimetría postural."
        )
        self.assertEqual(response.detection, DetectionCode.POSSIBLE_POSTURAL_SIGNS)

    def test_experimental_normal_predictions_are_not_presented_as_all_clear(self) -> None:
        response = ModelResponse(
            status="uncertain",
            detection=DetectionCode.INCONCLUSIVE,
            view_predictions=(
                ViewPrediction("posterior", "sin patrón posterior destacado", 0.76, False),
                ViewPrediction("lateral", "sin patrón lateral destacado", 0.69, False),
            ),
            engine="mediapipe-random-forest",
        )

        presentation = present_model_response(response)

        self.assertEqual(presentation.tone, "neutral")
        self.assertIn("no permiten", presentation.summary)
        self.assertNotIn("No se observaron señales", presentation.title)

    def test_unknown_model_text_is_conservative(self) -> None:
        response = adapt_single_model_response("respuesta desconocida")
        self.assertEqual(response.detection, DetectionCode.INCONCLUSIVE)
        self.assertEqual(response.status, "retake")

    def test_anormal_text_cannot_be_mistaken_for_normal(self) -> None:
        for text in ("Postura anormal", "La postura no es normal"):
            with self.subTest(text=text):
                response = adapt_single_model_response(text)
                self.assertEqual(
                    response.detection,
                    DetectionCode.POSSIBLE_POSTURAL_SIGNS,
                )

    def test_presentation_contains_medical_disclaimer(self) -> None:
        response = asyncio.run(
            MockAnalysisService(delay_seconds=0).analyze(b"posterior", b"lateral")
        )
        presentation = present_model_response(response)
        self.assertIn("diagnóstico médico", presentation.disclaimer)
        self.assertIn("profesional", presentation.summary)

    def test_mock_returns_decodable_annotated_posterior_image(self) -> None:
        posterior = make_model_input()
        response = asyncio.run(
            MockAnalysisService(delay_seconds=0).analyze(posterior, b"lateral")
        )
        self.assertIsNotNone(response.annotated_image)
        self.assertNotEqual(response.annotated_image, posterior)
        with Image.open(BytesIO(response.annotated_image or b"")) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertLessEqual(max(image.size), 1400)

    def test_adapter_preserves_model_image(self) -> None:
        annotated = b"imagen-procesada"
        response = adapt_single_model_response(
            "possible_postural_signs",
            annotated_image=annotated,
        )
        self.assertEqual(response.annotated_image, annotated)

    def test_real_presentation_is_marked_as_experimental(self) -> None:
        response = ModelResponse(
            status="ok",
            detection=DetectionCode.POSSIBLE_POSTURAL_SIGNS,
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
        presentation = present_model_response(response)
        self.assertIn("modelos experimentales", presentation.disclaimer)
        self.assertIn("coincidencia técnica 82%", presentation.reviewed_items[0])

    def test_real_mode_is_default_and_mock_requires_explicit_configuration(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            real_service = create_analysis_service()
        with patch.dict("os.environ", {"POSTURAIA_ANALYSIS_MODE": "mock"}, clear=True):
            mock_service = create_analysis_service()

        self.assertFalse(getattr(real_service, "is_simulated"))
        self.assertTrue(getattr(mock_service, "is_simulated"))


if __name__ == "__main__":
    unittest.main()
