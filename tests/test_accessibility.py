"""Pruebas de fuente configurable, atajos, tabulación y contraste (§22)."""

from __future__ import annotations

from typing import Any

import pytest
from PyQt6.QtGui import QAction, QColor, QFont, QShortcut
from PyQt6.QtWidgets import QApplication, QDialog
from pytestqt.qtbot import QtBot
from sqlalchemy.orm import Session, sessionmaker

from luciotech.services.settings_service import (
    set_ui_font_size,
    ui_font_size,
)
from luciotech.ui.accessibility import (
    apply_font_size,
    contrast_failures,
    contrast_ratio,
)
from luciotech.ui.dialogs.customer_dialog import CustomerDialog
from luciotech.ui.main_window import MainWindow
from luciotech.ui.pages import orders_page
from luciotech.ui.theme import apply_theme


def test_font_size_is_stored_and_validated(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as session:
        assert ui_font_size(session) == 0
        set_ui_font_size(session, 14)
        session.commit()
    with session_factory() as session:
        assert ui_font_size(session) == 14
    with session_factory() as session:
        with pytest.raises(ValueError):
            set_ui_font_size(session, 40)


def test_applying_font_size_can_restore_the_system_font(qapp: QApplication) -> None:
    original = QFont(qapp.font())
    try:
        apply_font_size(16)
        assert qapp.font().pointSize() == 16
        apply_font_size(0)
        assert qapp.font().pointSize() == original.pointSize()
    finally:
        qapp.setFont(original)


def test_the_customer_dialog_uses_shortcuts_and_tab_order(
    qtbot: QtBot, session_factory: sessionmaker[Session], monkeypatch: Any
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(CustomerDialog, "_save", lambda self: calls.append("save"))
    dialog = CustomerDialog(session_factory)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)

    chain = dialog._name.property("tabOrderChain")
    assert chain[1] is dialog._identification
    assert chain[2] is dialog._phone

    shortcuts = {
        shortcut.key().toString(): shortcut
        for shortcut in dialog.findChildren(QShortcut)
    }
    assert {"Ctrl+S", "Esc"}.issubset(shortcuts)
    shortcuts["Ctrl+S"].activated.emit()
    assert calls == ["save"]

    shortcuts["Esc"].activated.emit()
    assert dialog.result() == QDialog.DialogCode.Rejected


def test_main_window_shortcuts_search_and_start_a_reception(
    qtbot: QtBot, session_factory: sessionmaker[Session], monkeypatch: Any
) -> None:
    received: list[str] = []
    monkeypatch.setattr(
        orders_page.OrdersPage,
        "_new_reception",
        lambda self: received.append("new"),
    )
    window = MainWindow(session_factory)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    window._tabs.setCurrentWidget(window.orders_page)

    actions = {
        action.text().replace("&", ""): action
        for action in window.findChildren(QAction)
        if action.text()
    }
    assert actions["Buscar"].shortcut().toString() == "Ctrl+F"
    assert actions["Nueva recepción"].shortcut().toString() == "Ctrl+N"
    assert actions["Imprimir lista"].shortcut().toString() == "Ctrl+P"

    focused: list[bool] = []
    monkeypatch.setattr(
        window.orders_page._text, "setFocus", lambda: focused.append(True)
    )
    window._focus_search()
    assert focused == [True]

    actions["Nueva recepción"].trigger()
    assert received == ["new"]


def test_light_and_dark_themes_pass_the_contrast_check(qapp: QApplication) -> None:
    assert contrast_ratio(QColor(0, 0, 0), QColor(255, 255, 255)) == pytest.approx(
        21, rel=0.01
    )
    assert contrast_failures("light") == []
    assert contrast_failures("dark") == []
    apply_theme("light")
