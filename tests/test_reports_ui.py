"""Pruebas de la pestaña de reportes: tabla, totales y exportación CSV (§14)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QLabel
from pytestqt.qtbot import QtBot
from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.enums import BudgetLineType, Priority
from luciotech.database.models import Customer, Equipment
from luciotech.database.repositories import CustomerRepository, EquipmentRepository
from luciotech.services.budget_service import add_line
from luciotech.services.order_service import create_service_order
from luciotech.ui.pages.reports_page import ReportsPage

ENTRY = datetime(2026, 3, 10, 9, 0)
START = date(2026, 3, 1)
END = date(2026, 3, 31)


@pytest.fixture
def with_order(session_factory: sessionmaker[Session]) -> sessionmaker[Session]:
    with session_factory() as session:
        customer = CustomerRepository(session).add(Customer(nombre_completo="Ana Torres"))
        equipment = EquipmentRepository(session).add(
            Equipment(customer=customer, tipo_equipo="Laptop", marca="HP")
        )
        order = create_service_order(
            session,
            customer=customer,
            equipment=equipment,
            usuario="Ing. Lucio",
            prioridad=Priority.NORMAL,
            fecha_ingreso=ENTRY,
            costo_diagnostico=Decimal("100.00"),
        )
        add_line(
            session,
            order,
            tipo=BudgetLineType.REPUESTO,
            descripcion="Teclado",
            cantidad=Decimal("1"),
            precio_unitario=Decimal("25.00"),
        )
        session.commit()
    return session_factory


def test_reports_page_shows_the_selected_report(
    qtbot: QtBot, with_order: sessionmaker[Session]
) -> None:
    page = ReportsPage(with_order)
    qtbot.addWidget(page)
    page.select_kind("received")
    page.set_range(START, END)

    assert page.row_count() == 1
    assert page.cell_text(0, 0) == "OT-2026-000001"
    assert page.cell_text(0, 2) == "Ana Torres"


def test_changing_the_report_changes_the_table(
    qtbot: QtBot, with_order: sessionmaker[Session]
) -> None:
    page = ReportsPage(with_order)
    qtbot.addWidget(page)
    page.set_range(START, END)

    page.select_kind("by_type")
    assert page.row_count() == 2  # una fila de datos y la de totales
    assert page.cell_text(1, 1) == "1"

    page.select_kind("payments")
    assert page.row_count() == 1  # sin pagos ni fila de totales vacía
    assert page.cell_text(0, 0) == "Total"


def test_csv_export_writes_the_current_table(
    qtbot: QtBot, with_order: sessionmaker[Session], tmp_path: Path
) -> None:
    page = ReportsPage(with_order)
    qtbot.addWidget(page)
    page.select_kind("received")
    page.set_range(START, END)

    target = tmp_path / "reporte.csv"
    assert page.export_csv_to(target)
    content = target.read_text(encoding="utf-8-sig")
    assert "OT-2026-000001" in content
    assert "Ana Torres" in content


def test_export_without_data_does_nothing(
    qtbot: QtBot, session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    page = ReportsPage(session_factory)
    qtbot.addWidget(page)
    page._table_data = None
    assert not page.export_csv_to(tmp_path / "vacio.csv")


def test_empty_range_shows_no_rows(
    qtbot: QtBot, with_order: sessionmaker[Session]
) -> None:
    page = ReportsPage(with_order)
    qtbot.addWidget(page)
    page.select_kind("received")
    page.set_range(date(2025, 1, 1), date(2025, 1, 31))
    assert page.row_count() == 0


def test_the_chart_is_replaced_on_every_refresh(
    qtbot: QtBot, with_order: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Con Charts instalado, el gráfico se actualiza; sin él, la tabla sigue igual."""
    from luciotech.services.report_service import ReportTable
    from luciotech.ui.pages import reports_page

    built: list[QLabel] = []

    def fake_chart(table: ReportTable) -> QLabel:
        label = QLabel(table.title)
        built.append(label)
        return label

    monkeypatch.setattr(reports_page, "build_bar_chart", fake_chart)
    page = ReportsPage(with_order)
    qtbot.addWidget(page)

    assert page.chart_widget() is built[0]
    assert built[0].text() == page._table_data.title  # type: ignore[union-attr]

    page.select_kind("by_type")
    assert len(built) == 2
    assert page.chart_widget() is built[1]
    assert page.row_count() > 0


def test_the_page_works_when_charts_are_not_installed(
    qtbot: QtBot, with_order: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    from luciotech.ui.pages import reports_page

    monkeypatch.setattr(reports_page, "build_bar_chart", lambda _table: None)
    page = ReportsPage(with_order)
    qtbot.addWidget(page)

    assert page.chart_widget() is None
    page.select_kind("income")
    assert page.row_count() > 0
