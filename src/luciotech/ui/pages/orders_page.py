"""Lista de órdenes con filtros básicos y acceso a nueva recepción (§10, alcance Fase 1)."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from html import escape
from pathlib import Path

from PyQt6.QtCore import QDate, QSettings, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from luciotech.config import (
    DEFAULT_PAGE_MARGIN_MM,
    DEFAULT_PAPER_SIZE,
    DEFAULT_USER,
)
from luciotech.database.enums import OrderState, Priority
from luciotech.database.models import ServiceOrder
from luciotech.services.order_query_service import (
    PERIOD_DELIVERED_THIS_MONTH,
    PERIOD_RECEIVED_TODAY,
    OrderFilter,
    search_orders,
)
from luciotech.services.order_service import soft_delete_order
from luciotech.services.report_service import ReportTable, write_csv
from luciotech.services.settings_service import (
    equipment_types,
    page_margin_mm,
    paper_size,
)
from luciotech.ui.dialogs.order_detail_dialog import OrderDetailDialog
from luciotech.ui.dialogs.reception_dialog import ReceptionDialog
from luciotech.ui.documents import print_document, print_order_receipt
from luciotech.ui.formatting import format_datetime, format_money
from luciotech.ui.labels import equipment_type_label, priority_label, state_label
from luciotech.ui.status_badge import StateBadgeDelegate

# El nombre del técnico sale de la sesión abierta (`MainWindow`), no de una constante: es el
# que queda en el historial y el que se imprime. `DEFAULT_USER` solo cubre las llamadas
# antiguas y las pruebas.
OPERATOR = DEFAULT_USER

ANY = ""
NO_DATE = date(1900, 1, 1)
SEARCH_DEBOUNCE_MS = 250
SETTINGS_COLUMNS = "orders/columns_visible"
SETTINGS_WIDTHS = "orders/column_widths"
COLUMNS = (
    "Order number",
    "Received on",
    "Customer",
    "Phone",
    "Equipment type",
    "Brand and model",
    "Serial number",
    "Reported problem",
    "Status",
    "Priority",
    "Estimated date",
    "Total",
    "Balance",
)
STATE_COLUMN = COLUMNS.index("Status")
TOTAL_COLUMN = COLUMNS.index("Total")
BALANCE_COLUMN = COLUMNS.index("Balance")


class _SortableItem(QTableWidgetItem):
    """Celda que ordena por fecha o importe, no por el texto ya formateado."""

    def __init__(self, text: str, key: object, data: object | None = None) -> None:
        super().__init__(text)
        self._key = key
        if data is not None:
            self.setData(Qt.ItemDataRole.UserRole, data)

    def __lt__(self, other: QTableWidgetItem) -> bool:
        if isinstance(other, _SortableItem):
            try:
                return self._key < other._key  # type: ignore[operator]
            except TypeError:
                return str(self._key).casefold() < str(other._key).casefold()
        return super().__lt__(other)


class OrdersPage(QWidget):
    data_changed = pyqtSignal()

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        usuario: str = OPERATOR,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        self._usuario = usuario

        self._text = QLineEdit()
        self._text.setPlaceholderText(self.tr("Number, customer, phone, serial, brand or model"))
        self._text.setClearButtonEnabled(True)
        self._state = QComboBox()
        self._priority = QComboBox()
        self._equipment_type = QComboBox()
        self._only_balance = QCheckBox(self.tr("With an outstanding balance"))
        self._period = QComboBox()
        self._period.addItem(self.tr("Any date"), ANY)
        self._period.addItem(self.tr("Received today"), PERIOD_RECEIVED_TODAY)
        self._period.addItem(self.tr("Delivered this month"), PERIOD_DELIVERED_THIS_MONTH)

        self._order_number = QLineEdit()
        self._order_number.setPlaceholderText(self.tr("Order number"))
        self._customer = QLineEdit()
        self._customer.setPlaceholderText(self.tr("Customer"))
        self._phone = QLineEdit()
        self._phone.setPlaceholderText(self.tr("Phone"))
        self._brand = QLineEdit()
        self._brand.setPlaceholderText(self.tr("Brand"))
        self._serial = QLineEdit()
        self._serial.setPlaceholderText(self.tr("Serial number"))
        self._technician = QLineEdit()
        self._technician.setPlaceholderText(self.tr("Technician"))
        self._date_from = QDateEdit(NO_DATE, self)
        self._date_to = QDateEdit(NO_DATE, self)
        for date_edit in (self._date_from, self._date_to):
            date_edit.setMinimumDate(NO_DATE)
            date_edit.setCalendarPopup(True)
            date_edit.setDisplayFormat("dd/MM/yyyy")
            date_edit.setSpecialValueText(self.tr("Any date"))
            date_edit.setToolTip(self.tr("Leave at 'Any date' to ignore this bound"))
        self._only_overdue = QCheckBox(self.tr("Overdue"))

        self._export_button = QPushButton(self.tr("Export CSV"))
        self._export_button.clicked.connect(self._export_csv)
        self._print_button = QPushButton(self.tr("Print list"))
        self._print_button.clicked.connect(self._print_list)
        self._new_button = QPushButton(self.tr("New reception"))
        self._new_button.clicked.connect(self._new_reception)
        self._delete_button = QPushButton(self.tr("Delete"))
        self._delete_button.setToolTip(self.tr("Sends the selected orders to the trash"))
        self._delete_button.clicked.connect(self._delete_selected)
        self._order_ids: list[int] = []

        self._state.addItem(self.tr("All statuses"), ANY)
        for state in OrderState:
            self._state.addItem(state_label(state.value), state.value)
        self._priority.addItem(self.tr("All priorities"), ANY)
        for priority in Priority:
            self._priority.addItem(priority_label(priority.value), priority.value)

        filters = QHBoxLayout()
        filters.addWidget(self._text, 2)
        filters.addWidget(self._state)
        filters.addWidget(self._priority)
        filters.addWidget(self._equipment_type)
        filters.addWidget(self._only_balance)
        filters.addWidget(self._period)
        filters.addWidget(self._new_button)
        filters.addWidget(self._delete_button)
        filters.addWidget(self._export_button)
        filters.addWidget(self._print_button)

        more_filters = QGroupBox(self.tr("More filters"), self)
        more_filters.setCheckable(True)
        more_filters.setChecked(False)
        more_layout = QGridLayout(more_filters)
        more_layout.addWidget(self._order_number, 0, 0)
        more_layout.addWidget(self._customer, 0, 1)
        more_layout.addWidget(self._phone, 0, 2)
        more_layout.addWidget(self._brand, 0, 3)
        more_layout.addWidget(self._serial, 1, 0)
        more_layout.addWidget(self._technician, 1, 1)
        more_layout.addWidget(self._date_from, 1, 2)
        more_layout.addWidget(self._date_to, 1, 3)
        more_layout.addWidget(self._only_overdue, 1, 4)

        self._table = QTableWidget(0, len(COLUMNS))
        self._table.setHorizontalHeaderLabels([self.tr(c) for c in COLUMNS])
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.setItemDelegateForColumn(STATE_COLUMN, StateBadgeDelegate(self._table))
        self._header = self._table.horizontalHeader()
        self._header.setStretchLastSection(True)
        self._header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._header.customContextMenuRequested.connect(self._show_header_menu)
        self._header.sectionResized.connect(self._save_layout)
        self._table.setSortingEnabled(True)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._show_row_menu)
        self._restoring_layout = False
        self._table.doubleClicked.connect(lambda _index: self.open_selected())

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(SEARCH_DEBOUNCE_MS)
        self._search_timer.timeout.connect(self.refresh)

        self._text.textChanged.connect(lambda _text: self._queue_search())
        for line_edit in (
            self._order_number,
            self._customer,
            self._phone,
            self._brand,
            self._serial,
            self._technician,
        ):
            line_edit.textChanged.connect(lambda _text: self._queue_search())
        self._state.currentIndexChanged.connect(lambda _index: self.refresh())
        self._priority.currentIndexChanged.connect(lambda _index: self.refresh())
        self._equipment_type.currentIndexChanged.connect(lambda _index: self.refresh())
        self._only_balance.toggled.connect(lambda _checked: self.refresh())
        self._only_overdue.toggled.connect(lambda _checked: self.refresh())
        self._period.currentIndexChanged.connect(lambda _index: self.refresh())
        self._date_from.dateChanged.connect(lambda _date: self.refresh())
        self._date_to.dateChanged.connect(lambda _date: self.refresh())

        layout = QVBoxLayout(self)
        layout.addLayout(filters)
        layout.addWidget(more_filters)
        layout.addWidget(self._table)
        self._load_equipment_types()
        self._restore_layout()
        self.refresh()

    def _load_equipment_types(self) -> None:
        with self._session_factory() as session:
            types = equipment_types(session)
        self._equipment_type.clear()
        self._equipment_type.addItem(self.tr("All types"), ANY)
        for tipo in types:
            self._equipment_type.addItem(equipment_type_label(tipo), tipo)

    def current_filter(self) -> OrderFilter:
        return OrderFilter(
            text=self._text.text(),
            order_number=self._order_number.text(),
            customer=self._customer.text(),
            phone=self._phone.text(),
            brand=self._brand.text(),
            serial=self._serial.text(),
            technician=self._technician.text(),
            estado=self._state.currentData() or None,
            prioridad=self._priority.currentData() or None,
            tipo_equipo=self._equipment_type.currentData() or None,
            solo_con_saldo=self._only_balance.isChecked(),
            solo_con_retraso=self._only_overdue.isChecked(),
            period=self._period.currentData() or "",
            date_from=self._date_from.date().toPyDate()
            if self._date_from.date() > self._date_from.minimumDate()
            else None,
            date_to=self._date_to.date().toPyDate()
            if self._date_to.date() > self._date_to.minimumDate()
            else None,
        )

    def apply_filter(self, flt: OrderFilter) -> None:
        """Muestra los controles que corresponden a un filtro pedido desde el Inicio."""
        widgets = (
            self._text,
            self._order_number,
            self._customer,
            self._phone,
            self._brand,
            self._serial,
            self._technician,
            self._state,
            self._priority,
            self._equipment_type,
            self._only_balance,
            self._only_overdue,
            self._period,
            self._date_from,
            self._date_to,
        )
        self._search_timer.stop()
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self._text.setText(flt.text)
            self._order_number.setText(flt.order_number)
            self._customer.setText(flt.customer)
            self._phone.setText(flt.phone)
            self._brand.setText(flt.brand)
            self._serial.setText(flt.serial)
            self._technician.setText(flt.technician)
            self._select(self._state, flt.estado or ANY)
            self._select(self._priority, flt.prioridad or ANY)
            self._select(self._equipment_type, flt.tipo_equipo or ANY)
            self._select(self._period, flt.period or ANY)
            self._only_balance.setChecked(flt.solo_con_saldo)
            self._only_overdue.setChecked(flt.solo_con_retraso)
            self._set_date(self._date_from, flt.date_from)
            self._set_date(self._date_to, flt.date_to)
        finally:
            for widget in widgets:
                widget.blockSignals(False)
        self.refresh()

    def _queue_search(self) -> None:
        """Espera una pausa breve antes de consultar mientras se escribe (§10)."""
        self._search_timer.start(SEARCH_DEBOUNCE_MS)

    @staticmethod
    def _set_date(date_edit: QDateEdit, value: date | None) -> None:
        date_edit.setDate(
            QDate(value.year, value.month, value.day)
            if value is not None
            else date_edit.minimumDate()
        )

    @staticmethod
    def _select(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        combo.setCurrentIndex(index if index >= 0 else 0)

    def refresh(self) -> None:
        with self._session_factory() as session:
            orders = search_orders(session, self.current_filter())
            self._order_ids = [order.id for order in orders]
            rows = []
            for order in orders:
                brand_model = " ".join(
                    part for part in (order.equipment.marca, order.equipment.modelo) if part
                )
                estimated = order.fecha_estimada_entrega
                rows.append(
                    (
                        (
                            order.numero_orden,
                            format_datetime(order.fecha_ingreso),
                            order.customer.nombre_completo,
                            order.customer.telefono_principal or "",
                            equipment_type_label(order.equipment.tipo_equipo),
                            brand_model,
                            order.equipment.numero_serie or "",
                            (order.problema_reportado or "").replace("\n", " "),
                            state_label(order.estado),
                            priority_label(order.prioridad),
                            format_datetime(estimated),
                            format_money(order.total),
                            format_money(order.saldo_pendiente),
                        ),
                        (
                            order.numero_orden.casefold(),
                            order.fecha_ingreso,
                            order.customer.nombre_completo.casefold(),
                            (order.customer.telefono_principal or "").casefold(),
                            order.equipment.tipo_equipo.casefold(),
                            brand_model.casefold(),
                            (order.equipment.numero_serie or "").casefold(),
                            (order.problema_reportado or "").casefold(),
                            order.estado.casefold(),
                            order.prioridad.casefold(),
                            estimated or datetime.min,
                            Decimal(str(order.total)),
                            Decimal(str(order.saldo_pendiente)),
                        ),
                        order.id,
                        order.estado,
                    )
                )
        self._table.setRowCount(len(rows))
        for row, (cells, keys, order_id, raw_state) in enumerate(rows):
            for column, (value, key) in enumerate(zip(cells, keys)):
                data = (
                    order_id
                    if column == 0
                    else (raw_state if column == STATE_COLUMN else None)
                )
                self._table.setItem(row, column, _SortableItem(value, key, data))
        if not QSettings().value(SETTINGS_WIDTHS):
            self._table.resizeColumnsToContents()

    def focus_search(self) -> None:
        """Ctrl+F lleva el foco al cuadro de búsqueda principal (§22)."""
        self._text.setFocus()
        self._text.selectAll()

    def visible_row_count(self) -> int:
        return self._table.rowCount()

    def order_number_at(self, row: int) -> str:
        item = self._table.item(row, 0)
        return item.text() if item is not None else ""

    def order_id_at(self, row: int) -> int | None:
        """Lee el id de la celda, no de la posición: la tabla se puede ordenar."""
        item = self._table.item(row, 0)
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return value if isinstance(value, int) else (self._order_ids[row] if row < len(self._order_ids) else None)

    def _visible_columns(self) -> list[int]:
        return [
            column
            for column in range(self._table.columnCount())
            if not self._table.isColumnHidden(column)
        ]

    def _show_header_menu(self, position) -> None:
        """Menú de la cabecera para enseñar u ocultar columnas (§10)."""
        menu = QMenu(self)
        for column in range(self._table.columnCount()):
            title = self._table.horizontalHeaderItem(column).text()
            action = menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(not self._table.isColumnHidden(column))
            action.triggered.connect(
                lambda checked, col=column: self._toggle_column(col, checked)
            )
        menu.exec(self._header.viewport().mapToGlobal(position))

    def _toggle_column(self, column: int, checked: bool) -> None:
        if not checked and len(self._visible_columns()) == 1:
            action = self.sender()
            if isinstance(action, QAction):
                action.setChecked(True)
            return  # siempre debe quedar al menos una columna visible
        self._table.setColumnHidden(column, not checked)
        self._save_layout()

    def _save_layout(self, *_args: object) -> None:
        if self._restoring_layout:
            return
        settings = QSettings()
        visible = [not self._table.isColumnHidden(c) for c in range(self._table.columnCount())]
        widths = [self._table.columnWidth(c) for c in range(self._table.columnCount())]
        settings.setValue(SETTINGS_COLUMNS, json.dumps(visible))
        settings.setValue(SETTINGS_WIDTHS, json.dumps(widths))

    def _restore_layout(self) -> None:
        settings = QSettings()
        self._restoring_layout = True
        try:
            raw_visible = settings.value(SETTINGS_COLUMNS)
            if isinstance(raw_visible, str):
                visible = json.loads(raw_visible)
                if isinstance(visible, list) and len(visible) == self._table.columnCount():
                    for column, shown in enumerate(visible):
                        self._table.setColumnHidden(column, not bool(shown))
            raw_widths = settings.value(SETTINGS_WIDTHS)
            if isinstance(raw_widths, str):
                widths = json.loads(raw_widths)
                if isinstance(widths, list) and len(widths) == self._table.columnCount():
                    for column, width in enumerate(widths):
                        self._table.setColumnWidth(column, int(width))
        except (TypeError, ValueError):
            pass
        finally:
            self._restoring_layout = False

    def _show_row_menu(self, position) -> None:
        row = self._table.rowAt(position.y())
        if row < 0:
            return
        order_id = self.order_id_at(row)
        if order_id is None:
            return
        selected = {index.row() for index in self._table.selectionModel().selectedRows()}
        if row not in selected:
            self._table.selectRow(row)
        menu = QMenu(self)
        open_action = menu.addAction(self.tr("&Open order"))
        receipt_action = menu.addAction(self.tr("Print &receipt"))
        delete_action = menu.addAction(self.tr("&Move to trash"))
        chosen = menu.exec(self._table.viewport().mapToGlobal(position))
        if chosen is open_action:
            self.open_order(order_id)
        elif chosen is receipt_action:
            print_order_receipt(self._session_factory, order_id, self, printed_by=self._usuario)
        elif chosen is delete_action:
            self._delete_selected()

    def _export_csv(self) -> None:
        """Exporta el listado tal como se ve, con columnas y filas visibles."""
        columns = self._visible_columns()
        headers = tuple(self._table.horizontalHeaderItem(c).text() for c in columns)
        rows = [
            tuple(self._table.item(row, column).text() for column in columns)
            for row in range(self._table.rowCount())
            if all(self._table.item(row, column) is not None for column in columns)
        ]
        suggested = f"luciotech-orders-{date.today().isoformat()}.csv"
        chosen, _selected = QFileDialog.getSaveFileName(
            self, self.tr("Export CSV"), suggested, self.tr("CSV (*.csv)")
        )
        if not chosen:
            return
        write_csv(ReportTable(title=self.tr("Orders"), headers=headers, rows=rows), Path(chosen))

    def _print_list(self) -> None:
        """Imprime el listado filtrado con las columnas visibles (§10)."""
        columns = self._visible_columns()
        headers = tuple(self._table.horizontalHeaderItem(c).text() for c in columns)
        rows = [
            tuple(self._table.item(row, column).text() for column in columns)
            for row in range(self._table.rowCount())
            if all(self._table.item(row, column) is not None for column in columns)
        ]
        table = ReportTable(title=self.tr("Orders"), headers=headers, rows=rows)
        with self._session_factory() as session:
            paper = paper_size(session)
            margin = page_margin_mm(session)
        print_document(
            _orders_table_html(table),
            self,
            table.title,
            paper=paper or DEFAULT_PAPER_SIZE,
            margin_mm=margin or DEFAULT_PAGE_MARGIN_MM,
            pdf_name=f"luciotech-orders-{date.today().isoformat()}.pdf",
        )

    def open_selected(self) -> None:
        row = self._table.currentRow()
        if row < 0:
            return
        order_id = self.order_id_at(row)
        if order_id is not None:
            self.open_order(order_id)

    def open_order(self, order_id: int) -> None:
        dialog = OrderDetailDialog(self._session_factory, order_id, self._usuario, parent=self)
        dialog.exec()
        self.refresh()
        self.data_changed.emit()

    def _selected_rows(self) -> list[int]:
        return sorted({index.row() for index in self._table.selectionModel().selectedRows()})

    def _delete_selected(self) -> None:
        """Borra lógicamente todas las órdenes seleccionadas, con confirmación (§10 y §18)."""
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(
                self, self.windowTitle(), self.tr("Select an order from the list.")
            )
            return
        order_ids = [
            order_id
            for row in rows
            if (order_id := self.order_id_at(row)) is not None
        ]
        if not order_ids:
            return
        numbers = [self.order_number_at(row) for row in rows]
        if len(order_ids) == 1:
            message = self.tr(
                "Order %1 will be sent to the trash and will no longer appear in the list. "
                "You can restore it from the Trash tab.\n\nDo you want to continue?"
            ).replace("%1", numbers[0])
        else:
            message = self.tr(
                "%1 orders will be sent to the trash and will no longer appear in the list. "
                "You can restore them from the Trash tab.\n\n%2\n\nDo you want to continue?"
            ).replace("%1", str(len(order_ids))).replace("%2", ", ".join(numbers))
        answer = QMessageBox.warning(
            self,
            self.windowTitle(),
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            with self._session_factory() as session:
                for order_id in order_ids:
                    order = session.get(ServiceOrder, order_id)
                    if order is None:
                        raise ValueError(self.tr("The order no longer exists."))
                    soft_delete_order(session, order, usuario=self._usuario)
                session.commit()
        except ValueError as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))
            return
        except SQLAlchemyError:
            QMessageBox.critical(
                self, self.windowTitle(), self.tr("The order could not be deleted. Please try again.")
            )
            return
        self.refresh()
        self.data_changed.emit()

    def _new_reception(self) -> None:
        dialog = ReceptionDialog(self._session_factory, usuario=self._usuario, parent=self)
        if not dialog.exec():
            return
        self.refresh()
        self.data_changed.emit()
        if dialog.saved_order_id is not None:
            self._offer_follow_up(dialog.saved_order_id, dialog.saved_order_number or "")

    def _offer_follow_up(self, order_id: int, numero_orden: str) -> None:
        """Tras guardar la recepción se ofrece abrir la orden o imprimir el comprobante (§7.5)."""
        box = QMessageBox(self)
        box.setWindowTitle(self.tr("Reception recorded"))
        box.setText(
            self.tr("The reception was recorded with number %1.").replace("%1", numero_orden)
        )
        print_button = box.addButton(
            self.tr("Print receipt"), QMessageBox.ButtonRole.AcceptRole
        )
        open_button = box.addButton(self.tr("Open order"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(self.tr("Close"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is print_button:
            print_order_receipt(
                self._session_factory, order_id, self, printed_by=self._usuario
            )
        elif clicked is open_button:
            self.open_order(order_id)


def _orders_table_html(table: ReportTable) -> str:
    """HTML compacto para imprimir el listado filtrado (§10)."""
    headers = "".join(
        f'<th style="text-align:left; border-bottom:1pt solid #000; padding:1pt 3pt;">'
        f"{escape(header)}</th>"
        for header in table.headers
    )
    body = "".join(
        "<tr>"
        + "".join(
            f'<td style="padding:0.5pt 3pt; vertical-align:top;">{escape(value)}</td>'
            for value in row
        )
        + "</tr>"
        for row in table.rows
    )
    return (
        "<html><body>"
        f'<h2 style="margin:0 0 4pt 0;">{escape(table.title)}</h2>'
        '<table width="100%" cellspacing="0" cellpadding="0" '
        'style="font-size:7pt;">'
        f"<thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table>"
        "</body></html>"
    )
