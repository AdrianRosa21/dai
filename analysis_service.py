"""Contrato reemplazable para el modelo y presentación de sus respuestas.

La interfaz consume un código simple, no texto médico libre. El compañero que
integre el modelo puede sustituir MockAnalysisService sin modificar Flet.
"""

from __future__ import annotations

import asyncio
import os
import unicodedata
from dataclasses import dataclass
from enum import Enum
from io import BytesIO
from pathlib import Path
from typing import Protocol

from PIL import Image, ImageDraw, ImageFont, ImageOps


class DetectionCode(str, Enum):
    POSSIBLE_POSTURAL_SIGNS = "possible_postural_signs"
    NO_EVIDENT_SIGNS = "no_evident_signs"
    INCONCLUSIVE = "inconclusive"


@dataclass(frozen=True)
class ModelResponse:
    status: str
    detection: DetectionCode
    detail: str = ""
    is_simulated: bool = False
    annotated_image: bytes | None = None


@dataclass(frozen=True)
class ResultPresentation:
    tone: str
    eyebrow: str
    title: str
    summary: str
    explanation: str
    recommendation: str
    reviewed_items: tuple[str, ...]
    disclaimer: str


class AnalysisService(Protocol):
    async def analyze(self, posterior: bytes, lateral: bytes) -> ModelResponse:
        """Recibe dos imágenes locales y devuelve una única detección normalizada."""


def _load_annotation_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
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


