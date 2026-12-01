"""Sustitutos de la biblioteca estándar que faltan en Python 3.10.

El proyecto soporta Python 3.10, 3.11 y 3.12. Python 3.13 y posteriores no se
soportan todavía. `enum.StrEnum` llegó en 3.11, así que en 3.10 se define aquí
con el mismo comportamiento: los miembros son cadenas, `str()` devuelve el valor
y comparar contra una cadena funciona igual.

Se importa siempre desde este módulo (`from luciotech.utils.compat import StrEnum`)
y nunca directamente de `enum`, para que el código fuente sea el mismo en las tres
versiones soportadas.
"""

from __future__ import annotations

import sys
from enum import Enum

if sys.version_info >= (3, 11):
    from enum import StrEnum
else:

    class StrEnum(str, Enum):
        """`enum.StrEnum` para Python 3.10 (mismo contrato que la versión estándar).

        Los valores de todas las enumeraciones del dominio son cadenas, así que
        heredar de `str` basta para que se comporten como la versión de 3.11:
        `OrderState.RECIBIDO == "Recibido"` es cierto y `str()` devuelve el valor.
        """

        def __str__(self) -> str:
            return str(self.value)

        def __format__(self, format_spec: str) -> str:
            return str(self.value).__format__(format_spec)


def read_toml(path: "str | bytes | int") -> dict:
    """Lee un archivo TOML con `tomllib` (3.11+) o `tomli` (3.10).

    Solo lo usan las pruebas para comprobar el empaquetado; la aplicación nunca
    lee TOML en tiempo de ejecución.
    """
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        import tomli as tomllib  # type: ignore[no-redef]

    with open(path, "rb") as handle:
        return tomllib.load(handle)


__all__ = ["StrEnum", "read_toml"]
