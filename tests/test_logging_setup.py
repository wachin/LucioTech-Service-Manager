"""Pruebas del registro de errores de la aplicación (§20)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest
from PyQt6.QtWidgets import QMessageBox

from luciotech.utils import logging_setup


@pytest.fixture
def log_file(tmp_path: Path):
    """Configura un archivo de registro solo para esta prueba y lo retira después."""
    path = logging_setup.configure_logging(tmp_path)
    yield path
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler, logging.FileHandler) and Path(handler.baseFilename) == path:
            root.removeHandler(handler)
            handler.close()
    logging_setup._configured_path = None


def test_logging_is_written_to_the_chosen_directory_and_rotates(log_file: Path) -> None:
    assert log_file.name == logging_setup.LOG_FILE_NAME
    assert "Arranque" in log_file.read_text(encoding="utf-8")

    handler = next(
        handler
        for handler in logging.getLogger().handlers
        if isinstance(handler, logging.FileHandler)
        and Path(handler.baseFilename) == log_file
    )
    assert handler.maxBytes == logging_setup.MAX_LOG_BYTES
    assert handler.backupCount == logging_setup.LOG_BACKUPS


def test_configuring_twice_does_not_duplicate_handlers(log_file: Path) -> None:
    logging_setup.configure_logging(log_file.parent)

    handlers = [
        handler
        for handler in logging.getLogger().handlers
        if isinstance(handler, logging.FileHandler)
        and Path(handler.baseFilename) == log_file
    ]
    assert len(handlers) == 1


def test_redact_hides_passwords_tokens_and_encrypted_values() -> None:
    text = (
        "password=hunter2 token: abc123 pin='4321' "
        "enc:v1$bm9uY2U$dGFn$Y2lwaGVy"
    )
    cleaned = logging_setup.redact(text)

    assert "hunter2" not in cleaned
    assert "abc123" not in cleaned
    assert "4321" not in cleaned
    assert "enc:v1$" not in cleaned
    assert cleaned.count("[REDACTED]") == 4


def test_failure_logs_the_type_but_not_the_exception_message(log_file: Path) -> None:
    logging_setup.log_failure("guardar el cliente", ValueError("password=secreto"))

    text = log_file.read_text(encoding="utf-8")
    assert "guardar el cliente" in text
    assert "ValueError" in text
    assert "secreto" not in text


def test_shutdown_writes_a_closing_line(log_file: Path) -> None:
    logging_setup.log_shutdown()

    assert "Cierre de" in log_file.read_text(encoding="utf-8")


def test_exception_handler_shows_a_friendly_message_and_logs_safely(
    log_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown: list[str] = []

    def capture(_parent: Any, _title: str, text: str, *_args: Any) -> None:
        shown.append(text)

    monkeypatch.setattr(QMessageBox, "critical", capture)
    previous = logging_setup.install_exception_handler()
    try:
        try:
            raise ValueError("password=hunter2")
        except ValueError:
            import sys

            sys.excepthook(*sys.exc_info())
    finally:
        import sys

        sys.excepthook = previous

    assert len(shown) == 1
    assert "hunter2" not in shown[0]
    assert "excepción" in shown[0].lower() or "error" in shown[0].lower()

    text = log_file.read_text(encoding="utf-8")
    assert "ValueError" in text
    assert "hunter2" not in text
