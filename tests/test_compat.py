"""Pruebas de los sustitutos de la biblioteca estándar para Python 3.10 (utils/compat.py)."""

from __future__ import annotations

from pathlib import Path

from luciotech.database.enums import OrderState, PaymentType
from luciotech.ui.documents import DocumentKind
from luciotech.utils.compat import StrEnum, read_toml
from luciotech.utils.validators import CedulaError


def test_str_enum_members_behave_like_strings() -> None:
    """El sustituto de 3.10 tiene que comportarse como el `enum.StrEnum` de 3.11."""
    assert OrderState.RECIBIDO == "Recibido"
    assert f"{OrderState.RECIBIDO}" == "Recibido"
    assert str(PaymentType.REEMBOLSO) == "Reembolso"
    assert DocumentKind.PRESUPUESTO == "Presupuesto"
    assert CedulaError.LENGTH == "length"


def test_str_enum_keeps_member_lookup_by_value() -> None:
    assert OrderState("Entregado") is OrderState.ENTREGADO
    assert PaymentType("Anticipo") is PaymentType.ANTICIPO
    assert "Recibido" in {state.value for state in OrderState}


def test_str_enum_supports_format_specs() -> None:
    assert f"{OrderState.RECIBIDO:>12}" == "    Recibido"
    assert "{:^10}".format(OrderState.ENTREGADO) == "Entregado "
    assert f"{OrderState.ENTREGADO:*^11}" == "*Entregado*"


def test_str_enum_is_the_standard_one_on_python_311_and_later() -> None:
    import sys

    if sys.version_info < (3, 11):
        assert StrEnum.__module__ == "luciotech.utils.compat"
    else:
        assert StrEnum.__module__ == "enum"


def test_supported_python_range_is_declared_in_the_manifest() -> None:
    """El rango declarado tiene que cubrir los cinco intérpretes probados."""
    from packaging.specifiers import SpecifierSet
    from packaging.version import Version

    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    spec = SpecifierSet(read_toml(pyproject)["project"]["requires-python"])

    for supported in ("3.10", "3.11", "3.12", "3.13", "3.14"):
        assert Version(supported) in spec, f"{supported} debería estar soportado"
    for unsupported in ("3.9", "3.15"):
        assert Version(unsupported) not in spec, f"{unsupported} no debería estar soportado"


def test_read_toml_reads_the_project_manifest() -> None:
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    data = read_toml(pyproject)

    assert data["tool"]["pytest"]["ini_options"]["testpaths"] == ["tests"]
    assert data["project"]["requires-python"] == ">=3.10,<3.15"
