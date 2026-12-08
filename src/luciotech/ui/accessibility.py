"""Accesibilidad: fuente configurable, atajos, orden de tabulación y contraste (§22)."""

from __future__ import annotations

from collections.abc import Sequence

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QKeySequence, QPalette, QShortcut
from PyQt6.QtWidgets import QApplication, QDialog, QWidget

from luciotech.ui.theme import palette_for

_DEFAULT_FONT: QFont | None = None
MIN_CONTRAST_RATIO = 4.5

_CONTRAST_PAIRS: tuple[tuple[QPalette.ColorRole, QPalette.ColorRole], ...] = (
    (QPalette.ColorRole.WindowText, QPalette.ColorRole.Window),
    (QPalette.ColorRole.Text, QPalette.ColorRole.Base),
    (QPalette.ColorRole.ButtonText, QPalette.ColorRole.Button),
    (QPalette.ColorRole.HighlightedText, QPalette.ColorRole.Highlight),
)


def init_accessibility_state(app: QApplication) -> None:
    """Recuerda la fuente del sistema para poder volver a ella con tamaño 0."""
    global _DEFAULT_FONT
    _DEFAULT_FONT = QFont(app.font())


def apply_font_size(size: int) -> None:
    """Aplica el tamaño de letra elegido a toda la aplicación (0 = fuente del sistema)."""
    app = QApplication.instance()
    if app is None:
        return
    global _DEFAULT_FONT
    if _DEFAULT_FONT is None:
        _DEFAULT_FONT = QFont(app.font())
    font = QFont(_DEFAULT_FONT)
    if size:
        font.setPointSize(size)
    app.setFont(font)


def install_dialog_shortcuts(
    dialog: QDialog, save_callback=None, print_callback=None
) -> None:
    """Añade Ctrl+S, Ctrl+P y Esc cuando la ventana tiene el foco (§22)."""
    if save_callback is not None:
        save_shortcut = QShortcut(QKeySequence("Ctrl+S"), dialog)
        save_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        save_shortcut.activated.connect(save_callback)
    if print_callback is not None:
        print_shortcut = QShortcut(QKeySequence("Ctrl+P"), dialog)
        print_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        print_shortcut.activated.connect(print_callback)
    close_shortcut = QShortcut(QKeySequence("Esc"), dialog)
    close_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    close_shortcut.activated.connect(dialog.reject)


def set_tab_order(widgets: Sequence[QWidget]) -> None:
    """Fija el orden de tabulación explícito de un formulario (§22)."""
    for first, second in zip(widgets, widgets[1:]):
        QWidget.setTabOrder(first, second)
    if widgets:
        widgets[0].setProperty("tabOrderChain", list(widgets))


def _luminance(color: QColor) -> float:
    channels: list[float] = []
    for value in (color.redF(), color.greenF(), color.blueF()):
        channels.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(foreground: QColor, background: QColor) -> float:
    """Ratio WCAG de contraste entre dos colores, entre 1 y 21."""
    lighter, darker = sorted(
        (_luminance(foreground), _luminance(background)), reverse=True
    )
    return (lighter + 0.05) / (darker + 0.05)


def contrast_failures(mode: str) -> list[tuple[str, float]]:
    """Pares de colores del tema que no llegan al contraste mínimo exigido."""
    palette = palette_for(mode)
    failures: list[tuple[str, float]] = []
    for foreground, background in _CONTRAST_PAIRS:
        ratio = contrast_ratio(
            palette.color(foreground), palette.color(background)
        )
        if ratio < MIN_CONTRAST_RATIO:
            failures.append((f"{foreground.name}/{background.name}", round(ratio, 2)))
    return failures
