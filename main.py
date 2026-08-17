"""PosturaIA: prototipo educativo de evaluación preventiva de postura."""

from __future__ import annotations

import asyncio
from pathlib import Path

import flet as ft

from analysis_service import (
    ModelResponse,
    ResultPresentation,
    create_analysis_service,
    present_model_response,
)
from camera_capture import DEFAULT_COUNTDOWN_SECONDS, capture_photo
from image_validation import validate_image_bytes
from models import ImageValidationResult, SelectedImage, ViewKind


NAVY = "#0B1F33"
NAVY_SOFT = "#173B59"
TEAL = "#0EA88A"
TEAL_LIGHT = "#DDF7F0"
BLUE = "#1769AA"
BLUE_LIGHT = "#EAF4FC"
BACKGROUND = "#F3F7FA"
SURFACE = "#FFFFFF"
TEXT = "#142536"
MUTED = "#5E7080"
BORDER = "#D9E3EA"
SUCCESS = "#087A5B"
SUCCESS_LIGHT = "#E4F6F0"
AMBER = "#A76408"
AMBER_LIGHT = "#FFF4DA"
DANGER = "#BB2E2E"
DANGER_LIGHT = "#FDECEC"


def button_style(horizontal: int = 22, vertical: int = 15) -> ft.ButtonStyle:
    return ft.ButtonStyle(
        shape=ft.RoundedRectangleBorder(radius=12),
        padding=ft.Padding.symmetric(horizontal=horizontal, vertical=vertical),
    )


