"""Rutas de datos, estado y registros según el sistema operativo (§5 y §20)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from luciotech.config import APP_CONFIG, DEMO_MODE_ENV, DEMO_SUBDIR


def _is_windows() -> bool:
    return sys.platform.startswith("win")


def package_dir() -> Path:
    """Directorio del paquete `luciotech`, donde viajan los iconos y las traducciones.

    No sirve `Path(__file__)` en el punto de entrada: al compilar con Nuitka, `main.py` se
    convierte en el programa principal y su `__file__` queda en la raíz de la distribución,
    fuera del paquete. Por eso se le pregunta al paquete ya importado, que en la versión
    compilada también apunta a la carpeta `luciotech` de la distribución.
    """
    import luciotech

    return Path(luciotech.__file__).resolve().parent


def demo_mode_enabled() -> bool:
    """¿Está activo el juego de datos ficticios en este proceso?"""
    return os.environ.get(DEMO_MODE_ENV, "").strip().lower() in {"1", "true", "yes", "on"}


def set_demo_mode(enabled: bool) -> None:
    """Activa o desactiva el modo demo solo para el proceso en marcha."""
    if enabled:
        os.environ[DEMO_MODE_ENV] = "1"
    else:
        os.environ.pop(DEMO_MODE_ENV, None)


def _data_root() -> Path:
    """Raíz de datos del sistema, sin el nombre de la aplicación."""
    if _is_windows():
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))


def real_data_dir() -> Path:
    """Directorio de los datos verdaderos del taller."""
    return _data_root() / APP_CONFIG.app_id


def demo_data_dir() -> Path:
    """Directorio aislado de la demostración, dentro del de la aplicación."""
    return real_data_dir() / DEMO_SUBDIR


def data_dir() -> Path:
    """Directorio de datos: base de datos, adjuntos y logo.

    Linux: $XDG_DATA_HOME/<app_id> (por defecto ~/.local/share/<app_id>).
    Windows: %APPDATA%/<app_id>.
    En modo demo se añade un subdirectorio `demo`, así que nada mezcla los datos
    ficticios con los reales, incluidos adjuntos, respaldos y registros.
    """
    return demo_data_dir() if demo_mode_enabled() else real_data_dir()


def state_dir() -> Path:
    """Directorio de estado: registros (logs).

    Linux: $XDG_STATE_HOME/<app_id> (por defecto ~/.local/state/<app_id>).
    Windows: %LOCALAPPDATA%/<app_id>.
    """
    if _is_windows():
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / APP_CONFIG.app_id


def database_path() -> Path:
    """Ruta por defecto del archivo SQLite."""
    return data_dir() / "database.sqlite3"


def demo_database_path() -> Path:
    """Ruta de la base ficticia, aunque el proceso no esté en modo demo."""
    return demo_data_dir() / "database.sqlite3"


def attachments_dir() -> Path:
    """Carpeta base de adjuntos; cada orden usa una subcarpeta con su número."""
    return data_dir() / "attachments"


def demo_attachments_dir() -> Path:
    """Carpeta de fotos de la demo, aunque el proceso no esté en modo demo."""
    return demo_data_dir() / "attachments"


def log_dir() -> Path:
    """Carpeta de registros de la aplicación."""
    return state_dir() / "logs"


def backups_dir() -> Path:
    """Carpeta de respaldos automáticos y manuales (§15)."""
    return data_dir() / "backups"
