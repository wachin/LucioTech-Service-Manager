"""Formulario de recepción: cliente existente o nuevo, equipo, accesorios y fechas (§7)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from PyQt6.QtCore import Qt, QDateTime, QStringListModel
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from luciotech.config import DEFAULT_USER
from luciotech.database.enums import Priority
from luciotech.database.models import Customer, Equipment
from luciotech.database.repositories import CustomerRepository, EquipmentRepository
from luciotech.services.accessories import build_accessories_text, suggested_accessories
from luciotech.services.customer_profile_service import customer_profile
from luciotech.services.customer_service import CustomerData
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.order_number_service import peek_next_order_number
from luciotech.services.reception_service import (
    ReceptionData,
    ReceptionValidationError,
    ReceptionWarnings,
    reception_input_errors,
    reception_warnings,
    register_reception,
)
from luciotech.services.settings_service import equipment_types
from luciotech.ui.accessibility import install_dialog_shortcuts
from luciotech.ui.dialogs.reception_summary_dialog import ReceptionSummaryDialog
from luciotech.ui.formatting import format_datetime, format_money
from luciotech.ui.labels import (
    accessory_label,
    equipment_type_label,
    priority_label,
    state_label,
)
from luciotech.ui.validation_texts import error_text, field_label

NEW_CUSTOMER_KEY = -1
NEW_EQUIPMENT_KEY = 0


class ReceptionDialog(QDialog):
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        usuario: str = DEFAULT_USER,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        # Quien tiene la sesión abierta: se propone como técnico responsable y firma el
        # historial. Sigue siendo editable, porque a veces recibe uno y repara otro.
        self._usuario = usuario
        self.saved_order_number: str | None = None
        self.saved_order_id: int | None = None
        self.setWindowTitle(self.tr("New reception"))
        self.setMinimumSize(900, 600)
        self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

        # La búsqueda no sustituye al selector: solo filtra sus opciones y recuerda
        # qué etiqueta corresponde a cada cliente para poder autocompletar por
        # nombre, cédula o teléfono sin perder el id en el formulario.
        self._customer_search = QLineEdit()
        self._customer_search.setClearButtonEnabled(True)
        self._customer_search.setPlaceholderText(
            self.tr("Search by name, ID or phone…")
        )
        self._customer_combo = QComboBox()
        self._customers: list[tuple[int, str, str]] = []
        self._customer_labels: dict[str, int] = {}
        self._customer_names: dict[int, str] = {}
        self._customer_completer = QCompleter(self)
        self._customer_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._customer_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self._customer_search.setCompleter(self._customer_completer)
        self._equipment_combo = QComboBox()
        self._new_name = QLineEdit()
        self._new_identification = QLineEdit()
        self._new_phone = QLineEdit()
        self._new_email = QLineEdit()
        self._new_group = QGroupBox(self.tr("New customer"))
        new_form = QFormLayout(self._new_group)
        new_form.addRow(field_label("nombre_completo") + " *", self._new_name)
        new_form.addRow(field_label("numero_identificacion"), self._new_identification)
        new_form.addRow(field_label("telefono_principal"), self._new_phone)
        new_form.addRow(field_label("correo_electronico"), self._new_email)

        self._type = QComboBox()
        self._brand = QLineEdit()
        self._model = QLineEdit()
        self._serial = QLineEdit()
        self._color = QLineEdit()
        self._os = QLineEdit()
        self._password = QLineEdit()
        self._password.setEchoMode(QLineEdit.EchoMode.Password)
        self._password.setPlaceholderText(self.tr("Optional"))
        self._problem = QPlainTextEdit()
        self._problem.setFixedHeight(60)
        self._physical_state = QPlainTextEdit()
        self._physical_state.setFixedHeight(50)
        self._intake_notes = QPlainTextEdit()
        self._intake_notes.setFixedHeight(50)
        self._manual_accessories = QLineEdit()
        self._accessory_checks: dict[str, QCheckBox] = {}
        self._accessory_details: dict[str, QLineEdit] = {}
        self._accessories_grid = QGridLayout()
        self._accessories_grid.setColumnStretch(2, 1)

        self._entry = QDateTimeEdit(QDateTime.currentDateTime())
        self._entry.setDisplayFormat("dd/MM/yyyy HH:mm")
        self._estimate = QDateTimeEdit(QDateTime.currentDateTime().addDays(7))
        self._estimate.setDisplayFormat("dd/MM/yyyy HH:mm")
        self._priority = QComboBox()
        for priority in Priority:
            self._priority.addItem(priority_label(priority.value), priority.value)
        self._priority.setCurrentIndex(self._priority.findData(Priority.NORMAL.value))
        self._technician = QLineEdit(usuario)
        self._diagnosis_cost = QDoubleSpinBox()
        self._diagnosis_cost.setRange(0, 1_000_000)
        self._diagnosis_cost.setDecimals(2)
        self._deposit = QDoubleSpinBox()
        self._deposit.setRange(0, 1_000_000)
        self._deposit.setDecimals(2)

        self._history_group = QGroupBox(self.tr("Previous orders"))
        self._history_label = QLabel()
        self._history_label.setWordWrap(True)
        self._history_label.setMinimumHeight(70)
        self._history_label.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        history_layout = QVBoxLayout(self._history_group)
        history_layout.addWidget(self._history_label)

        self._number_label = QLabel()
        self._warning_label = QLabel()
        self._warning_label.setWordWrap(True)
        self._error_label = QLabel()
        self._error_label.setWordWrap(True)

        customer_form = QFormLayout()
        customer_form.addRow(self.tr("Find customer"), self._customer_search)
        customer_form.addRow(field_label("cliente") + " *", self._customer_combo)
        customer_form.addRow(self.tr("Equipment"), self._equipment_combo)

        equipment_form = QFormLayout()
        equipment_form.addRow(field_label("tipo_equipo") + " *", self._type)
        equipment_form.addRow(self.tr("Brand"), self._brand)
        equipment_form.addRow(self.tr("Model"), self._model)
        equipment_form.addRow(self.tr("Serial number"), self._serial)
        equipment_form.addRow(self.tr("Colour"), self._color)
        equipment_form.addRow(self.tr("Operating system"), self._os)
        equipment_form.addRow(self.tr("Password or PIN"), self._password)
        equipment_form.addRow(self.tr("Reported problem *"), self._problem)
        equipment_form.addRow(self.tr("Physical condition"), self._physical_state)
        equipment_form.addRow(self.tr("Intake notes"), self._intake_notes)

        order_form = QFormLayout()
        order_form.addRow(self.tr("Order number"), self._number_label)
        order_form.addRow(self.tr("Received date and time"), self._entry)
        order_form.addRow(self.tr("Estimated delivery date"), self._estimate)
        order_form.addRow(self.tr("Priority"), self._priority)
        order_form.addRow(self.tr("Technician in charge"), self._technician)
        order_form.addRow(self.tr("Initial diagnosis cost"), self._diagnosis_cost)
        order_form.addRow(self.tr("Deposit received"), self._deposit)

        accessories_group = QGroupBox(self.tr("Accessories received"))
        accessories_layout = QVBoxLayout(accessories_group)
        accessories_layout.addLayout(self._accessories_grid)
        accessories_layout.addWidget(QLabel(self.tr("Other accessories:")))
        accessories_layout.addWidget(self._manual_accessories)

        left_column = QVBoxLayout()
        left_column.addWidget(_section(self.tr("Customer"), customer_form))
        left_column.addWidget(self._history_group)
        left_column.addWidget(self._new_group)
        left_column.addWidget(_section(self.tr("Equipment"), equipment_form))
        left_column.addStretch(1)

        right_column = QVBoxLayout()
        right_column.addWidget(_section(self.tr("Reception"), order_form))
        right_column.addWidget(accessories_group)
        right_column.addStretch(1)

        columns = QHBoxLayout()
        columns.addLayout(left_column, 1)
        columns.addLayout(right_column, 1)

        scroll_body = QWidget()
        scroll_body.setLayout(columns)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(scroll_body)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(scroll, 1)
        layout.addWidget(self._warning_label)
        layout.addWidget(self._error_label)
        layout.addWidget(buttons)
        install_dialog_shortcuts(self, self._save)

        self._customer_combo.currentIndexChanged.connect(self._on_customer_changed)
        self._customer_search.textChanged.connect(self._filter_customers)
        self._customer_completer.activated[str].connect(self._select_customer_from_search)
        self._equipment_combo.currentIndexChanged.connect(lambda _index: self._on_equipment_changed())
        self._type.currentTextChanged.connect(self._rebuild_accessories)
        self._entry.dateTimeChanged.connect(self._refresh_number)
        self._load_choices()
        self._refresh_number()

    # Carga inicial

    def _load_choices(self) -> None:
        labels: list[str] = []
        with self._session_factory() as session:
            self._customer_combo.addItem(self.tr("— New customer —"), NEW_CUSTOMER_KEY)
            for customer in CustomerRepository(session).list_all():
                self._customer_combo.addItem(customer.nombre_completo, customer.id)
                name = customer.nombre_completo
                identity = " · ".join(
                    part
                    for part in (
                        customer.numero_identificacion,
                        customer.telefono_principal,
                        f"#{customer.id}",
                    )
                    if part
                )
                label = f"{name} · {identity}"
                if label in self._customer_labels:
                    label = f"{label} · #{customer.id}"
                self._customer_labels[label] = customer.id
                self._customer_names[customer.id] = name
                haystack = " ".join(
                    part.casefold()
                    for part in (
                        name,
                        customer.numero_identificacion or "",
                        customer.telefono_principal or "",
                    )
                    if part
                )
                self._customers.append((customer.id, name, haystack))
                labels.append(label)
            for tipo in equipment_types(session):
                self._type.addItem(equipment_type_label(tipo), tipo)
        labels.sort()
        self._customer_completion_model = QStringListModel(labels, self)
        self._customer_completer.setModel(self._customer_completion_model)
        self._rebuild_accessories(self._type.currentText())
        self._on_customer_changed()

    def _filter_customers(self, query: str) -> None:
        """Filtra el selector y propone el primer cliente que coincide (§7.1)."""
        needle = query.strip().casefold()
        chosen = self._customer_combo.currentData()
        self._customer_combo.blockSignals(True)
        self._customer_combo.clear()
        self._customer_combo.addItem(self.tr("— New customer —"), NEW_CUSTOMER_KEY)
        matches = [
            customer
            for customer in self._customers
            if not needle or needle in customer[2]
        ]
        for customer_id, name, _haystack in matches:
            self._customer_combo.addItem(name, customer_id)
        if chosen != NEW_CUSTOMER_KEY and not any(item[0] == chosen for item in matches):
            chosen = matches[0][0] if matches else NEW_CUSTOMER_KEY
        elif chosen == NEW_CUSTOMER_KEY and needle and matches:
            chosen = matches[0][0]
        index = self._customer_combo.findData(chosen)
        self._customer_combo.setCurrentIndex(index if index >= 0 else 0)
        self._customer_combo.blockSignals(False)
        self._on_customer_changed()

    def _select_customer_from_search(self, label: str) -> None:
        """Elige el cliente de una sugerencia del autocompletado."""
        customer_id = self._customer_labels.get(label)
        if customer_id is None:
            return
        self._filter_customers(self._customer_names.get(customer_id, ""))
        self._customer_search.blockSignals(True)
        self._customer_search.setText(label)
        self._customer_search.blockSignals(False)
        index = self._customer_combo.findData(customer_id)
        if index >= 0:
            self._customer_combo.setCurrentIndex(index)

    def _refresh_history(self) -> None:
        """Resume las órdenes anteriores del cliente elegido (§7.1)."""
        customer_id = self._customer_combo.currentData()
        if customer_id is None or customer_id == NEW_CUSTOMER_KEY:
            self._history_label.setText(
                self.tr("Select an existing customer to see their orders.")
            )
            return
        with self._session_factory() as session:
            profile = customer_profile(session, int(customer_id))
        if profile is None or not profile.orders:
            self._history_label.setText(self.tr("No previous orders for this customer."))
            return
        recent = profile.orders[:5]
        lines = [
            self.tr("Last visit: {date} · Orders: {count} · Balance: {balance}").format(
                date=format_datetime(profile.last_visit),
                count=len(profile.orders),
                balance=format_money(profile.balance),
            )
        ]
        for order in recent:
            equipment = " ".join(
                part
                for part in (
                    equipment_type_label(order.tipo_equipo),
                    order.marca,
                    order.modelo,
                )
                if part
            )
            lines.append(
                self.tr(
                    "{number} · {date} · {state} · {equipment} · Balance {balance}"
                ).format(
                    number=order.numero_orden,
                    date=format_datetime(order.fecha_ingreso),
                    state=state_label(order.estado),
                    equipment=equipment,
                    balance=format_money(order.saldo_pendiente),
                )
            )
        if len(profile.orders) > len(recent):
            lines.append(
                self.tr("and {count} more orders").format(
                    count=len(profile.orders) - len(recent)
                )
            )
        self._history_label.setText("\n".join(lines))

    def _rebuild_accessories(self, tipo: str) -> None:
        while self._accessories_grid.count():
            item = self._accessories_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._accessory_checks = {}
        self._accessory_details = {}
        for row, name in enumerate(suggested_accessories(tipo)):
            check = QCheckBox(accessory_label(name))
            detail = QLineEdit()
            detail.setPlaceholderText(self.tr("Model or details"))
            detail.setEnabled(False)
            check.toggled.connect(detail.setEnabled)
            self._accessory_checks[name] = check
            self._accessory_details[name] = detail
            self._accessories_grid.addWidget(check, row, 0)
            self._accessories_grid.addWidget(detail, row, 1, 1, 2)

    def _on_customer_changed(self) -> None:
        is_new = self._customer_combo.currentData() == NEW_CUSTOMER_KEY
        self._new_group.setVisible(is_new)
        self._reload_equipment_choices()
        self._refresh_history()

    # API para las pruebas

    def history_text(self) -> str:
        """Texto del resumen de órdenes anteriores mostrado al recepcionista."""
        return self._history_label.text()

    def _reload_equipment_choices(self) -> None:
        self._equipment_combo.blockSignals(True)
        self._equipment_combo.clear()
        self._equipment_combo.addItem(self.tr("— New equipment —"), NEW_EQUIPMENT_KEY)
        customer_id = self._customer_combo.currentData()
        if customer_id is not None and customer_id != NEW_CUSTOMER_KEY:
            with self._session_factory() as session:
                for equipment in EquipmentRepository(session).list_all():
                    if equipment.cliente_id == int(customer_id):
                        label = " ".join(
                            part
                            for part in (
                                equipment_type_label(equipment.tipo_equipo),
                                equipment.marca,
                                equipment.modelo,
                            )
                            if part
                        )
                        self._equipment_combo.addItem(label, equipment.id)
        self._equipment_combo.blockSignals(False)
        self._equipment_combo.setCurrentIndex(0)
        self._on_equipment_changed()

    def _on_equipment_changed(self) -> None:
        existing_id = self._equipment_combo.currentData()
        reuse = existing_id is not None and existing_id != NEW_EQUIPMENT_KEY
        for field in (self._type, self._brand, self._model, self._serial, self._color, self._os, self._password):
            field.setEnabled(not reuse)
        if reuse:
            self._fill_from_equipment(int(existing_id))

    def _fill_from_equipment(self, equipment_id: int) -> None:
        with self._session_factory() as session:
            equipment = session.get(Equipment, equipment_id)
            if equipment is None:
                return
            self._select_or_add_type(equipment.tipo_equipo)
            self._brand.setText(equipment.marca or "")
            self._model.setText(equipment.modelo or "")
            self._serial.setText(equipment.numero_serie or "")
            self._color.setText(equipment.color or "")
            self._os.setText(equipment.sistema_operativo or "")
            self._password.setText(equipment.contrasena_equipo or "")

    def _select_or_add_type(self, tipo: str) -> None:
        index = self._type.findData(tipo)
        if index < 0:
            self._type.addItem(equipment_type_label(tipo), tipo)
            index = self._type.count() - 1
        self._type.setCurrentIndex(index)

    def _refresh_number(self) -> None:
        year = self._entry.dateTime().toPyDateTime().year
        with self._session_factory() as session:
            self._number_label.setText(peek_next_order_number(session, year))

    # Datos del formulario

    def _collect(self) -> ReceptionData:
        is_new = self._customer_combo.currentData() == NEW_CUSTOMER_KEY
        customer_id = None if is_new else self._customer_combo.currentData()
        new_customer = (
            CustomerData(
                nombre_completo=self._new_name.text(),
                numero_identificacion=self._new_identification.text(),
                telefono_principal=self._new_phone.text(),
                correo_electronico=self._new_email.text(),
            )
            if is_new
            else None
        )
        selected = [name for name, check in self._accessory_checks.items() if check.isChecked()]
        details = {name: self._accessory_details[name].text() for name in selected}
        equipment = EquipmentData(
            cliente_id=None,
            tipo_equipo=self._type.currentData(),
            marca=self._brand.text(),
            modelo=self._model.text(),
            numero_serie=self._serial.text(),
            color=self._color.text(),
            sistema_operativo=self._os.text(),
            contrasena_equipo=self._password.text(),
            accesorios_recibidos=build_accessories_text(
                selected, self._manual_accessories.text(), details
            ),
            estado_fisico=self._physical_state.toPlainText(),
            problema_reportado_cliente=self._problem.toPlainText(),
            observaciones_ingreso=self._intake_notes.toPlainText(),
        )
        chosen_equipment = self._equipment_combo.currentData()
        reuse_id = (
            int(chosen_equipment)
            if chosen_equipment is not None and chosen_equipment != NEW_EQUIPMENT_KEY
            else None
        )
        return ReceptionData(
            equipment=equipment,
            customer_id=int(customer_id) if customer_id is not None else None,
            new_customer=new_customer,
            equipment_id=reuse_id,
            fecha_ingreso=self._entry.dateTime().toPyDateTime(),
            fecha_estimada_entrega=self._estimate.dateTime().toPyDateTime(),
            prioridad=self._priority.currentData(),
            tecnico_responsable=self._technician.text().strip() or None,
            costo_diagnostico=_decimal(self._diagnosis_cost.value()),
            anticipo=_decimal(self._deposit.value()),
            usuario=self._usuario,
        )

    def _save(self) -> None:
        data = self._collect()
        try:
            with self._session_factory() as session:
                errors = reception_input_errors(session, data)
                if errors:
                    self._show_errors(errors)
                    return
                warnings = reception_warnings(session, data)
                if warnings.has_any and not self._confirm_warnings(warnings):
                    return
                if not self._confirm_summary(session, data):
                    return
                order = register_reception(session, data)
                session.commit()
                self.saved_order_number = order.numero_orden
                self.saved_order_id = order.id
        except ReceptionValidationError as exc:
            self._show_errors(exc.errors)
            return
        except SQLAlchemyError:
            QMessageBox.critical(
                self,
                self.windowTitle(),
                self.tr("The reception could not be recorded. Please try again."),
            )
            return
        self.accept()

    def _confirm_summary(self, session: Session, data: ReceptionData) -> bool:
        """Último repaso antes de comprometer el número de orden (§7.5)."""
        planned = peek_next_order_number(session, data.fecha_ingreso.year)
        dialog = ReceptionSummaryDialog(
            data, planned, self._customer_name(data), parent=self
        )
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _customer_name(self, data: ReceptionData) -> str:
        if data.new_customer is not None:
            return data.new_customer.nombre_completo.strip()
        return self._customer_combo.currentText().strip()

    def _confirm_warnings(self, warnings: ReceptionWarnings) -> bool:
        lines: list[str] = []
        for customer in warnings.duplicate_customers:
            lines.append(self.tr("Similar customer: %1").replace("%1", _customer_label(customer)))
        for order in warnings.serial_orders:
            lines.append(
                self.tr("Same serial number on order %1").replace("%1", order.numero_orden)
            )
        message = "\n".join(lines) + "\n\n" + self.tr("Do you want to record the reception anyway?")
        answer = QMessageBox.question(
            self,
            self.windowTitle(),
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _show_errors(self, errors: dict[str, str]) -> None:
        self._error_label.setText(
            "\n".join(f"{field_label(field)}: {error_text(code)}" for field, code in errors.items())
        )


def _decimal(value: float) -> Decimal:
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except InvalidOperation:
        return Decimal("0.00")


def _customer_label(customer: Customer) -> str:
    return f"{customer.nombre_completo} ({customer.telefono_principal or '-'})"


def _section(title: str, content: QFormLayout) -> QGroupBox:
    box = QGroupBox(title)
    box.setLayout(content)
    return box
