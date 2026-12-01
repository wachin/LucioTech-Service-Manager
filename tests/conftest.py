"""Configuración común de pruebas: base SQLite temporal y Qt sin pantalla."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QDialog  # noqa: E402
from sqlalchemy import Engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from luciotech.database.connection import create_db_engine, create_session_factory  # noqa: E402
from luciotech.database.models import Base  # noqa: E402
from luciotech.services.settings_service import (  # noqa: E402
    KEY_TAX_ENABLED,
    set_value,
)


_TRANSLATORS: list = []


@pytest.fixture(autouse=True, scope="session")
def spanish_interface(qapp: QApplication) -> Iterator[None]:
    """Deja la interfaz en español, que es el idioma por defecto del taller.

    Las pruebas escriben sus comprobaciones en español porque es lo que ve el usuario; el
    inglés es el idioma fuente del código y vive en los literales de las llamadas `tr(...)`.
    """
    from luciotech.ui.translations import install_translations

    translators = install_translations(qapp, "es")
    assert translators, "falta el catálogo compilado luciotech_es.qm"
    _TRANSLATORS[:] = translators
    yield
    for translator in translators:
        qapp.removeTranslator(translator)


@pytest.fixture
def spanish_translators() -> list:
    """Traductores instalados por la sesión, para que una prueba pueda retirarlos y reponerlos."""
    return list(_TRANSLATORS)


@pytest.fixture(autouse=True)
def accept_reception_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    """El resumen previo al guardado (§7.5) es modal: la suite lo acepta sola.

    Las pruebas que necesitan comprobar el rechazo vuelven a parchear `exec` dentro
    del propio test, que se aplica después de este fixture.
    """
    from luciotech.ui.dialogs.reception_summary_dialog import ReceptionSummaryDialog

    monkeypatch.setattr(
        ReceptionSummaryDialog, "exec", lambda self: QDialog.DialogCode.Accepted
    )


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    url = f"sqlite:///{tmp_path / 'test.sqlite3'}"
    # La clave de cifrado se guarda junto a la base indicada aquí, así que cada
    # prueba usa la suya y ninguna escribe en el directorio real del taller.
    monkeypatch.setenv("LUCIOTECH_DATABASE_URL", url)
    db_engine = create_db_engine(url)
    Base.metadata.create_all(db_engine)
    yield db_engine
    db_engine.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return create_session_factory(engine)


@pytest.fixture
def session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Sesión abierta sobre la base temporal; se cierra al terminar la prueba."""
    with session_factory() as db_session:
        yield db_session


@pytest.fixture
def tax_enabled(session_factory: sessionmaker[Session]) -> None:
    """Activa el IVA del 15 % antes de crear la orden.

    El impuesto nace desactivado (`config.DEFAULT_TAX_ENABLED`), así que las pruebas que
    comprueban importes con IVA lo encienden a propósito. Debe pedirse antes que la orden.
    """
    with session_factory() as db_session:
        set_value(db_session, KEY_TAX_ENABLED, "true")
        db_session.commit()
