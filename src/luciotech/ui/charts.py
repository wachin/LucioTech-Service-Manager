"""Gráficos opcionales de los informes (§14).

PyQt6-Charts **no** es una dependencia obligatoria: si no está instalada, `build_bar_chart`
devuelve `None` y la pestaña de informes sigue mostrando la tabla, exportando CSV e
imprimiendo exactamente igual. Se comprueba en tiempo de ejecución y no al importar, para
que un entorno sin el módulo pueda arrancar la aplicación.
"""

from __future__ import annotations

import importlib.util
import re

from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget

from luciotech.services.report_service import ReportTable

_NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")


def charts_available() -> bool:
    """Indica si el paquete opcional PyQt6-Charts está instalado."""
    try:
        return importlib.util.find_spec("PyQt6.QtCharts") is not None
    except (ImportError, ValueError):
        return False


def _numeric_column(table: ReportTable) -> tuple[int, list[float]] | None:
    """Última columna que se pueda dibujar como barras, con sus valores."""
    columns = (
        reversed(table.right_columns)
        if table.right_columns
        else reversed(range(len(table.headers)))
    )
    for column in columns:
        values: list[float] = []
        for row in table.rows:
            if column >= len(row):
                break
            match = _NUMBER.search(row[column].replace(",", ""))
            if match is None:
                break
            values.append(float(match.group(0).replace(",", ".")))
        else:
            if values:
                return column, values
    return None


def build_bar_chart(table: ReportTable) -> QWidget | None:
    """Devuelve un gráfico de barras sencillo, o `None` si no se puede dibujar.

    Se usa la última columna numérica del informe: en los listados de conteos es el total
    y en el resumen económico es el importe. La primera columna son las etiquetas.
    """
    if not charts_available() or not table.rows:
        return None
    try:
        from PyQt6.QtCharts import (
            QBarCategoryAxis,
            QBarSeries,
            QBarSet,
            QChart,
            QChartView,
        )
    except ImportError:
        return None

    numeric = _numeric_column(table)
    if numeric is None:
        return None
    column, values = numeric
    labels = [row[0] if row else "" for row in table.rows]

    bar_set = QBarSet(table.headers[column] if column < len(table.headers) else "")
    for value in values:
        bar_set.append(value)

    series = QBarSeries()
    series.append(bar_set)

    chart = QChart()
    chart.addSeries(series)
    chart.setTitle(table.title)
    chart.createDefaultAxes()
    categories = QBarCategoryAxis()
    categories.append(labels)
    chart.setAxisX(categories, series)

    view = QChartView(chart)
    view.setRenderHint(QPainter.RenderHint.Antialiasing)
    view.setMinimumHeight(180)
    view.setMaximumHeight(280)
    return view
