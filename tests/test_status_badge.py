"""Pruebas de las etiquetas de estado con color y texto (§17)."""

from __future__ import annotations

from PyQt6.QtCore import QModelIndex, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPalette, QPen, QStandardItemModel
from PyQt6.QtWidgets import QStyleOptionViewItem
from pytestqt.qtbot import QtBot
from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.enums import OrderState
from luciotech.services.customer_service import CustomerData
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.order_service import soft_delete_order
from luciotech.services.reception_service import ReceptionData, register_reception
from luciotech.ui.labels import state_label
from luciotech.ui.pages.orders_page import STATE_COLUMN, OrdersPage
from luciotech.ui.pages.trash_page import STATE_COLUMN as TRASH_STATE_COLUMN
from luciotech.ui.pages.trash_page import TrashPage
from luciotech.ui.status_badge import StateBadgeDelegate, state_tint


def _make_order(factory: sessionmaker[Session]) -> int:
    with factory() as session:
        order = register_reception(
            session,
            ReceptionData(
                new_customer=CustomerData(
                    nombre_completo="Ana Prueba", telefono_principal="0991234567"
                ),
                equipment=EquipmentData(
                    cliente_id=None,
                    tipo_equipo="Laptop",
                    marca="Lenovo",
                    modelo="T480",
                ),
            ),
        )
        session.commit()
        return order.id


def test_each_state_has_its_own_semantic_tint() -> None:
    colors = {
        state.value: state_tint(state.value).name()
        for state in (
            OrderState.RECIBIDO,
            OrderState.EN_REPARACION,
            OrderState.ENTREGADO,
            OrderState.CANCELADO,
        )
    }
    assert len(set(colors.values())) == 4
    assert state_tint("Desconocido").name() == state_tint(None).name()
    assert state_tint("Desconocido").name() not in colors.values()


def test_status_cells_keep_the_text_and_the_raw_state(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    _make_order(session_factory)
    page = OrdersPage(session_factory)
    qtbot.addWidget(page)

    assert isinstance(page._table.itemDelegateForColumn(STATE_COLUMN), StateBadgeDelegate)
    item = page._table.item(0, STATE_COLUMN)
    assert item is not None
    assert item.text() == state_label(OrderState.RECIBIDO.value)
    assert item.data(Qt.ItemDataRole.UserRole) == OrderState.RECIBIDO.value
    assert page.order_id_at(0) is not None


def test_trash_status_cells_use_the_same_badge(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    order_id = _make_order(session_factory)
    with session_factory() as session:
        from luciotech.database.models import ServiceOrder

        order = session.get(ServiceOrder, order_id)
        assert order is not None
        soft_delete_order(session, order)
        session.commit()

    page = TrashPage(session_factory)
    qtbot.addWidget(page)

    assert isinstance(
        page._table.itemDelegateForColumn(TRASH_STATE_COLUMN), StateBadgeDelegate
    )
    item = page._table.item(0, TRASH_STATE_COLUMN)
    assert item is not None
    assert item.text() == state_label(OrderState.RECIBIDO.value)
    assert item.data(Qt.ItemDataRole.UserRole) == OrderState.RECIBIDO.value


def test_badge_takes_the_text_color_from_the_row_palette(monkeypatch) -> None:
    """Ni el tema claro ni el oscuro fuerzan un color de letra fijo."""
    from luciotech.ui import status_badge

    model = QStandardItemModel(1, 1)
    index: QModelIndex = model.index(0, 0)
    model.setData(index, state_label(OrderState.EN_REPARACION.value), Qt.ItemDataRole.DisplayRole)
    model.setData(index, OrderState.EN_REPARACION.value, Qt.ItemDataRole.UserRole)

    option = QStyleOptionViewItem()
    option.rect = option.rect.adjusted(0, 0, 140, 24)
    image = QImage(150, 32, QImage.Format.Format_ARGB32)
    delegate = StateBadgeDelegate()

    for palette in (QPalette(), _dark_palette()):
        option.palette = palette
        image.fill(Qt.GlobalColor.transparent)
        pens: list[object] = []
        monkeypatch.setattr(
            status_badge.QPainter,
            "setPen",
            lambda self, pen: pens.append(pen),
        )
        painter = QPainter(image)
        delegate.paint(painter, option, index)
        painter.end()
        monkeypatch.undo()

        expected = palette.color(QPalette.ColorRole.Text).name()
        assert any(
            isinstance(pen, QColor) and pen.name() == expected for pen in pens
        ), f"la etiqueta no usó el color de texto de la paleta ({expected})"
        assert any(isinstance(pen, QPen) for pen in pens), "falta el borde de la etiqueta"


def _dark_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Text, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Window, QColor("#353535"))
    return palette
