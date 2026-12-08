"""Pruebas de las cuatro listas del panel de inicio (§6)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from PyQt6.QtWidgets import QListWidget
from pytestqt.qtbot import QtBot
from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.enums import OrderState
from luciotech.services.customer_service import CustomerData
from luciotech.services.dashboard_service import dashboard_lists
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.order_detail_service import add_note
from luciotech.services.reception_service import ReceptionData, register_reception
from luciotech.services.state_service import change_order_state
from luciotech.ui.main_window import MainWindow
from luciotech.ui.pages.home_page import HomePage
from luciotech.ui.pages.orders_page import OrdersPage


def _make_order(
    factory: sessionmaker[Session],
    name: str,
    *,
    received: datetime,
    estimated: datetime | None = None,
    state: OrderState | None = None,
) -> tuple[int, str]:
    with factory() as session:
        order = register_reception(
            session,
            ReceptionData(
                new_customer=CustomerData(
                    nombre_completo=name, telefono_principal="0991234567"
                ),
                equipment=EquipmentData(
                    cliente_id=None,
                    tipo_equipo="Laptop",
                    marca="Dell",
                    modelo="XPS 13",
                    numero_serie=f"SN-{name}",
                ),
                fecha_ingreso=received,
            ),
        )
        order.fecha_estimada_entrega = estimated
        if state is not None:
            change_order_state(session, order, state, usuario="Ing. Lucio")
        session.commit()
        return order.id, order.numero_orden


def test_dashboard_lists_split_orders_by_estimated_date(
    session_factory: sessionmaker[Session],
) -> None:
    today = date(2026, 12, 8)
    _make_order(
        session_factory, "Reciente", received=datetime(2026, 12, 8, 9)
    )
    _make_order(
        session_factory,
        "Próxima",
        received=datetime(2026, 12, 1, 9),
        estimated=datetime(2026, 12, 10, 12),
    )
    _make_order(
        session_factory,
        "Vencida",
        received=datetime(2026, 11, 20, 9),
        estimated=datetime(2026, 12, 5, 12),
    )
    _make_order(
        session_factory,
        "Entregada",
        received=datetime(2026, 11, 18, 9),
        estimated=datetime(2026, 12, 4, 12),
        state=OrderState.ENTREGADO,
    )

    with session_factory() as session:
        lists = dashboard_lists(session, today=today)

    assert [row.customer for row in lists.latest] == [
        "Reciente",
        "Próxima",
        "Vencida",
        "Entregada",
    ]
    assert [row.customer for row in lists.upcoming] == ["Próxima"]
    assert [row.customer for row in lists.overdue] == ["Vencida"]


def test_dashboard_activity_mixes_state_changes_and_notes(
    session_factory: sessionmaker[Session],
) -> None:
    order_id, number = _make_order(
        session_factory, "Actividad", received=datetime(2026, 12, 8, 9)
    )
    with session_factory() as session:
        from luciotech.database.models import ServiceOrder

        order = session.get(ServiceOrder, order_id)
        change_order_state(session, order, OrderState.EN_REPARACION, usuario="Ana")
        add_note(
            session, order, titulo="Esperando repuesto", descripcion=None, usuario="Ana"
        )
        session.commit()

    with session_factory() as session:
        activity = dashboard_lists(session, today=date(2026, 12, 8)).activity

    assert len(activity) >= 2
    assert {"state", "event"}.issubset({row.kind for row in activity})
    assert all(row.order_id == order_id and row.number == number for row in activity)
    assert any(row.detail == "Esperando repuesto" for row in activity)
    assert [row.when for row in activity] == sorted(
        (row.when for row in activity), reverse=True
    )


def test_home_lists_show_rows_and_open_the_chosen_order(
    qtbot: QtBot,
    session_factory: sessionmaker[Session],
    monkeypatch: Any,
) -> None:
    order_id, number = _make_order(
        session_factory,
        "María",
        received=datetime.now().replace(microsecond=0),
        estimated=datetime.now() + timedelta(days=1),
    )
    page = HomePage(session_factory)
    qtbot.addWidget(page)
    rows = page.list_rows("latest")
    assert len(rows) == 1
    assert number in rows[0]
    assert "María" in rows[0]
    assert page.list_rows("overdue")
    assert number not in page.list_rows("overdue")[0]

    requested: list[int] = []
    page.order_requested.connect(requested.append)
    listing = page.findChild(QListWidget, "dashboardList_latest")
    listing.itemDoubleClicked.emit(listing.item(0))
    assert requested == [order_id]

    opened: list[int] = []
    monkeypatch.setattr(
        OrdersPage, "open_order", lambda self, order_number: opened.append(order_number)
    )
    window = MainWindow(session_factory)
    qtbot.addWidget(window)
    home_list = window.home_page.findChild(QListWidget, "dashboardList_upcoming")
    home_list.itemActivated.emit(home_list.item(0))
    assert opened == [order_id]
    assert window._tabs.currentWidget() is window.orders_page
