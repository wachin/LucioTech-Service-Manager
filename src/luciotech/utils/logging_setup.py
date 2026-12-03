"""Registro de errores de la aplicación (§20).

Los archivos van a ``log_dir()``, que en Linux respeta ``XDG_STATE_HOME`` y en Windows
usa ``%LOCALAPPDATA%``. Se rotan por tamaño para que un taller que deje el programa abierto
durante meses no llene el disco.

Nada de lo que se escribe aquí puede contener contraseñas: los mensajes propios de la
aplicación pasan por `redact`, y `log_failure` solo guarda el tipo de la excepción, nunca
su texto (un error de base de datos puede arrastrar los valores de la consulta).
"""

from __future__ import annotations

import atexit
import logging
import logging.handlers
import re
import sys
import traceback
from pathlib import Path
from types import TracebackType
from typing import Any

from PyQt6.QtCore import QCoreApplication
from PyQt6.QtWidgets import QApplication, QMessageBox

from luciotech.config import APP_CONFIG, APP_VERSION
from luciotech.utils.paths import log_dir

LOG_FILE_NAME = "luciotech.log"
MAX_LOG_BYTES = 2_000_000
LOG_BACKUPS = 5

_SENSITIVE = re.compile(
    r"(?i)\b(password|passwd|contrasena|contraseña|pin|token|secret|api[_-]?key)\b"
    r"(\s*[:=]\s*)(['\"]?)([^\s,;)\"']+)"
)
_ENCRYPTED = re.compile(r"enc:v1\$[A-Za-z0-9_-]+\$[A-Za-z0-9_-]+\$[A-Za-z0-9_-]+")
_REDACTED = "[REDACTED]"

logger = logging.getLogger("luciotech")
_configured_path: Path | None = None


def redact(text: str) -> str:
    """Quita contraseñas, PIN, tokens y valores cifrados de un texto."""
    cleaned = _SENSITIVE.sub(lambda match: match.group(1) + match.group(2) + match.group(3) + _REDACTED, text)
    return _ENCRYPTED.sub(_REDACTED, cleaned)


class _RedactingFilter(logging.Filter):
    """Última barrera: aplica `redact` a todo mensaje que llegue al archivo."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(str(record.msg))
        if record.args:
            if isinstance(record.args, dict):
                record.args = {key: redact(str(value)) for key, value in record.args.items()}
            else:
                record.args = tuple(redact(str(value)) for value in record.args)
        if record.exc_text:
            record.exc_text = redact(record.exc_text)
        return True


def configure_logging(directory: Path | None = None) -> Path:
    """Activa el archivo de registro con rotación y devuelve su ruta.

    Llamarla dos veces no añade otro manejador: `main` puede ejecutarse varias veces en
    las pruebas sin que el mismo evento aparezca repetido en el archivo.
    """
    global _configured_path

    target_dir = Path(directory) if directory is not None else log_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / LOG_FILE_NAME

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in root.handlers:
        if isinstance(handler, logging.FileHandler) and Path(handler.baseFilename) == path:
            _configured_path = path
            return path

    handler = logging.handlers.RotatingFileHandler(
        path,
        maxBytes=MAX_LOG_BYTES,
        backupCount=LOG_BACKUPS,
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)-8s %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    handler.addFilter(_RedactingFilter())
    root.addHandler(handler)
    _configured_path = path
    logger.info("Arranque de %s %s", APP_CONFIG.app_name, APP_VERSION)
    return path


def log_shutdown() -> None:
    """Escribe la línea de cierre si el registro llegó a configurarse."""
    if _configured_path is not None:
        logger.info("Cierre de %s %s", APP_CONFIG.app_name, APP_VERSION)


def register_shutdown_log() -> None:
    """Registra el cierre al salir, incluso si la ventana se cierra de forma brusca."""
    atexit.register(log_shutdown)


def log_failure(context: str, error: BaseException) -> None:
    """Registra un error sin escribir el mensaje de la excepción.

    Los mensajes de SQLAlchemy y de las librerías de imagen pueden incluir los valores que
    se estaban guardando: solo nos interesa qué operación falló y de qué tipo fue.
    """
    logger.error("Error al %s: %s", context, type(error).__name__)


def install_exception_handler(parent: Any = None) -> Any:
    """Muestra un aviso comprensible y guarda el traceback antes de salir.

    Devuelve el ``sys.excepthook`` anterior para que las pruebas puedan restaurarlo.
    """
    previous = sys.excepthook

    def handler(
        exc_type: type[BaseException],
        error: BaseException,
        tb: TracebackType | None,
    ) -> None:
        details = "".join(traceback.format_exception(exc_type, error, tb))
        logger.error("Excepción no controlada:\n%s", redact(details))
        message = QCoreApplication.translate(
            "LucioTech",
            "An unexpected error occurred. The details were saved to the log.",
        )
        if QApplication.instance() is not None:
            QMessageBox.critical(
                parent,
                QCoreApplication.translate("LucioTech", "Error"),
                message,
            )
        else:
            print(message, file=sys.stderr)

    sys.excepthook = handler
    return previous
