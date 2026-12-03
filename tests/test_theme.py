"""Pruebas de los temas claro, oscuro y del sistema (Fase 4).

`apply_theme` toca la paleta global de la `QApplication`, así que cada prueba devuelve
el tema del sistema al terminar: si no, el resto de la suite heredaría el fondo oscuro.
"""

from __future__ import annotations

import pytest
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication

from luciotech.ui.theme import apply_theme, init_theme_state


@pytest.fixture
def themed_app(qapp: QApplication):
    init_theme_state(qapp)
    yield qapp
    apply_theme("system")


def test_dark_theme_uses_fusion_and_a_dark_palette(themed_app: QApplication) -> None:
    apply_theme("dark")

    assert themed_app.style().objectName().lower() == "fusion"
    palette = themed_app.palette()
    assert palette.color(QPalette.ColorRole.Window).name() == "#353535"
    assert palette.color(QPalette.ColorRole.Base).name() == "#232323"
    assert palette.color(QPalette.ColorRole.WindowText).name() == "#ffffff"


def test_light_theme_restores_the_default_qt_palette(themed_app: QApplication) -> None:
    default = QPalette().color(QPalette.ColorRole.Window).name()

    apply_theme("dark")
    apply_theme("light")

    assert themed_app.style().objectName().lower() == "fusion"
    assert themed_app.palette().color(QPalette.ColorRole.Window).name() == default


def test_system_theme_restores_the_style_and_palette(themed_app: QApplication) -> None:
    style = themed_app.style().objectName()
    window = themed_app.palette().color(QPalette.ColorRole.Window).name()

    apply_theme("dark")
    apply_theme("system")

    assert themed_app.style().objectName() == style
    assert themed_app.palette().color(QPalette.ColorRole.Window).name() == window


def test_an_unknown_theme_falls_back_to_the_system(themed_app: QApplication) -> None:
    style = themed_app.style().objectName()

    apply_theme("dark")
    apply_theme("not-a-theme")

    assert themed_app.style().objectName() == style
