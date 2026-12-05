"""Comprobación de actualizaciones en segundo plano y aviso al arrancar (§16).

La consulta a GitHub se hace en un hilo aparte: si la red tarda o no hay conexión, la
ventana principal sigue respondiendo. El resultado vuelve por una señal, así que el diálogo
siempre se abre en el hilo de la interfaz.

Al arrancar solo se comprueba una vez al día, y se puede desactivar en Configuración.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timedelta

from PyQt6.QtCore import QCoreApplication, QObject, QSettings, QTimer, pyqtSignal
from PyQt6.QtWidgets import QMessageBox, QWidget

from luciotech.config import APP_VERSION
from luciotech.services.update_service import (
    ReleaseInfo,
    UpdateError,
    fetch_latest_release,
    is_newer,
)
from luciotech.ui.dialogs.update_dialog import UpdateDialog

SETTINGS_CHECK_ON_STARTUP = "updates/check_on_startup"
SETTINGS_LAST_CHECK = "updates/last_check"
CHECK_INTERVAL = timedelta(hours=24)
STARTUP_DELAY_MS = 1500
_CONTEXT = "LucioTech"


def _tr(text: str) -> str:
    return QCoreApplication.translate(_CONTEXT, text)


@dataclass(frozen=True)
class UpdateResult:
    """Lo que devuelve el hilo: una release o el motivo por el que no se pudo mirar."""

    release: ReleaseInfo | None = None
    error: str = ""


class UpdateChecker(QObject):
    """Lanza la consulta en un hilo y emite `finished` con el resultado."""

    finished = pyqtSignal(object)

    def __init__(self, parent: QObject | None = None, *, fetcher=None) -> None:
        super().__init__(parent)
        # Se resuelve al construir para que las pruebas puedan sustituir la función.
        self._fetcher = fetcher or fetch_latest_release
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._run, name="luciotech-update-check", daemon=True
        )
        self._thread.start()

    def wait(self, timeout: float | None = None) -> None:
        """Espera a que termine el hilo; lo usan las pruebas."""
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        try:
            result = UpdateResult(release=self._fetcher())
        except UpdateError as exc:
            result = UpdateResult(error=str(exc))
        except Exception:  # noqa: BLE001 - cualquier fallo de red deja el programa igual
            result = UpdateResult(
                error=_tr("The update check could not be completed.")
            )
        self.finished.emit(result)


def check_on_startup_enabled(settings: QSettings) -> bool:
    """Valor guardado de «comprobar al arrancar»; activado si no hay nada guardado."""
    value = settings.value(SETTINGS_CHECK_ON_STARTUP, True)
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def should_check_on_startup(settings: QSettings, now: datetime | None = None) -> bool:
    """¿Toca comprobar? Solo si está activado y no se miró en las últimas 24 horas."""
    if not check_on_startup_enabled(settings):
        return False

    raw = str(settings.value(SETTINGS_LAST_CHECK, "") or "").strip()
    if not raw:
        return True
    try:
        last = datetime.fromisoformat(raw)
    except ValueError:
        return True
    return (now or datetime.now()) - last >= CHECK_INTERVAL


def _record_check(settings: QSettings, when: datetime | None = None) -> None:
    settings.setValue(
        SETTINGS_LAST_CHECK, (when or datetime.now()).isoformat(timespec="seconds")
    )


def check_for_updates(parent: QWidget, *, silent: bool = False) -> UpdateChecker:
    """Comprueba si hay una versión nueva y avisa.

    Con `silent=True` (arranque) no se muestra nada si no hay novedades ni si falla la red;
    con `silent=False` (menú Ayuda) el usuario ve el resultado de lo que pidió.
    """
    checker = UpdateChecker(parent)
    # El padre conserva la referencia; además se deja a mano para las pruebas.
    setattr(parent, "_update_checker", checker)

    def handle(result: UpdateResult) -> None:
        if result.release is not None:
            _record_check(QSettings())
        if result.release is None:
            if not silent:
                QMessageBox.warning(
                    parent,
                    _tr("Check for updates"),
                    result.error,
                )
            return
        if is_newer(result.release.tag, APP_VERSION):
            UpdateDialog(APP_VERSION, result.release, parent).exec()
            return
        if not silent:
            QMessageBox.information(
                parent,
                _tr("Check for updates"),
                _tr("You are using the latest version (%1).").replace(
                    "%1", APP_VERSION
                ),
            )

    checker.finished.connect(handle)
    checker.start()
    return checker


def schedule_startup_update_check(window: QWidget, *, now: datetime | None = None) -> bool:
    """Programa la comprobación silenciosa del arranque. Devuelve si quedó programada."""
    if not should_check_on_startup(QSettings(), now):
        return False
    QTimer.singleShot(STARTUP_DELAY_MS, lambda: check_for_updates(window, silent=True))
    return True


def _catalog() -> None:
    """Mantiene los textos en el catálogo de pylupdate6; no se ejecuta nunca."""
    QCoreApplication.translate("LucioTech", "The update check could not be completed.")
    QCoreApplication.translate("LucioTech", "Check for updates")
    QCoreApplication.translate("LucioTech", "You are using the latest version (%1).")
