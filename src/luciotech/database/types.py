"""Tipos de columna con comportamiento propio (§19)."""

from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from luciotech.utils.crypto import (
    decrypt_secret,
    encrypt_secret,
    is_encrypted,
    load_or_create_key,
)


class EncryptedString(TypeDecorator):
    """Texto que se guarda cifrado y se lee en claro a través del ORM.

    La interfaz y los servicios siguen viendo la contraseña del equipo como texto normal;
    SQLite guarda un token `enc:v1$...` (más largo que la contraseña, pero SQLite no
    aplica la longitud declarada de VARCHAR). Los valores antiguos en claro siguen leyéndose
    igual y se cifran solos al volver a guardarse o con
    `services/equipment_service.py::encrypt_legacy_passwords`.
    """

    impl = String
    cache_ok = True

    def __init__(self, length: int = 200) -> None:
        super().__init__(length=length)

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None or is_encrypted(value):
            return value
        return encrypt_secret(value, load_or_create_key())

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None or not is_encrypted(value):
            return value
        return decrypt_secret(value, load_or_create_key())
