"""Pruebas de la comprobación de actualizaciones (§16)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from urllib.error import HTTPError, URLError

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QLabel, QWidget
from pytestqt.qtbot import QtBot

from luciotech.config import APP_VERSION
from luciotech.services.update_service import (
    ReleaseInfo,
    UpdateError,
    fetch_latest_release,
    is_newer,
    parse_version,
)
from luciotech.ui import update_check
from luciotech.ui.dialogs.update_dialog import UpdateDialog

# Una versión posterior a la que está en marcha, sea cual sea el número actual: así la
# prueba no deja de tener sentido al subir la versión del programa.
NEWER_TAG = f"v{APP_VERSION}.1"

PAYLOAD = {
    "tag_name": "v0.1.4",
    "name": "LucioTech Service Manager 0.1.4",
    "body": "## What's new\n\n- Faster lists",
    "html_url": "https://github.com/wachin/LucioTech-Service-Manager/releases/tag/v0.1.4",
    "published_at": "2026-12-10T10:00:00Z",
}


class _Response:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_args: object) -> bool:
        return False


def _opener(payload: dict | bytes):
    data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")

    def open_url(_request, timeout=None):
        return _Response(data)

    return open_url


def _release(tag: str = "v0.1.4") -> ReleaseInfo:
    return ReleaseInfo(
        tag=tag,
        name=f"Version {tag}",
        notes="Notas de la nueva versión.",
        url="https://github.com/wachin/LucioTech-Service-Manager/releases",
        published_at="2026-12-10T10:00:00Z",
    )


def test_versions_are_compared_numerically() -> None:
    assert parse_version("v0.1.3") == (0, 1, 3)
    assert parse_version("") == (0,)
    assert is_newer("v0.1.4", "0.1.3")
    assert is_newer("v0.2.0", "0.1.9")
    assert is_newer("0.1.10", "0.1.9")
    assert not is_newer("v0.1.3", "0.1.3")
    assert not is_newer("v0.1.2", "0.1.3")


def test_release_is_parsed_from_github() -> None:
    release = fetch_latest_release(opener=_opener(PAYLOAD))
    assert release.tag == "v0.1.4"
    assert release.name == "LucioTech Service Manager 0.1.4"
    assert "Faster lists" in release.notes
    assert release.url.endswith("v0.1.4")


def test_a_missing_release_is_reported() -> None:
    def not_found(_request, timeout=None):
        raise HTTPError("https://api.github.com", 404, "Not Found", None, None)

    with pytest.raises(UpdateError):
        fetch_latest_release(opener=not_found)


def test_offline_is_reported() -> None:
    def offline(_request, timeout=None):
        raise URLError("sin red")

    with pytest.raises(UpdateError):
        fetch_latest_release(opener=offline)


def test_invalid_json_is_reported() -> None:
    with pytest.raises(UpdateError):
        fetch_latest_release(opener=_opener(b"not json"))


def test_checker_emits_the_release(qtbot: QtBot) -> None:
    checker = update_check.UpdateChecker(fetcher=lambda: _release())
    with qtbot.waitSignal(checker.finished, timeout=2000) as blocker:
        checker.start()
    result = blocker.args[0]
    assert result.release is not None
    assert result.release.tag == "v0.1.4"
    assert result.error == ""


def test_checker_emits_the_error(qtbot: QtBot) -> None:
    def fail() -> ReleaseInfo:
        raise UpdateError("sin conexión")

    checker = update_check.UpdateChecker(fetcher=fail)
    with qtbot.waitSignal(checker.finished, timeout=2000) as blocker:
        checker.start()
    assert blocker.args[0].release is None
    assert "sin conexión" in blocker.args[0].error


@pytest.fixture
def isolated_settings(tmp_path, monkeypatch: pytest.MonkeyPatch):
    settings_file = tmp_path / "settings.ini"

    def factory() -> QSettings:
        return QSettings(str(settings_file), QSettings.Format.IniFormat)

    monkeypatch.setattr(update_check, "QSettings", factory)
    return factory


def test_startup_check_is_daily_and_can_be_disabled(isolated_settings) -> None:
    settings = isolated_settings()
    now = datetime(2026, 12, 5, 9, 0)

    assert update_check.should_check_on_startup(settings, now)
    settings.setValue(update_check.SETTINGS_LAST_CHECK, now.isoformat())
    assert not update_check.should_check_on_startup(settings, now)
    assert update_check.should_check_on_startup(
        settings, now + timedelta(hours=25)
    )

    settings.setValue(update_check.SETTINGS_CHECK_ON_STARTUP, False)
    assert not update_check.should_check_on_startup(
        settings, now + timedelta(days=5)
    )


def test_manual_check_shows_the_new_version(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, isolated_settings
) -> None:
    monkeypatch.setattr(
        update_check, "fetch_latest_release", lambda: _release(NEWER_TAG)
    )
    shown: list[ReleaseInfo] = []

    class FakeDialog:
        def __init__(self, current, release, parent=None) -> None:
            shown.append(release)

        def exec(self) -> int:
            return 0

    monkeypatch.setattr(update_check, "UpdateDialog", FakeDialog)
    # Sin esto, cualquier cambio en la comparación abriría un cuadro modal de verdad y la
    # prueba se quedaría esperando para siempre.
    monkeypatch.setattr(
        update_check.QMessageBox,
        "information",
        lambda *_args, **_kwargs: pytest.fail("no debería decir que está al día"),
    )

    parent = QWidget()
    checker = update_check.check_for_updates(parent, silent=False)
    checker.wait(2)
    qtbot.wait(50)

    assert [release.tag for release in shown] == [NEWER_TAG]
    assert update_check.should_check_on_startup(
        isolated_settings(), datetime.now()
    ) is False


def test_manual_check_reports_being_up_to_date(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, isolated_settings
) -> None:
    monkeypatch.setattr(
        update_check, "fetch_latest_release", lambda: _release(f"v{APP_VERSION}")
    )
    messages: list[str] = []
    monkeypatch.setattr(
        update_check.QMessageBox,
        "information",
        lambda _parent, _title, text: messages.append(text),
    )

    checker = update_check.check_for_updates(QWidget(), silent=False)
    checker.wait(2)
    qtbot.wait(50)

    assert messages and APP_VERSION in messages[0]


def test_silent_check_says_nothing_when_offline(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, isolated_settings
) -> None:
    def offline() -> ReleaseInfo:
        raise UpdateError("sin conexión")

    monkeypatch.setattr(update_check, "fetch_latest_release", offline)
    warnings: list[str] = []
    monkeypatch.setattr(
        update_check.QMessageBox,
        "warning",
        lambda _parent, _title, text: warnings.append(text),
    )

    checker = update_check.check_for_updates(QWidget(), silent=True)
    checker.wait(2)
    qtbot.wait(50)

    assert warnings == []


def test_update_dialog_shows_the_notes(qtbot: QtBot) -> None:
    dialog = UpdateDialog("0.1.3", _release())
    qtbot.addWidget(dialog)

    assert dialog.windowTitle() == "Actualización disponible"
    labels = [label.text() for label in dialog.findChildren(QLabel)]
    assert any("v0.1.4" in text for text in labels)
    assert any("0.1.3" in text for text in labels)
    assert "Notas de la nueva versión." in dialog.notes_text()
