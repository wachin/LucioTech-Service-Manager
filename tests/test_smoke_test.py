"""Pruebas de la comprobación de arranque (`--smoke-test`, §24).

Es lo que ejecuta la integración continua sobre el instalador y el ZIP portable recién
compilados, así que conviene probarla aquí: si se rompe, los paquetes de Windows se
publicarían sin que nadie los haya arrancado nunca.

Se lanza en un proceso aparte porque `main()` crea su propia `QApplication`, y una segunda
instancia chocaría con la que pytest-qt ya tiene abierta.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"


def _run_smoke_test(
    tmp_path: Path, *extra: str, flag: str = "--smoke-test"
) -> subprocess.CompletedProcess[str]:
    """Ejecuta el punto de entrada real como lo haría el ejecutable empaquetado."""
    environment = dict(os.environ)
    # Un entorno limpio: ni la base de datos de las pruebas ni la del usuario.
    environment.pop("LUCIOTECH_DATABASE_URL", None)
    environment["PYTHONPATH"] = str(SRC)
    environment["QT_QPA_PLATFORM"] = "offscreen"
    environment["PYTHONIOENCODING"] = "utf-8"
    # El informe se escribe en el directorio temporal, igual que en Windows.
    for variable in ("TMPDIR", "TEMP", "TMP"):
        environment[variable] = str(tmp_path)
    # Los directorios de datos del usuario, desviados a una carpeta vacía: si la prueba
    # escribe algo ahí, la prueba lo ve.
    environment["APPDATA"] = str(tmp_path / "appdata")
    environment["XDG_DATA_HOME"] = str(tmp_path / "xdg-data")
    environment["XDG_STATE_HOME"] = str(tmp_path / "xdg-state")

    return subprocess.run(
        [sys.executable, "-m", "luciotech.main", flag, *extra],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=environment,
        cwd=ROOT,
        timeout=180,
        check=False,
    )


def test_the_smoke_test_uses_the_minimal_platform_on_macos(monkeypatch) -> None:
    """Con sesión gráfica, `minimal` deja la prueba sin ventana en macOS."""
    from luciotech import main

    before = dict(os.environ)
    try:
        monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
        monkeypatch.delenv("LUCIOTECH_DATABASE_URL", raising=False)
        monkeypatch.setattr(main.sys, "platform", "darwin")
        main._prepare_smoke_test()

        assert os.environ["QT_QPA_PLATFORM"] == "minimal"
    finally:
        os.environ.clear()
        os.environ.update(before)


def test_the_headless_smoke_test_never_creates_a_qapplication(monkeypatch) -> None:
    """En macOS sin sesión gráfica, crear la QApplication hace SIGSEGV.

    La variante sin Qt tiene que terminar antes de tocar Qt: si alguien mueve la salida
    detrás de la construcción de la `QApplication`, esta prueba lo delata porque el
    doble de `QApplication` anota que se llamó.
    """
    from luciotech import main

    calls: list[list[str]] = []

    class _ExplosiveApplication:
        def __init__(self, *arguments: object) -> None:
            calls.append(list(arguments))
            raise AssertionError("la prueba sin Qt no debe crear la QApplication")

    monkeypatch.setattr(main, "QApplication", _ExplosiveApplication)

    exit_code = main.main([main.SMOKE_TEST_HEADLESS_FLAG])

    assert calls == []
    assert exit_code == 0


def test_the_headless_smoke_test_passes_on_the_source_tree(tmp_path: Path) -> None:
    result = _run_smoke_test(tmp_path, flag="--smoke-test-headless")

    assert result.returncode == 0, result.stderr
    assert "Prueba de arranque correcta" in result.stdout


def test_the_smoke_test_passes_on_the_source_tree(tmp_path: Path) -> None:
    result = _run_smoke_test(tmp_path)

    assert result.returncode == 0, result.stderr
    assert "Prueba de arranque correcta" in result.stdout


def test_the_smoke_test_writes_a_report_for_the_console_less_exe(tmp_path: Path) -> None:
    """El .exe de Windows no tiene consola: el informe en disco es lo único que se puede leer."""
    result = _run_smoke_test(tmp_path)
    report = tmp_path / "luciotech-smoke-test.txt"

    assert result.returncode == 0, result.stderr
    assert report.is_file()
    assert "Prueba de arranque correcta" in report.read_text(encoding="utf-8")


def test_the_smoke_test_does_not_touch_the_user_database(tmp_path: Path) -> None:
    """Corre contra una base temporal: probar un paquete no puede ensuciar datos reales."""
    result = _run_smoke_test(tmp_path)

    assert result.returncode == 0, result.stderr
    # La carpeta temporal de la prueba se borra al salir; lo que no puede aparecer es nada
    # en los directorios de datos del usuario, que aquí apuntan a una carpeta vacía.
    for folder in ("appdata", "xdg-data", "xdg-state"):
        assert not list((tmp_path / folder).glob("**/*.sqlite3")), folder
        assert not (tmp_path / folder / "luciotech-service-manager").exists(), folder


def test_the_smoke_test_flag_is_ignored_by_the_normal_startup() -> None:
    """El argumento solo lo mira `main`; Qt no debe quejarse de una opción desconocida."""
    from luciotech.main import SMOKE_TEST_FLAG

    assert SMOKE_TEST_FLAG == "--smoke-test"
    # Se descarta antes de construir la QApplication, igual que los otros argumentos
    # internos (`--smoke-test-headless` y `--demo`).
    source = (SRC / "luciotech" / "main.py").read_text(encoding="utf-8")
    assert (
        "if argument not in (SMOKE_TEST_FLAG, SMOKE_TEST_HEADLESS_FLAG, DEMO_FLAG)"
        in source
    )


def _run_check_in_process(qapp, tmp_path: Path, monkeypatch, **patches) -> tuple[int, str]:
    """Llama a la comprobación real con la QApplication que ya tiene abierta pytest-qt."""
    import tempfile

    from luciotech import main as entry_point
    from luciotech.database.connection import sqlite_url

    monkeypatch.setenv("LUCIOTECH_DATABASE_URL", sqlite_url(tmp_path / "smoke.sqlite3"))
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    for attribute, value in patches.items():
        monkeypatch.setattr(entry_point, attribute, value)

    code = entry_point._smoke_test(qapp)
    report = tmp_path / "luciotech-smoke-test.txt"
    return code, report.read_text(encoding="utf-8") if report.is_file() else ""


def test_the_check_passes_on_the_source_tree(qapp, tmp_path: Path, monkeypatch) -> None:
    code, report = _run_check_in_process(qapp, tmp_path, monkeypatch)

    assert code == 0
    assert "Prueba de arranque correcta" in report


def test_the_check_reports_a_missing_icon(qapp, tmp_path: Path, monkeypatch) -> None:
    """Si el paquete sale incompleto, el informe dice qué falta en vez de morir en silencio."""
    code, report = _run_check_in_process(
        qapp, tmp_path, monkeypatch, APP_ICON=tmp_path / "no-existe.svg"
    )

    assert code == 1
    assert "falta el icono" in report


def test_the_check_reports_missing_translations(qapp, tmp_path: Path, monkeypatch) -> None:
    code, report = _run_check_in_process(
        qapp, tmp_path, monkeypatch, TRANSLATIONS_DIR=tmp_path / "no-existe"
    )

    assert code == 1
    assert "luciotech_es.qm" in report
