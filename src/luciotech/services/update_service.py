"""Comprobación de actualizaciones contra las releases públicas de GitHub (§16).

La aplicación es offline: este es el **único** acceso a la red y solo ocurre si el usuario lo
permite. Se pide la última release publicada del repositorio, se compara su versión con la
que está en marcha y, si hay una nueva, se muestran las notas y un botón para abrir la página
de descarga. No se envía ningún dato del taller: es un GET anónimo a la API pública de GitHub.

Si no hay red, el repositorio no responde o la respuesta no se entiende, la comprobación
falla en silencio: el programa sigue funcionando igual.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PyQt6.QtCore import QCoreApplication

from luciotech.config import APP_CONFIG, APP_VERSION

GITHUB_REPO = "wachin/LucioTech-Service-Manager"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases"
API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
TIMEOUT_SECONDS = 6
USER_AGENT = f"{APP_CONFIG.app_name}/{APP_VERSION}"
_CONTEXT = "LucioTech"
_VERSION_PATTERN = re.compile(r"^v?(\d+(?:\.\d+)*)")


class UpdateError(RuntimeError):
    """La comprobación no se pudo completar; el mensaje ya viene traducido."""


@dataclass(frozen=True)
class ReleaseInfo:
    """Datos de la última release publicada."""

    tag: str
    name: str
    notes: str
    url: str
    published_at: str


def _tr(text: str) -> str:
    return QCoreApplication.translate("LucioTech", text)


def parse_version(text: str | None) -> tuple[int, ...]:
    """«v0.1.3» → (0, 1, 3). Cadena vacía o sin números → (0,)."""
    match = _VERSION_PATTERN.match((text or "").strip())
    if match is None:
        return (0,)
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(latest: str | None, current: str | None = APP_VERSION) -> bool:
    """¿La versión publicada es posterior a la que está en marcha?"""
    latest_parts = parse_version(latest)
    current_parts = parse_version(current)
    length = max(len(latest_parts), len(current_parts))
    return latest_parts + (0,) * (length - len(latest_parts)) > current_parts + (0,) * (
        length - len(current_parts)
    )


def _release_from_payload(payload: dict) -> ReleaseInfo:
    tag = str(payload.get("tag_name") or "").strip()
    if not tag:
        raise UpdateError(_tr("The release information is not valid."))
    return ReleaseInfo(
        tag=tag,
        name=str(payload.get("name") or tag).strip(),
        notes=str(payload.get("body") or ""),
        url=str(payload.get("html_url") or RELEASES_URL),
        published_at=str(payload.get("published_at") or ""),
    )


def fetch_latest_release(*, opener=None, timeout: float = TIMEOUT_SECONDS) -> ReleaseInfo:
    """Pide la última release a la API pública de GitHub.

    `opener` permite sustituir `urlopen` en las pruebas sin tocar la red.
    """
    request = Request(
        API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with (opener or urlopen)(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 404:
            raise UpdateError(_tr("The repository has no published releases yet.")) from exc
        raise UpdateError(
            _tr("GitHub answered with an error ({code}).").format(code=exc.code)
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise UpdateError(
            _tr("The update check could not connect to GitHub.")
        ) from exc
    except (ValueError, UnicodeDecodeError) as exc:
        raise UpdateError(_tr("The release information is not valid.")) from exc

    if not isinstance(payload, dict):
        raise UpdateError(_tr("The release information is not valid."))
    return _release_from_payload(payload)


def _catalog() -> None:
    """Mantiene los textos en el catálogo de pylupdate6; no se ejecuta nunca."""
    QCoreApplication.translate("LucioTech", "The release information is not valid.")
    QCoreApplication.translate("LucioTech", "The repository has no published releases yet.")
    QCoreApplication.translate("LucioTech", "GitHub answered with an error ({code}).")
    QCoreApplication.translate("LucioTech", "The update check could not connect to GitHub.")
