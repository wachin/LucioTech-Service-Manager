"""Pruebas de la limpieza del HTML clínico antes de imprimir (§8 y §13.1)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.models import ServiceOrder
from luciotech.services.customer_service import CustomerData
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.reception_service import ReceptionData, register_reception
from luciotech.ui import documents
from luciotech.utils.html_sanitizer import sanitize_html

ENTRY = datetime(2026, 3, 10, 9, 0)


def test_scripts_are_removed_with_their_content() -> None:
    cleaned = sanitize_html("<p>Hola</p><script>alert('x')</script><p>Adiós</p>")
    assert "script" not in cleaned
    assert "alert" not in cleaned
    assert cleaned == "<p>Hola</p><p>Adiós</p>"


def test_event_handlers_and_styles_are_dropped() -> None:
    cleaned = sanitize_html(
        '<p onclick="alert(1)" style="font-size: 90pt">Texto</p>'
        '<img src="file:///C:/secreto.png" onerror="x()">'
    )
    assert cleaned == "<p>Texto</p>"


def test_local_and_javascript_links_keep_only_their_text() -> None:
    cleaned = sanitize_html(
        '<a href="javascript:alert(1)">Pulsa</a>'
        '<a href="file:///C:/Windows/win.ini">Archivo</a>'
    )
    assert cleaned == "PulsaArchivo"


def test_formatting_tags_are_kept() -> None:
    html = "<p><b>Negrita</b> <i>cursiva</i><br />línea</p><ul><li>uno</li></ul>"
    assert sanitize_html(html) == html


def test_table_cell_spans_are_kept_and_other_attributes_dropped() -> None:
    cleaned = sanitize_html('<table><tr><td colspan="2" class="x">A</td></tr></table>')
    assert cleaned == '<table><tr><td colspan="2">A</td></tr></table>'


def test_unclosed_tags_are_closed() -> None:
    assert sanitize_html("<p><b>Texto") == "<p><b>Texto</b></p>"


def test_stray_closing_tags_are_ignored() -> None:
    assert sanitize_html("</div><p>Texto</p></div>") == "<p>Texto</p>"


def test_text_is_escaped_again() -> None:
    assert sanitize_html("5 < 6 & 7 > 2") == "5 &lt; 6 &amp; 7 &gt; 2"


def test_empty_input_returns_empty_string() -> None:
    assert sanitize_html(None) == ""
    assert sanitize_html("   ") == ""


def test_style_and_iframe_contents_are_removed() -> None:
    cleaned = sanitize_html(
        "<style>p { color: red }</style><iframe src='x'>fallback</iframe><p>OK</p>"
    )
    assert cleaned == "<p>OK</p>"


def _order_id(session_factory: sessionmaker[Session]) -> int:
    with session_factory() as session:
        order = register_reception(
            session,
            ReceptionData(
                equipment=EquipmentData(
                    cliente_id=None,
                    tipo_equipo="Laptop",
                    marca="Dell",
                    modelo="Inspiron 1750",
                    numero_serie="SN-1",
                ),
                new_customer=CustomerData(
                    nombre_completo="Ana Torres",
                    numero_identificacion="1301206320",
                    telefono_principal="0991234567",
                ),
                fecha_ingreso=ENTRY,
                tecnico_responsable="Ing. Lucio",
                costo_diagnostico=Decimal("100"),
            ),
        )
        session.commit()
        return order.id


def test_technical_report_prints_sanitized_clinical_text(
    session_factory: sessionmaker[Session],
) -> None:
    order_id = _order_id(session_factory)
    with session_factory() as session:
        order = session.get(ServiceOrder, order_id)
        order.diagnostico_html = (
            "<p><b>Falla la fuente</b></p><script>alert('x')</script>"
            '<img src="file:///C:/secreto.png">'
        )
        order.trabajo_realizado_html = "<p>Se cambió el conector.</p>"
        session.commit()
        html = documents.technical_report_html(session, order)

    assert "<b>Falla la fuente</b>" in html
    assert "script" not in html.lower()
    assert "alert" not in html
    assert "file:///" not in html
    assert "Se cambió el conector." in html
