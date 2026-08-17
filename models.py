"""Modelos de datos compartidos por la interfaz y los servicios."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ViewKind(str, Enum):
    POSTERIOR = "posterior"
    LATERAL = "lateral"

    @property
    def title(self) -> str:
        return "Vista posterior" if self is ViewKind.POSTERIOR else "Vista lateral"

    @property
    def short_title(self) -> str:
        return "Espalda" if self is ViewKind.POSTERIOR else "Perfil"


@dataclass(frozen=True)
class ImageQuality:
    width: int
    height: int
    file_size_bytes: int
    image_format: str
    lighting: str
    sharpness: str
    orientation: str
    overall: str

    @property
    def resolution_text(self) -> str:
        return f"{self.width} x {self.height} px"


@dataclass(frozen=True)
class ImageValidationResult:
    accepted: bool
    message: str
    preview_bytes: bytes | None = None
    quality: ImageQuality | None = None
    reasons: tuple[str, ...] = field(default_factory=tuple)
    warnings: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SelectedImage:
    view: ViewKind
    name: str
    source: str
    image_bytes: bytes
    preview_bytes: bytes
    quality: ImageQuality
    warnings: tuple[str, ...] = field(default_factory=tuple)
