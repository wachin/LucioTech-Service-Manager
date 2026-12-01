"""Pruebas del sistema de respaldos ZIP y de la restauración (§15)."""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.connection import create_db_engine, create_session_factory
from luciotech.database.models import Base, Customer
from luciotech.services.backup_service import (
    ATTACHMENTS_DIR,
    BACKUP_PREFIX,
    DB_NAME,
    MANIFEST_NAME,
    BackupError,
    create_backup,
    due_for_automatic_backup,
    latest_backup_time,
    list_backups,
    maybe_automatic_backup,
    restore_backup,
    rotate_backups,
    verify_backup,
)
from luciotech.utils.crypto import load_or_create_key


@pytest.fixture
def workshop(tmp_path: Path) -> dict[str, Path]:
    """Un directorio de datos con base, una foto y la clave de cifrado."""
    data = tmp_path / "data"
    data.mkdir()
    database = data / "database.sqlite3"
    attachments = data / ATTACHMENTS_DIR / "OT-2026-000001"
    attachments.mkdir(parents=True)
    (attachments / "foto.txt").write_text("contenido de la foto", encoding="utf-8")
    load_or_create_key(str(data / "secret.key"))

    engine = create_db_engine(f"sqlite:///{database}")
    Base.metadata.create_all(engine)
    with create_session_factory(engine)() as session:
        session.add(Customer(nombre_completo="Ana Torres"))
        session.commit()
    engine.dispose()

    return {
        "data": data,
        "database": database,
        "attachments": data / ATTACHMENTS_DIR,
        "backups": tmp_path / "backups",
    }


def _backup(workshop: dict[str, Path], when: datetime | None = None):
    return create_backup(
        workshop["backups"],
        database=workshop["database"],
        attachments=workshop["attachments"],
        data=workshop["data"],
        when=when,
    )


def test_backup_contains_database_key_attachments_and_manifest(
    workshop: dict[str, Path],
) -> None:
    info = _backup(workshop)
    assert info.path.is_file()
    assert info.size > 0
    with zipfile.ZipFile(info.path) as archive:
        names = set(archive.namelist())
    assert {MANIFEST_NAME, DB_NAME, "secret.key"} <= names
    assert f"{ATTACHMENTS_DIR}/OT-2026-000001/foto.txt" in names


def test_manifest_records_a_checksum_for_every_file(workshop: dict[str, Path]) -> None:
    info = _backup(workshop)
    manifest = verify_backup(info.path)
    assert manifest["format"] == 1
    assert manifest["app"] == "luciotech-service-manager"
    assert DB_NAME in manifest["files"]
    assert len(manifest["files"][DB_NAME]) == 64


def test_a_corrupted_backup_is_rejected(workshop: dict[str, Path], tmp_path: Path) -> None:
    info = _backup(workshop)
    broken = tmp_path / "roto.zip"
    with zipfile.ZipFile(info.path) as source, zipfile.ZipFile(broken, "w") as target:
        manifest = json.loads(source.read(MANIFEST_NAME).decode("utf-8"))
        target.writestr(MANIFEST_NAME, json.dumps(manifest))
        target.writestr(DB_NAME, b"no es la base original")
    with pytest.raises(BackupError):
        verify_backup(broken)


def test_a_zip_without_manifest_is_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "sin-manifiesto.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("cualquier-cosa.txt", "hola")
    with pytest.raises(BackupError):
        verify_backup(bad)


def test_list_backups_returns_newest_first(workshop: dict[str, Path]) -> None:
    old = _backup(workshop, when=datetime(2026, 1, 1, 10, 0))
    new = _backup(workshop, when=datetime(2026, 2, 1, 10, 0))
    listed = list_backups(workshop["backups"])
    assert [info.path.name for info in listed] == [new.path.name, old.path.name]


def test_rotation_keeps_only_the_last_n(workshop: dict[str, Path]) -> None:
    for day in range(1, 6):
        _backup(workshop, when=datetime(2026, 3, day, 10, 0))
    assert len(list_backups(workshop["backups"])) == 5
    assert rotate_backups(workshop["backups"], keep=2) == 3
    remaining = list_backups(workshop["backups"])
    assert len(remaining) == 2
    assert remaining[0].path.name.endswith("20260305-100000.zip")


def test_rotation_requires_keeping_at_least_one(workshop: dict[str, Path]) -> None:
    with pytest.raises(ValueError):
        rotate_backups(workshop["backups"], keep=0)


def test_restore_brings_back_the_data_and_creates_a_safety_backup(
    workshop: dict[str, Path],
) -> None:
    info = _backup(workshop)

    engine = create_db_engine(f"sqlite:///{workshop['database']}")
    with create_session_factory(engine)() as session:
        session.add(Customer(nombre_completo="Cliente posterior"))
        session.commit()
    engine.dispose()

    previous = restore_backup(
        info.path,
        database=workshop["database"],
        attachments=workshop["attachments"],
        data=workshop["data"],
        pre_restore_dir=workshop["backups"],
    )
    assert previous.path.is_file()

    engine = create_db_engine(f"sqlite:///{workshop['database']}")
    with create_session_factory(engine)() as session:
        names = [row for row in session.scalars(select(Customer.nombre_completo))]
    engine.dispose()
    assert names == ["Ana Torres"]


def test_restore_does_not_touch_a_corrupted_backup(workshop: dict[str, Path], tmp_path: Path) -> None:
    broken = tmp_path / "roto.zip"
    broken.write_bytes(b"no soy un zip")
    with pytest.raises(BackupError):
        restore_backup(
            broken,
            database=workshop["database"],
            attachments=workshop["attachments"],
            data=workshop["data"],
            pre_restore_dir=workshop["backups"],
        )


def test_automatic_backup_respects_the_interval(workshop: dict[str, Path]) -> None:
    now = datetime(2026, 3, 10, 12, 0)
    assert due_for_automatic_backup(None, 1, now) is True
    assert due_for_automatic_backup(now - timedelta(hours=2), 1, now) is False
    assert due_for_automatic_backup(now - timedelta(days=2), 1, now) is True
    assert due_for_automatic_backup(None, 0, now) is False


def test_maybe_automatic_backup_creates_and_rotates(workshop: dict[str, Path]) -> None:
    now = datetime(2026, 3, 10, 12, 0)
    paths = {
        "directory": workshop["backups"],
        "database": workshop["database"],
        "attachments": workshop["attachments"],
        "data": workshop["data"],
    }
    created = maybe_automatic_backup(days=1, keep=2, now=now, **paths)
    assert created is not None
    assert latest_backup_time(workshop["backups"]) == now
    # Un segundo intento el mismo día no crea nada.
    assert maybe_automatic_backup(days=1, keep=2, now=now, **paths) is None


def test_automatic_backup_is_disabled_with_zero_days(workshop: dict[str, Path]) -> None:
    assert (
        maybe_automatic_backup(
            days=0, keep=5, directory=workshop["backups"], now=datetime(2026, 3, 10, 12, 0)
        )
        is None
    )
    assert list_backups(workshop["backups"]) == []


def test_backup_name_uses_the_prefix_and_timestamp(workshop: dict[str, Path]) -> None:
    info = _backup(workshop, when=datetime(2026, 5, 4, 8, 9, 10))
    assert info.path.name == f"{BACKUP_PREFIX}20260504-080910.zip"