def create_simulated_annotation(posterior: bytes) -> bytes | None:
    """Genera una salida visual ilustrativa a partir de la foto posterior.

    Los trazos están colocados en posiciones normalizadas y no representan
    mediciones ni detecciones reales. Esta función existe para demostrar el
    contrato de imagen que después implementará el modelo del equipo.
    """

    try:
        with Image.open(BytesIO(posterior)) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
            image.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
    except (OSError, ValueError):
        return None

    width, height = image.size
    if width < 10 or height < 10:
        return None

    canvas = image.convert("RGBA")
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")

    line_width = max(4, int(min(width, height) * 0.008))
    marker_radius = max(7, int(min(width, height) * 0.014))

    left = int(width * 0.24)
    right = int(width * 0.76)
    top = int(height * 0.16)
    bottom = int(height * 0.88)
    center_x = int(width * 0.50)
    shoulder_left = (int(width * 0.31), int(height * 0.34))
    shoulder_right = (int(width * 0.69), int(height * 0.37))
    hip_left = (int(width * 0.35), int(height * 0.69))
    hip_right = (int(width * 0.65), int(height * 0.69))

    draw.rounded_rectangle(
        (left, top, right, bottom),
        radius=max(14, line_width * 3),
        outline=(255, 255, 255, 210),
        width=max(2, line_width // 2),
    )
    draw.line(
        (shoulder_left, shoulder_right),
        fill=(255, 177, 66, 235),
        width=line_width,
    )
    draw.line(
        ((center_x, int(height * 0.25)), (center_x, int(height * 0.78))),
        fill=(31, 209, 174, 235),
        width=line_width,
    )
    draw.line(
        (hip_left, hip_right),
        fill=(64, 156, 255, 235),
        width=line_width,
    )

    for x, y in (shoulder_left, shoulder_right, hip_left, hip_right):
        draw.ellipse(
            (x - marker_radius, y - marker_radius, x + marker_radius, y + marker_radius),
            fill=(255, 255, 255, 240),
            outline=(11, 31, 51, 230),
            width=max(2, line_width // 3),
        )

    title_font = _load_annotation_font(max(15, int(width * 0.025)), bold=True)
    note_font = _load_annotation_font(max(12, int(width * 0.018)))
    title = "SIMULACIÓN · SALIDA VISUAL DEL MODELO"
    note = "Marcadores ilustrativos: no representan mediciones reales"
    title_box = draw.textbbox((0, 0), title, font=title_font)
    note_box = draw.textbbox((0, 0), note, font=note_font)
    box_width = max(title_box[2] - title_box[0], note_box[2] - note_box[0]) + 36
    box_height = (title_box[3] - title_box[1]) + (note_box[3] - note_box[1]) + 34
    box_x = max(14, int((width - box_width) / 2))
    box_y = max(14, int(height * 0.03))
    draw.rounded_rectangle(
        (box_x, box_y, box_x + box_width, box_y + box_height),
        radius=14,
        fill=(11, 31, 51, 224),
    )
    draw.text(
        (box_x + 18, box_y + 9),
        title,
        font=title_font,
        fill=(255, 255, 255, 255),
    )
    draw.text(
        (box_x + 18, box_y + 13 + (title_box[3] - title_box[1])),
        note,
        font=note_font,
        fill=(190, 238, 227, 255),
    )

    composed = Image.alpha_composite(canvas, overlay).convert("RGB")
    output = BytesIO()
    composed.save(output, format="JPEG", quality=90, optimize=True)
    return output.getvalue()


class MockAnalysisService:
    """Servicio determinista para demostrar el flujo mientras llega el modelo."""

    def __init__(self, scenario: str | None = None, delay_seconds: float = 1.25) -> None:
        configured = scenario or os.getenv(
            "POSTURAIA_DEMO_RESULT", DetectionCode.POSSIBLE_POSTURAL_SIGNS.value
        )
        try:
            self.scenario = DetectionCode(configured)
        except ValueError:
            self.scenario = DetectionCode.POSSIBLE_POSTURAL_SIGNS
        self.delay_seconds = delay_seconds

    async def analyze(self, posterior: bytes, lateral: bytes) -> ModelResponse:
        if not posterior or not lateral:
            return ModelResponse(
                status="retake",
                detection=DetectionCode.INCONCLUSIVE,
                detail="Se necesitan las dos vistas antes de analizar.",
                is_simulated=True,
            )

        await asyncio.sleep(self.delay_seconds)
        return ModelResponse(
            status="ok",
            detection=self.scenario,
            detail="Respuesta generada por el servicio local de demostración.",
            is_simulated=True,
            annotated_image=create_simulated_annotation(posterior),
        )


def adapt_single_model_response(
    text: str, annotated_image: bytes | None = None
) -> ModelResponse:
    """Adapta la única respuesta textual de un modelo al contrato de la app.

    Si el modelo del equipo ya devuelve uno de los códigos documentados, se usa
    directamente. Para texto libre se aplican reglas conservadoras y, ante duda,
    se devuelve inconclusive.
    """

    raw = (text or "").strip()
    if not raw:
        return ModelResponse(
            "retake",
            DetectionCode.INCONCLUSIVE,
            "Respuesta vacía.",
            annotated_image=annotated_image,
        )

    try:
        return ModelResponse(
            "ok",
            DetectionCode(raw),
            raw,
            annotated_image=annotated_image,
        )
    except ValueError:
        pass

    normalized = "".join(
        character
        for character in unicodedata.normalize("NFD", raw.lower())
        if unicodedata.category(character) != "Mn"
    )

    if "asimetr" in normalized or "posibles signos" in normalized:
        code = DetectionCode.POSSIBLE_POSTURAL_SIGNS
        status = "ok"
    elif "sin signos" in normalized or "no se observaron" in normalized or "normal" in normalized:
        code = DetectionCode.NO_EVIDENT_SIGNS
        status = "ok"
    else:
        code = DetectionCode.INCONCLUSIVE
        status = "retake"

    return ModelResponse(
        status=status,
        detection=code,
        detail=raw,
        annotated_image=annotated_image,
    )


def present_model_response(response: ModelResponse) -> ResultPresentation:
    """Convierte una detección única en mensajes claros y accionables."""

    if response.detection is DetectionCode.POSSIBLE_POSTURAL_SIGNS:
        return ResultPresentation(
            tone="attention",
            eyebrow="ORIENTACIÓN PREVENTIVA",
            title="Se observaron posibles señales posturales",
            summary=(
                "Se identificaron posibles signos de asimetría postural. "
                "Se recomienda realizar una evaluación con un profesional de la salud."
            ),
            explanation=(
                "Este resultado sirve para orientar el siguiente paso. No confirma una "
                "enfermedad ni identifica por sí solo la causa de una asimetría."
            ),
            recommendation=(
                "Comparta sus inquietudes y, si lo considera conveniente, estas imágenes "
                "con un profesional de la salud capacitado."
            ),
            reviewed_items=(
                "Vista posterior preparada",
                "Vista lateral preparada",
                "Resultado preventivo generado",
            ),
            disclaimer=(
                "Este prototipo educativo utiliza una respuesta simulada. No ofrece "
                "ningún diagnóstico médico."
            ),
        )

    if response.detection is DetectionCode.NO_EVIDENT_SIGNS:
        return ResultPresentation(
            tone="calm",
            eyebrow="ORIENTACIÓN PREVENTIVA",
            title="No se observaron señales evidentes",
            summary=(
                "No se observaron señales visuales evidentes en estas imágenes. "
                "Esto no descarta un problema de espalda."
            ),
            explanation=(
                "La postura puede variar y una fotografía no sustituye una evaluación "
                "clínica ni estudios indicados por un profesional."
            ),
            recommendation=(
                "Si existe dolor, preocupación o un cambio visible de postura, consulte "
                "a un profesional de la salud aunque este resultado sea orientativo."
            ),
            reviewed_items=(
                "Vista posterior preparada",
                "Vista lateral preparada",
                "Resultado preventivo generado",
            ),
            disclaimer=(
                "Este prototipo educativo utiliza una respuesta simulada. No ofrece "
                "ningún diagnóstico médico."
            ),
        )

    return ResultPresentation(
        tone="retry",
        eyebrow="ANÁLISIS NO CONCLUYENTE",
        title="No fue posible generar una orientación",
        summary=(
            "No se logró obtener una respuesta confiable con las imágenes proporcionadas."
        ),
        explanation=(
            "Revise la iluminación, el enfoque y el encuadre de ambas vistas antes de "
            "intentarlo nuevamente."
        ),
        recommendation="Vuelva a la revisión y reemplace la imagen que necesite mejorar.",
        reviewed_items=(
            "Vista posterior recibida",
            "Vista lateral recibida",
            "Orientación no generada",
        ),
        disclaimer=(
            "No se generó ninguna conclusión médica. Las imágenes permanecieron en el equipo."
        ),
    )
