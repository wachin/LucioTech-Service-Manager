"""Pruebas de los gráficos opcionales de Informes (§14)."""

from __future__ import annotations

import importlib.util

from luciotech.services.report_service import ReportTable
from luciotech.ui import charts


def test_the_optional_dependency_is_detected_without_importing_it() -> None:
    assert isinstance(charts.charts_available(), bool)


def test_no_chart_is_built_when_qtcharts_is_missing(monkeypatch) -> None:
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
    table = ReportTable(
        title="Equipos por tipo",
        headers=("Tipo", "Cantidad"),
        rows=[("Laptop", "3"), ("Impresora", "2")],
    )

    assert charts.build_bar_chart(table) is None


def test_no_chart_is_built_for_an_empty_report(monkeypatch) -> None:
    monkeypatch.setattr(charts, "charts_available", lambda: True)
    table = ReportTable(title="Sin datos", headers=("Tipo", "Cantidad"))

    assert charts.build_bar_chart(table) is None


def test_the_last_numeric_column_is_chosen() -> None:
    table = ReportTable(
        title="Resumen",
        headers=("Concepto", "Detalle", "Importe"),
        rows=[("Repuestos", "Teclado", "25.00 USD"), ("Mano de obra", "1 h", "80.00 USD")],
        totals=("Total", "", "105.00 USD"),
    )

    numeric = charts._numeric_column(table)

    assert numeric is not None
    column, values = numeric
    assert column == 2
    assert values == [25.0, 80.0]


def test_a_report_without_numbers_has_no_chart() -> None:
    table = ReportTable(
        title="Clientes",
        headers=("Nombre", "Teléfono"),
        rows=[("Ana Torres", "sin teléfono")],
    )

    assert charts._numeric_column(table) is None
