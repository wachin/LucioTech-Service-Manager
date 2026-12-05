"""Formato configurable del número de orden (§5.3).

El taller puede cambiar el prefijo y la plantilla del número sin tocar el código. La
plantilla usa tres marcadores:

- `{prefix}`: el prefijo configurado (por defecto `OT`).
- `{year}`: el año de ingreso, con cuatro cifras.
- `{number}`: el consecutivo del año. Admite formato de Python, así que `{number:06d}`
  rellena con ceros hasta seis dígitos.

Este módulo solo valida y compone el texto: no toca la base de datos, de modo que la
pantalla de Configuración puede mostrar una vista previa sin reservar ningún número.
"""

from __future__ import annotations

from datetime import datetime
from string import Formatter

from PyQt6.QtCore import QCoreApplication

from luciotech.config import DEFAULT_ORDER_NUMBER_FORMAT, DEFAULT_ORDER_PREFIX

MAX_PREFIX_LENGTH = 12
# `service_orders.numero_orden` es VARCHAR(30); el número tiene que caber ahí.
MAX_NUMBER_LENGTH = 30
MAX_ATTEMPTS = 10_000
ALLOWED_FIELDS = frozenset({"prefix", "year", "number"})
REQUIRED_FIELD = "number"
_CONTEXT = "LucioTech"


class OrderNumberFormatError(ValueError):
    """El prefijo o la plantilla no producen un número de orden válido."""


def _tr(text: str) -> str:
    return QCoreApplication.translate("LucioTech", text)


def validate_prefix(prefix: str | None) -> str:
    """Devuelve el prefijo limpio o explica por qué no sirve."""
    value = (prefix or "").strip()
    if not value:
        raise OrderNumberFormatError(
            _tr("The order number prefix cannot be empty.")
        )
    if len(value) > MAX_PREFIX_LENGTH:
        raise OrderNumberFormatError(
            _tr("The prefix cannot be longer than {max} characters.").format(
                max=MAX_PREFIX_LENGTH
            )
        )
    if any(character.isspace() for character in value):
        raise OrderNumberFormatError(_tr("The prefix cannot contain spaces."))
    if "{" in value or "}" in value:
        raise OrderNumberFormatError(
            _tr("The prefix cannot contain braces.")
        )
    return value


def format_order_number(template: str, prefix: str, year: int, number: int) -> str:
    """Compone el número con la plantilla; lanza un error si no se puede formatear."""
    try:
        return str(template).format(prefix=prefix, year=year, number=number)
    except (KeyError, IndexError, ValueError) as exc:
        raise OrderNumberFormatError(
            _tr("The order number format is not valid: {error}").format(error=exc)
        ) from exc


def validate_format(template: str | None, prefix: str = DEFAULT_ORDER_PREFIX) -> str:
    """Comprueba la plantilla y devuelve la versión limpia.

    Se formatean dos consecutivos distintos: así se detecta una plantilla que no incluye
    `{number}` —todas las órdenes saldrían iguales— o un formato que no admite números.
    """
    value = (template or "").strip()
    if not value:
        raise OrderNumberFormatError(_tr("The order number format cannot be empty."))

    fields: list[str] = []
    try:
        for _literal, field, _spec, _conversion in Formatter().parse(value):
            if field is None:
                continue
            fields.append(field.split(".")[0].split("[")[0])
    except ValueError as exc:
        raise OrderNumberFormatError(
            _tr("The order number format is not valid: {error}").format(error=exc)
        ) from exc

    unknown = sorted(set(fields) - ALLOWED_FIELDS)
    if unknown:
        raise OrderNumberFormatError(
            _tr(
                "Unknown placeholders: {names}. Only {prefix}, {year} and {number} "
                "can be used."
            ).format(names=", ".join(unknown), prefix="{prefix}", year="{year}",
                     number="{number}")
        )
    if REQUIRED_FIELD not in fields:
        raise OrderNumberFormatError(
            _tr("The format must include {number}.").format(number="{number}")
        )

    first = format_order_number(value, prefix, datetime.now().year, 1)
    second = format_order_number(value, prefix, datetime.now().year, 2)
    if first == second:
        raise OrderNumberFormatError(
            _tr("The format must produce a different number for each order.")
        )
    if "\n" in first or "\r" in first:
        raise OrderNumberFormatError(_tr("The order number cannot span several lines."))
    if len(first) > MAX_NUMBER_LENGTH:
        raise OrderNumberFormatError(
            _tr("The resulting order number is longer than {max} characters.").format(
                max=MAX_NUMBER_LENGTH
            )
        )
    return value


def sample_order_number(
    template: str | None = None,
    prefix: str | None = None,
    *,
    year: int | None = None,
    number: int = 1,
) -> str:
    """Vista previa del número con los valores indicados; cadena vacía si no es válido."""
    try:
        clean_prefix = validate_prefix(prefix if prefix is not None else DEFAULT_ORDER_PREFIX)
        clean_template = validate_format(
            template if template is not None else DEFAULT_ORDER_NUMBER_FORMAT, clean_prefix
        )
    except OrderNumberFormatError:
        return ""
    return format_order_number(
        clean_template, clean_prefix, year or datetime.now().year, number
    )


def _catalog() -> None:
    """Mantiene los textos en el catálogo de pylupdate6; no se ejecuta nunca."""
    QCoreApplication.translate("LucioTech", "The order number prefix cannot be empty.")
    QCoreApplication.translate("LucioTech", "The prefix cannot be longer than {max} characters.")
    QCoreApplication.translate("LucioTech", "The prefix cannot contain spaces.")
    QCoreApplication.translate("LucioTech", "The prefix cannot contain braces.")
    QCoreApplication.translate("LucioTech", "The order number format is not valid: {error}")
    QCoreApplication.translate("LucioTech", "The order number format cannot be empty.")
    QCoreApplication.translate(
        "LucioTech",
        "Unknown placeholders: {names}. Only {prefix}, {year} and {number} can be used.",
    )
    QCoreApplication.translate("LucioTech", "The format must include {number}.")
    QCoreApplication.translate(
        "LucioTech", "The format must produce a different number for each order."
    )
    QCoreApplication.translate("LucioTech", "The order number cannot span several lines.")
    QCoreApplication.translate(
        "LucioTech", "The resulting order number is longer than {max} characters."
    )
