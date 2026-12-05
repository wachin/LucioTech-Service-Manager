"""Pruebas del formato configurable del número de orden (§5.3)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import Engine, delete
from sqlalchemy.orm import Session

from luciotech.database.connection import create_db_engine, create_session_factory
from luciotech.database.models import Base, Customer, Equipment, NumberSequence
from luciotech.database.repositories import CustomerRepository, EquipmentRepository
from luciotech.services.order_number_format import (
    OrderNumberFormatError,
    format_order_number,
    sample_order_number,
    validate_format,
    validate_prefix,
)
from luciotech.services.order_number_service import (
    next_order_number,
    peek_next_order_number,
)
from luciotech.services.order_service import create_service_order
from luciotech.services.settings_service import (
    order_number_format,
    order_number_prefix,
    set_order_number_format,
    set_order_number_prefix,
)

ENTRY = datetime(2026, 3, 10, 9, 0)


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    engine: Engine = create_db_engine(f"sqlite:///{tmp_path / 'test.sqlite3'}")
    Base.metadata.create_all(engine)
    with create_session_factory(engine)() as db_session:
        yield db_session
    engine.dispose()


def _make_order(session: Session, entry: datetime = ENTRY):
    customer = CustomerRepository(session).add(
        Customer(nombre_completo="Ana Torres", numero_identificacion="1710034065")
    )
    equipment = EquipmentRepository(session).add(
        Equipment(customer=customer, tipo_equipo="Laptop", marca="Dell")
    )
    return create_service_order(
        session,
        customer=customer,
        equipment=equipment,
        usuario="Ing. Lucio",
        fecha_ingreso=entry,
        costo_diagnostico=Decimal("0.00"),
    )


def test_default_format_is_unchanged(session: Session) -> None:
    assert order_number_prefix(session) == "OT"
    assert order_number_format(session) == "{prefix}-{year}-{number:06d}"
    assert peek_next_order_number(session, 2026) == "OT-2026-000001"
    assert next_order_number(session, 2026) == "OT-2026-000001"


def test_custom_prefix_and_format(session: Session) -> None:
    set_order_number_prefix(session, "ST")
    set_order_number_format(session, "{prefix}/{year}/{number:04d}")
    assert next_order_number(session, 2026) == "ST/2026/0001"
    assert next_order_number(session, 2026) == "ST/2026/0002"


def test_each_prefix_has_its_own_counter(session: Session) -> None:
    next_order_number(session, 2026)
    set_order_number_prefix(session, "ST")
    assert next_order_number(session, 2026) == "ST-2026-000001"
    set_order_number_prefix(session, "OT")
    assert next_order_number(session, 2026) == "OT-2026-000002"


def test_existing_numbers_are_skipped_after_the_counter_is_lost(session: Session) -> None:
    first = _make_order(session)
    assert first.numero_orden == "OT-2026-000001"
    session.execute(delete(NumberSequence))
    session.flush()
    # El contador volvió a cero, pero 000001 ya está usado: se reserva el siguiente.
    assert next_order_number(session, 2026) == "OT-2026-000002"


def test_peek_skips_numbers_in_use(session: Session) -> None:
    _make_order(session)
    session.execute(delete(NumberSequence))
    session.flush()
    assert peek_next_order_number(session, 2026) == "OT-2026-000002"


def test_peek_previews_a_format_that_is_not_saved_yet(session: Session) -> None:
    assert (
        peek_next_order_number(session, 2026, prefix="OT", template="OT-{year}-{number:03d}")
        == "OT-2026-001"
    )
    # La previsualización no reserva nada.
    assert peek_next_order_number(session, 2026) == "OT-2026-000001"


def test_format_must_include_the_counter() -> None:
    with pytest.raises(OrderNumberFormatError):
        validate_format("OT-{year}")


def test_unknown_placeholder_is_rejected() -> None:
    with pytest.raises(OrderNumberFormatError):
        validate_format("{prefix}-{year}-{number:06d}-{customer}")


def test_non_numeric_spec_is_rejected() -> None:
    with pytest.raises(OrderNumberFormatError):
        validate_format("{prefix}-{number:s}")


def test_format_without_distinct_numbers_is_rejected() -> None:
    with pytest.raises(OrderNumberFormatError):
        validate_format("{prefix}-{year}-000001")


def test_prefix_validation() -> None:
    assert validate_prefix("  OT  ") == "OT"
    for bad in ("", "   ", "OT 1", "OT{", "X" * 13):
        with pytest.raises(OrderNumberFormatError):
            validate_prefix(bad)


def test_peek_rejects_an_invalid_prefix(session: Session) -> None:
    with pytest.raises(OrderNumberFormatError):
        peek_next_order_number(session, 2026, prefix=" ", template="{number:06d}")


def test_settings_setters_validate(session: Session) -> None:
    with pytest.raises(OrderNumberFormatError):
        set_order_number_format(session, "{year}")
    with pytest.raises(OrderNumberFormatError):
        set_order_number_prefix(session, "")
    assert order_number_prefix(session) == "OT"


def test_sample_order_number_is_empty_when_invalid() -> None:
    assert sample_order_number("{prefix}-{number:06d}", "OT", year=2026, number=7) == "OT-000007"
    assert sample_order_number("{year}", "OT", year=2026) == ""


def test_format_order_number_uses_python_padding() -> None:
    assert format_order_number("{number:05d}", "OT", 2026, 42) == "00042"
