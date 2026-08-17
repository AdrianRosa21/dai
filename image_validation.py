"""Validación técnica local de imágenes.

Este módulo no diagnostica ni intenta inferir una condición médica. Únicamente
comprueba que los bytes correspondan a una imagen utilizable por el futuro
modelo: formato, tamaño, resolución, iluminación, contraste y nitidez.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError

from models import ImageQuality, ImageValidationResult


MAX_FILE_SIZE = 15 * 1024 * 1024
MAX_PIXELS = 40_000_000
MIN_WIDTH = 400
MIN_HEIGHT = 400
SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def _preview_bytes(image: Image.Image) -> bytes:
    preview = image.copy()
    preview.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
    output = BytesIO()
    preview.save(output, format="JPEG", quality=88, optimize=True)
    return output.getvalue()


def _sharpness_score(gray: Image.Image) -> float:
    sample = gray.copy()
    sample.thumbnail((900, 900), Image.Resampling.BILINEAR)
    array = np.asarray(sample, dtype=np.uint8)
    return float(cv2.Laplacian(array, cv2.CV_64F).var())


def validate_image_bytes(data: bytes, filename: str = "imagen") -> ImageValidationResult:
    """Valida bytes de una imagen sin transmitirlos ni guardarlos."""

    if not data:
        return ImageValidationResult(
            accepted=False,
            message="Imagen no aceptada.",
            reasons=("El archivo está vacío o no pudo leerse.",),
        )

    if len(data) > MAX_FILE_SIZE:
        return ImageValidationResult(
            accepted=False,
            message="Imagen no aceptada.",
            reasons=("El archivo supera el límite de 15 MB.",),
        )

    try:
        with Image.open(BytesIO(data)) as probe:
            detected_format = (probe.format or "").upper()
            width, height = probe.size
            if width * height > MAX_PIXELS:
                return ImageValidationResult(
                    accepted=False,
                    message="Imagen no aceptada.",
                    reasons=("La imagen es demasiado grande para procesarla de forma segura.",),
                )
            probe.verify()

        if detected_format not in SUPPORTED_FORMATS:
            return ImageValidationResult(
                accepted=False,
                message="Imagen no aceptada.",
                reasons=(
                    "El contenido no corresponde a un formato JPG, PNG o WEBP compatible.",
                ),
            )

        with Image.open(BytesIO(data)) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
            image.load()

        width, height = image.size
        reasons: list[str] = []
        warnings: list[str] = []

        if width < MIN_WIDTH or height < MIN_HEIGHT:
            reasons.append(
                f"La resolución es demasiado baja ({width} x {height} px). "
                f"Use al menos {MIN_WIDTH} x {MIN_HEIGHT} px."
            )

        gray = image.convert("L")
        metric_sample = gray.copy()
        metric_sample.thumbnail((700, 700), Image.Resampling.BILINEAR)
        statistics = ImageStat.Stat(metric_sample)
        brightness = float(statistics.mean[0])
        contrast = float(statistics.stddev[0])
        sharpness = _sharpness_score(gray)

        if brightness < 20:
            reasons.append("La imagen está demasiado oscura; aumente la iluminación.")
        elif brightness > 242:
            reasons.append("La imagen está sobreexpuesta; evite luz directa o reflejos.")

        if contrast < 7:
            reasons.append(
                "No hay suficiente detalle visual para reconocer la imagen; use un fondo distinto."
            )

        if sharpness < 10:
            reasons.append("La imagen está muy borrosa; mantenga la cámara quieta y repita la foto.")
        elif sharpness < 38:
            warnings.append("La nitidez es aceptable, pero una foto más enfocada puede ayudar.")

        orientation = "Vertical" if height >= width else "Horizontal"
        if orientation == "Horizontal":
            warnings.append("Se recomienda una foto vertical para incluir mejor el cuerpo.")

        lighting_label = "Adecuada" if 45 <= brightness <= 220 else "Aceptable"
        sharpness_label = "Adecuada" if sharpness >= 38 else "Aceptable"
        overall = "Buena" if not warnings and not reasons else "Aceptable"

        quality = ImageQuality(
            width=width,
            height=height,
            file_size_bytes=len(data),
            image_format=detected_format,
            lighting=lighting_label,
            sharpness=sharpness_label,
            orientation=orientation,
            overall=overall,
        )

        if reasons:
            return ImageValidationResult(
                accepted=False,
                message="No se pudo reconocer la imagen por problemas técnicos.",
                quality=quality,
                reasons=tuple(reasons),
                warnings=tuple(warnings),
            )

        return ImageValidationResult(
            accepted=True,
            message="Imagen reconocida localmente y lista para el análisis.",
            preview_bytes=_preview_bytes(image),
            quality=quality,
            warnings=tuple(warnings),
        )

    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        suffix = Path(filename).suffix.lower()
        format_hint = (
            " Aunque tenga extensión de imagen, su contenido no pudo decodificarse."
            if suffix in {".jpg", ".jpeg", ".png", ".webp"}
            else ""
        )
        return ImageValidationResult(
            accepted=False,
            message="Imagen no aceptada.",
            reasons=(f"El archivo no contiene una imagen válida.{format_hint}",),
        )
