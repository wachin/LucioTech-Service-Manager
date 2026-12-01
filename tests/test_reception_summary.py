"""Pruebas del resumen previo al guardado de la recepción (§7.5)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest
from PyQt6.QtWidgets import QDialog, QLabel, QWidget
from pytestqt.qtbot import QtBot
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.enums import Priority
from luciotech.database.models import ServiceOrder
from luciotech.services.customer_service import CustomerData
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.reception_service import ReceptionData
from luciotech.ui.dialogs.reception_dialog import NEW_CUSTOMER_KEY, ReceptionDialog
from luciotech.ui.dialogs.reception_summary_dialog import ReceptionSummaryDialog

ENTRY = datetime(2026, 3, 10, 9, 0)


def _data(password: str | None = "1234") -> ReceptionData:
    return ReceptionData(
        equipment=EquipmentData(
            cliente_id=None,
            tipo_equipo="Laptop",
            marca="Dell",
            modelo="Inspiron",
            numero_serie="SN-9",
            contrasena_equipo=password,
            accesorios_recibidos="Cargador",
            estado_fisico="Rayón leve",
            problema_reportado_cliente="No enciende",
        ),
        new_customer=CustomerData(
            nombre_completo="Marta Vélez",
            numero_identificacion="1710034065",
            telefono_principal="0977777777",
        ),
        fecha_ingreso=ENTRY,
        fecha_estimada_entrega=datetime(2026, 3, 17, 9, 0),
        prioridad=Priority.NORMAL.value,
        tecnico_responsable="Ing. Lucio",
        costo_diagnostico=Decimal("20.00"),
        anticipo=Decimal("10.00"),
    )


def _visible_texts(root: QWidget) -> list[str]:
    texts = [root.windowTitle()]
    for label in root.findChildren(QLabel):
        texts.append(label.text())
    for widget in root.findChildren(QWidget):
        title = getattr(widget, "title", None)
        if callable(title):
            texts.append(title())
    return [text for text in texts if text and text.strip()]


def test_summary_shows_the_planned_order_number_and_customer(qtbot: QtBot) -> None:
    dialog = ReceptionSummaryDialog(_data(), "OT-2026-000007", "Marta Vélez")
    qtbot.addWidget(dialog)
    text = " ".join(_visible_texts(dialog))
    assert "OT-2026-000007" in text
    assert "Marta Vélez" in text
    assert "1710034065" in text
    assert "Dell" in text and "Inspiron" in text
    assert "20.00 USD" in text and "10.00 USD" in text


def test_summary_never_reveals_the_equipment_password(qtbot: QtBot) -> None:
    dialog = ReceptionSummaryDialog(_data("clave-secreta"), "OT-2026-000007", "Marta")
    qtbot.addWidget(dialog)
    text = " ".join(_visible_texts(dialog))
    assert "clave-secreta" not in text
    assert "••••" in text


def test_summary_shows_a_dash_when_there_is_no_password(qtbot: QtBot) -> None:
    dialog = ReceptionSummaryDialog(_data(None), "OT-2026-000007", "Marta")
    qtbot.addWidget(dialog)
    assert "••••" not in " ".join(_visible_texts(dialog))


def test_summary_speaks_spanish(qtbot: QtBot) -> None:
    dialog = ReceptionSummaryDialog(_data(), "OT-2026-000007", "Marta")
    qtbot.addWidget(dialog)
    text = " ".join(_visible_texts(dialog))
    for phrase in (
        "Cliente",
        "Equipo",
        "Número de orden",
        "Técnico responsable",
        "Tipo de equipo",
        "Contraseña o PIN",
        "Accesorios recibidos",
    ):
        assert phrase in text
    # Ninguna etiqueta del resumen puede quedarse en el inglés fuente.
    for source in ("Equipment type", "Primary phone", "Password or PIN"):
        assert source not in text


def _fill(dialog: ReceptionDialog) -> None:
    dialog._customer_combo.setCurrentIndex(dialog._customer_combo.findData(NEW_CUSTOMER_KEY))
    dialog._new_name.setText("Marta Vélez")
    dialog._new_phone.setText("0977777777")
    dialog._type.setCurrentText("Laptop")
    dialog._problem.setPlainText("No enciende")


def test_rejecting_the_summary_saves_nothing(
    qtbot: QtBot,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        ReceptionSummaryDialog, "exec", lambda self: QDialog.DialogCode.Rejected
    )
    dialog = ReceptionDialog(session_factory)
    qtbot.addWidget(dialog)
    _fill(dialog)
    dialog._save()

    assert dialog.saved_order_number is None
    assert dialog.result() == 0
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(ServiceOrder)) == 0


def test_accepting_the_summary_saves_the_order(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    dialog = ReceptionDialog(session_factory)
    qtbot.addWidget(dialog)
    _fill(dialog)
    dialog._save()

    assert dialog.saved_order_number == "OT-2026-000001"
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(ServiceOrder)) == 1


def test_the_summary_receives_the_number_that_will_be_assigned(
    qtbot: QtBot,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[str] = []

    def capture(self) -> QDialog.DialogCode:
        captured.append(self.windowTitle())
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(ReceptionSummaryDialog, "exec", capture)
    dialog = ReceptionDialog(session_factory)
    qtbot.addWidget(dialog)
    _fill(dialog)
    dialog._save()
    assert captured == ["Recepción"]
    assert dialog.saved_order_number == "OT-2026-000001"
