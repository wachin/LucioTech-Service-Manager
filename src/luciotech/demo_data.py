"""Juego de datos ficticios para aprender a usar el programa (§25).

Nada de lo que hay aquí es real: clientes, equipos, importes y fechas son inventados. Los
datos se crean con los mismos servicios de negocio que usa la interfaz, de modo que los
totales, el historial de estados y los eventos quedan coherentes. Todo se guarda en la base
aislada del modo demo, nunca en la del taller.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.enums import (
    BudgetLineType,
    EventType,
    OrderState,
    PaymentMethod,
    PaymentType,
    PhotoType,
    Priority,
    UserRole,
)
from luciotech.database.models import ServiceOrder
from luciotech.services.budget_service import add_line, set_discount
from luciotech.services.clinical_text_service import ClinicalTexts, save_clinical_texts
from luciotech.services.customer_service import CustomerData
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.order_detail_service import add_note, mark_delivered, register_payment
from luciotech.services.order_service import soft_delete_order
from luciotech.services.photo_service import import_photo
from luciotech.services.reception_service import ReceptionData, register_reception
from luciotech.services.settings_service import get_value, set_value
from luciotech.services.state_service import change_order_state
from luciotech.services.user_service import CurrentUser
from luciotech.utils.paths import demo_attachments_dir, package_dir

DEMO_PHOTOS_DIR = package_dir() / "demo" / "photos"
DEMO_SEEDED_KEY = "demo_datos_semilla"
TECHNICIAN = "Técnico de demostración"

# Sin contraseña y sin cuenta real: en modo demo no se pide acceso y la barra de estado
# muestra este nombre en los documentos y en el historial de las órdenes.
DEMO_USER = CurrentUser(
    id=None,
    username="demo",
    full_name=TECHNICIAN,
    role=UserRole.TECNICO.value,
)


def demo_user() -> CurrentUser:
    """Devuelve el usuario ficticio de la sesión de demostración."""
    return DEMO_USER


def _days_ago(now: datetime, days: int, hour: int = 9) -> datetime:
    return (now - timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)


def _reception(
    session: Session,
    *,
    name: str,
    identification: str,
    phone: str,
    email: str,
    address: str,
    equipment_type: str,
    brand: str,
    model: str,
    serial: str,
    accessories: str,
    physical_state: str,
    reported_problem: str,
    received: datetime,
    estimated: datetime,
    priority: Priority = Priority.NORMAL,
    notes: str | None = None,
) -> ServiceOrder:
    """Da de alta cliente y equipo con el mismo camino que el diálogo de recepción."""
    data = ReceptionData(
        new_customer=CustomerData(
            nombre_completo=name,
            numero_identificacion=identification,
            telefono_principal=phone,
            correo_electronico=email,
            direccion=address,
            notas=notes,
        ),
        equipment=EquipmentData(
            cliente_id=None,
            tipo_equipo=equipment_type,
            marca=brand,
            modelo=model,
            numero_serie=serial,
            color="Gris oscuro",
            sistema_operativo="Windows 11 Pro",
            accesorios_recibidos=accessories,
            estado_fisico=physical_state,
            problema_reportado_cliente=reported_problem,
            observaciones_ingreso="Revisado en el mostrador; se entrega con número de orden.",
        ),
        fecha_ingreso=received,
        fecha_estimada_entrega=estimated,
        prioridad=priority,
        tecnico_responsable=TECHNICIAN,
        # El diagnóstico ya se factura como línea de presupuesto donde procede: cobrarlo
        # aquí también duplicaría el importe, porque la fórmula suma ambas cosas (§5.3).
        costo_diagnostico=Decimal("0.00"),
    )
    return register_reception(session, data)


def _advance(
    session: Session, order: ServiceOrder, state: OrderState, when: datetime, comment: str
) -> None:
    """Cambia de estado y le pone una fecha creíble al registro del historial."""
    entry = change_order_state(session, order, state, TECHNICIAN, comment)
    if entry is not None:
        entry.fecha = when


def _note(
    session: Session,
    order: ServiceOrder,
    title: str,
    detail: str,
    when: datetime,
    kind: EventType = EventType.NOTA_INTERNA,
) -> None:
    entry = add_note(session, order, titulo=title, descripcion=detail, usuario=TECHNICIAN, tipo=kind)
    entry.fecha = when


def _photo(
    session: Session,
    order: ServiceOrder,
    filename: str,
    description: str,
    when: datetime,
    kind: PhotoType = PhotoType.ESTADO_AL_RECIBIR,
) -> None:
    """Copia una de las fotos incluidas al directorio de adjuntos de la demo."""
    source = DEMO_PHOTOS_DIR / filename
    if not source.is_file():
        raise FileNotFoundError(f"Falta la foto de demostración: {source}")
    photo = import_photo(
        session,
        order,
        source,
        tipo=kind,
        descripcion=description,
        base_dir=demo_attachments_dir(),
    )
    photo.fecha_captura = when


def _delivered_laptop(session: Session, now: datetime) -> None:
    received = _days_ago(now, 12, 8)
    order = _reception(
        session,
        name="María José Carrasco",
        identification="CI-1723456789",
        phone="0991234567",
        email="maria.carrasco@example.com",
        address="Av. Amazonas 1234 y Veintimilla, Quito",
        equipment_type="Laptop",
        brand="Schenker",
        model="VIA 14",
        serial="VIA14-2021-0042",
        accessories="Cargador original y funda negra",
        physical_state="Buen estado; pantalla sin golpes",
        reported_problem="No carga el sistema, se queda en la pantalla de inicio.",
        received=received,
        estimated=_days_ago(now, 8, 16),
        notes="Cliente de taller habitual; prefiere que le avisen por WhatsApp.",
    )
    _photo(
        session,
        order,
        "Schenker_VIA14_Laptop_asv2021-01.jpg",
        "Equipo recibido: carcasa y pantalla sin daños visibles.",
        received + timedelta(minutes=20),
    )
    save_clinical_texts(
        session,
        order,
        ClinicalTexts(
            diagnostico_html=(
                "<p>Se comprueba el arranque: la BIOS reconoce el disco, pero el sistema "
                "se detiene durante la carga. Las pruebas SMART del SSD original devuelven "
                "errores de lectura en varios sectores.</p>"
            ),
            trabajo_realizado_html=(
                "<p>Se sustituye el SSD por un NVMe de 1 TB, se clona el sistema y se "
                "reinstalan los controladores. Se limpia el ventilador y se actualiza la BIOS.</p>"
            ),
            recomendaciones_html=(
                "<p>Se recomienda copia de seguridad periódica y revisar el estado del disco "
                "cada seis meses. La garantía cubre la mano de obra y el repuesto instalado.</p>"
            ),
        ),
    )
    add_line(session, order, tipo=BudgetLineType.DIAGNOSTICO, descripcion="Diagnóstico y pruebas", cantidad=Decimal("1"), precio_unitario=Decimal("25.00"))
    add_line(session, order, tipo=BudgetLineType.MANO_OBRA, descripcion="Clonado e instalación", cantidad=Decimal("1"), precio_unitario=Decimal("60.00"))
    add_line(session, order, tipo=BudgetLineType.REPUESTO, descripcion="SSD NVMe 1 TB", cantidad=Decimal("1"), precio_unitario=Decimal("78.50"))
    set_discount(session, order, Decimal("5.00"))
    order.repuestos_utilizados = "SSD NVMe 1 TB (Kingston NV2)"
    order.garantia_dias = 90
    order.notas_internas = "Equipo probado dos horas seguidas antes de la entrega."
    _advance(session, order, OrderState.PENDIENTE_DIAGNOSTICO, received + timedelta(hours=1), "Inicio de diagnóstico")
    _advance(session, order, OrderState.DIAGNOSTICADO, _days_ago(now, 11, 11), "SSD con sectores defectuosos")
    _advance(session, order, OrderState.ESPERANDO_APROBACION, _days_ago(now, 11, 12), "Presupuesto enviado")
    _note(session, order, "Presupuesto aprobado", "El cliente aprueba el presupuesto por WhatsApp.", _days_ago(now, 10, 9), EventType.PRESUPUESTO_APROBADO)
    _advance(session, order, OrderState.EN_REPARACION, _days_ago(now, 10, 10), "Repuesto recibido")
    register_payment(session, order, tipo=PaymentType.ANTICIPO, metodo=PaymentMethod.TRANSFERENCIA, monto=Decimal("25.00"), usuario=TECHNICIAN, fecha=_days_ago(now, 10, 10), referencia="TRF-4471")
    _advance(session, order, OrderState.REPARADO, _days_ago(now, 9, 13), "Pruebas de arranque correctas")
    _advance(session, order, OrderState.LISTO_PARA_ENTREGAR, _days_ago(now, 9, 15), "Aviso al cliente")
    _note(session, order, "Llamada al cliente", "Se confirma la recogida para el día siguiente.", _days_ago(now, 9, 16), EventType.LLAMADA_CLIENTE)
    delivered = _days_ago(now, 8, 10)
    mark_delivered(session, order, usuario=TECHNICIAN, fecha_entrega=delivered)
    for entry in order.state_changes:
        if entry.estado_nuevo == OrderState.ENTREGADO.value:
            entry.fecha = delivered
    for event in order.events:
        if event.tipo_evento == EventType.EQUIPO_ENTREGADO.value:
            event.fecha = delivered
    register_payment(session, order, tipo=PaymentType.PAGO_FINAL, metodo=PaymentMethod.TARJETA, monto=Decimal("133.50"), usuario=TECHNICIAN, fecha=delivered, referencia="POS-2210")


def _repairing_laptop(session: Session, now: datetime) -> None:
    received = _days_ago(now, 3, 11)
    order = _reception(
        session,
        name="Carlos Emiliano Vargas",
        identification="CI-1756123456",
        phone="0987654321",
        email="carlos.vargas@example.com",
        address="Calle García Moreno 456, Quito",
        equipment_type="Laptop",
        brand="IBM",
        model="ThinkPad R51",
        serial="R51-2004-0187",
        accessories="Cargador y batería",
        physical_state="Marcas de uso en la tapa; bisagra derecha floja",
        reported_problem="No enciende. Antes se apagaba solo cuando movía el cargador.",
        received=received,
        estimated=_days_ago(now, -2, 17),
        priority=Priority.ALTA,
    )
    _photo(
        session,
        order,
        "IBM_Thinkpad_R51.jpg",
        "Estado al recibir: equipo completo, sin señales de humedad.",
        received + timedelta(minutes=10),
    )
    save_clinical_texts(
        session,
        order,
        ClinicalTexts(
            diagnostico_html="<p>El conector DC jack tiene soldaduras frías. La fuente y la batería prueban correctamente.</p>",
            trabajo_realizado_html="<p>En curso: desmontaje de la carcasa y preparación para el cambio del conector.</p>",
            recomendaciones_html="",
        ),
    )
    add_line(session, order, tipo=BudgetLineType.DIAGNOSTICO, descripcion="Pruebas de fuente y placa", cantidad=Decimal("1"), precio_unitario=Decimal("25.00"))
    add_line(session, order, tipo=BudgetLineType.MANO_OBRA, descripcion="Soldadura del conector", cantidad=Decimal("1"), precio_unitario=Decimal("55.00"))
    add_line(session, order, tipo=BudgetLineType.REPUESTO, descripcion="Conector DC jack", cantidad=Decimal("1"), precio_unitario=Decimal("18.00"))
    order.repuestos_utilizados = "Conector DC jack (pendiente de instalación)"
    _advance(session, order, OrderState.PENDIENTE_DIAGNOSTICO, received + timedelta(hours=2), "Inicio de diagnóstico")
    _advance(session, order, OrderState.DIAGNOSTICADO, _days_ago(now, 2, 12), "Conector con soldaduras frías")
    _note(session, order, "Repuesto solicitado", "Se pide el conector al proveedor.", _days_ago(now, 2, 13), EventType.REPUESTO_SOLICITADO)
    _advance(session, order, OrderState.ESPERANDO_APROBACION, _days_ago(now, 2, 15), "Presupuesto enviado al cliente")
    _note(session, order, "Presupuesto aprobado", "El cliente autoriza la reparación.", _days_ago(now, 1, 9), EventType.PRESUPUESTO_APROBADO)
    register_payment(session, order, tipo=PaymentType.ANTICIPO, metodo=PaymentMethod.EFECTIVO, monto=Decimal("30.00"), usuario=TECHNICIAN, fecha=_days_ago(now, 1, 10))
    _advance(session, order, OrderState.EN_REPARACION, _days_ago(now, 1, 11), "Repuesto recibido; en taller")


def _waiting_for_part(session: Session, now: datetime) -> None:
    received = _days_ago(now, 6, 15)
    order = _reception(
        session,
        name="Ana Lucía Bermúdez",
        identification="CI-1709345678",
        phone="0967123456",
        email="ana.bermudez@example.com",
        address="Urbanización El Bosque, Quito",
        equipment_type="Computadora de escritorio",
        brand="HP",
        model="Pavilion 500",
        serial="HP500-1907",
        accessories="Teclado, ratón y cable de corriente",
        physical_state="Buen estado general",
        reported_problem="Se apaga de golpe bajo carga; sospecha de la fuente.",
        received=received,
        estimated=_days_ago(now, -1, 16),
    )
    save_clinical_texts(
        session,
        order,
        ClinicalTexts(
            diagnostico_html="<p>La fuente entrega 9 V en la línea de 12 V. Se confirma falla.</p>",
            trabajo_realizado_html="<p>Pendiente de repuesto.</p>",
            recomendaciones_html="",
        ),
    )
    add_line(session, order, tipo=BudgetLineType.REPUESTO, descripcion="Fuente de poder 500 W", cantidad=Decimal("1"), precio_unitario=Decimal("62.00"))
    add_line(session, order, tipo=BudgetLineType.MANO_OBRA, descripcion="Sustitución y pruebas", cantidad=Decimal("1"), precio_unitario=Decimal("35.00"))
    _advance(session, order, OrderState.PENDIENTE_DIAGNOSTICO, received + timedelta(hours=1), "Inicio de diagnóstico")
    _advance(session, order, OrderState.DIAGNOSTICADO, _days_ago(now, 5, 10), "Falla confirmada en la fuente")
    _note(session, order, "Repuesto solicitado", "El proveedor confirma entrega para los próximos días.", _days_ago(now, 4, 12), EventType.REPUESTO_SOLICITADO)
    _advance(session, order, OrderState.ESPERANDO_REPUESTO, _days_ago(now, 4, 13), "Esperando repuesto")
    register_payment(session, order, tipo=PaymentType.ANTICIPO, metodo=PaymentMethod.DEPOSITO, monto=Decimal("45.00"), usuario=TECHNICIAN, fecha=_days_ago(now, 4, 14), referencia="DEP-8890")


def _just_received(session: Session, now: datetime) -> None:
    received = now.replace(hour=10, minute=15, second=0, microsecond=0)
    order = _reception(
        session,
        name="Jorge Andrés Paredes",
        identification="CI-1802456789",
        phone="0978456123",
        email="jorge.paredes@example.com",
        address="Av. 6 de Diciembre 789, Quito",
        equipment_type="Impresora",
        brand="Epson",
        model="EcoTank ET-2710",
        serial="EPS-2710-5512",
        accessories="Cable USB y cargador original",
        physical_state="Sin golpes; bandeja de papel completa",
        reported_problem="Imprime con rayas negras y pide limpieza de cabezales.",
        received=received,
        estimated=now + timedelta(days=3),
        priority=Priority.URGENTE,
    )
    _note(session, order, "Entrega urgente", "El cliente necesita la impresora antes del viernes.", received + timedelta(minutes=5))


def _unrepairable_in_trash(session: Session, now: datetime) -> None:
    received = _days_ago(now, 25, 9)
    order = _reception(
        session,
        name="Fernanda Rivadeneira",
        identification="CI-1690123456",
        phone="0956123789",
        email="fernanda.r@example.com",
        address="Calle Veintimilla 321, Quito",
        equipment_type="Monitor",
        brand="LG",
        model="UltraGear 24",
        serial="LG-24G-7712",
        accessories="Cable HDMI y fuente",
        physical_state="Pantalla con líneas verticales",
        reported_problem="Se enciende pero muestra líneas y no da imagen.",
        received=received,
        estimated=_days_ago(now, 22, 17),
    )
    save_clinical_texts(
        session,
        order,
        ClinicalTexts(
            diagnostico_html="<p>Falla en la placa T-CON. El panel también presenta daño en la matriz.</p>",
            trabajo_realizado_html="<p>No se realizó reparación: el coste supera el valor del equipo.</p>",
            recomendaciones_html="",
        ),
    )
    add_line(session, order, tipo=BudgetLineType.DIAGNOSTICO, descripcion="Diagnóstico de placa y panel", cantidad=Decimal("1"), precio_unitario=Decimal("25.00"))
    _advance(session, order, OrderState.PENDIENTE_DIAGNOSTICO, received + timedelta(hours=2), "Inicio de diagnóstico")
    _advance(session, order, OrderState.DIAGNOSTICADO, _days_ago(now, 23, 11), "Panel dañado")
    _note(session, order, "Presupuesto rechazado", "El cliente decide no reparar el monitor.", _days_ago(now, 22, 12), EventType.PRESUPUESTO_RECHAZADO)
    _advance(session, order, OrderState.NO_REPARABLE, _days_ago(now, 22, 13), "Reparación no rentable")
    soft_delete_order(session, order, when=_days_ago(now, 21, 10), usuario=TECHNICIAN, motivo="El cliente retiró el equipo y cerró la orden.")


def seed_demo_data(session: Session, *, now: datetime | None = None) -> None:
    """Crea todas las órdenes ficticias. El llamador decide cuándo hacer commit."""
    moment = now or datetime.now().replace(microsecond=0)
    _delivered_laptop(session, moment)
    _repairing_laptop(session, moment)
    _waiting_for_part(session, moment)
    _just_received(session, moment)
    _unrepairable_in_trash(session, moment)
    session.flush()


def ensure_demo_data(session_factory: sessionmaker[Session]) -> bool:
    """Siembra la base aislada una sola vez. Devuelve True si creó los datos."""
    with session_factory() as session:
        if get_value(session, DEMO_SEEDED_KEY) == "1":
            return False
        already_used = session.scalar(select(func.count()).select_from(ServiceOrder)) or 0
        if already_used:
            # No se siembra encima de una base que el usuario ya haya usado en modo demo.
            set_value(session, DEMO_SEEDED_KEY, "1")
        else:
            seed_demo_data(session)
            set_value(session, DEMO_SEEDED_KEY, "1")
        session.commit()
        return already_used == 0
