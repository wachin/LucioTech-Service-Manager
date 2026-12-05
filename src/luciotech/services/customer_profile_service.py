"""Ficha completa de un cliente (§7.1): equipos, órdenes, pagos y saldo.

La ficha reúne en una sola consulta lo que antes había que mirar orden por orden: todos los
equipos del cliente, todas sus órdenes activas, los pagos recibidos, el total facturado, el
saldo pendiente y la fecha de la última visita. La interfaz solo pinta lo que devuelve este
servicio, y el historial impreso sale de los mismos datos.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from luciotech.database.enums import OrderState
from luciotech.database.models import Customer, Equipment, Payment, ServiceOrder

ZERO = Decimal("0.00")
CLOSED_STATES = (
    OrderState.ENTREGADO.value,
    OrderState.CANCELADO.value,
    OrderState.NO_REPARABLE.value,
)


@dataclass(frozen=True)
class ProfileOrder:
    """Una orden del cliente, con lo justo para la tabla y el historial."""

    id: int
    numero_orden: str
    fecha_ingreso: datetime
    fecha_entrega: datetime | None
    estado: str
    tipo_equipo: str
    marca: str
    modelo: str
    total: Decimal
    saldo_pendiente: Decimal


@dataclass(frozen=True)
class ProfileEquipment:
    id: int
    tipo_equipo: str
    marca: str
    modelo: str
    numero_serie: str
    ordenes: int


@dataclass(frozen=True)
class ProfilePayment:
    fecha: datetime
    numero_orden: str
    tipo_pago: str
    metodo_pago: str
    monto: Decimal
    anulado: bool


@dataclass(frozen=True)
class CustomerProfile:
    customer_id: int
    nombre_completo: str
    numero_identificacion: str
    telefono_principal: str
    telefono_secundario: str
    correo_electronico: str
    direccion: str
    notas: str
    orders: list[ProfileOrder]
    equipment: list[ProfileEquipment]
    payments: list[ProfilePayment]
    deleted_orders: int
    open_orders: int
    total_billed: Decimal
    total_advances: Decimal
    total_payments: Decimal
    total_paid: Decimal
    balance: Decimal
    first_order: datetime | None
    last_visit: datetime | None

    @property
    def display_name(self) -> str:
        return self.nombre_completo


def customer_profile(session: Session, customer_id: int) -> CustomerProfile | None:
    """Ficha del cliente o `None` si ya no existe."""
    customer = session.get(Customer, customer_id)
    if customer is None:
        return None

    orders = list(
        session.scalars(
            select(ServiceOrder)
            .where(ServiceOrder.cliente_id == customer_id, ServiceOrder.activo.is_(True))
            .order_by(ServiceOrder.fecha_ingreso.desc(), ServiceOrder.id.desc())
        )
    )
    deleted = session.scalar(
        select(func.count(ServiceOrder.id)).where(
            ServiceOrder.cliente_id == customer_id, ServiceOrder.activo.is_(False)
        )
    )

    def parts(order: ServiceOrder) -> tuple[str, str, str]:
        equipment_of_order = order.equipment
        if equipment_of_order is None:
            return "", "", ""
        return (
            equipment_of_order.tipo_equipo,
            equipment_of_order.marca or "",
            equipment_of_order.modelo or "",
        )

    profile_orders = []
    for order in orders:
        tipo, marca, modelo = parts(order)
        profile_orders.append(
            ProfileOrder(
                id=order.id,
                numero_orden=order.numero_orden,
                fecha_ingreso=order.fecha_ingreso,
                fecha_entrega=order.fecha_entrega,
                estado=order.estado,
                tipo_equipo=tipo,
                marca=marca,
                modelo=modelo,
                total=order.total or ZERO,
                saldo_pendiente=order.saldo_pendiente or ZERO,
            )
        )

    equipment_rows = list(
        session.scalars(
            select(Equipment)
            .where(Equipment.cliente_id == customer_id)
            .order_by(Equipment.fecha_creacion, Equipment.id)
        )
    )
    equipment = [
        ProfileEquipment(
            id=item.id,
            tipo_equipo=item.tipo_equipo,
            marca=item.marca or "",
            modelo=item.modelo or "",
            numero_serie=item.numero_serie or "",
            ordenes=sum(1 for order in orders if order.equipo_id == item.id),
        )
        for item in equipment_rows
    ]

    payments = list(
        session.scalars(
            select(Payment)
            .join(ServiceOrder, Payment.orden_id == ServiceOrder.id)
            .where(
                ServiceOrder.cliente_id == customer_id,
                ServiceOrder.activo.is_(True),
            )
            .order_by(Payment.fecha.desc(), Payment.id.desc())
        )
    )
    profile_payments = [
        ProfilePayment(
            fecha=payment.fecha,
            numero_orden=payment.order.numero_orden,
            tipo_pago=payment.tipo_pago,
            metodo_pago=payment.metodo_pago,
            monto=payment.monto,
            anulado=bool(payment.anulado),
        )
        for payment in payments
    ]

    billable = [order for order in orders if order.estado != OrderState.CANCELADO.value]
    total_billed = sum((order.total or ZERO for order in billable), ZERO)
    balance = sum((order.saldo_pendiente or ZERO for order in billable), ZERO)
    total_advances = sum((order.anticipo or ZERO for order in billable), ZERO)
    billable_ids = {order.id for order in billable}
    total_payments = sum(
        (
            payment.monto
            for payment in payments
            if not payment.anulado and payment.orden_id in billable_ids
        ),
        ZERO,
    )

    return CustomerProfile(
        customer_id=customer.id,
        nombre_completo=customer.nombre_completo,
        numero_identificacion=customer.numero_identificacion or "",
        telefono_principal=customer.telefono_principal or "",
        telefono_secundario=customer.telefono_secundario or "",
        correo_electronico=customer.correo_electronico or "",
        direccion=customer.direccion or "",
        notas=customer.notas or "",
        orders=profile_orders,
        equipment=equipment,
        payments=profile_payments,
        deleted_orders=int(deleted or 0),
        open_orders=sum(1 for order in orders if order.estado not in CLOSED_STATES),
        total_billed=total_billed,
        total_advances=total_advances,
        total_payments=total_payments,
        total_paid=total_advances + total_payments,
        balance=balance,
        first_order=min((order.fecha_ingreso for order in orders), default=None),
        last_visit=max((order.fecha_ingreso for order in orders), default=None),
    )
