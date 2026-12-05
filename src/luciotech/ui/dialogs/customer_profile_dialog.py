"""Ficha completa de un cliente (§7.1): resumen, órdenes, equipos y pagos.

La ventana solo pinta lo que devuelve `customer_profile_service`; el botón «Imprimir
historial» arma el mismo documento que se entrega al cliente y lo abre en la vista previa,
desde donde también se guarda en PDF.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QGroupBox,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.orm import Session, sessionmaker

from luciotech.services.customer_profile_service import (
    CustomerProfile,
    customer_profile,
)
from luciotech.ui.documents import print_customer_history
from luciotech.ui.formatting import format_datetime, format_money
from luciotech.ui.labels import (
    equipment_type_label,
    payment_method_label,
    payment_type_label,
    state_label,
)


class CustomerProfileDialog(QDialog):
    """Ficha de solo lectura con el historial completo del cliente."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        customer_id: int,
        parent: QWidget | None = None,
        *,
        printed_by: str | None = None,
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        self._customer_id = customer_id
        self._printed_by = printed_by
        self._profile: CustomerProfile | None = None
        self.setWindowTitle(self.tr("Customer profile"))
        self.setMinimumSize(820, 560)

        with session_factory() as session:
            self._profile = customer_profile(session, customer_id)
        if self._profile is None:
            QMessageBox.warning(
                self, self.windowTitle(), self.tr("The customer no longer exists.")
            )
            self._build_missing()
            return
        self._build(self._profile)

    # API para las pruebas

    @property
    def profile(self) -> CustomerProfile | None:
        return self._profile

    def order_count(self) -> int:
        return self._orders_table.rowCount()

    def equipment_count(self) -> int:
        return self._equipment_table.rowCount()

    def payment_count(self) -> int:
        return self._payments_table.rowCount()

    def summary_text(self) -> str:
        return " · ".join(label.text() for label in self._summary_values)

    # Construcción

    def _build_missing(self) -> None:
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(self.tr("The customer no longer exists.")))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _build(self, profile: CustomerProfile) -> None:
        self._name = QLabel(profile.nombre_completo)
        font = self._name.font()
        font.setPointSize(font.pointSize() + 4)
        font.setBold(True)
        self._name.setFont(font)

        contact = " · ".join(
            part
            for part in (
                profile.numero_identificacion,
                profile.telefono_principal,
                profile.telefono_secundario,
                profile.correo_electronico,
            )
            if part
        )
        self._contact = QLabel(contact or self.tr("No contact details"))
        self._contact.setWordWrap(True)
        self._contact.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        address = QLabel(profile.direccion or "")
        address.setWordWrap(True)
        address.setVisible(bool(profile.direccion))
        notes = QLabel(profile.notas or "")
        notes.setWordWrap(True)
        notes.setVisible(bool(profile.notas))

        summary = QGroupBox(self.tr("Summary"))
        grid = QGridLayout(summary)
        values = [
            (self.tr("Orders"), str(len(profile.orders))),
            (self.tr("Open orders"), str(profile.open_orders)),
            (self.tr("Equipment"), str(len(profile.equipment))),
            (self.tr("Total billed"), format_money(profile.total_billed)),
            (self.tr("Deposit received"), format_money(profile.total_advances)),
            (self.tr("Payments received"), format_money(profile.total_payments)),
            (self.tr("Outstanding balance"), format_money(profile.balance)),
            (self.tr("First visit"), format_datetime(profile.first_order) or "—"),
            (self.tr("Last visit"), format_datetime(profile.last_visit) or "—"),
        ]
        self._summary_values: list[QLabel] = []
        for index, (caption, value) in enumerate(values):
            row, column = divmod(index, 4)
            caption_label = QLabel(f"<b>{caption}</b>")
            value_label = QLabel(value)
            value_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            grid.addWidget(caption_label, row * 2, column)
            grid.addWidget(value_label, row * 2 + 1, column)
            self._summary_values.append(value_label)

        self._tabs = QTabWidget()
        self._orders_table = self._table(
            (
                self.tr("Order number"),
                self.tr("Received on"),
                self.tr("Equipment"),
                self.tr("Status"),
                self.tr("Total"),
                self.tr("Balance"),
            ),
            [
                (
                    order.numero_orden,
                    format_datetime(order.fecha_ingreso),
                    " ".join(
                        part
                        for part in (
                            equipment_type_label(order.tipo_equipo),
                            order.marca,
                            order.modelo,
                        )
                        if part
                    ),
                    state_label(order.estado),
                    format_money(order.total),
                    format_money(order.saldo_pendiente),
                )
                for order in profile.orders
            ],
            align_right=(4, 5),
        )
        self._equipment_table = self._table(
            (
                self.tr("Type"),
                self.tr("Brand and model"),
                self.tr("Serial number"),
                self.tr("Orders"),
            ),
            [
                (
                    equipment_type_label(item.tipo_equipo),
                    " ".join(part for part in (item.marca, item.modelo) if part),
                    item.numero_serie,
                    str(item.ordenes),
                )
                for item in profile.equipment
            ],
            align_right=(3,),
        )
        self._payments_table = self._table(
            (
                self.tr("Date"),
                self.tr("Order"),
                self.tr("Type"),
                self.tr("Method"),
                self.tr("Amount"),
            ),
            [
                (
                    format_datetime(payment.fecha),
                    payment.numero_orden,
                    payment_type_label(payment.tipo_pago),
                    payment_method_label(payment.metodo_pago),
                    format_money(payment.monto),
                )
                for payment in profile.payments
                if not payment.anulado
            ],
            align_right=(4,),
        )
        self._tabs.addTab(self._orders_table, self.tr("Orders"))
        self._tabs.addTab(self._equipment_table, self.tr("Equipment"))
        self._tabs.addTab(self._payments_table, self.tr("Payments received"))

        print_button = QPushButton(self.tr("Print history"))
        print_button.clicked.connect(self._print_history)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.addButton(print_button, QDialogButtonBox.ButtonRole.ActionRole)

        header = QVBoxLayout()
        header.setSpacing(2)
        header.addWidget(self._name)
        header.addWidget(self._contact)
        header.addWidget(address)
        header.addWidget(notes)

        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(summary)
        layout.addWidget(self._tabs, 1)
        layout.addWidget(buttons)

    def _table(
        self,
        headers: tuple[str, ...],
        rows: list[tuple[str, ...]],
        *,
        align_right: tuple[int, ...] = (),
    ) -> QTableWidget:
        table = QTableWidget(len(rows), len(headers))
        table.setHorizontalHeaderLabels(list(headers))
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setStretchLastSection(True)
        for row, cells in enumerate(rows):
            for column, value in enumerate(cells):
                item = QTableWidgetItem(value)
                if column in align_right:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                table.setItem(row, column, item)
        return table

    def _print_history(self) -> None:
        print_customer_history(
            self._session_factory, self._customer_id, self, self._printed_by
        )
