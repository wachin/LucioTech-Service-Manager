"""Pruebas de la captura opcional con cámara web (§5.4).

El equipo de pruebas puede no tener cámara: se comprueba el comportamiento sin dispositivos
—y que la pestaña de fotografías sigue importando la imagen devuelta por el diálogo— sin
abrir la cámara real.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QCoreApplication
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QMessageBox
from pytestqt.qtbot import QtBot
from sqlalchemy.orm import Session, sessionmaker

import luciotech.ui.dialogs.photographs_tab as photographs_tab
import luciotech.ui.dialogs.webcam_dialog as webcam_dialog
from luciotech.services.customer_service import CustomerData
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.photo_service import photos_for_order
from luciotech.services.reception_service import ReceptionData, register_reception
from luciotech.ui.dialogs.photographs_tab import PhotographsTab
from luciotech.ui.dialogs.webcam_dialog import WebcamDialog, capture_image


@pytest.fixture
def order_id(session_factory: sessionmaker[Session]) -> int:
    with session_factory() as session:
        order = register_reception(
            session,
            ReceptionData(
                equipment=EquipmentData(cliente_id=None, tipo_equipo="Laptop"),
                new_customer=CustomerData(
                    nombre_completo="Ana Torres", telefono_principal="0991234567"
                ),
                fecha_ingreso=datetime(2026, 3, 10, 9, 0),
            ),
        )
        session.commit()
        return order.id


def _make_png(path: Path) -> str:
    from PyQt6.QtGui import QImage

    image = QImage(20, 10, QImage.Format.Format_ARGB32)
    image.fill(0xFF33AA66)
    assert image.save(str(path), "PNG")
    return str(path)


def _imported_count(session_factory: sessionmaker[Session], order_id: int) -> int:
    with session_factory() as session:
        return len(photos_for_order(session, order_id))


def test_capture_image_rejects_an_empty_image() -> None:
    from PyQt6.QtGui import QImage

    assert capture_image(QImage()) is None


def test_capture_image_saves_a_jpeg(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyQt6.QtGui import QImage

    folder = tmp_path / "capture"
    folder.mkdir()
    monkeypatch.setattr(
        webcam_dialog, "tempfile", SimpleNamespace(mkdtemp=lambda prefix: str(folder))
    )
    image = QImage(20, 10, QImage.Format.Format_ARGB32)
    image.fill(0xFF112233)

    captured = capture_image(image)

    assert captured is not None
    assert captured.name == "capture.jpg"
    assert captured.read_bytes()[:2] == b"\xff\xd8"  # magic JPEG


def test_webcam_dialog_without_a_camera_shows_a_message_and_disables_capture(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sin dispositivos el diálogo avisa y no deja capturar, pero se puede cerrar."""

    class _NoDevices:
        @staticmethod
        def videoInputs() -> list:
            return []

    monkeypatch.setattr(webcam_dialog, "QMediaDevices", _NoDevices)
    dialog = WebcamDialog()
    qtbot.addWidget(dialog)

    assert dialog.captured_path is None
    assert not hasattr(dialog, "_preview")
    ok = dialog._buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert ok is not None and not ok.isEnabled()
    expected = QCoreApplication.translate(
        "LucioTech", "No camera was found on this computer."
    )
    assert any(
        isinstance(label, QLabel) and expected in label.text()
        for label in dialog.findChildren(QLabel)
    )


def test_camera_button_imports_the_captured_photo(
    qtbot: QtBot,
    session_factory: sessionmaker[Session],
    order_id: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    png = _make_png(tmp_path / "camara.png")
    captured: list[Path] = [Path(png)]

    class _FakeWebcamDialog:
        def __init__(self, parent=None) -> None:
            self.captured_path = captured[0]

        def exec(self) -> int:
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(photographs_tab, "WebcamDialog", _FakeWebcamDialog)
    tab = PhotographsTab(session_factory)
    qtbot.addWidget(tab)
    tab.set_order(order_id)

    assert tab._camera_button.isEnabled()
    tab._capture_webcam()

    assert tab.photo_count() == 1
    assert _imported_count(session_factory, order_id) == 1
    # import_photo copia la captura a la carpeta de datos: el JPEG temporal puede borrarse.
    assert captured[0].is_file()


def test_cancelling_the_camera_dialog_imports_nothing(
    qtbot: QtBot,
    session_factory: sessionmaker[Session],
    order_id: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    png = _make_png(tmp_path / "descartada.png")

    class _FakeWebcamDialog:
        captured_path = Path(png)

        def __init__(self, parent=None) -> None:
            pass

        def exec(self) -> int:
            return QDialog.DialogCode.Rejected

    monkeypatch.setattr(photographs_tab, "WebcamDialog", _FakeWebcamDialog)
    tab = PhotographsTab(session_factory)
    qtbot.addWidget(tab)
    tab.set_order(order_id)
    tab._capture_webcam()

    assert tab.photo_count() == 0
    assert _imported_count(session_factory, order_id) == 0


def test_camera_button_warns_when_qt_multimedia_is_missing(
    qtbot: QtBot,
    session_factory: sessionmaker[Session],
    order_id: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    warnings: list[str] = []
    monkeypatch.setattr(photographs_tab, "WebcamDialog", None)
    monkeypatch.setattr(
        QMessageBox, "warning", lambda parent, title, text, *a, **k: warnings.append(text)
    )
    tab = PhotographsTab(session_factory)
    qtbot.addWidget(tab)
    tab.set_order(order_id)

    tab._camera_button.click()

    assert warnings == [
        QCoreApplication.translate(
            "PhotographsTab", "Camera capture is not available on this computer."
        )
    ]
    assert tab.photo_count() == 0
