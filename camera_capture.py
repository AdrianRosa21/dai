"""Captura local de cámara mediante OpenCV.

Flet 0.86 no incluye un control de cámara de escritorio. Esta ventana nativa
mantiene los fotogramas en memoria y devuelve únicamente la foto seleccionada.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

import cv2


DEFAULT_COUNTDOWN_SECONDS = 5


@dataclass(frozen=True)
class CameraCaptureResult:
    success: bool
    image_bytes: bytes | None = None
    error: str = ""


def countdown_seconds_remaining(
    started_at: float,
    duration_seconds: int = DEFAULT_COUNTDOWN_SECONDS,
    current_time: float | None = None,
) -> int:
    """Devuelve los segundos visibles de una cuenta regresiva."""

    now = time.monotonic() if current_time is None else current_time
    elapsed = max(0.0, now - started_at)
    return max(0, math.ceil(duration_seconds - elapsed))


def _encode_capture(frame) -> CameraCaptureResult:
    encoded, buffer = cv2.imencode(
        ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 93]
    )
    if not encoded:
        return CameraCaptureResult(
            success=False,
            error="No se pudo preparar la foto capturada.",
        )
    return CameraCaptureResult(success=True, image_bytes=buffer.tobytes())


def _open_available_camera() -> cv2.VideoCapture | None:
    backends = [
        getattr(cv2, "CAP_MSMF", cv2.CAP_ANY),
        getattr(cv2, "CAP_DSHOW", cv2.CAP_ANY),
        cv2.CAP_ANY,
    ]

    attempted: set[tuple[int, int]] = set()
    for camera_index in (0, 1, 2):
        for backend in backends:
            key = (camera_index, int(backend))
            if key in attempted:
                continue
            attempted.add(key)
            capture = cv2.VideoCapture(camera_index, backend)
            if capture.isOpened():
                capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                for _ in range(8):
                    capture.read()
                return capture
            capture.release()
    return None


def capture_photo(
    view_label: str, countdown_seconds: int = DEFAULT_COUNTDOWN_SECONDS
) -> CameraCaptureResult:
    """Abre la cámara y toma la foto automáticamente al finalizar la cuenta."""

    if countdown_seconds < 0:
        raise ValueError("La cuenta regresiva no puede ser negativa.")

    capture: cv2.VideoCapture | None = None
    window_name = "PosturaIA - Camara local"

    try:
        capture = _open_available_camera()
        if capture is None:
            return CameraCaptureResult(
                success=False,
                error=(
                    "No se encontró una cámara disponible. Verifique la conexión y los "
                    "permisos de cámara de Windows."
                ),
            )

        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(window_name, 960, 640)
        failed_reads = 0
        countdown_started: float | None = None

        while True:
            ok, frame = capture.read()
            if not ok or frame is None:
                failed_reads += 1
                if failed_reads > 45:
                    return CameraCaptureResult(
                        success=False,
                        error="La cámara se abrió, pero no fue posible leer la imagen.",
                    )
                continue

            failed_reads = 0
            raw_frame = frame.copy()
            preview = cv2.flip(raw_frame, 1)
            if countdown_started is None:
                countdown_started = time.monotonic()
            remaining = countdown_seconds_remaining(
                countdown_started,
                duration_seconds=countdown_seconds,
            )

            overlay = preview.copy()
            cv2.rectangle(overlay, (0, 0), (preview.shape[1], 128), (9, 30, 51), -1)
            cv2.addWeighted(overlay, 0.88, preview, 0.12, 0, preview)
            cv2.putText(
                preview,
                f"PosturaIA | {view_label}",
                (28, 42),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.85,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                preview,
                f"Captura automatica en {remaining} s - pongase en posicion",
                (28, 82),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.63,
                (178, 243, 226),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                preview,
                "ESPACIO/ENTER: capturar ahora     ESC: cancelar",
                (28, 112),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.53,
                (224, 236, 244),
                1,
                cv2.LINE_AA,
            )

            countdown_layer = preview.copy()
            center = (preview.shape[1] // 2, preview.shape[0] // 2)
            radius = max(58, min(preview.shape[0], preview.shape[1]) // 11)
            cv2.circle(countdown_layer, center, radius, (9, 30, 51), -1)
            cv2.addWeighted(countdown_layer, 0.70, preview, 0.30, 0, preview)
            number_text = str(remaining)
            number_scale = max(2.0, radius / 38)
            number_size, _ = cv2.getTextSize(
                number_text,
                cv2.FONT_HERSHEY_SIMPLEX,
                number_scale,
                5,
            )
            cv2.putText(
                preview,
                number_text,
                (
                    center[0] - number_size[0] // 2,
                    center[1] + number_size[1] // 2,
                ),
                cv2.FONT_HERSHEY_SIMPLEX,
                number_scale,
                (255, 255, 255),
                5,
                cv2.LINE_AA,
            )

            cv2.imshow(window_name, preview)
            key = cv2.waitKey(25) & 0xFF

            if key == 27:
                return CameraCaptureResult(success=False, error="")

            try:
                if cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
                    return CameraCaptureResult(success=False, error="")
            except cv2.error:
                return CameraCaptureResult(success=False, error="")

            if key in (13, 32):
                return _encode_capture(raw_frame)

            if time.monotonic() - countdown_started >= countdown_seconds:
                return _encode_capture(raw_frame)

    except cv2.error as error:
        return CameraCaptureResult(
            success=False,
            error=f"No fue posible iniciar la cámara local: {error}",
        )
    finally:
        if capture is not None:
            capture.release()
        try:
            cv2.destroyWindow(window_name)
        except cv2.error:
            pass
