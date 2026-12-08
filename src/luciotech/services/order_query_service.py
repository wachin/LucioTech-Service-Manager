"""Consulta de órdenes con filtros básicos para la lista (§10 del ROADMAP, alcance Fase 1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from luciotech.database.enums import OrderState
from luciotech.database.models import Customer, Equipment, ServiceOrder

# Períodos predefinidos que comparten el panel de inicio y la lista de órdenes.
PERIOD_RECEIVED_TODAY = "received_today"
PERIOD_DELIVERED_THIS_MONTH = "delivered_this_month"


@dataclass(frozen=True)
class OrderFilter:
    text: str = ""
    order_number: str = ""
    customer: str = ""
    phone: str = ""
    brand: str = ""
    serial: str = ""
    technician: str = ""
    estado: str | None = None
    prioridad: str | None = None
    tipo_equipo: str | None = None
    solo_con_saldo: bool = False
    solo_con_retraso: bool = False
    incluir_eliminadas: bool = False
    solo_eliminadas: bool = False
    period: str = ""
    date_from: date | None = None
    date_to: date | None = None


def search_orders(
    session: Session, flt: OrderFilter, *, today: date | None = None
) -> list[ServiceOrder]:
    statement = select(ServiceOrder).join(ServiceOrder.customer).join(ServiceOrder.equipment)

    if flt.solo_eliminadas:
        statement = statement.where(ServiceOrder.activo.is_(False))
    elif not flt.incluir_eliminadas:
        statement = statement.where(ServiceOrder.activo.is_(True))

    text = flt.text.strip()
    if text:
        statement = statement.where(
            or_(
                ServiceOrder.numero_orden.icontains(text, autoescape=True),
                Customer.nombre_completo.icontains(text, autoescape=True),
                Customer.telefono_principal.icontains(text, autoescape=True),
                Equipment.numero_serie.icontains(text, autoescape=True),
                Equipment.marca.icontains(text, autoescape=True),
                Equipment.modelo.icontains(text, autoescape=True),
            )
        )
    for value, column in (
        (flt.order_number, ServiceOrder.numero_orden),
        (flt.customer, Customer.nombre_completo),
        (flt.brand, Equipment.marca),
        (flt.serial, Equipment.numero_serie),
        (flt.technician, ServiceOrder.tecnico_responsable),
    ):
        needle = value.strip()
        if needle:
            statement = statement.where(column.icontains(needle, autoescape=True))
    if flt.phone.strip():
        needle = flt.phone.strip()
        statement = statement.where(
            or_(
                Customer.telefono_principal.icontains(needle, autoescape=True),
                Customer.telefono_secundario.icontains(needle, autoescape=True),
            )
        )
    if flt.estado:
        statement = statement.where(ServiceOrder.estado == flt.estado)
    if flt.prioridad:
        statement = statement.where(ServiceOrder.prioridad == flt.prioridad)
    if flt.tipo_equipo:
        statement = statement.where(Equipment.tipo_equipo == flt.tipo_equipo)
    if flt.solo_con_saldo:
        statement = statement.where(ServiceOrder.saldo_pendiente > 0)

    reference = today or date.today()
    if flt.solo_con_retraso:
        statement = statement.where(
            ServiceOrder.estado.notin_(
                [OrderState.ENTREGADO.value, OrderState.CANCELADO.value]
            ),
            ServiceOrder.fecha_estimada_entrega < datetime.combine(reference, time.min),
        )
    if flt.date_from is not None:
        statement = statement.where(
            ServiceOrder.fecha_ingreso >= datetime.combine(flt.date_from, time.min)
        )
    if flt.date_to is not None:
        statement = statement.where(
            ServiceOrder.fecha_ingreso
            < datetime.combine(flt.date_to + timedelta(days=1), time.min)
        )

    if flt.period:
        day_start = datetime.combine(reference, time.min)
        day_end = day_start + timedelta(days=1)
        month_start = day_start.replace(day=1)
        next_month = month_start.replace(day=28) + timedelta(days=4)
        next_month = next_month.replace(day=1)
        if flt.period == PERIOD_RECEIVED_TODAY:
            statement = statement.where(
                ServiceOrder.fecha_ingreso >= day_start,
                ServiceOrder.fecha_ingreso < day_end,
            )
        elif flt.period == PERIOD_DELIVERED_THIS_MONTH:
            statement = statement.where(
                ServiceOrder.estado == OrderState.ENTREGADO.value,
                ServiceOrder.fecha_entrega >= month_start,
                ServiceOrder.fecha_entrega < next_month,
            )

    statement = statement.order_by(ServiceOrder.fecha_ingreso.desc(), ServiceOrder.id.desc())
    return list(session.scalars(statement))
