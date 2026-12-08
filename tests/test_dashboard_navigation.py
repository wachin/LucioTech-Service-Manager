"""Pruebas de las tarjetas clicables y de la tabla de órdenes (§6 y §10)."""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from PyQt6.QtCore import QSettings as QtSettings
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QFileDialog, QFrame, QMenu
from pytestqt.qtbot import QtBot
from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.enums import OrderState
from luciotech.services.customer_service import CustomerData
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.order_query_service import (
    PERIOD_DELIVERED_THIS_MONTH,
    PERIOD_RECEIVED_TODAY,
    OrderFilter,
    search_orders,
)
from luciotech.services.reception_service import ReceptionData, register_reception
from luciotech.ui.main_window import MainWindow
from luciotech.ui.pages.home_page import HomePage
from luciotech.ui.pages.orders_page import COLUMNS, OrdersPage


@pytest.fixture(autouse=True)
def isolated_qsettings(qapp, tmp_path: Path, monkeypatch) -> None:
    """La configuración de columnas no debe tocar la del usuario ni otras pruebas."""
    from luciotech.ui.pages import orders_page

    settings_file = tmp_path / "orders-settings.ini"
    monkeypatch.setattr(
        orders_page,
        "QSettings",
        lambda: QtSettings(str(settings_file), QtSettings.Format.IniFormat),
    )


def _make_order(
    factory: sessionmaker[Session],
    name: str,
    *,
    received: datetime | None = None,
    delivered: datetime | None = None,
    total: str = "0.00",
) -> int:
    with factory() as session:
        order = register_reception(
            session,
            ReceptionData(
                new_customer=CustomerData(
                    nombre_completo=name, telefono_principal="0991234567"
                ),
                equipment=EquipmentData(
                    cliente_id=None, tipo_equipo="Laptop", marca="Dell", modelo="XPS 13"
                ),
                fecha_ingreso=received or datetime.now().replace(microsecond=0),
            ),
        )
        order.total = Decimal(total)
        order.saldo_pendiente = Decimal(total)
        if delivered is not None:
            order.estado = OrderState.ENTREGADO.value
            order.fecha_entrega = delivered
        session.commit()
        return order.id


def test_the_period_filters_use_the_reference_date(
    session_factory: sessionmaker[Session],
) -> None:
    today = date(2026, 12, 4)
    _make_order(session_factory, "Hoy", received=datetime(2026, 12, 4, 10))
    _make_order(session_factory, "Ayer", received=datetime(2026, 12, 3, 10))
    _make_order(
        session_factory,
        "Entregada ahora",
        received=datetime(2026, 12, 1, 9),
        delivered=datetime(2026, 12, 2, 12),
    )
    _make_order(
        session_factory,
        "Entregada antes",
        received=datetime(2026, 11, 1, 9),
        delivered=datetime(2026, 11, 2, 12),
    )

    with session_factory() as session:
        received = [
            order.customer.nombre_completo
            for order in search_orders(
                session, OrderFilter(period=PERIOD_RECEIVED_TODAY), today=today
            )
        ]
        delivered = [
            order.customer.nombre_completo
            for order in search_orders(
                session, OrderFilter(period=PERIOD_DELIVERED_THIS_MONTH), today=today
            )
        ]
    assert received == ["Hoy"]
    assert delivered == ["Entregada ahora"]


def test_dashboard_cards_request_the_right_filter(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    page = HomePage(session_factory)
    qtbot.addWidget(page)
    requested: list[OrderFilter] = []
    page.filter_requested.connect(requested.append)

    for key in ("received_today", "pending_diagnosis", "under_repair", "outstanding_balance"):
        page.findChild(QFrame, f"dashboardCard_{key}").clicked.emit()

    assert requested[0].period == PERIOD_RECEIVED_TODAY
    assert requested[1].estado == OrderState.PENDIENTE_DIAGNOSTICO.value
    assert requested[2].estado == OrderState.EN_REPARACION.value
    assert requested[3].solo_con_saldo is True


def test_clicking_a_card_switches_to_the_filtered_order_list(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory)
    qtbot.addWidget(window)
    card = window.home_page.findChild(QFrame, "dashboardCard_awaiting_approval")
    card.clicked.emit()

    assert window._tabs.currentWidget() is window.orders_page
    assert (
        window.orders_page.current_filter().estado
        == OrderState.ESPERANDO_APROBACION.value
    )
    assert window.orders_page._state.currentData() == OrderState.ESPERANDO_APROBACION.value


def test_the_order_table_sorts_by_date_and_amount_not_by_text(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    small = _make_order(session_factory, "Pequeña", total="10.00")
    big = _make_order(session_factory, "Grande", total="30.00")
    middle = _make_order(session_factory, "Media", total="20.00")
    page = OrdersPage(session_factory)
    qtbot.addWidget(page)

    total_column = COLUMNS.index("Total")
    page._table.sortItems(total_column, Qt.SortOrder.AscendingOrder)
    assert [page.order_id_at(row) for row in range(3)] == [small, middle, big]
    page._table.sortItems(total_column, Qt.SortOrder.DescendingOrder)
    assert [page.order_id_at(row) for row in range(3)] == [big, middle, small]


def test_column_visibility_and_widths_are_remembered(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    page = OrdersPage(session_factory)
    qtbot.addWidget(page)
    page._table.setColumnWidth(0, 240)
    page._toggle_column(1, False)

    another = OrdersPage(session_factory)
    qtbot.addWidget(another)
    assert another._table.isColumnHidden(1) is True
    assert another._table.columnWidth(0) == 240

    # No se pueden ocultar todas las columnas.
    for column in range(another._table.columnCount() - 1):
        another._toggle_column(column, False)
    assert len(another._visible_columns()) == 1


def test_export_csv_writes_the_visible_list(
    qtbot: QtBot, session_factory: sessionmaker[Session], tmp_path: Path, monkeypatch
) -> None:
    _make_order(session_factory, "María José", total="158.50")
    page = OrdersPage(session_factory)
    qtbot.addWidget(page)
    destination = tmp_path / "orders.csv"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        staticmethod(lambda *_args, **_kwargs: (str(destination), "")),
    )

    page._export_button.click()
    with destination.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle, delimiter=";"))
    assert rows[0][0] in ("Order number", "Número de orden")
    assert any(header in ("Customer", "Cliente") for header in rows[0])
    assert any("María José" in row for row in rows[1:])


def test_the_row_context_menu_offers_the_usual_actions(
    qtbot: QtBot, session_factory: sessionmaker[Session], monkeypatch
) -> None:
    _make_order(session_factory, "Carlos")
    page = OrdersPage(session_factory)
    qtbot.addWidget(page)
    captured: list[QMenu] = []
    monkeypatch.setattr(
        QMenu, "exec", lambda self, _position: captured.append(self) or None
    )

    position = page._table.visualRect(page._table.model().index(0, 0)).center()
    page._show_row_menu(position)

    assert captured
    texts = [
        action.text().replace("&", "").lower()
        for action in captured[0].actions()
        if isinstance(action, QAction)
    ]
    assert any("orden" in text for text in texts)
    assert any("papelera" in text or "trash" in text for text in texts)
