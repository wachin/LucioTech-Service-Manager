"""Cifrado reversible de los secretos del equipo con la biblioteca estándar (§19).

La contraseña de un equipo se muestra al técnico en el diálogo de la orden, así que el
valor tiene que poder recuperarse. Guardarla en claro en SQLite la deja a la vista de
quien abra el archivo o un ZIP de respaldo. Aquí se cifra con HMAC-SHA256 en modo
contador y se autentica con encrypt-then-MAC:

    enc:v1$<nonce>$<etiqueta>$<cifrado>     (los tres bloques en base64)

La clave es aleatoria, de 32 bytes, y vive en un archivo junto a la base de datos. Si la
base se abre con `LUCIOTECH_DATABASE_URL`, la clave se busca al lado de ella; así las
pruebas no escriben en el directorio real del taller. Perder la clave significa perder
las contraseñas guardadas, por eso el archivo se incluye en los respaldos (§15).

Esto protege contra la lectura casual del archivo, no contra quien ya tiene acceso al
directorio de datos de la aplicación: la clave está ahí al lado. No se registra nunca
ni la clave ni el secreto en logs ni en mensajes de error.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from functools import lru_cache
from pathlib import Path

from luciotech.utils.paths import data_dir

TOKEN_PREFIX = "enc:v1"
KEY_BYTES = 32
NONCE_BYTES = 16
TAG_BYTES = 16
KEY_FILENAME = "secret.key"


class SecretIntegrityError(ValueError):
    """El texto cifrado está corrupto o se ha intentado modificar."""

    def __init__(self) -> None:
        super().__init__("The stored secret could not be verified.")


def secret_key_path() -> Path:
    """Ruta de la clave: junto a la base indicada por el entorno, o en `data_dir()`."""
    url = os.environ.get("LUCIOTECH_DATABASE_URL", "")
    if url.startswith("sqlite:///"):
        return Path(url.removeprefix("sqlite:///")).with_name(KEY_FILENAME)
    return data_dir() / KEY_FILENAME


@lru_cache(maxsize=8)
def load_or_create_key(path: str | None = None) -> bytes:
    """Lee la clave y la crea si no existe. Se cachea por ruta durante el proceso."""
    target = Path(path) if path is not None else secret_key_path()
    if target.is_file():
        key = target.read_bytes()
        if len(key) == KEY_BYTES:
            return key
        raise ValueError("The application secret key has an invalid length.")
    target.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(KEY_BYTES)
    # Un archivo de 0600 en Linux; en Windows el control lo da la ACL del directorio.
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(key)
    return key


def is_encrypted(value: str) -> bool:
    return value.startswith(f"{TOKEN_PREFIX}$")


def encrypt_secret(plaintext: str, key: bytes) -> str:
    """Cifra un secreto y devuelve el token listo para guardar."""
    nonce = secrets.token_bytes(NONCE_BYTES)
    data = plaintext.encode("utf-8")
    stream = _keystream(key, nonce, len(data))
    cipher = bytes(a ^ b for a, b in zip(data, stream))
    tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()[:TAG_BYTES]
    return "$".join(
        (TOKEN_PREFIX, _b64(nonce), _b64(tag), _b64(cipher))
    )


def decrypt_secret(token: str, key: bytes) -> str:
    """Recupera el secreto o lanza `SecretIntegrityError` si el token no es auténtico."""
    parts = token.split("$")
    if len(parts) != 4 or parts[0] != TOKEN_PREFIX:
        raise SecretIntegrityError()
    try:
        nonce, tag, cipher = (_unb64(part) for part in parts[1:])
    except (ValueError, TypeError) as exc:
        raise SecretIntegrityError() from exc
    expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()[:TAG_BYTES]
    if not hmac.compare_digest(tag, expected):
        raise SecretIntegrityError()
    stream = _keystream(key, nonce, len(cipher))
    plaintext = bytes(a ^ b for a, b in zip(cipher, stream))
    try:
        return plaintext.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SecretIntegrityError() from exc


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    """Genera bytes pseudoaleatorios con HMAC(key, nonce || contador)."""
    output = bytearray()
    counter = 0
    while len(output) < length:
        output.extend(
            hmac.new(key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        )
        counter += 1
    return bytes(output[:length])


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
