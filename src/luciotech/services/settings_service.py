"""Lectura y escritura de la configuración de negocio (tabla configuracion, §5.8)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
import os
import shutil

from PyQt6.QtCore import QCoreApplication
from sqlalchemy import select
from sqlalchemy.orm import Session

from luciotech.config import (
    APP_CONFIG,
    DEFAULT_BACKUP_DAYS,
    DEFAULT_BACKUP_KEEP,
    DEFAULT_BUDGET_VALIDITY_DAYS,
    DEFAULT_EQUIPMENT_TYPES,
    DEFAULT_LANGUAGE,
    DEFAULT_ORDER_NUMBER_FORMAT,
    DEFAULT_ORDER_PREFIX,
    DEFAULT_PAGE_MARGIN_MM,
    DEFAULT_PAPER_SIZE,
    DEFAULT_PHOTO_COMPRESS,
    DEFAULT_PHOTO_MAX_SIDE,
    DEFAULT_PHOTO_QUALITY,
    DEFAULT_RETENTION_MONTHS,
    DEFAULT_SERVICE_TERMS,
    DEFAULT_TAX_ENABLED,
    DEFAULT_TAX_PERCENT,
    DEFAULT_UI_FONT_SIZE,
    DEFAULT_WARRANTY_DAYS,
    MAX_UI_FONT_SIZE,
    MIN_UI_FONT_SIZE,
    DEFAULT_WARRANTY_TERMS,
    MAX_PAGE_MARGIN_MM,
    MAX_PHOTO_MAX_SIDE,
    MAX_PHOTO_QUALITY,
    MIN_PAGE_MARGIN_MM,
    MIN_PHOTO_MAX_SIDE,
    MIN_PHOTO_QUALITY,
    PAPER_SIZES,
)
from luciotech.database.models import Configuration, ServiceOrder
from luciotech.services.order_number_format import validate_format, validate_prefix
from luciotech.utils.paths import backups_dir, data_dir

KEY_TAX_PERCENT = "impuesto_porcentaje"
KEY_TAX_ENABLED = "impuesto_activo"
KEY_EQUIPMENT_TYPES = "tipos_equipo"
KEY_SERVICE_TERMS = "condiciones_servicio"
KEY_WARRANTY_TERMS = "condiciones_garantia"
KEY_WARRANTY_DAYS = "garantia_dias"
KEY_RETENTION_MONTHS = "retencion_meses"
KEY_BUDGET_VALIDITY_DAYS = "presupuesto_validez_dias"
KEY_PAPER_SIZE = "tamano_papel"
KEY_PAGE_MARGIN_MM = "margen_pagina_mm"
KEY_WORKSHOP_NAME = "nombre_taller"
KEY_WORKSHOP_PHONE = "telefono_taller"
KEY_WORKSHOP_ADDRESS = "direccion_taller"
KEY_WORKSHOP_EMAIL = "correo_taller"
KEY_LANGUAGE = "idioma"
KEY_BACKUP_DAYS = "respaldo_automatico_dias"
KEY_BACKUP_KEEP = "respaldos_a_conservar"
KEY_BACKUP_DIR = "carpeta_respaldos"
KEY_ORDER_PREFIX = "prefijo_orden"
KEY_ORDER_FORMAT = "formato_orden"
KEY_PHOTO_COMPRESS = "fotos_comprimir"
KEY_PHOTO_MAX_SIDE = "fotos_lado_maximo"
KEY_PHOTO_QUALITY = "fotos_calidad"
KEY_LOGO = "logo_taller"
KEY_UI_FONT_SIZE = "tamano_letra_interfaz"
# Fingerprint de las reglas que afectan a los totales guardados. Solo se recalculan
# todas las órdenes al arrancar si este valor cambia (§5.3).
KEY_TOTALS_FINGERPRINT = "totales_reglas_version"


@dataclass(frozen=True)
class TaxSettings:
    percent: Decimal
    enabled: bool


def language(session: Session) -> str:
    """Código del idioma elegido; si no hay ninguno guardado, el de `config.py`."""
    raw = (get_value(session, KEY_LANGUAGE, DEFAULT_LANGUAGE) or "").strip()
    return raw or DEFAULT_LANGUAGE


def set_language(session: Session, code: str) -> None:
    """Guarda el idioma elegido. Se aplica al volver a abrir la aplicación."""
    set_value(session, KEY_LANGUAGE, code.strip() or DEFAULT_LANGUAGE)


def ui_font_size(session: Session) -> int:
    """Puntos de la fuente de la interfaz; 0 deja la fuente del sistema (§22)."""
    raw = (get_value(session, KEY_UI_FONT_SIZE, str(DEFAULT_UI_FONT_SIZE)) or "").strip()
    try:
        size = int(raw)
    except ValueError:
        return DEFAULT_UI_FONT_SIZE
    return size if size == 0 or MIN_UI_FONT_SIZE <= size <= MAX_UI_FONT_SIZE else DEFAULT_UI_FONT_SIZE


def set_ui_font_size(session: Session, size: int) -> None:
    """Guarda el tamaño elegido, fuera de rango se interpreta como «del sistema»."""
    if size != 0 and not MIN_UI_FONT_SIZE <= size <= MAX_UI_FONT_SIZE:
        raise ValueError(QCoreApplication.translate("LucioTech", "Invalid font size."))
    set_value(session, KEY_UI_FONT_SIZE, str(size))


def get_value(session: Session, clave: str, default: str | None = None) -> str | None:
    row = session.scalar(select(Configuration).where(Configuration.clave == clave))
    if row is None or row.valor is None:
        return default
    return row.valor


def set_value(session: Session, clave: str, valor: str) -> None:
    row = session.scalar(select(Configuration).where(Configuration.clave == clave))
    if row is None:
        session.add(Configuration(clave=clave, valor=valor))
    else:
        row.valor = valor
    session.flush()


def equipment_types(session: Session) -> list[str]:
    """Tipos de equipo: uno por línea en la configuración, o los valores por defecto."""
    raw = get_value(session, KEY_EQUIPMENT_TYPES)
    if raw is None:
        return list(DEFAULT_EQUIPMENT_TYPES)
    items = [line.strip() for line in raw.splitlines() if line.strip()]
    return items or list(DEFAULT_EQUIPMENT_TYPES)


def set_equipment_types(session: Session, text: str) -> None:
    """Guarda los tipos de equipo, uno por línea, tal como los escribe el usuario."""
    set_value(session, KEY_EQUIPMENT_TYPES, text.strip())


def order_number_prefix(session: Session) -> str:
    """Prefijo del número de orden; `OT` mientras nadie lo cambie."""
    raw = (get_value(session, KEY_ORDER_PREFIX, DEFAULT_ORDER_PREFIX) or "").strip()
    return raw or DEFAULT_ORDER_PREFIX


def set_order_number_prefix(session: Session, prefix: str) -> None:
    """Valida y guarda el prefijo. Las órdenes ya creadas conservan su número."""
    set_value(session, KEY_ORDER_PREFIX, validate_prefix(prefix))


def order_number_format(session: Session) -> str:
    """Plantilla del número de orden, con `{prefix}`, `{year}` y `{number}`."""
    raw = (get_value(session, KEY_ORDER_FORMAT, DEFAULT_ORDER_NUMBER_FORMAT) or "").strip()
    if not raw:
        return DEFAULT_ORDER_NUMBER_FORMAT
    try:
        return validate_format(raw, order_number_prefix(session))
    except ValueError:
        # Un valor guardado a mano en la base no puede impedir crear órdenes.
        return DEFAULT_ORDER_NUMBER_FORMAT


def set_order_number_format(session: Session, template: str) -> None:
    """Valida la plantilla contra el prefijo guardado y la almacena."""
    set_value(
        session, KEY_ORDER_FORMAT, validate_format(template, order_number_prefix(session))
    )


def tax_settings(session: Session) -> TaxSettings:
    raw_percent = get_value(session, KEY_TAX_PERCENT, str(DEFAULT_TAX_PERCENT)) or ""
    try:
        percent = Decimal(raw_percent.strip())
    except InvalidOperation as exc:
        raise ValueError(
            QCoreApplication.translate("LucioTech", "Invalid tax percentage: {value}").format(
                value=raw_percent
            )
        ) from exc
    if not Decimal("0") <= percent <= Decimal("100"):
        raise ValueError(
            QCoreApplication.translate("LucioTech", "The tax percentage must be between 0 and 100.")
        )

    raw_enabled = get_value(session, KEY_TAX_ENABLED, str(DEFAULT_TAX_ENABLED).lower()) or ""
    return TaxSettings(percent=percent, enabled=raw_enabled.strip().lower() == "true")


def set_tax_settings(session: Session, percent: Decimal, enabled: bool) -> None:
    if not Decimal("0") <= percent <= Decimal("100"):
        raise ValueError(
            QCoreApplication.translate("LucioTech", "The tax percentage must be between 0 and 100.")
        )
    set_value(session, KEY_TAX_PERCENT, str(percent))
    set_value(session, KEY_TAX_ENABLED, str(bool(enabled)).lower())


def workshop_name(session: Session) -> str:
    return (get_value(session, KEY_WORKSHOP_NAME, APP_CONFIG.organization_name) or "").strip()


def workshop_phone(session: Session) -> str:
    return (get_value(session, KEY_WORKSHOP_PHONE, "") or "").strip()


def workshop_address(session: Session) -> str:
    return (get_value(session, KEY_WORKSHOP_ADDRESS, "") or "").strip()


def workshop_email(session: Session) -> str:
    return (get_value(session, KEY_WORKSHOP_EMAIL, "") or "").strip()


def workshop_contact(session: Session) -> str:
    """Línea de contacto del taller para los encabezados de los documentos."""
    return " · ".join(
        part
        for part in (
            workshop_phone(session),
            workshop_email(session),
            workshop_address(session),
        )
        if part
    )


def set_workshop_details(
    session: Session, *, name: str, phone: str, email: str, address: str
) -> None:
    """Guarda los cuatro datos del taller que aparecen en la cabecera de los documentos."""
    set_value(session, KEY_WORKSHOP_NAME, name.strip())
    set_value(session, KEY_WORKSHOP_PHONE, phone.strip())
    set_value(session, KEY_WORKSHOP_EMAIL, email.strip())
    set_value(session, KEY_WORKSHOP_ADDRESS, address.strip())


def retention_months(session: Session) -> int:
    """Plazo en meses para retirar un equipo antes de darlo de baja (§5.8)."""
    raw = get_value(session, KEY_RETENTION_MONTHS)
    try:
        months = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_RETENTION_MONTHS
    return months if months > 0 else DEFAULT_RETENTION_MONTHS


def budget_validity_days(session: Session) -> int:
    """Días de validez del presupuesto impreso (§13.1.3)."""
    raw = get_value(session, KEY_BUDGET_VALIDITY_DAYS)
    try:
        days = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_BUDGET_VALIDITY_DAYS
    return days if days > 0 else DEFAULT_BUDGET_VALIDITY_DAYS


def set_budget_validity_days(session: Session, days: int) -> None:
    if days <= 0:
        raise ValueError(
            QCoreApplication.translate(
                "LucioTech", "Budget validity must be greater than zero days."
            )
        )
    set_value(session, KEY_BUDGET_VALIDITY_DAYS, str(int(days)))


def paper_size(session: Session) -> str:
    """Hoja de los documentos: «A4» o «Carta» (§13.2)."""
    raw = (get_value(session, KEY_PAPER_SIZE, DEFAULT_PAPER_SIZE) or "").strip()
    for name in PAPER_SIZES:
        if name.lower() == raw.lower():
            return name
    return DEFAULT_PAPER_SIZE


def page_margin_mm(session: Session) -> int:
    """Márgenes de la hoja en milímetros; fuera de rango se usa el valor por defecto."""
    raw = get_value(session, KEY_PAGE_MARGIN_MM)
    try:
        margin = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_PAGE_MARGIN_MM
    return margin if MIN_PAGE_MARGIN_MM <= margin <= MAX_PAGE_MARGIN_MM else DEFAULT_PAGE_MARGIN_MM


def set_paper_size(session: Session, paper: str) -> None:
    name = paper.strip().title()
    if name not in PAPER_SIZES:
        raise ValueError(
            QCoreApplication.translate("LucioTech", "Invalid paper size: {value}").format(
                value=paper
            )
        )
    set_value(session, KEY_PAPER_SIZE, name)


def set_page_margin_mm(session: Session, margin: int) -> None:
    if not MIN_PAGE_MARGIN_MM <= margin <= MAX_PAGE_MARGIN_MM:
        raise ValueError(
            QCoreApplication.translate(
                "LucioTech", "Margins must be between {min} and {max} mm."
            ).format(min=MIN_PAGE_MARGIN_MM, max=MAX_PAGE_MARGIN_MM)
        )
    set_value(session, KEY_PAGE_MARGIN_MM, str(int(margin)))


def default_service_terms() -> str:
    """Términos por defecto en el idioma elegido (el inglés es el texto fuente)."""
    return QCoreApplication.translate("LucioTech", DEFAULT_SERVICE_TERMS)


def default_warranty_terms() -> str:
    """Condiciones de garantía por defecto en el idioma elegido."""
    return QCoreApplication.translate("LucioTech", DEFAULT_WARRANTY_TERMS)


def service_terms(session: Session) -> str:
    """Términos y condiciones tal como se guardaron, con `{meses}` sin sustituir."""
    text = (get_value(session, KEY_SERVICE_TERMS) or "").strip()
    return text or default_service_terms()


def service_conditions(session: Session) -> str:
    """Términos listos para mostrar: el plazo configurado sustituye a `{meses}`."""
    return service_terms(session).replace("{meses}", str(retention_months(session)))


def set_service_terms(session: Session, text: str) -> None:
    set_value(session, KEY_SERVICE_TERMS, text.strip())


def warranty_terms(session: Session) -> str:
    """Condiciones de garantía tal como se guardaron.

    Un texto vacío guardado a propósito desactiva el apartado: solo la ausencia de la clave
    hace volver a los valores por defecto.
    """
    raw = get_value(session, KEY_WARRANTY_TERMS)
    return default_warranty_terms() if raw is None else raw.strip()


def set_warranty_terms(session: Session, text: str) -> None:
    set_value(session, KEY_WARRANTY_TERMS, text.strip())


def warranty_days(session: Session) -> int:
    """Días de garantía que reciben las órdenes nuevas (§13.1.2)."""
    raw = get_value(session, KEY_WARRANTY_DAYS)
    try:
        days = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_WARRANTY_DAYS
    return days if days >= 0 else DEFAULT_WARRANTY_DAYS


def set_warranty_days(session: Session, days: int) -> None:
    if days < 0:
        raise ValueError(
            QCoreApplication.translate("LucioTech", "Warranty days cannot be negative.")
        )
    set_value(session, KEY_WARRANTY_DAYS, str(int(days)))


def effective_warranty_days(session: Session, order: ServiceOrder) -> int:
    """Días de garantía con los que se imprime una orden.

    Una orden sin días propios —las creadas antes de que existiera esta configuración, o las
    que se dejaron en cero— usa el plazo general del taller. Poner el plazo general en cero
    apaga la garantía para todas las órdenes, incluso las que tengan un plazo propio.
    """
    general = warranty_days(session)
    if general <= 0:
        return 0
    own = int(order.garantia_dias or 0)
    return own if own > 0 else general


def warranty_conditions(session: Session, order: ServiceOrder) -> str:
    """Condiciones de garantía listas para imprimir, con los marcadores sustituidos.

    Devuelve una cadena vacía si no hay garantía o si el texto se dejó en blanco, para que
    el documento no saque un apartado sin contenido.
    """
    days = effective_warranty_days(session, order)
    text = warranty_terms(session)
    if days <= 0 or not text:
        return ""
    return (
        text.replace("{dias}", str(days))
        .replace("{orden}", order.numero_orden)
        .replace("{meses}", str(retention_months(session)))
    )


def _catalog() -> None:
    """Mantiene los textos por defecto en el catálogo de pylupdate6; no se ejecuta nunca."""
    QCoreApplication.translate(
        "LucioTech",
        "1. The repair starts only with the budget approved by the customer.\n"
        "2. The repaired equipment is covered by a warranty on the work performed.\n"
        "3. If the equipment is not collected within {meses} months from the date of receipt, "
        "it will be considered abandoned and the workshop may dispose of it.",
    )
    QCoreApplication.translate(
        "LucioTech",
        "1. The warranty covers the work performed and the parts invoiced for {dias} days "
        "from the delivery of the equipment.\n"
        "2. It does not cover damage from knocks, liquids, electrical surges, software "
        "installed by the customer or third-party work.\n"
        "3. To claim the warranty, the customer must present this document with order "
        "{orden}.",
    )


def backup_days(session: Session) -> int:
    """Cada cuántos días se hace un respaldo automático; 0 lo desactiva (§15)."""
    return _int_setting(session, KEY_BACKUP_DAYS, DEFAULT_BACKUP_DAYS, minimum=0)


def set_backup_days(session: Session, days: int) -> None:
    if days < 0:
        raise ValueError(
            QCoreApplication.translate("LucioTech", "The interval cannot be negative.")
        )
    set_value(session, KEY_BACKUP_DAYS, str(int(days)))


def backups_to_keep(session: Session) -> int:
    """Cuántos respaldos se conservan antes de borrar los más antiguos."""
    return _int_setting(session, KEY_BACKUP_KEEP, DEFAULT_BACKUP_KEEP, minimum=1)


def set_backups_to_keep(session: Session, count: int) -> None:
    if count < 1:
        raise ValueError(
            QCoreApplication.translate("LucioTech", "At least one backup must be kept.")
        )
    set_value(session, KEY_BACKUP_KEEP, str(int(count)))


def _int_setting(session: Session, key: str, default: int, *, minimum: int) -> int:
    raw = get_value(session, key)
    try:
        value = int(str(raw).strip()) if raw is not None else default
    except ValueError:
        return default
    return value if value >= minimum else default


def set_retention_months(session: Session, months: int) -> None:
    if months <= 0:
        raise ValueError(
            QCoreApplication.translate(
                "LucioTech", "The collection deadline must be greater than zero."
            )
        )
    set_value(session, KEY_RETENTION_MONTHS, str(int(months)))


@dataclass(frozen=True)
class PhotoCompression:
    """Ajustes de compresión de las fotografías importadas (§7.4)."""

    enabled: bool
    max_side: int
    quality: int


def photo_compression(session: Session) -> PhotoCompression:
    """Compresión opcional: apagada de fábrica para no tocar las fotos de nadie."""
    raw_enabled = get_value(session, KEY_PHOTO_COMPRESS)
    enabled = (
        DEFAULT_PHOTO_COMPRESS
        if raw_enabled is None
        else raw_enabled.strip().lower() == "true"
    )
    max_side = _int_setting(session, KEY_PHOTO_MAX_SIDE, DEFAULT_PHOTO_MAX_SIDE, minimum=1)
    quality = _int_setting(session, KEY_PHOTO_QUALITY, DEFAULT_PHOTO_QUALITY, minimum=1)
    return PhotoCompression(
        enabled=enabled,
        max_side=min(max(max_side, MIN_PHOTO_MAX_SIDE), MAX_PHOTO_MAX_SIDE),
        quality=min(max(quality, MIN_PHOTO_QUALITY), MAX_PHOTO_QUALITY),
    )


def set_photo_compression(
    session: Session, *, enabled: bool, max_side: int, quality: int
) -> None:
    if not MIN_PHOTO_MAX_SIDE <= max_side <= MAX_PHOTO_MAX_SIDE:
        raise ValueError(
            QCoreApplication.translate(
                "LucioTech", "The longest side must be between {min} and {max} pixels."
            ).format(min=MIN_PHOTO_MAX_SIDE, max=MAX_PHOTO_MAX_SIDE)
        )
    if not MIN_PHOTO_QUALITY <= quality <= MAX_PHOTO_QUALITY:
        raise ValueError(
            QCoreApplication.translate(
                "LucioTech", "The quality must be between {min} and {max}."
            ).format(min=MIN_PHOTO_QUALITY, max=MAX_PHOTO_QUALITY)
        )
    set_value(session, KEY_PHOTO_COMPRESS, str(bool(enabled)).lower())
    set_value(session, KEY_PHOTO_MAX_SIDE, str(int(max_side)))
    set_value(session, KEY_PHOTO_QUALITY, str(int(quality)))


LOGO_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})
MAX_LOGO_BYTES = 5 * 1024 * 1024


def logo_path(session: Session) -> Path | None:
    """Logo del taller, si se configuró y el archivo sigue existiendo."""
    raw = (get_value(session, KEY_LOGO) or "").strip()
    if not raw:
        return None
    path = Path(raw)
    return path if path.is_file() else None


def set_logo_path(session: Session, source: str | Path | None) -> None:
    """Copia el logo a la carpeta de datos y guarda su ruta.

    Se copia en vez de guardar la ruta original para que el logo no desaparezca si el
    archivo elegido se mueve o se borra. Con `None` se quita el logo.
    """
    if source is None or str(source).strip() == "":
        previous = logo_path(session)
        if previous is not None:
            previous.unlink(missing_ok=True)
        set_value(session, KEY_LOGO, "")
        return

    origin = Path(source)
    suffix = origin.suffix.lower()
    if suffix not in LOGO_SUFFIXES:
        raise ValueError(
            QCoreApplication.translate(
                "LucioTech", "The logo must be a PNG, JPEG, WebP or BMP image."
            )
        )
    if not origin.is_file():
        raise ValueError(QCoreApplication.translate("LucioTech", "The logo file does not exist."))
    if origin.stat().st_size > MAX_LOGO_BYTES:
        raise ValueError(
            QCoreApplication.translate("LucioTech", "The logo cannot be larger than 5 MB.")
        )

    folder = data_dir() / "logo"
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / f"logo{suffix}"
    previous = logo_path(session)
    if previous is not None and previous != destination:
        previous.unlink(missing_ok=True)
    shutil.copyfile(origin, destination)
    set_value(session, KEY_LOGO, str(destination))


def backup_directory(session: Session) -> Path:
    """Carpeta donde se guardan y buscan los respaldos (§15)."""
    raw = (get_value(session, KEY_BACKUP_DIR) or "").strip()
    if not raw:
        return backups_dir()
    return Path(raw).expanduser()


def set_backup_directory(session: Session, directory: str | Path) -> None:
    """Valida la carpeta de respaldos y la guarda; vacío vuelve a la de siempre."""
    raw = str(directory).strip()
    if not raw:
        set_value(session, KEY_BACKUP_DIR, "")
        return
    target = Path(raw).expanduser()
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(
            QCoreApplication.translate(
                "LucioTech", "The backup folder could not be created: {error}"
            ).format(error=exc)
        ) from exc
    if not target.is_dir():
        raise ValueError(
            QCoreApplication.translate("LucioTech", "The backup folder is not a folder.")
        )
    if not os.access(target, os.W_OK):
        raise ValueError(
            QCoreApplication.translate(
                "LucioTech", "The backup folder is not writable."
            )
        )
    set_value(session, KEY_BACKUP_DIR, str(target.resolve()))
