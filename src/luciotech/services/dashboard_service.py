"""Conteos del panel de inicio (§6). Solo cuentan órdenes activas."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from luciotech.database.enums import OrderState, PaymentType
from luciotech.database.models import OrderEvent, Payment, ServiceOrder, StateHistory

CENT = Decimal("0.01")


@dataclass(frozen=True)
class DashboardCounts:
    received_today: int
    pending_diagnosis: int
    under_repair: int
    awaiting_approval: int
    ready_for_delivery: int
    delivered_this_month: int
    outstanding_balance: Decimal
    monthly_income: Decimal


def dashboard_counts(session: Session, today: date) -> DashboardCounts:
    day_start = datetime.combine(today, time.min)
    day_end = day_start + timedelta(days=1)
    month_start = day_start.replace(day=1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)

    return DashboardCounts(
        received_today=_count_orders(
            session,
            ServiceOrder.fecha_ingreso >= day_start,
            ServiceOrder.fecha_ingreso < day_end,
        ),
        pending_diagnosis=_count_state(session, OrderState.PENDIENTE_DIAGNOSTICO),
        under_repair=_count_state(session, OrderState.EN_REPARACION),
        awaiting_approval=_count_state(session, OrderState.ESPERANDO_APROBACION),
        ready_for_delivery=_count_state(session, OrderState.LISTO_PARA_ENTREGAR),
        delivered_this_month=_count_orders(
            session,
            ServiceOrder.estado == OrderState.ENTREGADO.value,
            ServiceOrder.fecha_entrega >= month_start,
            ServiceOrder.fecha_entrega < next_month,
        ),
        outstanding_balance=_outstanding_balance(session),
        monthly_income=_monthly_income(session, month_start, next_month),
    )


def _count_orders(session: Session, *conditions: Any) -> int:
    statement = (
        select(func.count())
        .select_from(ServiceOrder)
        .where(ServiceOrder.activo.is_(True), *conditions)
    )
    return int(session.scalar(statement) or 0)


def _count_state(session: Session, state: OrderState) -> int:
    return _count_orders(session, ServiceOrder.estado == state.value)


def _outstanding_balance(session: Session) -> Decimal:
    statement = select(func.coalesce(func.sum(ServiceOrder.saldo_pendiente), 0)).where(
        ServiceOrder.activo.is_(True),
        ServiceOrder.estado != OrderState.CANCELADO.value,
    )
    return _money(session.scalar(statement))


def _monthly_income(session: Session, start: datetime, end: datetime) -> Decimal:
    is_refund = Payment.tipo_pago == PaymentType.REEMBOLSO.value
    statement = select(
        func.coalesce(func.sum(Payment.monto).filter(~is_refund), 0)
        - func.coalesce(func.sum(Payment.monto).filter(is_refund), 0)
    ).where(Payment.fecha >= start, Payment.fecha < end)
    return _money(session.scalar(statement))


def _money(value: Any) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class DashboardOrderRow:
    """Una orden en una de las listas del panel de inicio (§6)."""

    order_id: int
    number: str
    customer: str
    detail: str
    when: datetime | None


@dataclass(frozen=True)
class DashboardActivityRow:
    """Un cambio de estado o un evento reciente del historial (§6)."""

    order_id: int
    number: str
    when: datetime
    kind: str
    detail: str
    user: str


@dataclass(frozen=True)
class DashboardLists:
    """Las cuatro listas que complementan las tarjetas del inicio (§6)."""

    latest: tuple[DashboardOrderRow, ...]
    upcoming: tuple[DashboardOrderRow, ...]
    overdue: tuple[DashboardOrderRow, ...]
    activity: tuple[DashboardActivityRow, ...]


def dashboard_lists(
    session: Session, today: date | None = None, *, limit: int = 5
) -> DashboardLists:
    """Devuelve las listas recientes, próximas, vencidas y de actividad del panel."""
    reference = today or date.today()
    day_start = datetime.combine(reference, time.min)
    active = ServiceOrder.activo.is_(True)
    not_closed = ServiceOrder.estado.notin_(
        [OrderState.ENTREGADO.value, OrderState.CANCELADO.value]
    )

    latest = _order_rows(
        session,
        select(ServiceOrder)
        .where(active)
        .order_by(ServiceOrder.fecha_ingreso.desc(), ServiceOrder.id.desc())
        .limit(limit),
        "fecha_ingreso",
    )
    upcoming = _order_rows(
        session,
        select(ServiceOrder)
        .where(
            active,
            not_closed,
            ServiceOrder.fecha_estimada_entrega.is_not(None),
            ServiceOrder.fecha_estimada_entrega >= day_start,
        )
        .order_by(ServiceOrder.fecha_estimada_entrega.asc(), ServiceOrder.id.asc())
        .limit(limit),
        "fecha_estimada_entrega",
    )
    overdue = _order_rows(
        session,
        select(ServiceOrder)
        .where(
            active,
            not_closed,
            ServiceOrder.fecha_estimada_entrega.is_not(None),
            ServiceOrder.fecha_estimada_entrega < day_start,
        )
        .order_by(ServiceOrder.fecha_estimada_entrega.asc(), ServiceOrder.id.asc())
        .limit(limit),
        "fecha_estimada_entrega",
    )
    return DashboardLists(
        latest=latest,
        upcoming=upcoming,
        overdue=overdue,
        activity=_activity_rows(session, limit),
    )


def _order_rows(
    session: Session, statement: Any, when_field: str
) -> tuple[DashboardOrderRow, ...]:
    rows: list[DashboardOrderRow] = []
    for order in session.scalars(statement):
        brand_model = " ".join(
            part for part in (order.equipment.marca, order.equipment.modelo) if part
        )
        rows.append(
            DashboardOrderRow(
                order_id=order.id,
                number=order.numero_orden,
                customer=order.customer.nombre_completo,
                detail=brand_model,
                when=getattr(order, when_field),
            )
        )
    return tuple(rows)


def _activity_rows(session: Session, limit: int) -> tuple[DashboardActivityRow, ...]:
    active = ServiceOrder.activo.is_(True)
    state_statement = (
        select(StateHistory, ServiceOrder.numero_orden)
        .join(ServiceOrder, StateHistory.orden_id == ServiceOrder.id)
        .where(active)
        .order_by(StateHistory.fecha.desc(), StateHistory.id.desc())
        .limit(limit * 2)
    )
    event_statement = (
        select(OrderEvent, ServiceOrder.numero_orden)
        .join(ServiceOrder, OrderEvent.orden_id == ServiceOrder.id)
        .where(active)
        .order_by(OrderEvent.fecha.desc(), OrderEvent.id.desc())
        .limit(limit * 2)
    )
    rows: list[DashboardActivityRow] = []
    for history, number in session.execute(state_statement):
        rows.append(
            DashboardActivityRow(
                order_id=history.orden_id,
                number=number,
                when=history.fecha,
                kind="state",
                detail=history.estado_nuevo,
                user=history.usuario,
            )
        )
    for event, number in session.execute(event_statement):
        rows.append(
            DashboardActivityRow(
                order_id=event.orden_id,
                number=number,
                when=event.fecha,
                kind="event",
                detail=event.titulo,
                user=event.usuario,
            )
        )
    rows.sort(key=lambda row: row.when, reverse=True)
    return tuple(rows[:limit])
