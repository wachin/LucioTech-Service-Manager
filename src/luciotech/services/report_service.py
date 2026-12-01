"""Reportes del taller con filtro por rango de fechas y exportación CSV (§14).

Cada reporte se calcula aquí, sin Qt de por medio, y se devuelve como una `ReportTable`
lista para pintar o volcar a CSV. La interfaz solo elige el tipo y las fechas.

Convenciones:

- Los reportes de órdenes miran las órdenes activas (las de la papelera no cuentan).
- El rango de fechas es inclusivo por los dos extremos y se aplica sobre la fecha de
  ingreso, salvo en «entregados» (fecha de entrega) y en los reportes de dinero (fecha
  del pago o de la línea).
- Los importes se suman con `Decimal`; nunca con `float`.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from PyQt6.QtCore import QCoreApplication
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from luciotech.database.enums import BudgetLineType, OrderState, PaymentType
from luciotech.database.models import BudgetLine, Customer, Payment, ServiceOrder
from luciotech.ui.formatting import format_datetime, format_money
from luciotech.ui.labels import equipment_type_label, state_label

ZERO = Decimal("0.00")
_CONTEXT = "LucioTech"
MAX_FREQUENT_CUSTOMERS = 20
CLOSED_STATES = (
    OrderState.ENTREGADO.value,
    OrderState.CANCELADO.value,
    OrderState.NO_REPARABLE.value,
)


def _t(text: str) -> str:
    return QCoreApplication.translate(_CONTEXT, text)


@dataclass(frozen=True)
class ReportKind:
    """Identificador estable y nombre visible de un reporte."""

    key: str
    label: str


REPORT_KINDS: tuple[ReportKind, ...] = (
    ReportKind("received", "Equipment received"),
    ReportKind("delivered", "Equipment delivered"),
    ReportKind("pending", "Equipment pending"),
    ReportKind("by_type", "Equipment by type"),
    ReportKind("by_brand", "Equipment by brand"),
    ReportKind("by_state", "Orders by status"),
    ReportKind("overdue", "Overdue orders"),
    ReportKind("unrepairable", "Unrepairable jobs"),
    ReportKind("income", "Economic summary"),
    ReportKind("payments", "Payments received"),
    ReportKind("balances", "Outstanding balances"),
    ReportKind("frequent", "Frequent customers"),
    ReportKind("parts", "Spare parts used"),
)


@dataclass(frozen=True)
class ReportTable:
    """Tabla ya calculada: cabeceras, filas y una fila de totales opcional."""

    title: str
    headers: tuple[str, ...]
    rows: list[tuple[str, ...]] = field(default_factory=list)
    totals: tuple[str, ...] | None = None
    # Columnas que se alinean a la derecha (importes y cantidades).
    right_columns: tuple[int, ...] = ()

    def is_empty(self) -> bool:
        return not self.rows


def _range_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    if end < start:
        start, end = end, start
    return datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1), time.min)


def _active_orders(session: Session, start: date, end: date) -> list[ServiceOrder]:
    lower, upper = _range_bounds(start, end)
    return list(
        session.scalars(
            select(ServiceOrder)
            .where(
                ServiceOrder.activo.is_(True),
                ServiceOrder.fecha_ingreso >= lower,
                ServiceOrder.fecha_ingreso < upper,
            )
            .order_by(ServiceOrder.fecha_ingreso, ServiceOrder.numero_orden)
        )
    )


def build_report(session: Session, key: str, start: date, end: date) -> ReportTable:
    """Calcula el reporte pedido. Un `key` desconocido lanza `KeyError`."""
    builders = {
        "received": _received,
        "delivered": _delivered,
        "pending": _pending,
        "by_type": _by_type,
        "by_brand": _by_brand,
        "by_state": _by_state,
        "overdue": _overdue,
        "unrepairable": _unrepairable,
        "income": _income,
        "payments": _payments,
        "balances": _balances,
        "frequent": _frequent,
        "parts": _parts,
    }
    return builders[key](session, start, end)


def report_label(key: str) -> str:
    for kind in REPORT_KINDS:
        if kind.key == key:
            return _t(kind.label)
    raise KeyError(key)


def _received(session: Session, start: date, end: date) -> ReportTable:
    orders = _active_orders(session, start, end)
    rows = [
        (
            order.numero_orden,
            format_datetime(order.fecha_ingreso),
            order.customer.nombre_completo,
            equipment_type_label(order.equipment.tipo_equipo),
            order.equipment.marca or "—",
            state_label(order.estado),
        )
        for order in orders
    ]
    return ReportTable(
        title=_t("Equipment received"),
        headers=(
            _t("Order number"),
            _t("Date"),
            _t("Customer"),
            _t("Equipment type"),
            _t("Brand"),
            _t("Status"),
        ),
        rows=rows,
    )


def _delivered(session: Session, start: date, end: date) -> ReportTable:
    lower, upper = _range_bounds(start, end)
    orders = session.scalars(
        select(ServiceOrder)
        .where(
            ServiceOrder.activo.is_(True),
            ServiceOrder.fecha_entrega.is_not(None),
            ServiceOrder.fecha_entrega >= lower,
            ServiceOrder.fecha_entrega < upper,
        )
        .order_by(ServiceOrder.fecha_entrega)
    ).all()
    rows = [
        (
            order.numero_orden,
            format_datetime(order.fecha_entrega),
            order.customer.nombre_completo,
            equipment_type_label(order.equipment.tipo_equipo),
            format_money(order.total),
        )
        for order in orders
    ]
    total = sum((order.total or ZERO for order in orders), ZERO)
    return ReportTable(
        title=_t("Equipment delivered"),
        headers=(
            _t("Order number"),
            _t("Date"),
            _t("Customer"),
            _t("Equipment type"),
            _t("Total"),
        ),
        rows=rows,
        totals=(_t("Total"), "", "", "", format_money(total)),
        right_columns=(4,),
    )


def _pending(session: Session, start: date, end: date) -> ReportTable:
    orders = [
        order
        for order in _active_orders(session, start, end)
        if order.estado not in CLOSED_STATES
    ]
    rows = [
        (
            order.numero_orden,
            format_datetime(order.fecha_ingreso),
            order.customer.nombre_completo,
            state_label(order.estado),
            format_money(order.saldo_pendiente),
        )
        for order in orders
    ]
    total = sum((order.saldo_pendiente or ZERO for order in orders), ZERO)
    return ReportTable(
        title=_t("Equipment pending"),
        headers=(
            _t("Order number"),
            _t("Date"),
            _t("Customer"),
            _t("Status"),
            _t("Outstanding balance"),
        ),
        rows=rows,
        totals=(_t("Total"), "", "", "", format_money(total)),
        right_columns=(4,),
    )


def _by_type(session: Session, start: date, end: date) -> ReportTable:
    counts: dict[str, int] = defaultdict(int)
    for order in _active_orders(session, start, end):
        counts[order.equipment.tipo_equipo] += 1
    rows = sorted(
        ((equipment_type_label(name), str(count)) for name, count in counts.items()),
        key=lambda row: (-int(row[1]), row[0]),
    )
    return ReportTable(
        title=_t("Equipment by type"),
        headers=(_t("Equipment type"), _t("Quantity")),
        rows=rows,
        totals=(_t("Total"), str(sum(counts.values()))),
        right_columns=(1,),
    )


def _by_brand(session: Session, start: date, end: date) -> ReportTable:
    counts: dict[str, int] = defaultdict(int)
    for order in _active_orders(session, start, end):
        counts[(order.equipment.marca or "—").strip() or "—"] += 1
    rows = sorted(
        ((name, str(count)) for name, count in counts.items()),
        key=lambda row: (-int(row[1]), row[0].lower()),
    )
    return ReportTable(
        title=_t("Equipment by brand"),
        headers=(_t("Brand"), _t("Quantity")),
        rows=rows,
        totals=(_t("Total"), str(sum(counts.values()))),
        right_columns=(1,),
    )


def _by_state(session: Session, start: date, end: date) -> ReportTable:
    counts: dict[str, int] = defaultdict(int)
    for order in _active_orders(session, start, end):
        counts[order.estado] += 1
    rows = sorted(
        ((state_label(name), str(count)) for name, count in counts.items()),
        key=lambda row: (-int(row[1]), row[0]),
    )
    return ReportTable(
        title=_t("Orders by status"),
        headers=(_t("Status"), _t("Quantity")),
        rows=rows,
        totals=(_t("Total"), str(sum(counts.values()))),
        right_columns=(1,),
    )


def _overdue(session: Session, start: date, end: date) -> ReportTable:
    """Órdenes cuya fecha estimada ya pasó y siguen sin cerrarse."""
    _, upper = _range_bounds(start, end)
    orders = session.scalars(
        select(ServiceOrder)
        .where(
            ServiceOrder.activo.is_(True),
            ServiceOrder.fecha_estimada_entrega.is_not(None),
            ServiceOrder.fecha_estimada_entrega < upper,
            ServiceOrder.estado.not_in(CLOSED_STATES),
        )
        .order_by(ServiceOrder.fecha_estimada_entrega)
    ).all()
    rows = [
        (
            order.numero_orden,
            format_datetime(order.fecha_estimada_entrega),
            order.customer.nombre_completo,
            state_label(order.estado),
            format_money(order.saldo_pendiente),
        )
        for order in orders
    ]
    return ReportTable(
        title=_t("Overdue orders"),
        headers=(
            _t("Order number"),
            _t("Estimated delivery date"),
            _t("Customer"),
            _t("Status"),
            _t("Outstanding balance"),
        ),
        rows=rows,
        right_columns=(4,),
    )


def _unrepairable(session: Session, start: date, end: date) -> ReportTable:
    orders = [
        order
        for order in _active_orders(session, start, end)
        if order.estado == OrderState.NO_REPARABLE.value
    ]
    rows = [
        (
            order.numero_orden,
            format_datetime(order.fecha_ingreso),
            order.customer.nombre_completo,
            equipment_type_label(order.equipment.tipo_equipo),
            format_money(order.total),
        )
        for order in orders
    ]
    return ReportTable(
        title=_t("Unrepairable jobs"),
        headers=(
            _t("Order number"),
            _t("Date"),
            _t("Customer"),
            _t("Equipment type"),
            _t("Total"),
        ),
        rows=rows,
        right_columns=(4,),
    )


def _net_payment_amount(payment: Payment) -> Decimal:
    if payment.anulado:
        return ZERO
    if payment.tipo_pago == PaymentType.REEMBOLSO.value:
        return -payment.monto
    return payment.monto


def _payments_in_range(session: Session, start: date, end: date) -> list[Payment]:
    lower, upper = _range_bounds(start, end)
    return list(
        session.scalars(
            select(Payment)
            .where(Payment.fecha >= lower, Payment.fecha < upper)
            .order_by(Payment.fecha)
        )
    )


def _parts_cost(session: Session, start: date, end: date) -> Decimal:
    lower, upper = _range_bounds(start, end)
    total = session.scalar(
        select(func.coalesce(func.sum(BudgetLine.cantidad * BudgetLine.precio_unitario), 0))
        .join(BudgetLine.order)
        .where(
            ServiceOrder.activo.is_(True),
            ServiceOrder.fecha_ingreso >= lower,
            ServiceOrder.fecha_ingreso < upper,
            BudgetLine.tipo_linea == BudgetLineType.REPUESTO.value,
        )
    )
    return Decimal(str(total or 0)).quantize(Decimal("0.01"))


def _labour_cost(session: Session, start: date, end: date) -> Decimal:
    lower, upper = _range_bounds(start, end)
    total = session.scalar(
        select(func.coalesce(func.sum(BudgetLine.cantidad * BudgetLine.precio_unitario), 0))
        .join(BudgetLine.order)
        .where(
            ServiceOrder.activo.is_(True),
            ServiceOrder.fecha_ingreso >= lower,
            ServiceOrder.fecha_ingreso < upper,
            BudgetLine.tipo_linea == BudgetLineType.MANO_OBRA.value,
        )
    )
    return Decimal(str(total or 0)).quantize(Decimal("0.01"))


def _income(session: Session, start: date, end: date) -> ReportTable:
    """Resumen económico: cobrado, costos, saldo y promedios por día, semana y mes."""
    payments = _payments_in_range(session, start, end)
    collected = sum((_net_payment_amount(payment) for payment in payments), ZERO)
    parts = _parts_cost(session, start, end)
    labour = _labour_cost(session, start, end)
    balance = sum(
        (order.saldo_pendiente or ZERO for order in _active_orders(session, start, end)),
        ZERO,
    )
    days = max((end - start).days + 1, 1)
    weeks = max(days / 7, 1)
    months = max(days / 30, 1)
    rows = [
        (_t("Total collected"), format_money(collected)),
        (_t("Income per day (average)"), format_money(collected / days)),
        (_t("Income per week (average)"), format_money(collected / Decimal(str(weeks)))),
        (_t("Income per month (average)"), format_money(collected / Decimal(str(months)))),
        (_t("Spare parts cost"), format_money(parts)),
        (_t("Labour"), format_money(labour)),
        (_t("Outstanding balance"), format_money(balance)),
    ]
    return ReportTable(
        title=_t("Economic summary"),
        headers=(_t("Concept"), _t("Amount")),
        rows=rows,
        right_columns=(1,),
    )


def _payments(session: Session, start: date, end: date) -> ReportTable:
    rows = []
    total = ZERO
    for payment in _payments_in_range(session, start, end):
        amount = _net_payment_amount(payment)
        total += amount
        rows.append(
            (
                format_datetime(payment.fecha),
                payment.order.numero_orden,
                payment.order.customer.nombre_completo,
                _payment_type_label(payment.tipo_pago),
                format_money(amount),
            )
        )
    return ReportTable(
        title=_t("Payments received"),
        headers=(
            _t("Date"),
            _t("Order number"),
            _t("Customer"),
            _t("Type"),
            _t("Amount"),
        ),
        rows=rows,
        totals=(_t("Total"), "", "", "", format_money(total)),
        right_columns=(4,),
    )


def _balances(session: Session, start: date, end: date) -> ReportTable:
    orders = [
        order
        for order in _active_orders(session, start, end)
        if (order.saldo_pendiente or ZERO) > ZERO
    ]
    rows = [
        (
            order.numero_orden,
            order.customer.nombre_completo,
            format_money(order.total),
            format_money(order.total - order.saldo_pendiente),
            format_money(order.saldo_pendiente),
        )
        for order in orders
    ]
    total = sum((order.saldo_pendiente or ZERO for order in orders), ZERO)
    return ReportTable(
        title=_t("Outstanding balances"),
        headers=(
            _t("Order number"),
            _t("Customer"),
            _t("Total"),
            _t("Payments received"),
            _t("Outstanding balance"),
        ),
        rows=rows,
        totals=(_t("Total"), "", "", "", format_money(total)),
        right_columns=(2, 3, 4),
    )


def _frequent(session: Session, start: date, end: date) -> ReportTable:
    lower, upper = _range_bounds(start, end)
    statement = (
        select(
            Customer.nombre_completo,
            func.count(ServiceOrder.id),
            func.coalesce(func.sum(ServiceOrder.total), 0),
        )
        .join(ServiceOrder, ServiceOrder.cliente_id == Customer.id)
        .where(
            ServiceOrder.activo.is_(True),
            ServiceOrder.fecha_ingreso >= lower,
            ServiceOrder.fecha_ingreso < upper,
        )
        .group_by(Customer.id, Customer.nombre_completo)
        .order_by(func.count(ServiceOrder.id).desc(), Customer.nombre_completo)
        .limit(MAX_FREQUENT_CUSTOMERS)
    )
    rows = [
        (name, str(count), format_money(Decimal(str(total))))
        for name, count, total in session.execute(statement)
    ]
    return ReportTable(
        title=_t("Frequent customers"),
        headers=(_t("Customer"), _t("Orders"), _t("Total")),
        rows=rows,
        right_columns=(1, 2),
    )


def _parts(session: Session, start: date, end: date) -> ReportTable:
    lower, upper = _range_bounds(start, end)
    statement = (
        select(
            BudgetLine.descripcion,
            func.sum(BudgetLine.cantidad),
            func.sum(BudgetLine.cantidad * BudgetLine.precio_unitario),
        )
        .join(BudgetLine.order)
        .where(
            ServiceOrder.activo.is_(True),
            ServiceOrder.fecha_ingreso >= lower,
            ServiceOrder.fecha_ingreso < upper,
            BudgetLine.tipo_linea == BudgetLineType.REPUESTO.value,
        )
        .group_by(BudgetLine.descripcion)
        .order_by(func.sum(BudgetLine.cantidad * BudgetLine.precio_unitario).desc())
    )
    rows = []
    total = ZERO
    for description, quantity, amount in session.execute(statement):
        line_total = Decimal(str(amount or 0)).quantize(Decimal("0.01"))
        total += line_total
        rows.append((description, _quantity(quantity), format_money(line_total)))
    return ReportTable(
        title=_t("Spare parts used"),
        headers=(_t("Description"), _t("Quantity"), _t("Amount")),
        rows=rows,
        totals=(_t("Total"), "", format_money(total)),
        right_columns=(1, 2),
    )


def _quantity(value: object) -> str:
    number = Decimal(str(value or 0))
    return str(number.quantize(Decimal("1")) if number == number.to_integral() else number)


def _payment_type_label(value: str) -> str:
    for kind in PaymentType:
        if kind.value == value:
            return _t(kind.value)
    return value


def write_csv(table: ReportTable, path: Path) -> None:
    """Escribe la tabla en CSV UTF-8 con BOM, que es lo que abre bien Excel."""
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(table.headers)
        writer.writerows(table.rows)
        if table.totals is not None:
            writer.writerow(table.totals)


def default_file_name(key: str, start: date, end: date) -> str:
    """Nombre descriptivo del CSV, con el mismo criterio que los PDF (§13.2)."""
    return f"{key}_{start.isoformat()}_{end.isoformat()}.csv"


__all__ = [
    "REPORT_KINDS",
    "ReportTable",
    "build_report",
    "default_file_name",
    "report_label",
    "write_csv",
]
