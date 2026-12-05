"""Pruebas de tamaño y apertura de la ventana principal (maximizada y adaptable)."""

from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtCore import QSettings as QtSettings
from PyQt6.QtCore import Qt
from pytestqt.qtbot import QtBot
from sqlalchemy.orm import Session, sessionmaker

from luciotech.ui import main_window
from luciotech.ui.main_window import MIN_HEIGHT, MIN_WIDTH, MainWindow


@pytest.fixture(autouse=True)
def isolated_window_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Cada prueba parte de una ventana nueva, sin geometría guardada de otra prueba."""
    settings_file = tmp_path / "window.ini"
    monkeypatch.setattr(
        main_window,
        "QSettings",
        lambda: QtSettings(str(settings_file), QtSettings.Format.IniFormat),
    )
    return settings_file


def test_main_window_opens_maximized(qtbot: QtBot, session_factory: sessionmaker[Session]) -> None:
    window = MainWindow(session_factory)
    qtbot.addWidget(window)
    assert window.windowState() & Qt.WindowState.WindowMaximized


def test_main_window_has_minimum_size_for_small_screens(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory)
    qtbot.addWidget(window)
    assert window.minimumWidth() == MIN_WIDTH
    assert window.minimumHeight() == MIN_HEIGHT


def test_main_window_shows_all_tabs(qtbot: QtBot, session_factory: sessionmaker[Session]) -> None:
    window = MainWindow(session_factory)
    qtbot.addWidget(window)
    tabs = [window._tabs.tabText(index) for index in range(window._tabs.count())]
    # La etiqueta de Reportes no se fija aquí: su traducción llega con el próximo
    # `./tools/update-translations.sh` y este test no debe romperse por eso.
    assert tabs[:4] == ["Inicio", "Órdenes", "Clientes", "Equipos"]
    assert tabs[-1] == "Papelera"
    assert len(tabs) == 6


def test_main_window_remembers_size_position_and_tab(
    qtbot: QtBot,
    session_factory: sessionmaker[Session],
    isolated_window_settings: Path,
) -> None:
    first = MainWindow(session_factory)
    qtbot.addWidget(first)
    first.show()
    first.showNormal()
    # Pantallas offscreen de CI: 800 px de ancho, así que no pedimos más de lo que caben.
    first.resize(800, 700)
    first.move(10, 10)
    first._tabs.setCurrentIndex(2)
    first.close()

    second = MainWindow(session_factory)
    qtbot.addWidget(second)
    assert not second.windowState() & Qt.WindowState.WindowMaximized
    stored = QtSettings(
        str(isolated_window_settings), QtSettings.Format.IniFormat
    ).value(main_window.SETTINGS_GEOMETRY)
    assert stored == first.saveGeometry()
    assert second.size() == first.size()
    assert second._tabs.currentIndex() == 2


def test_main_window_remembers_a_maximized_session(
    qtbot: QtBot, session_factory: sessionmaker[Session]
) -> None:
    first = MainWindow(session_factory)
    qtbot.addWidget(first)
    first.show()
    first.showNormal()
    first.showMaximized()
    first.close()

    second = MainWindow(session_factory)
    qtbot.addWidget(second)
    assert second.windowState() & Qt.WindowState.WindowMaximized
