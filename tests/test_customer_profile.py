"""Pruebas de la ficha completa del cliente (§7.1)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest
from pytestqt.qtbot import QtBot
from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.enums import OrderState, PaymentMethod, PaymentType
from luciotech.database.models import ServiceOrder
from luciotech.services.customer_profile_service import customer_profile
from luciotech.services.customer_service import CustomerData
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.order_detail_service import register_payment
from luciotech.services.order_service import soft_delete_order
from luciotech.services.reception_service import ReceptionData, register_reception
from luciotech.ui import documents
from luciotech.ui.dialogs.customer_profile_dialog import CustomerProfileDialog

USER = "Ing. Lucio"


def _reception(
    *,
    entry: datetime,
    customer_id: int | None = None,
    equipment_id: int | None = None,
    serial: str = "SN-1",
    cost: str = "100",
    advance: str = "0",
) -> ReceptionData:
    return ReceptionData(
        equipment=EquipmentData(
            cliente_id=customer_id,
            tipo_equipo="Laptop",
            marca="Dell",
            modelo="Inspiron 1750",
            numero_serie=serial,
        ),
        customer_id=customer_id,
        new_customer=None
        if customer_id is not None
        else CustomerData(
            nombre_completo="Ana Torres",
            numero_identificacion="1301206320",
            telefono_principal="0991234567",
            correo_electronico="ana@ejemplo.com",
            direccion="Av. Siempre Viva 742",
        ),
        equipment_id=equipment_id,
        fecha_ingreso=entry,
        tecnico_responsable=USER,
        costo_diagnostico=Decimal(cost),
        anticipo=Decimal(advance),
        usuario=USER,
    )


@pytest.fixture
def profile_data(session_factory: sessionmaker[Session]) -> int:
    """Cliente con dos equipos, tres órdenes (una en la papelera) y dos pagos."""
    with session_factory() as session:
        first = register_reception(session, _reception(entry=datetime(2026, 1, 10, 9, 0)))
        session.flush()
        customer_id = first.cliente_id
        equipment_id = first.equipo_id
        second = register_reception(
            session,
            _reception(
                entry=datetime(2026, 2, 20, 9, 0),
                customer_id=customer_id,
                equipment_id=equipment_id,
                cost="250",
                advance="50",
            ),
        )
        third = register_reception(
            session,
            _reception(
                entry=datetime(2026, 3, 5, 9, 0),
                customer_id=customer_id,
                serial="SN-2",
                cost="80",
            ),
        )
        register_payment(
            session,
            first,
            tipo=PaymentType.ABONO,
            metodo=PaymentMethod.EFECTIVO,
            monto=Decimal("40"),
            usuario=USER,
            fecha=datetime(2026, 1, 12, 10, 0),
        )
        register_payment(
            session,
            second,
            tipo=PaymentType.ABONO,
            metodo=PaymentMethod.TRANSFERENCIA,
            monto=Decimal("100"),
            usuario=USER,
            fecha=datetime(2026, 2, 22, 10, 0),
        )
        soft_delete_order(session, third, datetime(2026, 3, 6, 10, 0), usuario=USER)
        session.commit()
        return customer_id


def test_profile_gathers_orders_equipment_and_payments(
    session_factory: sessionmaker[Session], profile_data: int
) -> None:
    with session_factory() as session:
        profile = customer_profile(session, profile_data)

    assert profile is not None
    assert profile.nombre_completo == "Ana Torres"
    assert len(profile.orders) == 2
    assert profile.deleted_orders == 1
    assert len(profile.equipment) == 2
    assert profile.equipment[0].ordenes == 2
    assert profile.equipment[1].ordenes == 0
    assert len(profile.payments) == 2
    assert profile.total_payments == Decimal("140.00")
    assert profile.total_advances == Decimal("50.00")
    assert profile.total_paid == Decimal("190.00")
    assert profile.total_billed == Decimal("350.00")
    assert profile.balance == Decimal("160.00")
    assert profile.last_visit == datetime(2026, 2, 20, 9, 0)
    assert profile.first_order == datetime(2026, 1, 10, 9, 0)
    assert profile.open_orders == 2


def test_cancelled_orders_do_not_count_towards_the_balance(
    session_factory: sessionmaker[Session], profile_data: int
) -> None:
    with session_factory() as session:
        order = session.query(ServiceOrder).filter_by(activo=True).first()
        order.estado = OrderState.CANCELADO.value
        session.commit()
        profile = customer_profile(session, profile_data)

    assert profile is not None
    assert profile.balance == Decimal("100.00")
    assert profile.total_billed == Decimal("250.00")
    assert profile.total_payments == Decimal("100.00")
    assert profile.total_paid == Decimal("150.00")


def test_missing_customer_returns_none(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as session:
        assert customer_profile(session, 9999) is None


def test_dialog_shows_the_three_tables(
    qtbot: QtBot, session_factory: sessionmaker[Session], profile_data: int
) -> None:
    dialog = CustomerProfileDialog(session_factory, profile_data)
    qtbot.addWidget(dialog)

    assert dialog.order_count() == 2
    assert dialog.equipment_count() == 2
    assert dialog.payment_count() == 2
    assert "160.00" in dialog.summary_text()
    assert dialog._tabs.count() == 3


def test_history_html_contains_the_profile_data(
    session_factory: sessionmaker[Session], profile_data: int
) -> None:
    with session_factory() as session:
        profile = customer_profile(session, profile_data)
        html = documents.customer_history_html(session, profile)

    assert "Ana Torres" in html
    assert "1301206320" in html
    assert "OT-2026-000001" in html
    assert "Dell Inspiron 1750" in html
    assert "140.00" in html
    assert "160.00" in html


def test_print_history_opens_the_preview(
    session_factory: sessionmaker[Session],
    profile_data: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_print(html, parent, title, **kwargs):
        captured["html"] = html
        captured["title"] = title
        captured["pdf_name"] = kwargs.get("pdf_name")

    monkeypatch.setattr(documents, "print_document", fake_print)

    assert documents.print_customer_history(session_factory, profile_data, None, USER)
    assert "Ana Torres" in captured["html"]
    assert captured["pdf_name"].endswith("_Ana-Torres.pdf")
