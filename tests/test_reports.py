"""Pruebas de los reportes del taller y de la exportación CSV (§14)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from luciotech.database.enums import (
    BudgetLineType,
    OrderState,
    PaymentMethod,
    PaymentType,
    Priority,
)
from luciotech.database.models import Customer, Equipment
from luciotech.database.repositories import CustomerRepository, EquipmentRepository
from luciotech.services.budget_service import add_line
from luciotech.services.order_detail_service import mark_delivered, register_payment
from luciotech.services.order_service import create_service_order
from luciotech.services.report_service import (
    REPORT_KINDS,
    build_report,
    default_file_name,
    report_label,
    write_csv,
)
from luciotech.services.state_service import change_order_state
from luciotech.ui.labels import equipment_type_label, state_label

MARCH_START = date(2026, 3, 1)
MARCH_END = date(2026, 3, 31)


def _customer(session: Session, name: str) -> Customer:
    return CustomerRepository(session).add(Customer(nombre_completo=name))


def _order(
    session: Session,
    customer: Customer,
    *,
    entry: datetime,
    tipo: str = "Laptop",
    marca: str = "HP",
    costo: Decimal = Decimal("100.00"),
    anticipo: Decimal = Decimal("0.00"),
    estimada: datetime | None = None,
):
    equipment = EquipmentRepository(session).add(
        Equipment(customer=customer, tipo_equipo=tipo, marca=marca)
    )
    return create_service_order(
        session,
        customer=customer,
        equipment=equipment,
        usuario="Ing. Lucio",
        prioridad=Priority.NORMAL,
        fecha_ingreso=entry,
        fecha_estimada_entrega=estimada,
        costo_diagnostico=costo,
        anticipo=anticipo,
    )


@pytest.fixture
def workshop(session: Session) -> dict[str, object]:
    """Un taller pequeño con marzo completo: dos clientes, cuatro órdenes y dinero."""
    ana = _customer(session, "Ana Torres")
    luis = _customer(session, "Luis Paz")

    first = _order(session, ana, entry=datetime(2026, 3, 10, 9, 0))
    add_line(
        session,
        first,
        tipo=BudgetLineType.REPUESTO,
        descripcion="Pantalla 15\"",
        cantidad=Decimal("1"),
        precio_unitario=Decimal("50.00"),
    )
    add_line(
        session,
        first,
        tipo=BudgetLineType.MANO_OBRA,
        descripcion="Cambio de pantalla",
        cantidad=Decimal("2"),
        precio_unitario=Decimal("20.00"),
    )
    register_payment(
        session,
        first,
        tipo=PaymentType.ABONO,
        metodo=PaymentMethod.EFECTIVO,
        monto=Decimal("30.00"),
        usuario="Ing. Lucio",
        fecha=datetime(2026, 3, 11, 10, 0),
    )

    second = _order(
        session,
        luis,
        entry=datetime(2026, 3, 15, 9, 0),
        tipo="Computadora de escritorio",
        marca="Dell",
        costo=Decimal("200.00"),
    )
    mark_delivered(
        session, second, usuario="Ing. Lucio", fecha_entrega=datetime(2026, 3, 20, 12, 0)
    )

    _order(session, ana, entry=datetime(2026, 2, 1, 9, 0), marca="Lenovo")

    overdue = _order(
        session,
        luis,
        entry=datetime(2026, 2, 20, 9, 0),
        estimada=datetime(2026, 3, 1, 9, 0),
    )
    change_order_state(session, overdue, OrderState.EN_REPARACION, usuario="Ing. Lucio")

    session.commit()
    return {"ana": ana, "luis": luis, "first": first, "second": second, "overdue": overdue}


def test_received_report_filters_by_entry_date(session: Session, workshop: dict) -> None:
    table = build_report(session, "received", MARCH_START, MARCH_END)
    numbers = [row[0] for row in table.rows]
    assert numbers == ["OT-2026-000001", "OT-2026-000002"]


def test_delivered_report_uses_the_delivery_date(session: Session, workshop: dict) -> None:
    table = build_report(session, "delivered", MARCH_START, MARCH_END)
    assert [row[0] for row in table.rows] == ["OT-2026-000002"]
    assert table.totals is not None and "200.00" in table.totals[4]


def test_pending_report_leaves_out_closed_orders(session: Session, workshop: dict) -> None:
    table = build_report(session, "pending", MARCH_START, MARCH_END)
    assert [row[0] for row in table.rows] == ["OT-2026-000001"]


def test_grouped_reports_count_by_type_brand_and_state(session: Session, workshop: dict) -> None:
    by_type = dict(build_report(session, "by_type", MARCH_START, MARCH_END).rows)
    assert by_type[equipment_type_label("Laptop")] == "1"
    assert by_type[equipment_type_label("Computadora de escritorio")] == "1"

    by_brand = dict(build_report(session, "by_brand", MARCH_START, MARCH_END).rows)
    assert by_brand["HP"] == "1" and by_brand["Dell"] == "1"

    by_state = dict(build_report(session, "by_state", MARCH_START, MARCH_END).rows)
    assert by_state[state_label(OrderState.RECIBIDO.value)] == "1"
    assert by_state[state_label(OrderState.ENTREGADO.value)] == "1"


def test_overdue_report_lists_orders_whose_estimate_passed(session: Session, workshop: dict) -> None:
    table = build_report(session, "overdue", date(2026, 3, 15), date(2026, 3, 31))
    assert [row[0] for row in table.rows] == ["OT-2026-000004"]


def test_unrepairable_report_is_empty_without_such_orders(session: Session, workshop: dict) -> None:
    table = build_report(session, "unrepairable", MARCH_START, MARCH_END)
    assert table.is_empty()


def test_economic_summary_adds_payments_parts_and_labour(session: Session, workshop: dict) -> None:
    table = build_report(session, "income", MARCH_START, MARCH_END)
    # El orden de las filas es estable: cobrado, día, semana, mes, repuestos, mano de
    # obra y saldo. Se comprueba por posición para no depender de la traducción.
    amounts = [row[1] for row in table.rows]
    assert amounts[0] == "30.00 USD"
    assert amounts[4] == "50.00 USD"
    assert amounts[5] == "40.00 USD"
    # Saldo: 160 de la primera (190 − 30 pagados) + 200 de la entregada sin cobrar.
    assert amounts[6] == "360.00 USD"


def test_payments_report_shows_net_amounts(session: Session, workshop: dict) -> None:
    table = build_report(session, "payments", MARCH_START, MARCH_END)
    assert len(table.rows) == 1
    assert table.rows[0][1] == "OT-2026-000001"
    assert table.rows[0][0].startswith("11/03/2026")
    assert table.rows[0][4] == "30.00 USD"
    assert table.totals is not None and table.totals[4] == "30.00 USD"


def test_balances_report_only_lists_orders_with_debt(session: Session, workshop: dict) -> None:
    table = build_report(session, "balances", MARCH_START, MARCH_END)
    # La entregada sin cobrar también debe: entregar no es cobrar.
    assert [row[0] for row in table.rows] == ["OT-2026-000001", "OT-2026-000002"]
    assert table.rows[0][4] == "160.00 USD"
    assert table.rows[1][4] == "200.00 USD"
    assert table.totals is not None and table.totals[4] == "360.00 USD"


def test_frequent_customers_counts_orders_per_customer(session: Session, workshop: dict) -> None:
    table = build_report(session, "frequent", MARCH_START, MARCH_END)
    assert [row[0] for row in table.rows] == ["Ana Torres", "Luis Paz"]
    assert table.rows[0][1] == "1"


def test_parts_report_groups_by_description(session: Session, workshop: dict) -> None:
    table = build_report(session, "parts", MARCH_START, MARCH_END)
    assert table.rows == [("Pantalla 15\"", "1", "50.00 USD")]
    assert table.totals is not None and table.totals[2] == "50.00 USD"


def test_every_declared_report_can_be_built(session: Session, workshop: dict) -> None:
    for kind in REPORT_KINDS:
        table = build_report(session, kind.key, MARCH_START, MARCH_END)
        assert table.headers, kind.key


def test_an_unknown_report_is_rejected(session: Session) -> None:
    with pytest.raises(KeyError):
        build_report(session, "inventado", MARCH_START, MARCH_END)
    with pytest.raises(KeyError):
        report_label("inventado")


def test_the_date_range_is_inclusive_and_swaps_when_reversed(session: Session, workshop: dict) -> None:
    forward = build_report(session, "received", MARCH_START, MARCH_END)
    backward = build_report(session, "received", MARCH_END, MARCH_START)
    assert forward.rows == backward.rows


def test_csv_export_writes_headers_rows_and_totals(
    session: Session, workshop: dict, tmp_path: Path
) -> None:
    table = build_report(session, "payments", MARCH_START, MARCH_END)
    target = tmp_path / default_file_name("payments", MARCH_START, MARCH_END)
    write_csv(table, target)

    raw = target.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # BOM para Excel
    lines = target.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].split(";") == list(table.headers)
    assert "OT-2026-000001" in lines[1]
    assert lines[-1].startswith("Total;")
