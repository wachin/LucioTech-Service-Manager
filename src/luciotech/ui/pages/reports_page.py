"""Pestaña de reportes: filtro por fechas, tabla, CSV e impresión (§14)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from PyQt6.QtCore import QDate
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from luciotech.config import DEFAULT_PAGE_MARGIN_MM, DEFAULT_PAPER_SIZE
from luciotech.services.report_service import (
    REPORT_KINDS,
    ReportTable,
    build_report,
    default_file_name,
    report_label,
    write_csv,
)
from luciotech.services.settings_service import page_margin_mm, paper_size
from luciotech.ui.charts import build_bar_chart
from luciotech.ui.documents import print_document


class ReportsPage(QWidget):
    """Elige un reporte y un rango de fechas, lo pinta y lo exporta."""

    def __init__(
        self, session_factory: sessionmaker[Session], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        self._table_data: ReportTable | None = None
        self._chart: QWidget | None = None

        self._kind = QComboBox()
        for kind in REPORT_KINDS:
            self._kind.addItem(report_label(kind.key), kind.key)

        today = date.today()
        self._start = QDateEdit(QDate(today.year, today.month, 1))
        self._end = QDateEdit(QDate(today.year, today.month, today.day))
        for editor in (self._start, self._end):
            editor.setCalendarPopup(True)
            editor.setDisplayFormat("dd/MM/yyyy")

        self._status = QLabel()
        self._table = QTableWidget()
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.verticalHeader().setVisible(False)

        export_button = QPushButton(self.tr("Export CSV"))
        export_button.clicked.connect(self._export_csv)
        print_button = QPushButton(self.tr("Print"))
        print_button.clicked.connect(self._print)

        filters = QHBoxLayout()
        filters.addWidget(QLabel(self.tr("Report")))
        filters.addWidget(self._kind, 1)
        filters.addWidget(QLabel(self.tr("From")))
        filters.addWidget(self._start)
        filters.addWidget(QLabel(self.tr("To")))
        filters.addWidget(self._end)
        filters.addStretch(1)
        filters.addWidget(export_button)
        filters.addWidget(print_button)

        layout = QVBoxLayout(self)
        layout.addLayout(filters)
        layout.addWidget(self._table, 1)
        layout.addWidget(self._status)

        self._kind.currentIndexChanged.connect(lambda _index: self.refresh())
        self._start.dateChanged.connect(lambda _value: self.refresh())
        self._end.dateChanged.connect(lambda _value: self.refresh())
        self.refresh()

    # API para las pruebas y para la ventana principal

    def current_kind(self) -> str:
        return str(self._kind.currentData())

    def row_count(self) -> int:
        return self._table.rowCount()

    def cell_text(self, row: int, column: int) -> str:
        item = self._table.item(row, column)
        return item.text() if item is not None else ""

    def chart_widget(self) -> QWidget | None:
        """Gráfico visible ahora, o `None` si no hay PyQt6-Charts o no hay datos."""
        return self._chart

    def select_kind(self, key: str) -> None:
        index = self._kind.findData(key)
        if index >= 0:
            self._kind.setCurrentIndex(index)

    def set_range(self, start: date, end: date) -> None:
        self._start.setDate(QDate(start.year, start.month, start.day))
        self._end.setDate(QDate(end.year, end.month, end.day))
        self.refresh()

    # Comportamiento

    def refresh(self) -> None:
        start = self._start.date().toPyDate()
        end = self._end.date().toPyDate()
        try:
            with self._session_factory() as session:
                table = build_report(session, self.current_kind(), start, end)
        except SQLAlchemyError:
            QMessageBox.critical(
                self,
                self.windowTitle(),
                self.tr("The report could not be calculated."),
            )
            return
        self._table_data = table
        self._fill_table(table)
        self._replace_chart(table)
        self._status.setText(self.tr("Rows: %1").replace("%1", str(len(table.rows))))

    def _replace_chart(self, table: ReportTable) -> None:
        """Pinta el gráfico opcional encima de la tabla; sin Charts no hay nada que quitar."""
        if self._chart is not None:
            self.layout().removeWidget(self._chart)
            self._chart.deleteLater()
            self._chart = None
        chart = build_bar_chart(table)
        if chart is not None:
            self.layout().insertWidget(1, chart)
            self._chart = chart

    def _fill_table(self, table: ReportTable) -> None:
        self._table.clear()
        self._table.setColumnCount(len(table.headers))
        self._table.setHorizontalHeaderLabels(list(table.headers))
        has_totals = table.totals is not None
        self._table.setRowCount(len(table.rows) + (1 if has_totals else 0))

        for row_index, values in enumerate(table.rows):
            for column, value in enumerate(values):
                self._table.setItem(row_index, column, QTableWidgetItem(value))

        if has_totals and table.totals is not None:
            bold = QFont()
            bold.setBold(True)
            for column, value in enumerate(table.totals):
                item = QTableWidgetItem(value)
                item.setFont(bold)
                self._table.setItem(len(table.rows), column, item)

        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        if len(table.headers) > 1:
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

    def export_csv_to(self, path: Path) -> bool:
        """Vuelca la tabla actual. Devuelve `False` si no hay nada calculado."""
        if self._table_data is None:
            return False
        write_csv(self._table_data, path)
        return True

    def _export_csv(self) -> None:
        if self._table_data is None:
            return
        suggested = default_file_name(
            self.current_kind(), self._start.date().toPyDate(), self._end.date().toPyDate()
        )
        chosen, _ = QFileDialog.getSaveFileName(
            self, self.tr("Export CSV"), suggested, "CSV (*.csv)"
        )
        if not chosen:
            return
        try:
            self.export_csv_to(Path(chosen))
        except OSError:
            QMessageBox.critical(
                self, self.windowTitle(), self.tr("The file could not be written.")
            )
            return
        self._status.setText(self.tr("Saved to %1").replace("%1", chosen))

    def _print(self) -> None:
        if self._table_data is None:
            return
        with self._session_factory() as session:
            paper = paper_size(session)
            margin = page_margin_mm(session)
        print_document(
            report_html(self._table_data, self._start.date().toPyDate(), self._end.date().toPyDate()),
            self,
            self._table_data.title,
            paper=paper or DEFAULT_PAPER_SIZE,
            margin_mm=margin or DEFAULT_PAGE_MARGIN_MM,
            pdf_name=default_file_name(
                self.current_kind(),
                self._start.date().toPyDate(),
                self._end.date().toPyDate(),
            ).replace(".csv", ".pdf"),
        )


def report_html(table: ReportTable, start: date, end: date) -> str:
    """HTML del reporte para la vista previa y el PDF (§13.2)."""
    head = "".join(
        f'<th style="text-align:left; border-bottom:1pt solid #000; padding:1pt 4pt;">{header}</th>'
        for header in table.headers
    )
    body = []
    for values in table.rows:
        cells = "".join(
            f'<td style="padding:0.5pt 4pt; vertical-align:top;">{value}</td>' for value in values
        )
        body.append(f"<tr>{cells}</tr>")
    if table.totals is not None:
        cells = "".join(
            f'<td style="padding:0.5pt 4pt; font-weight:bold;">{value}</td>'
            for value in table.totals
        )
        body.append(f"<tr>{cells}</tr>")
    return (
        "<html><body>"
        f'<h2 style="margin:0 0 2pt 0;">{table.title}</h2>'
        f'<p style="margin:0 0 6pt 0;">{start.strftime("%d/%m/%Y")} — '
        f'{end.strftime("%d/%m/%Y")}</p>'
        '<table width="100%" cellspacing="0" cellpadding="0">'
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"
        "</body></html>"
    )
