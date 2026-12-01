"""Resumen de la recepción antes de guardarla (§7.5).

Se abre al pulsar Guardar, cuando los datos ya están validados y las advertencias
confirmadas. Repite en una sola pantalla lo que se va a registrar y el número de orden
que se asignará, para que el técnico lo revise antes de comprometerlo.

Los textos se piden al contexto `ReceptionDialog` a propósito: son las mismas frases que
ya están traducidas en el catálogo y así el resumen sale en español sin depender de una
compilación nueva de `.qm` (§21).
"""

from __future__ import annotations

from PyQt6.QtCore import QCoreApplication
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from luciotech.services.reception_service import ReceptionData
from luciotech.ui.formatting import format_datetime, format_money
from luciotech.ui.labels import equipment_type_label, priority_label
from luciotech.ui.validation_texts import field_label

EMPTY = "—"
MASKED = "••••"
_CONTEXT = "ReceptionDialog"


def _t(text: str) -> str:
    return QCoreApplication.translate(_CONTEXT, text)


class ReceptionSummaryDialog(QDialog):
    """Muestra los datos que se van a guardar y pide confirmación."""

    def __init__(
        self,
        data: ReceptionData,
        order_number: str,
        customer_name: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(_t("Reception"))
        self.setMinimumWidth(560)

        body = QVBoxLayout()
        body.addWidget(_section(_t("Customer"), _customer_rows(data, customer_name)))
        body.addWidget(_section(_t("Equipment"), _equipment_rows(data)))
        body.addWidget(_section(_t("Reception"), _reception_rows(data, order_number)))
        body.addStretch(1)

        content = QWidget()
        content.setLayout(body)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(scroll, 1)
        layout.addWidget(buttons)


def _section(title: str, rows: list[tuple[str, str]]) -> QGroupBox:
    box = QGroupBox(title)
    form = QFormLayout(box)
    for label, value in rows:
        text = QLabel(value)
        text.setWordWrap(True)
        text.setTextInteractionFlags(text.textInteractionFlags().TextSelectableByMouse)
        form.addRow(f"{label}:", text)
    return box


def _customer_rows(data: ReceptionData, customer_name: str) -> list[tuple[str, str]]:
    rows = [(_t("Customer"), customer_name or EMPTY)]
    customer = data.new_customer
    if customer is not None:
        # Estas dos etiquetas viven en el contexto `LucioTech`, no en `ReceptionDialog`.
        if customer.numero_identificacion:
            rows.append((field_label("numero_identificacion"), customer.numero_identificacion))
        if customer.telefono_principal:
            rows.append((field_label("telefono_principal"), customer.telefono_principal))
        if customer.correo_electronico:
            rows.append((_t("Email"), customer.correo_electronico))
    return rows


def _equipment_rows(data: ReceptionData) -> list[tuple[str, str]]:
    equipment = data.equipment
    rows = [
        (field_label("tipo_equipo"), equipment_type_label(equipment.tipo_equipo) or EMPTY),
        (_t("Brand"), equipment.marca or EMPTY),
        (_t("Model"), equipment.modelo or EMPTY),
        (_t("Serial number"), equipment.numero_serie or EMPTY),
        (_t("Colour"), equipment.color or EMPTY),
        (_t("Operating system"), equipment.sistema_operativo or EMPTY),
        (_t("Password or PIN"), MASKED if equipment.contrasena_equipo else EMPTY),
        (_t("Reported problem *"), equipment.problema_reportado_cliente or EMPTY),
        (_t("Physical condition"), equipment.estado_fisico or EMPTY),
        (_t("Intake notes"), equipment.observaciones_ingreso or EMPTY),
        (_t("Accessories received"), equipment.accesorios_recibidos or EMPTY),
    ]
    return rows


def _reception_rows(data: ReceptionData, order_number: str) -> list[tuple[str, str]]:
    return [
        (_t("Order number"), order_number),
        (_t("Received date and time"), format_datetime(data.fecha_ingreso)),
        (_t("Estimated delivery date"), format_datetime(data.fecha_estimada_entrega)),
        (_t("Priority"), priority_label(data.prioridad)),
        (_t("Technician in charge"), data.tecnico_responsable or EMPTY),
        (_t("Initial diagnosis cost"), format_money(data.costo_diagnostico)),
        (_t("Deposit received"), format_money(data.anticipo)),
    ]
