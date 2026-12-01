"""Pruebas del cifrado en reposo de la contraseña del equipo (§19)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from luciotech.services.equipment_service import encrypt_legacy_passwords
from luciotech.utils.crypto import (
    SecretIntegrityError,
    decrypt_secret,
    encrypt_secret,
    is_encrypted,
    load_or_create_key,
    secret_key_path,
)


def test_encrypt_decrypt_roundtrip_keeps_unicode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LUCIOTECH_DATABASE_URL", f"sqlite:///{tmp_path / 'test.sqlite3'}")
    key = load_or_create_key()
    for value in ("", "1234", "Contraseña-Ñ-€-🔧", " espacios "):
        token = encrypt_secret(value, key)
        assert is_encrypted(token)
        assert decrypt_secret(token, key) == value


def test_plaintext_password_never_appears_in_the_stored_token(tmp_path: Path) -> None:
    monkeypatch_key = load_or_create_key(str(tmp_path / "secret.key"))
    token = encrypt_secret("clave-sensible-9876", monkeypatch_key)
    assert "clave-sensible-9876" not in token
    assert token.startswith("enc:v1$")


def test_modified_token_is_rejected(tmp_path: Path) -> None:
    key = load_or_create_key(str(tmp_path / "secret.key"))
    token = encrypt_secret("1234", key)
    nonce, tag, cipher = token.split("$")[1:]
    altered_tag = ("A" if tag[0] != "A" else "B") + tag[1:]
    with pytest.raises(SecretIntegrityError):
        decrypt_secret(f"enc:v1${nonce}${altered_tag}${cipher}", key)


def test_key_file_is_created_once_and_reused(tmp_path: Path) -> None:
    path = tmp_path / "secret.key"
    first = load_or_create_key(str(path))
    second = load_or_create_key(str(path))
    assert first == second
    assert path.read_bytes() == first
    assert len(first) == 32


def test_key_path_follows_the_configured_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    url = f"sqlite:///{tmp_path / 'base.sqlite3'}"
    monkeypatch.setenv("LUCIOTECH_DATABASE_URL", url)
    assert secret_key_path() == tmp_path / "secret.key"


def test_equipment_password_is_encrypted_in_the_database(session: Session) -> None:
    """El ORM devuelve la contraseña en claro, pero SQLite no debe guardarla así."""
    from luciotech.database.models import Customer, Equipment

    customer = Customer(nombre_completo="Prueba")
    session.add(customer)
    session.flush()
    equipment = Equipment(cliente_id=customer.id, tipo_equipo="Portátil")
    equipment.contrasena_equipo = "clave-de-prueba"
    session.add(equipment)
    session.flush()

    assert equipment.contrasena_equipo == "clave-de-prueba"
    raw = session.execute(
        text("SELECT contrasena_equipo FROM equipment WHERE id = :id"), {"id": equipment.id}
    ).scalar_one()
    assert is_encrypted(raw)
    assert "clave-de-prueba" not in raw


def test_legacy_plaintext_passwords_are_encrypted_once(session: Session) -> None:
    from luciotech.database.models import Customer, Equipment

    customer = Customer(nombre_completo="Prueba")
    session.add(customer)
    session.flush()
    equipment = Equipment(cliente_id=customer.id, tipo_equipo="Portátil")
    session.add(equipment)
    session.flush()
    session.execute(
        text("UPDATE equipment SET contrasena_equipo = :value WHERE id = :id"),
        {"value": "contraseña-antigua", "id": equipment.id},
    )

    assert encrypt_legacy_passwords(session) == 1
    assert encrypt_legacy_passwords(session) == 0
    raw = session.execute(
        text("SELECT contrasena_equipo FROM equipment WHERE id = :id"), {"id": equipment.id}
    ).scalar_one()
    assert is_encrypted(raw)
    session.expire_all()
    assert session.get(Equipment, equipment.id).contrasena_equipo == "contraseña-antigua"


def test_legacy_encryption_skips_empty_values(session: Session) -> None:
    from luciotech.database.models import Customer, Equipment

    customer = Customer(nombre_completo="Prueba")
    session.add(customer)
    session.flush()
    session.add(Equipment(cliente_id=customer.id, tipo_equipo="Portátil"))
    session.flush()
    assert encrypt_legacy_passwords(session) == 0