class PostureApp:
    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.file_picker = ft.FilePicker()
        self.page.services.append(self.file_picker)
        self.analyzer = create_analysis_service()

        self.screen = "welcome"
        self.consent = False
        self.images: dict[ViewKind, SelectedImage] = {}
        self.validation_errors: dict[ViewKind, ImageValidationResult] = {}
        self.busy_view: ViewKind | None = None
        self.model_response: ModelResponse | None = None
        self.presentation: ResultPresentation | None = None

    def start(self) -> None:
        self.render()

    @property
    def simulation_mode(self) -> bool:
        return bool(getattr(self.analyzer, "is_simulated", False))

    def render(self) -> None:
        self.page.clean()
        content = self._screen_content()
        controls: list[ft.Control] = [self._header()]

        if self.screen != "welcome":
            controls.append(self._stepper())

        controls.extend(
            [
                ft.Container(
                    content=content,
                    width=1120,
                    padding=ft.Padding.only(left=22, top=24, right=22, bottom=28),
                ),
                self._footer(),
            ]
        )

        self.page.add(
            ft.SafeArea(
                ft.Column(
                    controls=[
                        controls[0],
                        *[
                            ft.Row(
                                controls=[control],
                                alignment=ft.MainAxisAlignment.CENTER,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                            )
                            if index > 0
                            else control
                            for index, control in enumerate(controls[1:], start=1)
                        ],
                    ],
                    spacing=0,
                    scroll=ft.ScrollMode.AUTO,
                    expand=True,
                ),
                expand=True,
            )
        )

    def _screen_content(self) -> ft.Control:
        if self.screen == "welcome":
            return self._welcome_screen()
        if self.screen == "prepare":
            return self._prepare_screen()
        if self.screen == "posterior":
            return self._capture_screen(ViewKind.POSTERIOR)
        if self.screen == "lateral":
            return self._capture_screen(ViewKind.LATERAL)
        if self.screen == "review":
            return self._review_screen()
        if self.screen == "analyzing":
            return self._analyzing_screen()
        if self.screen == "result":
            return self._result_screen()
        return self._welcome_screen()

    def _header(self) -> ft.Control:
        logo = ft.Container(
            width=44,
            height=44,
            border_radius=14,
            bgcolor=TEAL,
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(
                ft.Icons.ACCESSIBILITY_NEW_ROUNDED,
                color=ft.Colors.WHITE,
                size=27,
                semantics_label="Logotipo PosturaIA",
            ),
        )

        return ft.Container(
            bgcolor=NAVY,
            padding=ft.Padding.symmetric(horizontal=30, vertical=16),
            content=ft.Row(
                controls=[
                    ft.Row(
                        controls=[
                            logo,
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        "PosturaIA",
                                        size=22,
                                        weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.WHITE,
                                    ),
                                    ft.Text(
                                        "Orientación preventiva de postura",
                                        size=12,
                                        color="#BFD0DC",
                                    ),
                                ],
                                spacing=0,
                                tight=True,
                            ),
                        ],
                        spacing=12,
                        tight=True,
                    ),
                    ft.Row(
                        controls=[
                            self._pill(
                                "PROTOTIPO SIMULADO"
                                if self.simulation_mode
                                else "MODELO IA LOCAL",
                                ft.Icons.AUTO_AWESOME_ROUNDED
                                if self.simulation_mode
                                else ft.Icons.PSYCHOLOGY_ROUNDED,
                                "#153B54",
                                "#BCEEE3",
                            ),
                            self._pill(
                                "PROCESAMIENTO LOCAL",
                                ft.Icons.LOCK_ROUNDED,
                                "#153B54",
                                "#D7E8F4",
                            ),
                        ],
                        spacing=8,
                        wrap=True,
                        alignment=ft.MainAxisAlignment.END,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    def _footer(self) -> ft.Control:
        return ft.Container(
            padding=ft.Padding.only(left=22, top=12, right=22, bottom=24),
            content=ft.Row(
                controls=[
                    ft.Text(
                        "Proyecto DAI 2026 · Interfaz Flet por Rodrigo Rosa",
                        size=12,
                        color=MUTED,
                    ),
                    ft.Text(
                        "Las imágenes no se envían",
                        size=12,
                        color=SUCCESS,
                        weight=ft.FontWeight.W_600,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                wrap=True,
            ),
        )

    def _stepper(self) -> ft.Control:
        active_by_screen = {
            "prepare": 0,
            "posterior": 1,
            "lateral": 1,
            "review": 2,
            "analyzing": 2,
            "result": 3,
        }
        active = active_by_screen.get(self.screen, 0)
        labels = (
            ("Preparación", "Privacidad e indicaciones"),
            ("Fotografías", "Posterior y lateral"),
            ("Revisión", "Calidad técnica"),
            ("Resultado", "Orientación preventiva"),
        )
        items: list[ft.Control] = []

        for index, (title, subtitle) in enumerate(labels):
            completed = index < active
            current = index == active
            circle_color = SUCCESS if completed else (BLUE if current else "#E8EEF2")
            circle_text_color = ft.Colors.WHITE if completed or current else MUTED
            circle_content: ft.Control = (
                ft.Icon(ft.Icons.CHECK_ROUNDED, size=17, color=ft.Colors.WHITE)
                if completed
                else ft.Text(
                    str(index + 1),
                    size=13,
                    color=circle_text_color,
                    weight=ft.FontWeight.BOLD,
                )
            )
            items.append(
                ft.Container(
                    col={"sm": 3},
                    padding=ft.Padding.symmetric(horizontal=10, vertical=12),
                    content=ft.Row(
                        controls=[
                            ft.Container(
                                width=34,
                                height=34,
                                border_radius=17,
                                bgcolor=circle_color,
                                alignment=ft.Alignment.CENTER,
                                content=circle_content,
                            ),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        title,
                                        size=13,
                                        weight=ft.FontWeight.W_600,
                                        color=TEXT if current or completed else MUTED,
                                    ),
                                    ft.Text(
                                        subtitle,
                                        size=10,
                                        color=MUTED,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                ],
                                spacing=1,
                                expand=True,
                            ),
                        ],
                        spacing=10,
                    ),
                )
            )

        return ft.Container(
            width=1120,
            margin=ft.Margin.only(left=22, top=18, right=22),
            bgcolor=SURFACE,
            border=ft.Border.all(1, BORDER),
            border_radius=18,
            content=ft.ResponsiveRow(controls=items, spacing=0, run_spacing=0),
        )

    def _welcome_screen(self) -> ft.Control:
        def begin(_: ft.Event[ft.Control]) -> None:
            self.screen = "prepare"
            self.render()

        hero_text = ft.Column(
            col={"sm": 12, "md": 7},
            controls=[
                self._pill(
                    "EVALUACIÓN PREVENTIVA",
                    ft.Icons.SHIELD_OUTLINED,
                    TEAL_LIGHT,
                    SUCCESS,
                ),
                ft.Text(
                    "Tu postura,\nen dos vistas.",
                    size=56,
                    style=ft.TextStyle(height=1.02),
                    weight=ft.FontWeight.BOLD,
                    color=NAVY,
                ),
                ft.Text(
                    "Captura una foto posterior y otra lateral. La aplicación valida "
                    "la calidad de ambas imágenes y genera una orientación sencilla.",
                    size=18,
                    style=ft.TextStyle(height=1.45),
                    color=MUTED,
                ),
                ft.Row(
                    controls=[
                        self._feature_line(ft.Icons.PHOTO_CAMERA_OUTLINED, "Cámara o archivo"),
                        self._feature_line(ft.Icons.LOCK_OUTLINED, "Sin envíos"),
                        self._feature_line(ft.Icons.TASK_ALT_ROUNDED, "Flujo guiado"),
                    ],
                    spacing=18,
                    wrap=True,
                ),
                ft.FilledButton(
                    "Comenzar evaluación",
                    icon=ft.Icons.ARROW_FORWARD_ROUNDED,
                    bgcolor=NAVY,
                    color=ft.Colors.WHITE,
                    style=button_style(26, 17),
                    on_click=begin,
                ),
                ft.Container(
                    padding=16,
                    bgcolor=AMBER_LIGHT,
                    border_radius=14,
                    content=ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.INFO_OUTLINE_ROUNDED, color=AMBER, size=23),
                            ft.Text(
                                "No es una prueba diagnóstica y no sustituye una "
                                "evaluación profesional.",
                                size=13,
                                color="#68430B",
                                expand=True,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                ),
            ],
            spacing=22,
        )

        hero_visual = ft.Container(
            col={"sm": 12, "md": 5},
            padding=22,
            bgcolor="#EAF7F4",
            border_radius=24,
            content=ft.Column(
                controls=[
                    ft.Image(
                        src="welcome_visual.svg",
                        height=335,
                        fit=ft.BoxFit.CONTAIN,
                        semantics_label="Ilustración de una evaluación de postura",
                    ),
                    ft.ResponsiveRow(
                        controls=[
                            self._mini_stat(
                                "2 vistas", "Posterior + lateral", ft.Icons.VIEW_CAROUSEL_OUTLINED
                            ),
                            self._mini_stat(
                                "Local", "Privacidad primero", ft.Icons.SECURITY_ROUNDED
                            ),
                        ],
                        spacing=10,
                    ),
                ],
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        return ft.Container(
            bgcolor=SURFACE,
            border_radius=28,
            border=ft.Border.all(1, BORDER),
            shadow=ft.BoxShadow(
                blur_radius=28,
                spread_radius=0,
                color="#140B1F33",
                offset=ft.Offset(0, 7),
            ),
            padding=ft.Padding.all(34),
            content=ft.ResponsiveRow(
                controls=[hero_text, hero_visual],
                spacing=30,
                run_spacing=28,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    def _prepare_screen(self) -> ft.Control:
        continue_button = ft.FilledButton(
            "Continuar a las fotografías",
            icon=ft.Icons.ARROW_FORWARD_ROUNDED,
            bgcolor=NAVY,
            color=ft.Colors.WHITE,
            style=button_style(),
            disabled=not self.consent,
        )

        def consent_changed(event: ft.Event[ft.Checkbox]) -> None:
            self.consent = bool(event.control.value)
            continue_button.disabled = not self.consent
            continue_button.update()

        def continue_flow(_: ft.Event[ft.Control]) -> None:
            if self.consent:
                self.screen = "posterior"
                self.render()

        def go_back(_: ft.Event[ft.Control]) -> None:
            self.screen = "welcome"
            self.render()

        continue_button.on_click = continue_flow

        preparation_cards = ft.ResponsiveRow(
            controls=[
                self._instruction_card(
                    ft.Icons.LIGHT_MODE_ROUNDED,
                    "Buena iluminación",
                    "Evite sombras fuertes, contraluz y reflejos sobre la persona.",
                    1,
                ),
                self._instruction_card(
                    ft.Icons.CENTER_FOCUS_STRONG_ROUNDED,
                    "Cuerpo visible",
                    "Use fondo despejado y deje visibles hombros, tronco y cadera.",
                    2,
                ),
                self._instruction_card(
                    ft.Icons.ACCESSIBILITY_NEW_ROUNDED,
                    "Postura natural",
                    "Mantenga los pies apoyados y no fuerce la posición del cuerpo.",
                    3,
                ),
            ],
            spacing=14,
            run_spacing=14,
        )

        return self._surface_card(
            ft.Column(
                controls=[
                    self._title_block(
                        "Antes de comenzar",
                        "Prepare el espacio para que las dos fotografías sean claras y útiles.",
                    ),
                    preparation_cards,
                    ft.Container(
                        padding=20,
                        bgcolor=TEAL_LIGHT,
                        border_radius=16,
                        content=ft.Row(
                            controls=[
                                ft.Container(
                                    width=46,
                                    height=46,
                                    border_radius=14,
                                    bgcolor=ft.Colors.WHITE,
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Icon(
                                        ft.Icons.LOCK_ROUNDED, color=SUCCESS, size=25
                                    ),
                                ),
                                ft.Column(
                                    controls=[
                                        ft.Text(
                                            "Privacidad por diseño",
                                            size=16,
                                            weight=ft.FontWeight.BOLD,
                                            color=TEXT,
                                        ),
                                        ft.Text(
                                            "Las imágenes se leen y validan en este equipo. "
                                            "La aplicación no las sube, no las comparte y no "
                                            "solicita datos personales.",
                                            size=13,
                                            style=ft.TextStyle(height=1.4),
                                            color=MUTED,
                                        ),
                                    ],
                                    spacing=4,
                                    expand=True,
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.START,
                        ),
                    ),
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=16, vertical=10),
                        border=ft.Border.all(1, BORDER),
                        border_radius=14,
                        content=ft.Checkbox(
                            label=(
                                "Comprendo que esta herramienta es educativa, usa un "
                                "resultado simulado y no ofrece un diagnóstico médico."
                                if self.simulation_mode
                                else "Comprendo que los modelos son experimentales, pueden "
                                "equivocarse y no ofrecen un diagnóstico médico."
                            ),
                            value=self.consent,
                            active_color=TEAL,
                            on_change=consent_changed,
                        ),
                    ),
                    ft.Row(
                        controls=[
                            ft.TextButton(
                                "Volver",
                                icon=ft.Icons.ARROW_BACK_ROUNDED,
                                on_click=go_back,
                                style=button_style(),
                            ),
                            continue_button,
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                ],
                spacing=22,
            )
        )

    def _capture_screen(self, view: ViewKind) -> ft.Control:
        selected = self.images.get(view)
        error = self.validation_errors.get(view)
        busy = self.busy_view is view

        async def upload_handler(_: ft.Event[ft.Control]) -> None:
            await self._pick_image(view)

        async def camera_handler(_: ft.Event[ft.Control]) -> None:
            await self._take_photo(view)

        def remove_handler(_: ft.Event[ft.Control]) -> None:
            self.images.pop(view, None)
            self.validation_errors.pop(view, None)
            self.render()

        def go_back(_: ft.Event[ft.Control]) -> None:
            self.screen = "prepare" if view is ViewKind.POSTERIOR else "posterior"
            self.render()

        def go_next(_: ft.Event[ft.Control]) -> None:
            if view not in self.images:
                return
            self.screen = "lateral" if view is ViewKind.POSTERIOR else "review"
            self.render()

        preview: ft.Control
        if selected:
            preview = ft.Stack(
                controls=[
                    ft.Image(
                        src=selected.preview_bytes,
                        width=600,
                        height=420,
                        fit=ft.BoxFit.COVER,
                        border_radius=18,
                        semantics_label=f"Previsualización de {view.title.lower()}",
                    ),
                    ft.Container(
                        top=16,
                        right=16,
                        bgcolor="#E8FFFFFF",
                        border_radius=12,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=7),
                        content=ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color=SUCCESS, size=18),
                                ft.Text(
                                    "Imagen reconocida",
                                    size=12,
                                    color=SUCCESS,
                                    weight=ft.FontWeight.BOLD,
                                ),
                            ],
                            spacing=6,
                            tight=True,
                        ),
                    ),
                ],
                width=600,
                height=420,
            )
        else:
            guide_asset = (
                "back_guide.svg" if view is ViewKind.POSTERIOR else "profile_guide.svg"
            )
            preview = ft.Container(
                height=420,
                bgcolor="#F7FAFC",
                border_radius=18,
                border=ft.Border.all(1, BORDER),
                alignment=ft.Alignment.CENTER,
                content=ft.Column(
                    controls=[
                        ft.Image(
                            src=guide_asset,
                            height=260,
                            fit=ft.BoxFit.CONTAIN,
                            semantics_label=f"Guía para {view.title.lower()}",
                        ),
                        ft.Text(
                            f"Añada la {view.title.lower()}",
                            size=16,
                            weight=ft.FontWeight.W_600,
                            color=NAVY,
                        ),
                        ft.Text(
                            "Puede elegir un archivo o usar la cámara del equipo.",
                            size=12,
                            color=MUTED,
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                    spacing=8,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
            )

        state_controls: list[ft.Control] = []
        if busy:
            state_controls.append(
                ft.Container(
                    padding=14,
                    bgcolor=BLUE_LIGHT,
                    border_radius=12,
                    content=ft.Row(
                        controls=[
                            ft.ProgressRing(width=22, height=22, stroke_width=3, color=BLUE),
                            ft.Text(
                                "Validando la imagen de forma local…",
                                size=13,
                                color=BLUE,
                                weight=ft.FontWeight.W_600,
                            ),
                        ],
                    ),
                )
            )

        if error and not busy:
            reason_controls = [
                ft.Text(
                    f"• {reason}",
                    size=12,
                    color="#762020",
                    style=ft.TextStyle(height=1.35),
                )
                for reason in error.reasons
            ]
            if selected:
                reason_controls.append(
                    ft.Text(
                        "La imagen válida anterior se conserva.",
                        size=12,
                        color="#762020",
                        italic=True,
                    )
                )
            state_controls.append(
                ft.Container(
                    padding=16,
                    bgcolor=DANGER_LIGHT,
                    border_radius=12,
                    content=ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.ERROR_OUTLINE_ROUNDED, color=DANGER, size=24),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        error.message,
                                        size=14,
                                        weight=ft.FontWeight.BOLD,
                                        color=DANGER,
                                    ),
                                    *reason_controls,
                                ],
                                spacing=4,
                                expand=True,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                )
            )

        if selected and not busy:
            quality = selected.quality
            state_controls.append(
                ft.Container(
                    padding=16,
                    bgcolor=SUCCESS_LIGHT,
                    border_radius=12,
                    content=ft.Column(
                        controls=[
                            ft.Row(
                                controls=[
                                    ft.Icon(
                                        ft.Icons.CHECK_CIRCLE_ROUNDED,
                                        color=SUCCESS,
                                        size=23,
                                    ),
                                    ft.Column(
                                        controls=[
                                            ft.Text(
                                                "Imagen reconocida y lista",
                                                size=14,
                                                weight=ft.FontWeight.BOLD,
                                                color=SUCCESS,
                                            ),
                                            ft.Text(
                                                f"{selected.source} · {selected.name}",
                                                size=11,
                                                color=MUTED,
                                                max_lines=1,
                                                overflow=ft.TextOverflow.ELLIPSIS,
                                            ),
                                        ],
                                        spacing=1,
                                        expand=True,
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                        icon_color=DANGER,
                                        tooltip="Eliminar imagen",
                                        on_click=remove_handler,
                                    ),
                                ]
                            ),
                            ft.ResponsiveRow(
                                controls=[
                                    self._quality_metric(
                                        "Resolución",
                                        quality.resolution_text,
                                        ft.Icons.HIGH_QUALITY_OUTLINED,
                                    ),
                                    self._quality_metric(
                                        "Iluminación",
                                        quality.lighting,
                                        ft.Icons.LIGHT_MODE_OUTLINED,
                                    ),
                                    self._quality_metric(
                                        "Nitidez",
                                        quality.sharpness,
                                        ft.Icons.CENTER_FOCUS_STRONG_OUTLINED,
                                    ),
                                ],
                                spacing=8,
                                run_spacing=8,
                            ),
                            *[
                                ft.Text(
                                    f"Nota: {warning}",
                                    size=11,
                                    color=AMBER,
                                    italic=True,
                                )
                                for warning in selected.warnings
                            ],
                        ],
                        spacing=10,
                    ),
                )
            )

        capture_panel = ft.Container(
            col={"sm": 12, "md": 7},
            content=ft.Column(
                controls=[
                    preview,
                    *state_controls,
                    ft.ResponsiveRow(
                        controls=[
                            ft.FilledButton(
                                "Reemplazar archivo" if selected else "Subir imagen",
                                icon=ft.Icons.UPLOAD_FILE_ROUNDED,
                                bgcolor=NAVY,
                                color=ft.Colors.WHITE,
                                style=button_style(),
                                on_click=upload_handler,
                                disabled=busy,
                                col={"sm": 6},
                            ),
                            ft.OutlinedButton(
                                "Tomar otra foto" if selected else "Usar cámara",
                                icon=ft.Icons.PHOTO_CAMERA_OUTLINED,
                                style=button_style(),
                                on_click=camera_handler,
                                disabled=busy,
                                col={"sm": 6},
                            ),
                        ],
                        spacing=10,
                        run_spacing=10,
                    ),
                ],
                spacing=14,
            ),
        )

        instructions = self._capture_instructions(view)
        side_panel = ft.Container(
            col={"sm": 12, "md": 5},
            padding=22,
            bgcolor="#F8FBFD",
            border=ft.Border.all(1, BORDER),
            border_radius=18,
            content=instructions,
        )

        step_number = "1 de 2" if view is ViewKind.POSTERIOR else "2 de 2"
        return self._surface_card(
            ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            self._title_block(
                                view.title,
                                (
                                    "Fotografíe la espalda de forma recta y centrada."
                                    if view is ViewKind.POSTERIOR
                                    else "Fotografíe el perfil izquierdo, de pie y sin girar el tronco."
                                ),
                            ),
                            self._pill(
                                step_number,
                                ft.Icons.PHOTO_LIBRARY_OUTLINED,
                                BLUE_LIGHT,
                                BLUE,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    ft.ResponsiveRow(
                        controls=[capture_panel, side_panel],
                        spacing=18,
                        run_spacing=18,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    ft.Row(
                        controls=[
                            ft.TextButton(
                                "Volver",
                                icon=ft.Icons.ARROW_BACK_ROUNDED,
                                on_click=go_back,
                                style=button_style(),
                            ),
                            ft.FilledButton(
                                "Continuar" if view is ViewKind.POSTERIOR else "Revisar fotografías",
                                icon=ft.Icons.ARROW_FORWARD_ROUNDED,
                                bgcolor=TEAL,
                                color=ft.Colors.WHITE,
                                style=button_style(),
                                on_click=go_next,
                                disabled=selected is None or busy,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                ],
                spacing=22,
            )
        )

    def _capture_instructions(self, view: ViewKind) -> ft.Control:
        if view is ViewKind.POSTERIOR:
            bullets = (
                "Coloque la cámara a la altura media del tronco.",
                "Incluya hombros, espalda, cintura y cadera.",
                "Mantenga ambos brazos relajados a los lados.",
                "Asegúrese de que aparezca una sola persona.",
                "Use un fondo liso y evite prendas muy holgadas.",
            )
            note = (
                "En el análisis, MediaPipe comprobará los puntos de hombros y caderas "
                "antes de ejecutar el modelo posterior."
                if not self.simulation_mode
                else "En modo demostración solo se valida la calidad técnica de la imagen."
            )
        else:
            bullets = (
                "Use el perfil izquierdo, que corresponde al entrenamiento del modelo.",
                "Mire al frente y mantenga la postura natural.",
                "Incluya cabeza, hombros, tronco, cadera y rodillas.",
                "Asegúrese de que aparezca una sola persona.",
                "No incline ni gire el cuerpo hacia la cámara.",
            )
            note = (
                "El modelo local usa puntos de oreja, hombro, cadera y rodilla para "
                "comparar características generales de la postura."
                if not self.simulation_mode
                else "La vista lateral completa el flujo de demostración."
            )

        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Container(
                            width=40,
                            height=40,
                            border_radius=12,
                            bgcolor=TEAL_LIGHT,
                            alignment=ft.Alignment.CENTER,
                            content=ft.Icon(
                                ft.Icons.TIPS_AND_UPDATES_OUTLINED, color=SUCCESS, size=23
                            ),
                        ),
                        ft.Text(
                            "Cómo tomar esta foto",
                            size=17,
                            weight=ft.FontWeight.BOLD,
                            color=NAVY,
                        ),
                    ]
                ),
                *[
                    self._numbered_line(index + 1, text)
                    for index, text in enumerate(bullets)
                ],
                ft.Divider(color=BORDER),
                ft.Container(
                    padding=14,
                    bgcolor=BLUE_LIGHT,
                    border_radius=12,
                    content=ft.Text(
                        note,
                        size=12,
                        style=ft.TextStyle(height=1.4),
                        color=NAVY_SOFT,
                    ),
                ),
                ft.Container(
                    padding=14,
                    bgcolor=AMBER_LIGHT,
                    border_radius=12,
                    content=ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.TIMER_OUTLINED, color=AMBER, size=21),
                            ft.Text(
                                "Cámara manos libres: al abrirla tendrá 5 segundos "
                                "para colocarse. La foto se tomará automáticamente.",
                                size=12,
                                style=ft.TextStyle(height=1.35),
                                color="#68430B",
                                expand=True,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                ),
                ft.Text(
                    "Formatos: JPG, PNG o WEBP · Máximo 15 MB",
                    size=11,
                    color=MUTED,
                ),
            ],
            spacing=13,
        )

    async def _pick_image(self, view: ViewKind) -> None:
        try:
            files = await self.file_picker.pick_files(
                dialog_title=f"Seleccionar {view.title.lower()}",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["jpg", "jpeg", "png", "webp"],
                allow_multiple=False,
                with_data=True,
            )
            if not files:
                return

            selected_file = files[0]
            raw_data = getattr(selected_file, "bytes", None)
            if raw_data is not None:
                raw_data = bytes(raw_data)
            elif selected_file.path:
                raw_data = await asyncio.to_thread(Path(selected_file.path).read_bytes)
            else:
                raise ValueError("El selector no devolvió datos legibles.")

            await self._validate_and_store(
                view=view,
                data=raw_data,
                name=selected_file.name,
                source="Archivo local",
            )
        except Exception as error:
            self.busy_view = None
            self.validation_errors[view] = ImageValidationResult(
                accepted=False,
                message="No se pudo abrir la imagen.",
                reasons=(str(error),),
            )
            self.render()

    async def _take_photo(self, view: ViewKind) -> None:
        self.busy_view = view
        self.validation_errors.pop(view, None)
        self.render()
        self._show_message(
            "La cámara tomará la foto automáticamente en 5 segundos. "
            "Espacio o Enter captura antes; Esc cancela.",
            BLUE,
        )

        result = await asyncio.to_thread(
            capture_photo,
            view.title,
            DEFAULT_COUNTDOWN_SECONDS,
        )
        if not result.success:
            self.busy_view = None
            if result.error:
                self.validation_errors[view] = ImageValidationResult(
                    accepted=False,
                    message="No se pudo obtener la fotografía.",
                    reasons=(result.error,),
                )
            self.render()
            return

        await self._validate_and_store(
            view=view,
            data=result.image_bytes or b"",
            name=f"{view.value}_camara.jpg",
            source="Cámara local",
        )

    async def _validate_and_store(
        self,
        view: ViewKind,
        data: bytes,
        name: str,
        source: str,
    ) -> None:
        self.busy_view = view
        self.validation_errors.pop(view, None)
        self.render()

        result = await asyncio.to_thread(validate_image_bytes, data, name)
        self.busy_view = None

        if result.accepted and result.preview_bytes and result.quality:
            self.images[view] = SelectedImage(
                view=view,
                name=name,
                source=source,
                image_bytes=data,
                preview_bytes=result.preview_bytes,
                quality=result.quality,
                warnings=result.warnings,
            )
            self.validation_errors.pop(view, None)
            self._show_message("Imagen reconocida localmente y lista.", SUCCESS)
        else:
            self.validation_errors[view] = result

        self.render()

    def _review_screen(self) -> ft.Control:
        posterior = self.images.get(ViewKind.POSTERIOR)
        lateral = self.images.get(ViewKind.LATERAL)
        ready = posterior is not None and lateral is not None

        def go_back(_: ft.Event[ft.Control]) -> None:
            self.screen = "lateral"
            self.render()

        async def analyze_handler(_: ft.Event[ft.Control]) -> None:
            await self._run_analysis()

        cards: list[ft.Control] = []
        for view, selected in (
            (ViewKind.POSTERIOR, posterior),
            (ViewKind.LATERAL, lateral),
        ):
            if selected is not None:
                cards.append(self._review_image_card(view, selected))

        return self._surface_card(
            ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            self._title_block(
                                "Revise las dos vistas",
                                "Confirme que ambas imágenes representan la vista solicitada.",
                            ),
                            self._pill(
                                f"{len(self.images)} de 2 listas",
                                ft.Icons.CHECKLIST_ROUNDED,
                                SUCCESS_LIGHT if ready else AMBER_LIGHT,
                                SUCCESS if ready else AMBER,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    ft.ResponsiveRow(
                        controls=cards,
                        spacing=16,
                        run_spacing=16,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    ft.Container(
                        padding=18,
                        bgcolor=BLUE_LIGHT,
                        border_radius=14,
                        content=ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.AUTO_AWESOME_ROUNDED, color=BLUE, size=25),
                                ft.Column(
                                    controls=[
                                        ft.Text(
                                            "Análisis de demostración"
                                            if self.simulation_mode
                                            else "Análisis con modelo local",
                                            size=14,
                                            weight=ft.FontWeight.BOLD,
                                            color=BLUE,
                                        ),
                                        ft.Text(
                                            (
                                                "El resultado se genera con un servicio simulado "
                                                "y determinista."
                                                if self.simulation_mode
                                                else "MediaPipe extraerá landmarks y los dos modelos "
                                                "Random Forest procesarán las vistas sin enviar las imágenes."
                                            ),
                                            size=12,
                                            style=ft.TextStyle(height=1.4),
                                            color=NAVY_SOFT,
                                        ),
                                    ],
                                    spacing=3,
                                    expand=True,
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.START,
                        ),
                    ),
                    ft.Row(
                        controls=[
                            ft.TextButton(
                                "Volver a las fotos",
                                icon=ft.Icons.ARROW_BACK_ROUNDED,
                                on_click=go_back,
                                style=button_style(),
                            ),
                            ft.FilledButton(
                                "Iniciar análisis simulado"
                                if self.simulation_mode
                                else "Analizar con IA local",
                                icon=ft.Icons.IMAGE_SEARCH_ROUNDED,
                                bgcolor=NAVY,
                                color=ft.Colors.WHITE,
                                style=button_style(24, 16),
                                on_click=analyze_handler,
                                disabled=not ready,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                ],
                spacing=22,
            )
        )

    def _review_image_card(
        self, view: ViewKind, selected: SelectedImage
    ) -> ft.Control:
        def edit(_: ft.Event[ft.Control]) -> None:
            self.screen = view.value
            self.render()

        return ft.Container(
            col={"sm": 12, "md": 6},
            padding=18,
            border=ft.Border.all(1, BORDER),
            border_radius=18,
            content=ft.Column(
                controls=[
                    ft.Stack(
                        controls=[
                            ft.Image(
                                src=selected.preview_bytes,
                                height=245,
                                fit=ft.BoxFit.COVER,
                                border_radius=14,
                                semantics_label=f"Miniatura de {view.title.lower()}",
                            ),
                            ft.Container(
                                top=12,
                                left=12,
                                bgcolor="#E8FFFFFF",
                                border_radius=10,
                                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                content=ft.Text(
                                    view.title,
                                    size=11,
                                    color=NAVY,
                                    weight=ft.FontWeight.BOLD,
                                ),
                            ),
                        ],
                        height=245,
                    ),
                    ft.Row(
                        controls=[
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        selected.name,
                                        size=14,
                                        color=TEXT,
                                        weight=ft.FontWeight.W_600,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        f"{selected.source} · Calidad {selected.quality.overall.lower()}",
                                        size=11,
                                        color=MUTED,
                                    ),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            ft.TextButton(
                                "Editar",
                                icon=ft.Icons.EDIT_OUTLINED,
                                on_click=edit,
                            ),
                        ],
                    ),
                    ft.Row(
                        controls=[
                            self._compact_check("Imagen válida"),
                            self._compact_check(selected.quality.resolution_text),
                        ],
                        spacing=8,
                        wrap=True,
                    ),
                ],
                spacing=12,
            ),
        )

    async def _run_analysis(self) -> None:
        posterior = self.images.get(ViewKind.POSTERIOR)
        lateral = self.images.get(ViewKind.LATERAL)
        if posterior is None or lateral is None:
            self._show_message("Se necesitan ambas fotografías.", DANGER)
            return

        self.screen = "analyzing"
        self.model_response = None
        self.presentation = None
        self.render()

        try:
            response = await self.analyzer.analyze(
                posterior=posterior.image_bytes,
                lateral=lateral.image_bytes,
            )
            self.model_response = response
            self.presentation = present_model_response(response)
            self.screen = "result"
        except Exception as error:
            self.screen = "review"
            self._show_message(
                f"El análisis no pudo completarse: {error}. No se generó una conclusión.",
                DANGER,
            )
        self.render()

    def _analyzing_screen(self) -> ft.Control:
        stages = (
            ("Fotografías verificadas", True),
            (
                "Preparando las dos vistas"
                if self.simulation_mode
                else "Extrayendo landmarks corporales",
                True,
            ),
            (
                "Generando orientación simulada"
                if self.simulation_mode
                else "Ejecutando los modelos locales",
                False,
            ),
        )
        return self._surface_card(
            ft.Column(
                controls=[
                    ft.Container(
                        width=92,
                        height=92,
                        border_radius=46,
                        bgcolor=TEAL_LIGHT,
                        alignment=ft.Alignment.CENTER,
                        content=ft.ProgressRing(
                            width=54,
                            height=54,
                            stroke_width=6,
                            color=TEAL,
                            bgcolor="#BFE9DE",
                        ),
                    ),
                    ft.Text(
                        "Preparando su orientación",
                        size=28,
                        weight=ft.FontWeight.BOLD,
                        color=NAVY,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Text(
                        "El prototipo está procesando las imágenes localmente. "
                        "No cierre la aplicación.",
                        size=14,
                        color=MUTED,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Container(
                        width=520,
                        padding=20,
                        bgcolor="#F8FBFD",
                        border=ft.Border.all(1, BORDER),
                        border_radius=16,
                        content=ft.Column(
                            controls=[
                                self._analysis_stage(text, done)
                                for text, done in stages
                            ],
                            spacing=14,
                        ),
                    ),
                    self._pill(
                        "MODO SIMULACIÓN"
                        if self.simulation_mode
                        else "MODELO IA LOCAL",
                        ft.Icons.AUTO_AWESOME_ROUNDED
                        if self.simulation_mode
                        else ft.Icons.PSYCHOLOGY_ROUNDED,
                        BLUE_LIGHT,
                        BLUE,
                    ),
                ],
                spacing=18,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=42,
        )

    def _result_screen(self) -> ft.Control:
        if self.presentation is None:
            self.screen = "review"
            return self._review_screen()

        presentation = self.presentation
        response = self.model_response
        is_demo = response is None or response.is_simulated
        tone = {
            "attention": (AMBER, AMBER_LIGHT, ft.Icons.MANAGE_SEARCH_ROUNDED),
            "calm": (SUCCESS, SUCCESS_LIGHT, ft.Icons.CHECK_CIRCLE_OUTLINED),
            "neutral": (BLUE, BLUE_LIGHT, ft.Icons.INFO_OUTLINE_ROUNDED),
            "retry": (BLUE, BLUE_LIGHT, ft.Icons.REFRESH_ROUNDED),
        }
        accent, light, icon = tone[presentation.tone]
        process_icon = {
            "attention": ft.Icons.MANAGE_SEARCH_ROUNDED,
            "calm": ft.Icons.CHECK_CIRCLE_ROUNDED,
            "neutral": ft.Icons.INFO_OUTLINE_ROUNDED,
            "retry": ft.Icons.INFO_OUTLINE_ROUNDED,
        }[presentation.tone]
        process_color = {
            "attention": AMBER,
            "calm": SUCCESS,
            "neutral": BLUE,
            "retry": BLUE,
        }[presentation.tone]

        def new_evaluation(_: ft.Event[ft.Control]) -> None:
            self.reset()

        def review_photos(_: ft.Event[ft.Control]) -> None:
            self.screen = "review"
            self.render()

        result_main = ft.Container(
            col={"sm": 12, "md": 8},
            padding=26,
            bgcolor=light,
            border_radius=20,
            content=ft.Column(
                controls=[
                    ft.Container(
                        width=58,
                        height=58,
                        border_radius=18,
                        bgcolor=ft.Colors.WHITE,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Icon(icon, color=accent, size=31),
                    ),
                    ft.Text(
                        presentation.eyebrow,
                        size=11,
                        weight=ft.FontWeight.BOLD,
                        color=accent,
                    ),
                    ft.Text(
                        presentation.title,
                        size=30,
                        weight=ft.FontWeight.BOLD,
                        color=NAVY,
                    ),
                    ft.Text(
                        presentation.summary,
                        size=17,
                        weight=ft.FontWeight.W_600,
                        style=ft.TextStyle(height=1.45),
                        color=TEXT,
                    ),
                    ft.Divider(color="#30000000"),
                    ft.Text(
                        presentation.explanation,
                        size=14,
                        style=ft.TextStyle(height=1.5),
                        color=MUTED,
                    ),
                    ft.Container(
                        padding=16,
                        bgcolor=ft.Colors.WHITE,
                        border_radius=14,
                        content=ft.Row(
                            controls=[
                                ft.Icon(
                                    ft.Icons.MEDICAL_SERVICES_OUTLINED,
                                    color=accent,
                                    size=25,
                                ),
                                ft.Column(
                                    controls=[
                                        ft.Text(
                                            "Siguiente paso recomendado",
                                            size=13,
                                            weight=ft.FontWeight.BOLD,
                                            color=TEXT,
                                        ),
                                        ft.Text(
                                            presentation.recommendation,
                                            size=13,
                                            style=ft.TextStyle(height=1.4),
                                            color=MUTED,
                                        ),
                                    ],
                                    spacing=3,
                                    expand=True,
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.START,
                        ),
                    ),
                ],
                spacing=14,
            ),
        )

        result_status = ft.Container(
            col={"sm": 12, "md": 4},
            padding=22,
            border=ft.Border.all(1, BORDER),
            border_radius=20,
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Resumen del proceso",
                        size=17,
                        weight=ft.FontWeight.BOLD,
                        color=NAVY,
                    ),
                    *[
                        ft.Row(
                            controls=[
                                ft.Icon(process_icon, color=process_color, size=20),
                                ft.Text(item, size=12, color=TEXT, expand=True),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.START,
                        )
                        for item in presentation.reviewed_items
                    ],
                    ft.Divider(color=BORDER),
                    self._result_image_status(ViewKind.POSTERIOR),
                    self._result_image_status(ViewKind.LATERAL),
                    ft.Container(
                        padding=12,
                        bgcolor=BLUE_LIGHT,
                        border_radius=12,
                        content=ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.LOCK_ROUNDED, color=BLUE, size=19),
                                ft.Text(
                                    "Procesado localmente",
                                    size=11,
                                    color=BLUE,
                                    weight=ft.FontWeight.W_600,
                                ),
                            ]
                        ),
                    ),
                ],
                spacing=13,
            ),
        )
        visualization = self._result_visualization_card()

        return self._surface_card(
            ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            self._title_block(
                                "Resultado",
                                "Orientación generada a partir del flujo de demostración."
                                if is_demo
                                else "Orientación generada por los modelos locales conectados.",
                            ),
                            self._pill(
                                "RESPUESTA SIMULADA"
                                if is_demo
                                else "RESPUESTA DEL MODELO",
                                ft.Icons.AUTO_AWESOME_ROUNDED
                                if is_demo
                                else ft.Icons.PSYCHOLOGY_ROUNDED,
                                BLUE_LIGHT,
                                BLUE,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    ft.ResponsiveRow(
                        controls=[result_main, result_status],
                        spacing=16,
                        run_spacing=16,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    *([visualization] if visualization is not None else []),
                    ft.Container(
                        padding=18,
                        bgcolor=DANGER_LIGHT,
                        border_radius=14,
                        content=ft.Row(
                            controls=[
                                ft.Icon(
                                    ft.Icons.HEALTH_AND_SAFETY_OUTLINED,
                                    color=DANGER,
                                    size=25,
                                ),
                                ft.Column(
                                    controls=[
                                        ft.Text(
                                            "Atención",
                                            size=13,
                                            weight=ft.FontWeight.BOLD,
                                            color=DANGER,
                                        ),
                                        ft.Text(
                                            "Si existe dolor intenso, debilidad, entumecimiento, "
                                            "dificultad para respirar o una lesión reciente, busque "
                                            "atención profesional sin esperar el resultado de esta app.",
                                            size=12,
                                            style=ft.TextStyle(height=1.4),
                                            color="#762020",
                                        ),
                                    ],
                                    spacing=3,
                                    expand=True,
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.START,
                        ),
                    ),
                    ft.Container(
                        padding=16,
                        border=ft.Border.all(1, BORDER),
                        border_radius=14,
                        content=ft.Text(
                            presentation.disclaimer,
                            size=12,
                            style=ft.TextStyle(height=1.45),
                            color=MUTED,
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ),
                    ft.Row(
                        controls=[
                            ft.OutlinedButton(
                                "Revisar fotografías",
                                icon=ft.Icons.EDIT_OUTLINED,
                                on_click=review_photos,
                                style=button_style(),
                            ),
                            ft.FilledButton(
                                "Nueva evaluación",
                                icon=ft.Icons.RESTART_ALT_ROUNDED,
                                bgcolor=NAVY,
                                color=ft.Colors.WHITE,
                                on_click=new_evaluation,
                                style=button_style(),
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.END,
                        spacing=10,
                    ),
                ],
                spacing=22,
            )
        )

    def reset(self) -> None:
        self.images.clear()
        self.validation_errors.clear()
        self.model_response = None
        self.presentation = None
        self.busy_view = None
        self.consent = False
        self.screen = "welcome"
        self.render()

    def _result_image_status(self, view: ViewKind) -> ft.Control:
        selected = self.images[view]
        return ft.Row(
            controls=[
                ft.Container(
                    width=42,
                    height=42,
                    border_radius=10,
                    content=ft.Image(
                        src=selected.preview_bytes,
                        width=42,
                        height=42,
                        fit=ft.BoxFit.COVER,
                        border_radius=10,
                    ),
                ),
                ft.Column(
                    controls=[
                        ft.Text(
                            view.title,
                            size=12,
                            weight=ft.FontWeight.W_600,
                            color=TEXT,
                        ),
                        ft.Text(
                            f"Calidad {selected.quality.overall.lower()}",
                            size=10,
                            color=SUCCESS,
                        ),
                    ],
                    spacing=1,
                ),
            ]
        )

    def _result_visualization_card(self) -> ft.Control | None:
        response = self.model_response
        if response is None or response.annotated_image is None:
            return None

        is_demo = response.is_simulated
        title = (
            "Imagen posterior simulada del modelo"
            if is_demo
            else "Landmarks detectados en la vista posterior"
        )
        badge = "SIMULACIÓN VISUAL" if is_demo else "GUÍA DE POSE"
        description = (
            "El prototipo dibuja guías ilustrativas sobre la foto posterior para "
            "demostrar cómo puede verse una imagen devuelta por la IA."
            if is_demo
            else (
                "MediaPipe dibujó los puntos corporales detectados sobre la fotografía. "
                "La imagen ayuda a verificar la pose usada; no es una localización clínica."
            )
        )

        return ft.Container(
            padding=22,
            bgcolor="#F8FBFD",
            border=ft.Border.all(1, BORDER),
            border_radius=20,
            content=ft.ResponsiveRow(
                controls=[
                    ft.Container(
                        col={"sm": 12, "md": 7},
                        height=430,
                        padding=12,
                        bgcolor=NAVY,
                        border_radius=16,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Image(
                            src=response.annotated_image,
                            height=406,
                            fit=ft.BoxFit.CONTAIN,
                            border_radius=12,
                            semantics_label=title,
                        ),
                    ),
                    ft.Container(
                        col={"sm": 12, "md": 5},
                        padding=ft.Padding.only(left=10, top=6, right=6, bottom=6),
                        content=ft.Column(
                            controls=[
                                self._pill(
                                    badge,
                                    ft.Icons.IMAGE_SEARCH_ROUNDED,
                                    BLUE_LIGHT,
                                    BLUE,
                                ),
                                ft.Text(
                                    title,
                                    size=22,
                                    weight=ft.FontWeight.BOLD,
                                    color=NAVY,
                                ),
                                ft.Text(
                                    description,
                                    size=13,
                                    style=ft.TextStyle(height=1.45),
                                    color=MUTED,
                                ),
                                ft.Divider(color=BORDER),
                                self._numbered_line(
                                    1,
                                    "Usa la fotografía posterior validada como base visual.",
                                ),
                                self._numbered_line(
                                    2,
                                    (
                                        "Los marcadores son fijos y no representan mediciones reales."
                                        if is_demo
                                        else "Los puntos y conexiones corresponden a landmarks "
                                        "detectados por MediaPipe."
                                    ),
                                ),
                                self._numbered_line(
                                    3,
                                    (
                                        "Esta imagen demuestra el contrato visual de la interfaz."
                                        if is_demo
                                        else "El Random Forest analiza características numéricas; "
                                        "la guía visual solo evidencia la pose detectada."
                                    ),
                                ),
                                ft.Container(
                                    padding=14,
                                    bgcolor=AMBER_LIGHT,
                                    border_radius=12,
                                    content=ft.Row(
                                        controls=[
                                            ft.Icon(
                                                ft.Icons.INFO_OUTLINE_ROUNDED,
                                                color=AMBER,
                                                size=21,
                                            ),
                                            ft.Text(
                                                "Esta visualización no señala una lesión, "
                                                "curvatura ni diagnóstico.",
                                                size=12,
                                                style=ft.TextStyle(height=1.35),
                                                color="#68430B",
                                                expand=True,
                                            ),
                                        ],
                                        vertical_alignment=ft.CrossAxisAlignment.START,
                                    ),
                                ),
                            ],
                            spacing=13,
                        ),
                    ),
                ],
                spacing=16,
                run_spacing=16,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
        )

    def _surface_card(
        self, content: ft.Control, padding: int = 28
    ) -> ft.Control:
        return ft.Container(
            bgcolor=SURFACE,
            border=ft.Border.all(1, BORDER),
            border_radius=24,
            padding=ft.Padding.all(padding),
            shadow=ft.BoxShadow(
                blur_radius=22,
                spread_radius=0,
                color="#100B1F33",
                offset=ft.Offset(0, 5),
            ),
            content=content,
        )

    def _title_block(self, title: str, subtitle: str) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Text(
                    title,
                    size=28,
                    weight=ft.FontWeight.BOLD,
                    color=NAVY,
                ),
                ft.Text(
                    subtitle,
                    size=14,
                    style=ft.TextStyle(height=1.4),
                    color=MUTED,
                ),
            ],
            spacing=5,
        )

    def _pill(
        self,
        text: str,
        icon: ft.IconData,
        background: str,
        foreground: str,
    ) -> ft.Control:
        return ft.Container(
            bgcolor=background,
            border_radius=99,
            padding=ft.Padding.symmetric(horizontal=12, vertical=7),
            content=ft.Row(
                controls=[
                    ft.Icon(icon, size=15, color=foreground),
                    ft.Text(
                        text,
                        size=10,
                        weight=ft.FontWeight.BOLD,
                        color=foreground,
                    ),
                ],
                spacing=6,
                tight=True,
            ),
        )

    def _feature_line(self, icon: ft.IconData, label: str) -> ft.Control:
        return ft.Row(
            controls=[
                ft.Icon(icon, color=TEAL, size=19),
                ft.Text(label, size=12, color=TEXT, weight=ft.FontWeight.W_600),
            ],
            spacing=6,
            tight=True,
        )

    def _mini_stat(self, title: str, subtitle: str, icon: ft.IconData) -> ft.Control:
        return ft.Container(
            col={"sm": 6},
            padding=13,
            bgcolor=ft.Colors.WHITE,
            border_radius=13,
            content=ft.Row(
                controls=[
                    ft.Icon(icon, color=TEAL, size=21),
                    ft.Column(
                        controls=[
                            ft.Text(
                                title,
                                size=13,
                                weight=ft.FontWeight.BOLD,
                                color=NAVY,
                            ),
                            ft.Text(subtitle, size=9, color=MUTED),
                        ],
                        spacing=0,
                    ),
                ],
                spacing=8,
            ),
        )

    def _instruction_card(
        self, icon: ft.IconData, title: str, text: str, number: int
    ) -> ft.Control:
        return ft.Container(
            col={"sm": 12, "md": 4},
            padding=18,
            border=ft.Border.all(1, BORDER),
            border_radius=16,
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Container(
                                width=40,
                                height=40,
                                bgcolor=BLUE_LIGHT,
                                border_radius=12,
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(icon, color=BLUE, size=23),
                            ),
                            ft.Container(
                                width=26,
                                height=26,
                                bgcolor="#EEF2F5",
                                border_radius=13,
                                alignment=ft.Alignment.CENTER,
                                content=ft.Text(
                                    str(number),
                                    size=11,
                                    weight=ft.FontWeight.BOLD,
                                    color=MUTED,
                                ),
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Text(
                        title,
                        size=15,
                        weight=ft.FontWeight.BOLD,
                        color=TEXT,
                    ),
                    ft.Text(
                        text,
                        size=12,
                        style=ft.TextStyle(height=1.4),
                        color=MUTED,
                    ),
                ],
                spacing=11,
            ),
        )

    def _numbered_line(self, number: int, text: str) -> ft.Control:
        return ft.Row(
            controls=[
                ft.Container(
                    width=26,
                    height=26,
                    bgcolor=ft.Colors.WHITE,
                    border=ft.Border.all(1, BORDER),
                    border_radius=13,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        str(number),
                        size=11,
                        weight=ft.FontWeight.BOLD,
                        color=BLUE,
                    ),
                ),
                ft.Text(
                    text,
                    size=12,
                    style=ft.TextStyle(height=1.35),
                    color=TEXT,
                    expand=True,
                ),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )

    def _quality_metric(
        self, label: str, value: str, icon: ft.IconData
    ) -> ft.Control:
        return ft.Container(
            col={"sm": 4},
            padding=10,
            bgcolor=ft.Colors.WHITE,
            border_radius=10,
            content=ft.Row(
                controls=[
                    ft.Icon(icon, size=18, color=SUCCESS),
                    ft.Column(
                        controls=[
                            ft.Text(label, size=9, color=MUTED),
                            ft.Text(
                                value,
                                size=10,
                                color=TEXT,
                                weight=ft.FontWeight.W_600,
                            ),
                        ],
                        spacing=0,
                    ),
                ],
                spacing=7,
            ),
        )

    def _compact_check(self, text: str) -> ft.Control:
        return ft.Container(
            padding=ft.Padding.symmetric(horizontal=9, vertical=6),
            bgcolor=SUCCESS_LIGHT,
            border_radius=99,
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.CHECK_ROUNDED, color=SUCCESS, size=14),
                    ft.Text(text, size=10, color=SUCCESS, weight=ft.FontWeight.W_600),
                ],
                spacing=4,
                tight=True,
            ),
        )

    def _analysis_stage(self, text: str, done: bool) -> ft.Control:
        return ft.Row(
            controls=[
                ft.Container(
                    width=30,
                    height=30,
                    border_radius=15,
                    bgcolor=SUCCESS_LIGHT if done else BLUE_LIGHT,
                    alignment=ft.Alignment.CENTER,
                    content=(
                        ft.Icon(ft.Icons.CHECK_ROUNDED, color=SUCCESS, size=18)
                        if done
                        else ft.ProgressRing(width=17, height=17, stroke_width=2, color=BLUE)
                    ),
                ),
                ft.Text(
                    text,
                    size=13,
                    color=TEXT,
                    weight=ft.FontWeight.W_600 if not done else ft.FontWeight.NORMAL,
                ),
            ],
            spacing=11,
        )

    def _show_message(self, message: str, color: str) -> None:
        self.page.show_dialog(
            ft.SnackBar(
                content=ft.Text(message, color=ft.Colors.WHITE),
                bgcolor=color,
                show_close_icon=True,
                close_icon_color=ft.Colors.WHITE,
                duration=3500,
            )
        )


async def main(page: ft.Page) -> None:
    page.title = "PosturaIA · Evaluación preventiva"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.bgcolor = BACKGROUND
    page.theme = ft.Theme(
        color_scheme_seed=TEAL,
        font_family="Segoe UI",
        use_material3=True,
    )
    page.window.width = 1180
    page.window.height = 850
    page.window.min_width = 900
    page.window.min_height = 700
    await page.window.center()

    app = PostureApp(page)
    app.start()


if __name__ == "__main__":
    ft.run(main, assets_dir="assets")
