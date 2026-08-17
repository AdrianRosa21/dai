from __future__ import annotations

import asyncio
import unittest
from io import BytesIO

from PIL import Image

from analysis_service import (
    DetectionCode,
    MockAnalysisService,
    adapt_single_model_response,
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

    def test_unknown_model_text_is_conservative(self) -> None:
        response = adapt_single_model_response("respuesta desconocida")
        self.assertEqual(response.detection, DetectionCode.INCONCLUSIVE)
        self.assertEqual(response.status, "retake")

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


if __name__ == "__main__":
    unittest.main()
