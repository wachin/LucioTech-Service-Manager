"""Panel de inicio con tarjetas de conteos (§6)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget
from sqlalchemy.orm import Session, sessionmaker

from luciotech.config import DEFAULT_CURRENCY
from luciotech.database.enums import OrderState
from luciotech.services.dashboard_service import DashboardCounts, dashboard_counts
from luciotech.services.order_query_service import (
    PERIOD_DELIVERED_THIS_MONTH,
    PERIOD_RECEIVED_TODAY,
    OrderFilter,
)

CARDS_PER_ROW = 4


class _DashboardCard(QFrame):
    """Tarjeta que se puede pulsar con ratón o teclado (§6 y §22)."""

    clicked = pyqtSignal()

    def __init__(self, caption: str, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName(name)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip(caption)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (nombre de Qt)
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (nombre de Qt)
        if event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)


class HomePage(QWidget):
    filter_requested = pyqtSignal(object)
    """Pide a la ventana principal que abra Órdenes con el filtro indicado."""

    def __init__(
        self, session_factory: sessionmaker[Session], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        self._values: dict[str, QLabel] = {}

        title = QLabel(self.tr("Workshop summary"))
        title_font = title.font()
        title_font.setPointSizeF(title_font.pointSizeF() * 1.4)
        title_font.setBold(True)
        title.setFont(title_font)

        grid = QGridLayout()
        for index, (key, caption) in enumerate(self._card_specs()):
            card, value = self._make_card(caption, key)
            card.clicked.connect(
                lambda _checked=False, item=key: self.filter_requested.emit(
                    self._filter_for(item)
                )
            )
            self._values[key] = value
            grid.addWidget(card, index // CARDS_PER_ROW, index % CARDS_PER_ROW)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addLayout(grid)
        layout.addStretch(1)
        self.refresh()

    def value_text(self, key: str) -> str:
        return self._values[key].text()

    def refresh(self) -> None:
        with self._session_factory() as session:
            counts = dashboard_counts(session, date.today())
        self._show(counts)

    def _card_specs(self) -> list[tuple[str, str]]:
        return [
            ("received_today", self.tr("Equipment received today")),
            ("pending_diagnosis", self.tr("Pending diagnosis")),
            ("under_repair", self.tr("Under repair")),
            ("awaiting_approval", self.tr("Awaiting approval")),
            ("ready_for_delivery", self.tr("Ready for delivery")),
            ("delivered_this_month", self.tr("Delivered this month")),
            ("outstanding_balance", self.tr("Outstanding balance")),
            ("monthly_income", self.tr("Income this month")),
        ]

    def _filter_for(self, key: str) -> OrderFilter:
        """Traduce una tarjeta en el filtro que abre su lista de órdenes."""
        states = {
            "pending_diagnosis": OrderState.PENDIENTE_DIAGNOSTICO,
            "under_repair": OrderState.EN_REPARACION,
            "awaiting_approval": OrderState.ESPERANDO_APROBACION,
            "ready_for_delivery": OrderState.LISTO_PARA_ENTREGAR,
        }
        if key in states:
            return OrderFilter(estado=states[key].value)
        if key == "received_today":
            return OrderFilter(period=PERIOD_RECEIVED_TODAY)
        if key in ("delivered_this_month", "monthly_income"):
            return OrderFilter(period=PERIOD_DELIVERED_THIS_MONTH)
        if key == "outstanding_balance":
            return OrderFilter(solo_con_saldo=True)
        return OrderFilter()

    def _make_card(self, caption: str, key: str) -> tuple[QFrame, QLabel]:
        card = _DashboardCard(caption, f"dashboardCard_{key}", self)
        card.setToolTip(self.tr("Show orders: %1").replace("%1", caption))
        caption_label = QLabel(caption)
        caption_label.setWordWrap(True)
        value_label = QLabel("–")
        value_font = value_label.font()
        value_font.setPointSizeF(value_font.pointSizeF() * 1.6)
        value_font.setBold(True)
        value_label.setFont(value_font)
        card_layout = QVBoxLayout(card)
        card_layout.addWidget(caption_label)
        card_layout.addWidget(value_label)
        return card, value_label

    def _show(self, counts: DashboardCounts) -> None:
        self._values["received_today"].setText(str(counts.received_today))
        self._values["pending_diagnosis"].setText(str(counts.pending_diagnosis))
        self._values["under_repair"].setText(str(counts.under_repair))
        self._values["awaiting_approval"].setText(str(counts.awaiting_approval))
        self._values["ready_for_delivery"].setText(str(counts.ready_for_delivery))
        self._values["delivered_this_month"].setText(str(counts.delivered_this_month))
        self._values["outstanding_balance"].setText(_money(counts.outstanding_balance))
        self._values["monthly_income"].setText(_money(counts.monthly_income))


def _money(amount: Decimal) -> str:
    return f"{amount:,.2f} {DEFAULT_CURRENCY}"
