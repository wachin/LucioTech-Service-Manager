"""Pruebas del diálogo de respaldos (§15)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot
from sqlalchemy.orm import Session, sessionmaker

from luciotech.services.backup_service import BACKUP_PREFIX, BACKUP_SUFFIX
from luciotech.services.settings_service import backup_days, backups_to_keep
from luciotech.ui.dialogs.backup_dialog import BackupDialog, human_size


@pytest.fixture
def backup_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "respaldos"
    folder.mkdir()
    for stamp in ("20260301-090000", "20260305-180000"):
        (folder / f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}").write_bytes(b"PK\x05\x06" + b"\x00" * 18)
    return folder


def test_dialog_lists_the_backups_newest_first(
    qtbot: QtBot, session_factory: sessionmaker[Session], backup_dir: Path
) -> None:
    dialog = BackupDialog(session_factory, directory=backup_dir)
    qtbot.addWidget(dialog)
    assert dialog.row_count() == 2
    assert "20260305" in dialog.cell_text(0, 2)
    assert "20260301" in dialog.cell_text(1, 2)
    assert dialog.cell_text(0, 0).startswith("05/03/2026")


def test_dialog_without_backups_shows_an_empty_table(
    qtbot: QtBot, session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    dialog = BackupDialog(session_factory, directory=tmp_path / "vacia")
    qtbot.addWidget(dialog)
    assert dialog.row_count() == 0


def test_settings_start_from_the_stored_values(
    qtbot: QtBot, session_factory: sessionmaker[Session], backup_dir: Path
) -> None:
    dialog = BackupDialog(session_factory, directory=backup_dir)
    qtbot.addWidget(dialog)
    with session_factory() as session:
        assert dialog._days.value() == backup_days(session)
        assert dialog._keep.value() == backups_to_keep(session)


def test_changing_the_settings_is_persisted(
    qtbot: QtBot, session_factory: sessionmaker[Session], backup_dir: Path
) -> None:
    dialog = BackupDialog(session_factory, directory=backup_dir)
    qtbot.addWidget(dialog)
    dialog._days.setValue(3)
    dialog._keep.setValue(5)
    with session_factory() as session:
        assert backup_days(session) == 3
        assert backups_to_keep(session) == 5


@pytest.mark.parametrize(
    ("size", "expected"),
    [(850, "850 B"), (2048, "2.0 KB"), (5 * 1024 * 1024, "5.0 MB")],
)
def test_human_size_is_readable(size: int, expected: str) -> None:
    assert human_size(size) == expected
