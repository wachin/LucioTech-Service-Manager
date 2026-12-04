"""Pruebas del juego de datos ficticios y de su aislamiento (§25)."""

from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QLabel, QMessageBox
from pytestqt.qtbot import QtBot
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from luciotech.config import DEMO_MODE_ENV
from luciotech.database.connection import (
    create_db_engine,
    create_session_factory,
    resolve_database_url,
    sqlite_url,
)
from luciotech.database.enums import OrderState
from luciotech.database.migrate import upgrade_database
from luciotech.database.models import (
    BudgetLine,
    Customer,
    Payment,
    Photograph,
    ServiceOrder,
)
from luciotech.demo_data import DEMO_PHOTOS_DIR, demo_user, ensure_demo_data
from luciotech.ui.main_window import MainWindow
from luciotech.utils import paths
from luciotech.utils.compat import read_toml

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def isolated_demo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Apunta todas las rutas a una carpeta temporal y activa el modo demo."""
    monkeypatch.setattr(paths, "_is_windows", lambda: False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv(DEMO_MODE_ENV, "")
    monkeypatch.delenv("LUCIOTECH_DATABASE_URL", raising=False)
    paths.set_demo_mode(True)
    return tmp_path


def test_demo_mode_isolates_database_attachments_and_backups(
    isolated_demo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_data = paths.real_data_dir()
    assert paths.data_dir() == real_data / "demo"
    assert paths.database_path() == real_data / "demo" / "database.sqlite3"
    assert paths.attachments_dir() == real_data / "demo" / "attachments"
    assert paths.backups_dir() == real_data / "demo" / "backups"
    assert resolve_database_url() == sqlite_url(paths.demo_database_path())

    paths.set_demo_mode(False)
    assert paths.data_dir() == real_data
    assert resolve_database_url() == sqlite_url(real_data / "database.sqlite3")
    paths.set_demo_mode(True)


def test_seeding_creates_a_realistic_workshop(
    isolated_demo: Path, qapp
) -> None:
    url = resolve_database_url()
    upgrade_database(url)
    factory = create_session_factory(create_db_engine(url))

    assert ensure_demo_data(factory) is True
    with factory() as session:
        orders = list(session.scalars(select(ServiceOrder).order_by(ServiceOrder.id)))
        assert len(orders) == 5
        states = {order.estado for order in orders}
        assert OrderState.ENTREGADO.value in states
        assert OrderState.EN_REPARACION.value in states
        assert OrderState.RECIBIDO.value in states
        assert any(not order.activo for order in orders), "la papelera debe tener una orden"

        delivered = next(order for order in orders if order.estado == OrderState.ENTREGADO.value)
        assert delivered.saldo_pendiente == 0
        assert delivered.fecha_entrega is not None
        assert len(delivered.budget_lines) == 3
        assert len(delivered.payments) == 2
        assert "<p>" in delivered.diagnostico_html
        assert delivered.garantia_dias == 90
        assert delivered.state_changes and delivered.events

        photos = list(session.scalars(select(Photograph)))
        assert len(photos) == 2
        for photo in photos:
            assert Path(photo.ruta_archivo).is_file(), "la foto tiene que estar copiada"
            assert Path(photo.ruta_archivo).parent == paths.demo_attachments_dir() / photo.order.numero_orden
        assert session.scalar(select(func.count()).select_from(Payment)) == 4
        assert session.scalar(select(func.count()).select_from(BudgetLine)) == 9

    assert not (paths.real_data_dir() / "database.sqlite3").exists()
    assert not (paths.real_data_dir() / "attachments").exists()
    # Volver a abrir la base no debe duplicar nada.
    assert ensure_demo_data(factory) is False
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Customer)) == 5


def test_demo_user_is_not_a_real_account() -> None:
    user = demo_user()
    assert user.id is None
    assert user.username == "demo"
    assert not user.is_admin
    assert "demostración" in user.display_name.lower()


def test_the_main_window_can_enter_and_leave_demo(
    qtbot: QtBot, session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes),
    )
    window = MainWindow(session_factory)
    qtbot.addWidget(window)
    action = window.findChild(QAction, "demoDataAction")
    assert action is not None
    assert "demo" in action.text().lower()

    action.trigger()
    assert window.demo_toggle_requested is True
    assert window.demo_toggle_enabled is True

    demo_window = MainWindow(session_factory, demo_user(), demo_mode=True)
    qtbot.addWidget(demo_window)
    assert "demo" in demo_window.windowTitle().lower()
    assert demo_window.findChild(QLabel, "demoBanner") is not None
    back = demo_window.findChild(QAction, "demoDataAction")
    assert back is not None
    back.trigger()
    assert demo_window.demo_toggle_requested is True
    assert demo_window.demo_toggle_enabled is False


def test_declining_the_demo_confirmation_does_not_switch(
    qtbot: QtBot,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *_args, **_kwargs: QMessageBox.StandardButton.No),
    )
    window = MainWindow(session_factory)
    qtbot.addWidget(window)
    window.findChild(QAction, "demoDataAction").trigger()
    assert window.demo_toggle_requested is False


def test_demo_photos_are_packaged_everywhere() -> None:
    for filename in ("IBM_Thinkpad_R51.jpg", "Schenker_VIA14_Laptop_asv2021-01.jpg"):
        assert (DEMO_PHOTOS_DIR / filename).is_file()
    assert (DEMO_PHOTOS_DIR / "CREDITS.md").is_file()

    for script in ("build-windows.ps1", "build-linux.sh", "build-macos.sh"):
        text = (ROOT / "packaging" / script).read_text(encoding="utf-8")
        assert "demo/photos" in text or "demo\\photos" in text, script

    package_data = read_toml(ROOT / "pyproject.toml")["tool"]["setuptools"]["package-data"]
    assert "photos/*.jpg" in package_data["luciotech.demo"]
    assert (ROOT / "src" / "luciotech" / "demo" / "__init__.py").is_file()


def test_the_demo_flag_exists() -> None:
    from luciotech import main

    assert main.DEMO_FLAG == "--demo"
