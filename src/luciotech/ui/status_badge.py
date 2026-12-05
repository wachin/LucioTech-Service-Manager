"""Etiquetas de estado con color **y** texto en las tablas (§17).

El color solo acompaña: el texto traducido sigue siendo la fuente de verdad, así que la
lista se entiende sin depender de la vista de colores. El relleno se pinta con alfa sobre
el fondo de la paleta y el texto se toma de la paleta de cada fila; de esta forma funciona
igual con el tema claro, el oscuro y el del sistema, incluidas las filas seleccionadas.
"""

from __future__ import annotations

from PyQt6.QtCore import QModelIndex, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QPen
from PyQt6.QtWidgets import QStyleOptionViewItem, QStyledItemDelegate

from luciotech.database.enums import OrderState

# Tono semántico por estado guardado en la base (no por su traducción). Azul = recién
# entrado, ámbar = esperando, violeta = en taller, verde = terminado, rojo = sin solución.
_TINTS: dict[str, str] = {
    OrderState.RECIBIDO.value: "#2f80ed",
    OrderState.PENDIENTE_DIAGNOSTICO.value: "#e2a03f",
    OrderState.DIAGNOSTICADO.value: "#56ccf2",
    OrderState.ESPERANDO_APROBACION.value: "#f2994a",
    OrderState.ESPERANDO_REPUESTO.value: "#9b51e0",
    OrderState.EN_REPARACION.value: "#f2c94c",
    OrderState.REPARADO.value: "#27ae60",
    OrderState.LISTO_PARA_ENTREGAR.value: "#00a6a6",
    OrderState.ENTREGADO.value: "#219653",
    OrderState.NO_REPARABLE.value: "#eb5757",
    OrderState.CANCELADO.value: "#828282",
}
_NEUTRAL_TINT = "#6b7280"
_FILL_ALPHA = 56
_BORDER_ALPHA = 150


def state_tint(value: str | None) -> QColor:
    """Color semántico de un estado; los desconocidos usan un gris neutro."""
    return QColor(_TINTS.get(str(value or ""), _NEUTRAL_TINT))


class StateBadgeDelegate(QStyledItemDelegate):
    """Dibuja el estado como una etiqueta redondeada sin perder texto ni ordenación."""

    def paint(
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        state = index.data(Qt.ItemDataRole.UserRole)
        text = index.data(Qt.ItemDataRole.DisplayRole)
        if not isinstance(state, str) or not text:
            super().paint(painter, option, index)
            return

        tint = state_tint(state)
        fill = QColor(tint)
        fill.setAlpha(_FILL_ALPHA)
        border = QColor(tint)
        border.setAlpha(_BORDER_ALPHA)

        rect = option.rect.adjusted(4, 3, -4, -3)
        font = QFont(option.font)
        font.setBold(True)
        metrics = QFontMetrics(font)
        shown = metrics.elidedText(str(text), Qt.TextElideMode.ElideRight, rect.width() - 8)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(fill)
        painter.setPen(QPen(border, 1))
        painter.drawRoundedRect(rect, 5, 5)
        painter.setFont(font)
        # La paleta de `option` ya trae HighlightedText cuando la fila está seleccionada.
        painter.setPen(option.palette.color(QPalette.ColorRole.Text))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, shown)
        painter.restore()


__all__ = ["StateBadgeDelegate", "state_tint"]
