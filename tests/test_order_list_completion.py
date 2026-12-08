"""Pruebas de las columnas, filtros, búsqueda diferida, impresión y multiselección (§10)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from PyQt6.QtCore import QItemSelectionModel
from PyQt6.QtWidgets import QMessageBox
from pytestqt.qtbot import QtBot
from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.enums import OrderState
from luciotech.services.customer_service import CustomerData
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.order_query_service import OrderFilter, search_orders
from luciotech.services.reception_service import ReceptionData, register_reception
from luciotech.services.state_service import change_order_state
from luciotech.ui.pages import orders_page
from luciotech.ui.pages.orders_page import COLUMNS, SEARCH_DEBOUNCE_MS, OrdersPage


def _make_order(
    factory: sessionmaker[Session],
    name: str,
    *,
    phone: str,
    brand: str,
    serial: str,
    technician: str,
    received: datetime,
    estimated: datetime | None = None,
    state: OrderState | None = None,
) -> tuple[int, str]:
    with factory() as session:
        order = register_reception(
            session,
            ReceptionData(
                new_customer=CustomerData(
                    nombre_completo=name, telefono_principal=phone
                ),
                equipment=EquipmentData(
                    cliente_id=None,
                    tipo_equipo="Laptop",
                    marca=brand,
                    modelo="XPS 13",
                    numero_serie=serial,
                    problema_reportado_cliente="No enciende",
                ),
                fecha_ingreso=received,
                fecha_estimada_entrega=estimated,
                tecnico_responsable=technician,
            ),
        )
        if state is not None:
            change_order_state(session, order, state, usuario="Ing. Lucio")
        session.commit()
        return order.id, order.numero_orden


def _seed(session_factory: sessionmaker[Session]) -> dict[str, str]:
    _, ana_number = _make_order(
        session_factory,
        "Ana Torres",
        phone="0991111111",
        brand="Dell",
        serial="SN-ANA",
        technician="Ana",
        received=datetime(2026, 12, 1, 9),
        estimated=datetime(2026, 12, 10, 12),
    )
    _, luis_number = _make_order(
        session_factory,
        "Luis Paz",
        phone="0992222222",
        brand="HP",
        serial="SN-LUIS",
        technician="Luis",
        received=datetime(2026, 12, 3, 9),
        estimated=datetime(2026, 12, 5, 12),
    )
    _make_order(
        session_factory,
        "Marta Ríos",
        phone="0993333333",
        brand="Lenovo",
        serial="SN-MARTA",
        technician="Marta",
        received=datetime(2026, 11, 20, 9),
        estimated=datetime(2026, 12, 1, 12),
        state=OrderState.ENTREGADO,
    )
    return {"ana": ana_number, "luis": luis_number}


def test_the_order_table_has_every_defined_column(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    page = OrdersPage(session_factory)
    qtbot.addWidget(page)
    assert page._table.columnCount() == 13
    assert all(
        not page._table.isColumnHidden(column)
        for column in range(page._table.columnCount())
    )
    assert "Phone" in COLUMNS
    assert "Serial number" in COLUMNS
    assert "Reported problem" in COLUMNS
    assert "Estimated date" in COLUMNS


def test_all_remaining_filters_reach_the_query(
    session_factory: sessionmaker[Session],
) -> None:
    numbers = _seed(session_factory)
    today = date(2026, 12, 8)

    def names(flt: OrderFilter) -> list[str]:
        with session_factory() as session:
            return [
                order.customer.nombre_completo
                for order in search_orders(session, flt, today=today)
            ]

    assert names(OrderFilter(order_number=numbers["ana"])) == ["Ana Torres"]
    assert names(OrderFilter(customer="ana")) == ["Ana Torres"]
    assert names(OrderFilter(phone="222")) == ["Luis Paz"]
    assert names(OrderFilter(brand="dell")) == ["Ana Torres"]
    assert names(OrderFilter(serial="sn-luis")) == ["Luis Paz"]
    assert names(OrderFilter(technician="luis")) == ["Luis Paz"]
    assert names(OrderFilter(date_from=date(2026, 12, 2), date_to=date(2026, 12, 3))) == [
        "Luis Paz"
    ]
    assert names(OrderFilter(solo_con_retraso=True)) == ["Luis Paz"]


def test_search_waits_before_querying(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    _seed(session_factory)
    page = OrdersPage(session_factory)
    qtbot.addWidget(page)
    assert page.visible_row_count() == 3

    page._text.setText("no existe")
    assert page.visible_row_count() == 3
    qtbot.wait(SEARCH_DEBOUNCE_MS + 250)
    assert page.visible_row_count() == 0

    page._text.clear()
    qtbot.wait(SEARCH_DEBOUNCE_MS + 250)
    assert page.visible_row_count() == 3


def test_multiple_rows_can_be_deleted_at_once(
    qtbot: QtBot, session_factory: sessionmaker[Session], monkeypatch: Any
) -> None:
    first, _ = _make_order(
        session_factory,
        "Uno",
        phone="0991111111",
        brand="Dell",
        serial="SN-1",
        technician="Ana",
        received=datetime(2026, 12, 1, 9),
    )
    second, _ = _make_order(
        session_factory,
        "Dos",
        phone="0992222222",
        brand="HP",
        serial="SN-2",
        technician="Luis",
        received=datetime(2026, 12, 2, 9),
    )
    page = OrdersPage(session_factory)
    qtbot.addWidget(page)
    assert page.visible_row_count() == 2

    selection = page._table.selectionModel()
    flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
    for row in (0, 1):
        selection.select(page._table.model().index(row, 0), flags)
    assert len(page._selected_rows()) == 2

    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )
    page._delete_selected()
    assert page.visible_row_count() == 0
    with session_factory() as session:
        from luciotech.database.models import ServiceOrder

        assert all(
            session.get(ServiceOrder, order_id).activo is False
            for order_id in (first, second)
        )


def test_print_list_sends_the_filtered_table_to_the_printer(
    qtbot: QtBot, session_factory: sessionmaker[Session], monkeypatch: Any
) -> None:
    numbers = _seed(session_factory)
    page = OrdersPage(session_factory)
    qtbot.addWidget(page)
    page.apply_filter(OrderFilter(customer="Ana"))
    captured: list[tuple[str, str, dict[str, Any]]] = []
    monkeypatch.setattr(
        orders_page,
        "print_document",
        lambda html, parent, title, **kwargs: captured.append((html, title, kwargs)),
    )

    page._print_button.click()

    assert captured
    html, title, kwargs = captured[0]
    assert numbers["ana"] in html
    assert numbers["luis"] not in html
    assert kwargs["pdf_name"].endswith(".pdf")
