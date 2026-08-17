from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from PIL import Image

from analysis_service import DetectionCode
from real_analysis_service import (
    BackProblemAnalysisService,
    ModelConfigurationError,
    ViewRejectedError,
    _verify_model_hash,
    combine_predictions,
    lateral_features,
    normalize_prediction,
    orientation_ratio,
    posterior_features,
)


DEFAULT_SOURCE_MODEL_DIR = Path(__file__).resolve().parents[2] / "Problemas_espalda"


def blank_landmarks() -> list[tuple[float, float, float, float]]:
    return [(0.0, 0.0, 0.0, 1.0) for _ in range(33)]


class FeatureContractTests(unittest.TestCase):
    def test_posterior_features_follow_notebook_order(self) -> None:
        landmarks = blank_landmarks()
        landmarks[11] = (0.2, 0.3, 0.0, 1.0)
        landmarks[12] = (0.8, 0.4, 0.0, 1.0)
        landmarks[23] = (0.3, 0.7, 0.0, 1.0)
        landmarks[24] = (0.7, 0.7, 0.0, 1.0)

        shoulder_angle, hip_angle, deviation = posterior_features(landmarks)

        self.assertAlmostEqual(shoulder_angle, 9.462322, places=5)
        self.assertAlmostEqual(hip_angle, 0.0, places=7)
        self.assertAlmostEqual(deviation, 0.0, places=7)

    def test_lateral_features_are_numerically_safe(self) -> None:
        landmarks = blank_landmarks()
        landmarks[7] = (0.4, 0.1, 0.0, 1.0)
        landmarks[11] = (0.4, 0.3, 0.0, 1.0)
        landmarks[23] = (0.4, 0.6, 0.0, 1.0)
        landmarks[25] = (0.4, 0.9, 0.0, 1.0)

        head_angle, trunk_angle = lateral_features(landmarks)

        self.assertAlmostEqual(head_angle, 180.0, places=7)
        self.assertAlmostEqual(trunk_angle, 180.0, places=7)

    def test_lateral_zero_length_vector_requests_retake(self) -> None:
        landmarks = blank_landmarks()
        with self.assertRaises(ViewRejectedError):
            lateral_features(landmarks)

    def test_orientation_ratio_separates_profile_from_non_profile(self) -> None:
        posterior = blank_landmarks()
        posterior[11] = (0.20, 0.30, 0.0, 1.0)
        posterior[12] = (0.80, 0.30, 0.0, 1.0)
        posterior[23] = (0.30, 0.70, 0.0, 1.0)
        posterior[24] = (0.70, 0.70, 0.0, 1.0)
        lateral = blank_landmarks()
        lateral[11] = (0.48, 0.30, 0.0, 1.0)
        lateral[12] = (0.52, 0.30, 0.0, 1.0)
        lateral[23] = (0.49, 0.70, 0.0, 1.0)
        lateral[24] = (0.51, 0.70, 0.0, 1.0)

        self.assertGreater(orientation_ratio(posterior), 0.372)
        self.assertLess(orientation_ratio(lateral), 0.307)

    def test_each_slot_rejects_the_opposite_orientation(self) -> None:
        posterior = blank_landmarks()
        posterior[11] = (0.20, 0.30, 0.0, 1.0)
        posterior[12] = (0.80, 0.30, 0.0, 1.0)
        posterior[23] = (0.30, 0.70, 0.0, 1.0)
        posterior[24] = (0.70, 0.70, 0.0, 1.0)
        lateral = blank_landmarks()
        lateral[11] = (0.48, 0.30, 0.0, 1.0)
        lateral[12] = (0.52, 0.30, 0.0, 1.0)
        lateral[23] = (0.49, 0.70, 0.0, 1.0)
        lateral[24] = (0.51, 0.70, 0.0, 1.0)

        with self.assertRaisesRegex(ViewRejectedError, "vista posterior"):
            BackProblemAnalysisService._validate_landmarks("posterior", lateral)
        with self.assertRaisesRegex(ViewRejectedError, "vista lateral"):
            BackProblemAnalysisService._validate_landmarks("lateral", posterior)

    def test_internal_labels_are_normalized_to_non_diagnostic_text(self) -> None:
        posterior = normalize_prediction("posterior", "escoliosis", 0.82)
        lateral = normalize_prediction("lateral", "cifosis", 0.61)

        self.assertEqual(posterior.display_label, "posible asimetría posterior")
        self.assertEqual(lateral.display_label, "posible patrón postural dorsal")
        self.assertTrue(posterior.flagged)
        self.assertEqual(
            combine_predictions((posterior, lateral)),
            DetectionCode.POSSIBLE_POSTURAL_SIGNS,
        )

    def test_two_normal_views_remain_inconclusive(self) -> None:
        posterior = normalize_prediction("posterior", "normal_espalda", 0.72)
        lateral = normalize_prediction("lateral", "normal_lateral", 0.68)
        self.assertEqual(
            combine_predictions((posterior, lateral)),
            DetectionCode.INCONCLUSIVE,
        )

    def test_changed_pickle_is_rejected_before_loading(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            changed_model = Path(temp_dir) / "modelo_posterior.pkl"
            changed_model.write_bytes(b"not-the-approved-checkpoint")

            with self.assertRaisesRegex(ModelConfigurationError, "checkpoint aprobado"):
                _verify_model_hash(changed_model)


@unittest.skipUnless(
    os.getenv("POSTURAIA_RUN_MODEL_TESTS") == "1",
    "Prueba integral opcional; requiere MediaPipe y el dataset externo.",
)
class RealModelIntegrationTests(unittest.TestCase):
    def test_real_service_rejects_images_without_a_person(self) -> None:
        source = Path(
            os.getenv(
                "POSTURAIA_SOURCE_MODEL_DIR",
                str(DEFAULT_SOURCE_MODEL_DIR),
            )
        )
        image = Image.new("RGB", (720, 960), (205, 215, 225))
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=90)

        response = asyncio.run(
            BackProblemAnalysisService(model_dir=source).analyze(
                buffer.getvalue(),
                buffer.getvalue(),
            )
        )

        self.assertEqual(response.status, "retake")
        self.assertEqual(response.detection, DetectionCode.INCONCLUSIVE)
        self.assertIn("No se detectó una persona", response.detail)

    def test_real_models_process_a_dataset_pair(self) -> None:
        source = Path(
            os.getenv(
                "POSTURAIA_SOURCE_MODEL_DIR",
                str(DEFAULT_SOURCE_MODEL_DIR),
            )
        )
        posterior_candidates = sorted(
            (source / "Dataset_Imagenes" / "Posterior" / "normal_espalda").glob("*.jpg")
        )
        lateral_candidates = sorted(
            (source / "Dataset_Imagenes" / "Lateral" / "normal_lateral").glob("*.jpg")
        )
        self.assertTrue(posterior_candidates and lateral_candidates)

        service = BackProblemAnalysisService(model_dir=source)
        attempts = []
        response = None
        for posterior_path, lateral_path in zip(
            posterior_candidates[:12], lateral_candidates[:12]
        ):
            response = asyncio.run(
                service.analyze(
                    posterior_path.read_bytes(),
                    lateral_path.read_bytes(),
                )
            )
            attempts.append(response.detail)
            if response.status == "ok":
                break

        self.assertIsNotNone(response)
        self.assertEqual(response.status, "ok", attempts)
        self.assertFalse(response.is_simulated)
        self.assertEqual(len(response.view_predictions), 2)
        self.assertIsNotNone(response.annotated_image)
        combined_text = " ".join(
            [response.detail]
            + [prediction.display_label for prediction in response.view_predictions]
        ).lower()
        self.assertNotIn("escoliosis", combined_text)
        with Image.open(BytesIO(response.annotated_image or b"")) as image:
            self.assertEqual(image.format, "JPEG")

    def test_real_service_rejects_swapped_dataset_views(self) -> None:
        source = Path(
            os.getenv(
                "POSTURAIA_SOURCE_MODEL_DIR",
                str(DEFAULT_SOURCE_MODEL_DIR),
            )
        )
        posterior = (
            source
            / "Dataset_Imagenes"
            / "Posterior"
            / "normal_espalda"
            / "espalda (14).jpg"
        ).read_bytes()
        lateral = (
            source
            / "Dataset_Imagenes"
            / "Lateral"
            / "normal_lateral"
            / "lateral (14).jpg"
        ).read_bytes()
        service = BackProblemAnalysisService(model_dir=source)

        lateral_as_posterior = asyncio.run(service.analyze(lateral, lateral))
        posterior_as_lateral = asyncio.run(service.analyze(posterior, posterior))

        self.assertEqual(lateral_as_posterior.status, "retake")
        self.assertIn("vista posterior parece lateral", lateral_as_posterior.detail)
        self.assertEqual(posterior_as_lateral.status, "retake")
        self.assertIn("vista lateral", posterior_as_lateral.detail)


if __name__ == "__main__":
    unittest.main()
