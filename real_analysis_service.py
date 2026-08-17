"""Integración local de los modelos de problemas posturales del equipo.

Los modelos conservan etiquetas internas procedentes del dataset, pero este
módulo solo entrega a Flet mensajes generales y no diagnósticos.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import os
import threading
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps

from analysis_service import DetectionCode, ModelResponse, ViewPrediction


POSTERIOR_MODEL_FILENAME = "modelo_posterior.pkl"
LATERAL_MODEL_FILENAME = "modelo_lateral.pkl"
EXPECTED_SKLEARN_VERSION = "1.7.2"
EXPECTED_MODEL_HASHES = {
    POSTERIOR_MODEL_FILENAME: "911e43a43f9e9b7e5caf716f5468e14402b647be403f18e6e75c934e301066a7",
    LATERAL_MODEL_FILENAME: "86f20c7469942bb36392e9261e5419faa0ba2b5e941ed89cd4801f8b8abd2774",
}
MAX_PROCESSING_SIDE = 1920
MIN_LANDMARK_VISIBILITY = 0.25
# Umbrales derivados de las 720 imágenes del dataset del equipo. La zona
# intermedia se rechaza para no forzar una orientación dudosa.
POSTERIOR_MIN_ORIENTATION_RATIO = 0.372
LATERAL_MAX_ORIENTATION_RATIO = 0.307

EXPECTED_CLASSES = {
    "posterior": {"escoliosis", "normal_espalda"},
    "lateral": {"cifosis", "lordosis", "normal_lateral"},
}
EXPECTED_FEATURES = {"posterior": 3, "lateral": 2}
ESSENTIAL_LANDMARKS = {
    "posterior": (11, 12, 23, 24),
    "lateral": (7, 11, 23, 25),
}


class ModelConfigurationError(RuntimeError):
    """El runtime o los artefactos del modelo no están disponibles."""


class ViewRejectedError(ValueError):
    """Una fotografía no contiene los landmarks necesarios."""


@dataclass
class _Runtime:
    cv2: Any
    mp: Any
    np: Any
    pose: Any
    posterior_model: Any
    lateral_model: Any


def resolve_model_dir(explicit: str | Path | None = None) -> Path:
    """Localiza los checkpoints sin fijar una ruta personal en el código."""

    if explicit is not None:
        return Path(explicit).expanduser().resolve()

    configured = os.getenv("POSTURAIA_MODEL_DIR", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()

    app_dir = Path(__file__).resolve().parent
    candidates = (
        app_dir / "model_assets",
        app_dir.parent / "Problemas_espalda",
    )
    for candidate in candidates:
        if all(
            (candidate / filename).is_file()
            for filename in (POSTERIOR_MODEL_FILENAME, LATERAL_MODEL_FILENAME)
        ):
            return candidate.resolve()

    return (app_dir / "model_assets").resolve()


def _point(landmarks: Sequence[Sequence[float]], index: int) -> tuple[float, float]:
    return float(landmarks[index][0]), float(landmarks[index][1])


def _safe_angle_degrees(
    first: tuple[float, float], second: tuple[float, float]
) -> float:
    first_norm = math.hypot(*first)
    second_norm = math.hypot(*second)
    if first_norm <= 1e-9 or second_norm <= 1e-9:
        raise ViewRejectedError(
            "No se pudieron calcular los ángulos de postura; repita la fotografía."
        )
    cosine = (first[0] * second[0] + first[1] * second[1]) / (
        first_norm * second_norm
    )
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def posterior_features(landmarks: Sequence[Sequence[float]]) -> tuple[float, ...]:
    """Reproduce las tres características usadas para entrenar el modelo."""

    left_shoulder = _point(landmarks, 11)
    right_shoulder = _point(landmarks, 12)
    left_hip = _point(landmarks, 23)
    right_hip = _point(landmarks, 24)

    shoulder_inclination = math.degrees(
        math.atan2(
            right_shoulder[1] - left_shoulder[1],
            right_shoulder[0] - left_shoulder[0],
        )
    )
    hip_inclination = math.degrees(
        math.atan2(
            right_hip[1] - left_hip[1],
            right_hip[0] - left_hip[0],
        )
    )
    shoulder_center_x = (left_shoulder[0] + right_shoulder[0]) / 2
    hip_center_x = (left_hip[0] + right_hip[0]) / 2
    lateral_deviation = shoulder_center_x - hip_center_x
    return shoulder_inclination, hip_inclination, lateral_deviation


def orientation_ratio(landmarks: Sequence[Sequence[float]]) -> float:
    """Estima si la pose está de perfil usando la anchura visible del torso.

    La medida separa una vista lateral de una no lateral. No permite diferenciar
    de forma fiable una fotografía posterior de una frontal.
    """

    left_shoulder = _point(landmarks, 11)
    right_shoulder = _point(landmarks, 12)
    left_hip = _point(landmarks, 23)
    right_hip = _point(landmarks, 24)
    mid_shoulders = (
        (left_shoulder[0] + right_shoulder[0]) / 2,
        (left_shoulder[1] + right_shoulder[1]) / 2,
    )
    mid_hips = (
        (left_hip[0] + right_hip[0]) / 2,
        (left_hip[1] + right_hip[1]) / 2,
    )
    torso = math.hypot(
        mid_hips[0] - mid_shoulders[0],
        mid_hips[1] - mid_shoulders[1],
    )
    if torso <= 1e-9:
        raise ViewRejectedError(
            "No se pudo comprobar la orientación del cuerpo; repita la fotografía."
        )
    shoulder_span = abs(left_shoulder[0] - right_shoulder[0])
    hip_span = abs(left_hip[0] - right_hip[0])
    ratio = max(shoulder_span, hip_span) / torso
    if not math.isfinite(ratio):
        raise ViewRejectedError(
            "No se pudo comprobar la orientación del cuerpo; repita la fotografía."
        )
    return ratio


def lateral_features(landmarks: Sequence[Sequence[float]]) -> tuple[float, ...]:
    """Reproduce los dos ángulos laterales usados durante el entrenamiento."""

    ear = _point(landmarks, 7)
    shoulder = _point(landmarks, 11)
    hip = _point(landmarks, 23)
    knee = _point(landmarks, 25)

    ear_from_shoulder = (ear[0] - shoulder[0], ear[1] - shoulder[1])
    hip_from_shoulder = (hip[0] - shoulder[0], hip[1] - shoulder[1])
    shoulder_from_hip = (shoulder[0] - hip[0], shoulder[1] - hip[1])
    knee_from_hip = (knee[0] - hip[0], knee[1] - hip[1])
    return (
        _safe_angle_degrees(ear_from_shoulder, hip_from_shoulder),
        _safe_angle_degrees(shoulder_from_hip, knee_from_hip),
    )


def normalize_prediction(view: str, raw_label: str, score: float) -> ViewPrediction:
    """Oculta etiquetas clínicas del dataset y devuelve lenguaje preventivo."""

    labels = {
        ("posterior", "normal_espalda"): (
            "sin patrón posterior destacado",
            False,
        ),
        ("posterior", "escoliosis"): (
            "posible asimetría posterior",
            True,
        ),
        ("lateral", "normal_lateral"): (
            "sin patrón lateral destacado",
            False,
        ),
        ("lateral", "cifosis"): (
            "posible patrón postural dorsal",
            True,
        ),
        ("lateral", "lordosis"): (
            "posible patrón postural lumbar",
            True,
        ),
    }
    try:
        display_label, flagged = labels[(view, raw_label)]
    except KeyError as error:
        raise ModelConfigurationError(
            f"El modelo de vista {view} devolvió una clase no compatible."
        ) from error
    return ViewPrediction(
        view=view,
        display_label=display_label,
        model_score=max(0.0, min(1.0, float(score))),
        flagged=flagged,
    )


def combine_predictions(predictions: Sequence[ViewPrediction]) -> DetectionCode:
    if len(predictions) != 2:
        return DetectionCode.INCONCLUSIVE
    if any(prediction.flagged for prediction in predictions):
        return DetectionCode.POSSIBLE_POSTURAL_SIGNS
    # Estos checkpoints no sostienen un resultado negativo confiable: en la
    # evaluación guardada la clase posterior normal obtuvo recall 0. Un par de
    # etiquetas internas "normal" se conserva como resultado no concluyente.
    return DetectionCode.INCONCLUSIVE


def _verify_model_hash(path: Path) -> None:
    """Comprueba el artefacto antes de deserializar el pickle de confianza."""

    expected = EXPECTED_MODEL_HASHES[path.name]
    digest = hashlib.sha256()
    with path.open("rb") as model_file:
        for block in iter(lambda: model_file.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ModelConfigurationError(
            f"El archivo {path.name} cambió o no es el checkpoint aprobado. "
            "Restaure el modelo documentado antes de iniciar la aplicación."
        )


def _annotation_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        Path("C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"),
        Path("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
    )
    for candidate in candidates:
        try:
            return ImageFont.truetype(str(candidate), size=size)
        except OSError:
            continue
    return ImageFont.load_default()


class BackProblemAnalysisService:
    """Ejecuta MediaPipe y ambos Random Forest completamente en el equipo."""

    is_simulated = False

    def __init__(self, model_dir: str | Path | None = None) -> None:
        self.model_dir = resolve_model_dir(model_dir)
        self._runtime: _Runtime | None = None
        self._lock = threading.Lock()

    async def analyze(self, posterior: bytes, lateral: bytes) -> ModelResponse:
        if not posterior or not lateral:
            return ModelResponse(
                status="retake",
                detection=DetectionCode.INCONCLUSIVE,
                detail="Se necesitan las dos vistas antes de analizar.",
                engine="mediapipe-random-forest",
            )
        return await asyncio.to_thread(self._analyze_sync, posterior, lateral)

    def _analyze_sync(self, posterior: bytes, lateral: bytes) -> ModelResponse:
        with self._lock:
            runtime = self._ensure_runtime()
            predictions: list[ViewPrediction] = []

            try:
                posterior_prediction, posterior_rgb, posterior_pose = self._predict_view(
                    runtime,
                    "posterior",
                    posterior,
                    runtime.posterior_model,
                )
                predictions.append(posterior_prediction)
            except ViewRejectedError as error:
                return self._retake_response(str(error), predictions)

            try:
                lateral_prediction, _, _ = self._predict_view(
                    runtime,
                    "lateral",
                    lateral,
                    runtime.lateral_model,
                )
                predictions.append(lateral_prediction)
            except ViewRejectedError as error:
                return self._retake_response(str(error), predictions)

            detection = combine_predictions(predictions)
            annotated = self._annotate_posterior(runtime, posterior_rgb, posterior_pose)
            detail = " · ".join(
                f"{prediction.view_title}: {prediction.display_label} "
                f"({prediction.model_score:.0%} de coincidencia técnica)"
                for prediction in predictions
            )
            return ModelResponse(
                status=("uncertain" if detection is DetectionCode.INCONCLUSIVE else "ok"),
                detection=detection,
                detail=detail,
                is_simulated=False,
                annotated_image=annotated,
                view_predictions=tuple(predictions),
                engine="mediapipe-random-forest",
            )

    def _retake_response(
        self, reason: str, predictions: Sequence[ViewPrediction]
    ) -> ModelResponse:
        return ModelResponse(
            status="retake",
            detection=DetectionCode.INCONCLUSIVE,
            detail=reason,
            is_simulated=False,
            view_predictions=tuple(predictions),
            engine="mediapipe-random-forest",
        )

    def _ensure_runtime(self) -> _Runtime:
        if self._runtime is not None:
            return self._runtime

        try:
            import cv2
            import joblib
            import mediapipe as mp
            import numpy as np
            import sklearn
        except ImportError as error:
            raise ModelConfigurationError(
                "Falta el entorno del modelo. Ejecute INICIAR_POSTURAIA.bat para "
                "instalar Python 3.12 y sus dependencias."
            ) from error

        if sklearn.__version__ != EXPECTED_SKLEARN_VERSION:
            raise ModelConfigurationError(
                "Los modelos requieren scikit-learn 1.7.2; el entorno actual usa "
                f"{sklearn.__version__}."
            )
        if not hasattr(mp, "solutions") or not hasattr(mp.solutions, "pose"):
            raise ModelConfigurationError(
                "La versión instalada de MediaPipe no contiene solutions.pose. "
                "Instale las versiones fijadas en requirements.txt."
            )

        posterior_path = self.model_dir / POSTERIOR_MODEL_FILENAME
        lateral_path = self.model_dir / LATERAL_MODEL_FILENAME
        missing = [
            str(path)
            for path in (posterior_path, lateral_path)
            if not path.is_file()
        ]
        if missing:
            raise ModelConfigurationError(
                "No se encontraron los modelos requeridos: " + ", ".join(missing)
            )

        _verify_model_hash(posterior_path)
        _verify_model_hash(lateral_path)

        try:
            posterior_model = joblib.load(posterior_path)
            lateral_model = joblib.load(lateral_path)
        except Exception as error:
            raise ModelConfigurationError(
                "No fue posible cargar los archivos del modelo."
            ) from error

        self._validate_model("posterior", posterior_model)
        self._validate_model("lateral", lateral_model)
        pose = mp.solutions.pose.Pose(
            static_image_mode=True,
            model_complexity=1,
            enable_segmentation=False,
            min_detection_confidence=0.5,
        )
        self._runtime = _Runtime(
            cv2=cv2,
            mp=mp,
            np=np,
            pose=pose,
            posterior_model=posterior_model,
            lateral_model=lateral_model,
        )
        return self._runtime

    @staticmethod
    def _validate_model(view: str, model: Any) -> None:
        feature_count = int(getattr(model, "n_features_in_", -1))
        classes = {str(value) for value in getattr(model, "classes_", ())}
        if feature_count != EXPECTED_FEATURES[view] or classes != EXPECTED_CLASSES[view]:
            raise ModelConfigurationError(
                f"El archivo del modelo de vista {view} no coincide con el contrato esperado."
            )

    def _predict_view(
        self,
        runtime: _Runtime,
        view: str,
        image_bytes: bytes,
        model: Any,
    ) -> tuple[ViewPrediction, Any, Any]:
        rgb = self._decode_rgb(runtime, image_bytes, view)
        pose_result = runtime.pose.process(rgb)
        if pose_result.pose_landmarks is None:
            raise ViewRejectedError(
                f"No se detectó una persona en la vista {view}. "
                "Use un fondo despejado y muestre el cuerpo solicitado."
            )

        landmarks = [
            (point.x, point.y, point.z, point.visibility)
            for point in pose_result.pose_landmarks.landmark
        ]
        self._validate_landmarks(view, landmarks)
        features = (
            posterior_features(landmarks)
            if view == "posterior"
            else lateral_features(landmarks)
        )
        if not all(math.isfinite(value) for value in features):
            raise ViewRejectedError(
                f"La vista {view} no permitió calcular medidas visuales estables. "
                "Repita la fotografía con el cuerpo recto y completo."
            )

        probabilities = model.predict_proba(
            runtime.np.asarray([features], dtype=runtime.np.float64)
        )[0]
        best_index = int(runtime.np.argmax(probabilities))
        raw_label = str(model.classes_[best_index])
        prediction = normalize_prediction(
            view,
            raw_label,
            float(probabilities[best_index]),
        )
        return prediction, rgb, pose_result

    @staticmethod
    def _decode_rgb(runtime: _Runtime, image_bytes: bytes, view: str) -> Any:
        try:
            with Image.open(BytesIO(image_bytes)) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGB")
                image.thumbnail(
                    (MAX_PROCESSING_SIDE, MAX_PROCESSING_SIDE),
                    Image.Resampling.LANCZOS,
                )
                
                # Pad to square to avoid MediaPipe aspect ratio distortion and NORM_RECT warnings
                width, height = image.size
                max_dim = max(width, height)
                image = ImageOps.pad(image, (max_dim, max_dim), color=(0, 0, 0))
                
                return runtime.np.ascontiguousarray(image)
        except (OSError, ValueError) as error:
            raise ViewRejectedError(
                f"La vista {view} no contiene una imagen que el modelo pueda leer."
            ) from error

    @staticmethod
    def _validate_landmarks(
        view: str, landmarks: Sequence[Sequence[float]]
    ) -> None:
        if len(landmarks) != 33:
            raise ViewRejectedError(
                f"La vista {view} no contiene una pose corporal completa."
            )

        ratio = orientation_ratio(landmarks)
        if view == "posterior" and ratio < POSTERIOR_MIN_ORIENTATION_RATIO:
            raise ViewRejectedError(
                "La imagen colocada como vista posterior parece lateral o está demasiado "
                "girada. Tome una foto recta de la espalda y vuelva a intentarlo."
            )
        if view == "lateral" and ratio > LATERAL_MAX_ORIENTATION_RATIO:
            raise ViewRejectedError(
                "La imagen colocada como vista lateral no está suficientemente de perfil. "
                "Use el perfil izquierdo y vuelva a intentarlo."
            )

        missing = []
        for index in ESSENTIAL_LANDMARKS[view]:
            x, y, _, visibility = landmarks[index]
            if (
                float(visibility) < MIN_LANDMARK_VISIBILITY
                or not -0.05 <= float(x) <= 1.05
                or not -0.05 <= float(y) <= 1.05
            ):
                missing.append(index)
        if missing:
            instruction = (
                "muestre hombros y caderas completos"
                if view == "posterior"
                else "muestre el perfil izquierdo desde la cabeza hasta las rodillas"
            )
            raise ViewRejectedError(
                f"No se reconocieron todos los puntos necesarios en la vista {view}; "
                f"{instruction} y repita la fotografía."
            )

    @staticmethod
    def _annotate_posterior(runtime: _Runtime, rgb: Any, pose_result: Any) -> bytes:
        canvas = rgb.copy()
        runtime.mp.solutions.drawing_utils.draw_landmarks(
            canvas,
            pose_result.pose_landmarks,
            runtime.mp.solutions.pose.POSE_CONNECTIONS,
            runtime.mp.solutions.drawing_utils.DrawingSpec(
                color=(22, 105, 170), thickness=3, circle_radius=3
            ),
            runtime.mp.solutions.drawing_utils.DrawingSpec(
                color=(14, 168, 138), thickness=3, circle_radius=2
            ),
        )

        image = Image.fromarray(canvas).convert("RGB")
        image.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(image, "RGBA")
        width, height = image.size
        title_font = _annotation_font(max(16, int(width * 0.025)), bold=True)
        note_font = _annotation_font(max(12, int(width * 0.017)))
        title = "GUÍA DE POSE · MODELO LOCAL"
        note = "Landmarks detectados; no representan mediciones clínicas"
        title_box = draw.textbbox((0, 0), title, font=title_font)
        note_box = draw.textbbox((0, 0), note, font=note_font)
        box_width = min(
            width - 24,
            max(title_box[2] - title_box[0], note_box[2] - note_box[0]) + 36,
        )
        box_height = (title_box[3] - title_box[1]) + (note_box[3] - note_box[1]) + 34
        box_x = max(12, (width - box_width) // 2)
        box_y = max(12, int(height * 0.025))
        draw.rounded_rectangle(
            (box_x, box_y, box_x + box_width, box_y + box_height),
            radius=14,
            fill=(11, 31, 51, 225),
        )
        draw.text(
            (box_x + 18, box_y + 8),
            title,
            font=title_font,
            fill=(255, 255, 255, 255),
        )
        draw.text(
            (box_x + 18, box_y + 13 + (title_box[3] - title_box[1])),
            note,
            font=note_font,
            fill=(207, 241, 234, 255),
        )
        output = BytesIO()
        image.save(output, format="JPEG", quality=90, optimize=True)
        return output.getvalue()
