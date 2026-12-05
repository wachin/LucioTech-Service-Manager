"""Pruebas del logo del taller y de la carpeta de respaldos (§5.8, §13.1 y §15)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from PyQt6.QtGui import QImage
from sqlalchemy.orm import Session, sessionmaker

from luciotech.services import settings_service as settings
from luciotech.services.customer_service import CustomerData
from luciotech.services.equipment_service import EquipmentData
from luciotech.services.reception_service import ReceptionData, register_reception
from luciotech.ui import documents
from luciotech.utils.paths import backups_dir


def _png(path: Path, width: int = 20, height: int = 10) -> Path:
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(0xFF224466)
    assert image.save(str(path), "PNG")
    return path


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


def test_logo_is_copied_into_the_data_folder(
    session_factory: sessionmaker[Session],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = tmp_path / "data"
    monkeypatch.setattr(settings, "data_dir", lambda: data)
    source = _png(tmp_path / "logo.png")

    with session_factory() as session:
        settings.set_logo_path(session, source)
        session.commit()
        stored = settings.logo_path(session)

    assert stored is not None
    assert stored.is_file()
    assert stored.parent == data / "logo"
    # El original puede desaparecer: el documento sigue teniendo logo.
    source.unlink()
    with session_factory() as session:
        assert settings.logo_path(session) == stored


def test_removing_the_logo_deletes_the_copy(
    session_factory: sessionmaker[Session],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "data_dir", lambda: tmp_path / "data")
    with session_factory() as session:
        settings.set_logo_path(session, _png(tmp_path / "logo.png"))
        stored = settings.logo_path(session)
        settings.set_logo_path(session, None)
        session.commit()

        assert stored is not None and not stored.exists()
        assert settings.logo_path(session) is None


def test_logo_rejects_unsupported_files(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    with session_factory() as session:
        with pytest.raises(ValueError):
            settings.set_logo_path(session, tmp_path / "logo.pdf")


def test_backup_folder_is_created_and_saved(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    target = tmp_path / "copias"
    with session_factory() as session:
        settings.set_backup_directory(session, target)
        session.commit()
        assert settings.backup_directory(session) == target.resolve()
    assert target.is_dir()

    with session_factory() as session:
        settings.set_backup_directory(session, "")
        session.commit()
        assert settings.backup_directory(session) == backups_dir()


def test_backup_folder_rejects_a_file(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    not_a_folder = tmp_path / "archivo.txt"
    not_a_folder.write_text("x", encoding="utf-8")
    with session_factory() as session:
        with pytest.raises(ValueError):
            settings.set_backup_directory(session, not_a_folder)


def test_photo_compression_round_trip(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as session:
        assert not settings.photo_compression(session).enabled
        settings.set_photo_compression(session, enabled=True, max_side=1280, quality=70)
        session.commit()
        compression = settings.photo_compression(session)

        assert compression.enabled
        assert compression.max_side == 1280
        assert compression.quality == 70

        with pytest.raises(ValueError):
            settings.set_photo_compression(
                session, enabled=True, max_side=100, quality=70
            )


def test_document_header_includes_the_logo(
    session_factory: sessionmaker[Session],
    order_id: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logo = _png(tmp_path / "logo.png")
    monkeypatch.setattr(documents, "logo_path", lambda _session: logo)

    with session_factory() as session:
        order = session.get(documents.ServiceOrder, order_id)
        html = documents.receipt_html(session, order)

    assert "<img" in html
    assert "logo.png" in html
    assert "file:" in html


def test_document_header_without_logo_has_no_image(
    session_factory: sessionmaker[Session], order_id: int
) -> None:
    with session_factory() as session:
        order = session.get(documents.ServiceOrder, order_id)
        html = documents.receipt_html(session, order)

    assert "<img" not in html
