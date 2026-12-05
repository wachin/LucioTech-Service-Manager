"""Numeración atómica de órdenes con formato configurable (§5.3).

El consecutivo vive en la tabla `number_sequences`, con una fila por prefijo y año, y se
reserva dentro de la misma transacción que crea la orden: si la transacción se revierte, el
número también se libera y no quedan huecos.

La plantilla la decide el taller (`order_number_format`). Cambiarla no renumera nada: si el
número que toca ya existe —porque la plantilla nueva produce el mismo texto que la vieja— se
reserva el siguiente hasta encontrar uno libre.
"""

from __future__ import annotations

from PyQt6.QtCore import QCoreApplication
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from luciotech.config import DEFAULT_ORDER_PREFIX
from luciotech.database.models import NumberSequence, ServiceOrder
from luciotech.services import settings_service
from luciotech.services.order_number_format import (
    MAX_ATTEMPTS,
    OrderNumberFormatError,
    format_order_number,
    validate_format,
    validate_prefix,
)

ORDER_PREFIX = DEFAULT_ORDER_PREFIX
_CONTEXT = "LucioTech"


def _tr(text: str) -> str:
    return QCoreApplication.translate("LucioTech", text)


def _sequence_key(prefix: str, year: int) -> str:
    """Clave de la secuencia. Conserva la de las versiones anteriores (`OT-2026`)."""
    return f"{prefix}-{year}"


def _settings(session: Session) -> tuple[str, str]:
    prefix = settings_service.order_number_prefix(session)
    template = settings_service.order_number_format(session)
    return prefix, template


def _number_in_use(session: Session, candidate: str) -> bool:
    return (
        session.scalar(
            select(ServiceOrder.id).where(ServiceOrder.numero_orden == candidate)
        )
        is not None
    )


def peek_next_order_number(
    session: Session,
    year: int,
    *,
    prefix: str | None = None,
    template: str | None = None,
) -> str:
    """Muestra el número que tendría la próxima orden, sin reservarlo.

    Los argumentos opcionales permiten previsualizar un formato que todavía no se ha
    guardado, que es lo que hace la pantalla de Configuración.
    """
    saved_prefix, saved_template = _settings(session)
    if prefix is None:
        prefix = saved_prefix
    else:
        prefix = validate_prefix(prefix)
    if template is None:
        template = saved_template
    else:
        template = validate_format(template, prefix)
    key = _sequence_key(prefix, year)
    current = session.scalar(
        select(NumberSequence.ultimo_valor).where(NumberSequence.clave == key)
    )
    number = (current or 0) + 1
    for _attempt in range(MAX_ATTEMPTS):
        candidate = format_order_number(template, prefix, year, number)
        if not _number_in_use(session, candidate):
            return candidate
        number += 1
    raise OrderNumberFormatError(
        _tr("No free order number was found with the current format.")
    )


def next_order_number(session: Session, year: int) -> str:
    """Reserva el siguiente número del año dentro de la transacción actual."""
    prefix, template = _settings(session)
    key = _sequence_key(prefix, year)
    session.execute(
        insert(NumberSequence)
        .values(clave=key, ultimo_valor=0)
        .on_conflict_do_nothing(index_elements=["clave"])
    )
    for _attempt in range(MAX_ATTEMPTS):
        session.execute(
            update(NumberSequence)
            .where(NumberSequence.clave == key)
            .values(ultimo_valor=NumberSequence.ultimo_valor + 1)
        )
        value = session.scalar(
            select(NumberSequence.ultimo_valor).where(NumberSequence.clave == key)
        )
        candidate = format_order_number(template, prefix, year, value or 1)
        if not _number_in_use(session, candidate):
            return candidate
    raise OrderNumberFormatError(
        _tr("No free order number was found with the current format.")
    )


def _catalog() -> None:
    """Mantiene el texto en el catálogo de pylupdate6; no se ejecuta nunca."""
    QCoreApplication.translate(
        _CONTEXT, "No free order number was found with the current format."
    )
