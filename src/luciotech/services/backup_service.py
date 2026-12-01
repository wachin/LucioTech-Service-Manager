"""Respaldos ZIP del taller y restauración verificada (§15).

Un respaldo contiene:

- `database.sqlite3`: la base completa, copiada con la API de respaldo de SQLite para que
  salga consistente aunque la aplicación esté abierta. Ahí van también la configuración,
  los textos legales, las plantillas de los documentos y los usuarios.
- `attachments/`: las fotografías, con la misma estructura de carpetas por orden.
- `secret.key`: la clave con la que se cifran las contraseñas de los equipos. **Sin este
  archivo, las contraseñas restauradas serían ilegibles**, así que el ZIP debe guardarse
  como un documento sensible.
- `manifest.json`: fecha, versión, lista de archivos y su SHA-256, que es lo que se
  comprueba antes de restaurar.

Restaurar sustituye la base y las fotografías actuales. Antes de hacerlo se crea siempre un
respaldo del estado presente, y la aplicación debe reiniciarse para volver a leer la base.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import Engine

from luciotech.config import APP_CONFIG, DEFAULT_BACKUP_KEEP, DEFAULT_BACKUP_DAYS
from luciotech.utils.paths import backups_dir, data_dir, database_path
from luciotech.utils.crypto import KEY_FILENAME

BACKUP_PREFIX = "luciotech-backup-"
BACKUP_SUFFIX = ".zip"
MANIFEST_NAME = "manifest.json"
DB_NAME = "database.sqlite3"
ATTACHMENTS_DIR = "attachments"
FORMAT_VERSION = 1


class BackupError(Exception):
    """El respaldo no se pudo crear, verificar o restaurar."""


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    created: datetime
    size: int

    @property
    def name(self) -> str:
        return self.path.name


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_database(source: Path, target: Path) -> None:
    """Copia consistente de SQLite, aunque haya conexiones abiertas."""
    if not source.is_file():
        raise BackupError("The database file does not exist.")
    origin = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        destination = sqlite3.connect(target)
        try:
            origin.backup(destination)
        finally:
            destination.close()
    finally:
        origin.close()


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def create_backup(
    destination_dir: Path | None = None,
    *,
    database: Path | None = None,
    attachments: Path | None = None,
    data: Path | None = None,
    when: datetime | None = None,
) -> BackupInfo:
    """Crea el ZIP y devuelve su información. `destination_dir` es la carpeta destino."""
    target_dir = Path(destination_dir) if destination_dir is not None else backups_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    db_path = Path(database) if database is not None else database_path()
    attachments_path = Path(attachments) if attachments is not None else data_dir() / ATTACHMENTS_DIR
    data_path = Path(data) if data is not None else data_dir()

    created = when or datetime.now()
    name = f"{BACKUP_PREFIX}{created.strftime('%Y%m%d-%H%M%S')}{BACKUP_SUFFIX}"
    target = target_dir / name
    counter = 1
    while target.exists():
        target = target_dir / f"{BACKUP_PREFIX}{created.strftime('%Y%m%d-%H%M%S')}-{counter}{BACKUP_SUFFIX}"
        counter += 1

    with tempfile.TemporaryDirectory() as staging_name:
        staging = Path(staging_name)
        snapshot = staging / DB_NAME
        _copy_database(db_path, snapshot)

        files: dict[str, str] = {DB_NAME: _sha256(snapshot)}
        key_path = data_path / KEY_FILENAME
        if key_path.is_file():
            shutil.copy2(key_path, staging / KEY_FILENAME)
            files[KEY_FILENAME] = _sha256(staging / KEY_FILENAME)

        manifest = {
            "format": FORMAT_VERSION,
            "app": APP_CONFIG.app_id,
            "version": APP_CONFIG.application_version,
            "created": created.isoformat(timespec="seconds"),
            "files": files,
        }
        (staging / MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(staging / MANIFEST_NAME, MANIFEST_NAME)
            archive.write(snapshot, DB_NAME)
            if (staging / KEY_FILENAME).is_file():
                archive.write(staging / KEY_FILENAME, KEY_FILENAME)
            if attachments_path.is_dir():
                for file in sorted(attachments_path.rglob("*")):
                    if file.is_file():
                        relative = Path(ATTACHMENTS_DIR) / file.relative_to(attachments_path)
                        archive.write(file, relative.as_posix())

    return BackupInfo(path=target, created=created, size=target.stat().st_size)


def verify_backup(path: Path) -> dict:
    """Comprueba el manifiesto y el SHA-256 de cada archivo. Devuelve el manifiesto."""
    target = Path(path)
    if not target.is_file():
        raise BackupError("The backup file does not exist.")
    try:
        with zipfile.ZipFile(target) as archive:
            names = set(archive.namelist())
            if MANIFEST_NAME not in names:
                raise BackupError("The backup has no manifest.")
            manifest = json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
            if manifest.get("format") != FORMAT_VERSION:
                raise BackupError("The backup format is not supported.")
            expected: dict[str, str] = manifest.get("files") or {}
            if DB_NAME not in expected:
                raise BackupError("The backup does not contain the database.")
            for name, digest in expected.items():
                if name not in names:
                    raise BackupError(f"The backup is missing {name}.")
                actual = hashlib.sha256(archive.read(name)).hexdigest()
                if actual != digest:
                    raise BackupError(f"The file {name} is corrupted.")
    except zipfile.BadZipFile as exc:
        raise BackupError("The backup is not a valid ZIP file.") from exc
    return manifest


def _created_from_name(path: Path) -> datetime:
    """Fecha que lleva el nombre del respaldo; si no se puede leer, la del archivo."""
    stem = path.stem.removeprefix(BACKUP_PREFIX)
    try:
        return datetime.strptime(stem[:15], "%Y%m%d-%H%M%S")
    except ValueError:
        return datetime.fromtimestamp(path.stat().st_mtime)


def list_backups(directory: Path | None = None) -> list[BackupInfo]:
    """Respaldos de la carpeta, del más reciente al más antiguo."""
    target_dir = Path(directory) if directory is not None else backups_dir()
    if not target_dir.is_dir():
        return []
    backups: list[BackupInfo] = []
    for path in target_dir.glob(f"{BACKUP_PREFIX}*{BACKUP_SUFFIX}"):
        backups.append(
            BackupInfo(
                path=path, created=_created_from_name(path), size=path.stat().st_size
            )
        )
    return sorted(backups, key=lambda info: info.created, reverse=True)


def rotate_backups(directory: Path | None = None, keep: int = DEFAULT_BACKUP_KEEP) -> int:
    """Borra los respaldos más viejos y deja los `keep` últimos. Devuelve cuántos borró."""
    if keep < 1:
        raise ValueError("At least one backup must be kept.")
    backups = list_backups(directory)
    removed = 0
    for info in backups[keep:]:
        info.path.unlink(missing_ok=True)
        removed += 1
    return removed


def restore_backup(
    path: Path,
    *,
    database: Path | None = None,
    attachments: Path | None = None,
    data: Path | None = None,
    pre_restore_dir: Path | None = None,
    engine: Engine | None = None,
) -> BackupInfo:
    """Restaura el ZIP tras verificar su integridad y respaldar el estado actual.

    Devuelve el respaldo previo que se creó por seguridad. La aplicación tiene que
    reiniciarse después: la base en memoria ya no es la que está en disco.
    """
    verify_backup(path)
    db_path = Path(database) if database is not None else database_path()
    attachments_path = Path(attachments) if attachments is not None else data_dir() / ATTACHMENTS_DIR
    data_path = Path(data) if data is not None else data_dir()
    safety_dir = Path(pre_restore_dir) if pre_restore_dir is not None else backups_dir()

    previous = create_backup(
        safety_dir, database=db_path, attachments=attachments_path, data=data_path
    )
    if engine is not None:
        engine.dispose()

    with tempfile.TemporaryDirectory() as staging_name:
        staging = Path(staging_name)
        with zipfile.ZipFile(path) as archive:
            archive.extractall(staging)

        restored_db = staging / DB_NAME
        if not restored_db.is_file():
            raise BackupError("The backup does not contain the database.")

        db_path.parent.mkdir(parents=True, exist_ok=True)
        incoming = db_path.with_suffix(db_path.suffix + ".restoring")
        shutil.copy2(restored_db, incoming)
        os.replace(incoming, db_path)

        restored_key = staging / KEY_FILENAME
        if restored_key.is_file():
            shutil.copy2(restored_key, data_path / KEY_FILENAME)

        restored_attachments = staging / ATTACHMENTS_DIR
        if restored_attachments.is_dir():
            if attachments_path.exists():
                aside = attachments_path.with_name(
                    f"{attachments_path.name}.replaced-{_timestamp()}"
                )
                os.replace(attachments_path, aside)
            shutil.copytree(restored_attachments, attachments_path)

    return previous


def due_for_automatic_backup(last: datetime | None, days: int, now: datetime | None = None) -> bool:
    """¿Toca respaldo automático? `days` en 0 o menos lo desactiva."""
    if days <= 0:
        return False
    if last is None:
        return True
    moment = now or datetime.now()
    return (moment - last).total_seconds() >= days * 86400


def latest_backup_time(directory: Path | None = None) -> datetime | None:
    backups = list_backups(directory)
    return backups[0].created if backups else None


def maybe_automatic_backup(
    *,
    days: int = DEFAULT_BACKUP_DAYS,
    keep: int = DEFAULT_BACKUP_KEEP,
    directory: Path | None = None,
    database: Path | None = None,
    attachments: Path | None = None,
    data: Path | None = None,
    now: datetime | None = None,
) -> BackupInfo | None:
    """Crea el respaldo automático si ha pasado el plazo y rota los antiguos."""
    target_dir = Path(directory) if directory is not None else backups_dir()
    if not due_for_automatic_backup(latest_backup_time(target_dir), days, now):
        return None
    info = create_backup(
        target_dir, database=database, attachments=attachments, data=data, when=now
    )
    rotate_backups(target_dir, keep)
    return info
