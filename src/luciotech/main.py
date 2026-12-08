"""Punto de entrada de LucioTech Service Manager."""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QTranslator
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication
from sqlalchemy.orm import Session, sessionmaker

from luciotech.config import APP_CONFIG, APP_VERSION
from luciotech.database.connection import (
    DATABASE_URL_ENV,
    create_db_engine,
    create_session_factory,
    resolve_database_url,
    sqlite_url,
)
from luciotech.database.migrate import upgrade_database
from luciotech.demo_data import demo_user, ensure_demo_data
from luciotech.services.backup_service import BackupError, maybe_automatic_backup
from luciotech.services.equipment_service import encrypt_legacy_passwords
from luciotech.services.settings_service import (
    backup_days,
    backup_directory,
    backups_to_keep,
    language,
    tax_settings,
    ui_font_size,
)
from luciotech.services.totals_service import recalculate_stored_totals
from luciotech.ui.accessibility import apply_font_size, init_accessibility_state
from luciotech.ui.dialogs.login_dialog import login_user
from luciotech.ui.main_window import MainWindow
from luciotech.ui.theme import apply_theme, init_theme_state
from luciotech.ui.translations import TRANSLATIONS_DIR, install_translations
from luciotech.ui.update_check import schedule_startup_update_check
from luciotech.utils.logging_setup import (
    configure_logging,
    install_exception_handler,
    log_failure,
    register_shutdown_log,
)
from luciotech.utils.paths import demo_mode_enabled, package_dir, set_demo_mode

# Icono de la aplicación y de cada ventana que no fije el suyo. Se resuelve desde el paquete
# y no desde este archivo: en la versión compilada este módulo es el programa principal y su
# `__file__` cae en la raíz de la distribución (ver `package_dir`).
APP_ICON = package_dir() / "ui" / "resources" / "icons" / "app-icon.svg"

# Argumento que usan los paquetes recién construidos para comprobar que arrancan (§24).
SMOKE_TEST_FLAG = "--smoke-test"
# Variante que no crea la QApplication. En macOS, un runner de integración no tiene sesión
# gráfica y crear la aplicación revienta con SIGSEGV aunque se pida un plugin sin ventana
# (`offscreen` y `minimal` fallan igual), así que allí se comprueba el contenido del
# paquete y las migraciones sin levantar Qt.
SMOKE_TEST_HEADLESS_FLAG = "--smoke-test-headless"
# Abre directamente el juego de datos ficticios, sin pedir acceso (§25).
DEMO_FLAG = "--demo"
# El ejecutable de Windows se compila sin consola, así que el informe también va a un archivo.
SMOKE_TEST_REPORT = "luciotech-smoke-test.txt"


def _prepare_smoke_test() -> None:
    """Aísla la prueba de arranque: sin pantalla y sin tocar los datos del usuario.

    La base de datos se crea en una carpeta temporal, así el ejecutable recién empaquetado
    se puede probar en un servidor de integración sin ensuciar el perfil de nadie.
    """
    # En macOS el plugin "offscreen" de Qt 6.9 provoca un SIGSEGV al crear la
    # QApplication. "minimal" evita abrir ventana cuando hay sesión gráfica, pero en un
    # runner sin sesión también revienta: por eso macOS usa `--smoke-test-headless`.
    platform = "minimal" if sys.platform == "darwin" else "offscreen"
    os.environ.setdefault("QT_QPA_PLATFORM", platform)
    if not os.environ.get(DATABASE_URL_ENV):
        folder = Path(tempfile.mkdtemp(prefix="luciotech-smoke-"))
        atexit.register(shutil.rmtree, folder, True)
        os.environ[DATABASE_URL_ENV] = sqlite_url(folder / "smoke.sqlite3")


def _smoke_problems(app: QApplication | None) -> list[str]:
    """Comprueba las cuatro cosas que suelen romperse al empaquetar (§24).

    El icono, las traducciones compiladas, las migraciones de Alembic y la base de datos
    que queda después de migrar. Con `app` en `None` no se toca Qt: basta con que los
    archivos estén dentro del paquete, que es el fallo real de empaquetado, y con que las
    migraciones corran.
    """
    problems: list[str] = []

    if not APP_ICON.is_file():
        problems.append(f"falta el icono: {APP_ICON}")
    elif app is not None and QIcon(str(APP_ICON)).isNull():
        problems.append(f"el icono no se pudo cargar: {APP_ICON}")

    compiled_translation = TRANSLATIONS_DIR / "luciotech_es.qm"
    if not compiled_translation.is_file():
        problems.append(f"falta la traducción compilada: {compiled_translation}")
    elif app is not None:
        translator = QTranslator(app)
        if not translator.load("luciotech_es", str(TRANSLATIONS_DIR)):
            problems.append(f"no se pudo cargar luciotech_es.qm desde {TRANSLATIONS_DIR}")

    try:
        upgrade_database(resolve_database_url())
    except Exception as error:  # noqa: BLE001 - el informe debe salir completo
        problems.append(f"fallaron las migraciones: {error}")

    return problems


def _finish_smoke_test(problems: list[str]) -> int:
    """Escribe el informe y devuelve 0 si todo está en su sitio, 1 si algo falló.

    El informe se escribe además en un archivo temporal: el ejecutable de Windows se compila
    sin consola y, cuando falla, ese archivo es lo único que se puede leer.
    """
    report = Path(tempfile.gettempdir()) / SMOKE_TEST_REPORT
    if problems:
        lines = ["Prueba de arranque FALLIDA:", *(f"  - {problem}" for problem in problems)]
        exit_code = 1
    else:
        lines = [f"Prueba de arranque correcta: {APP_CONFIG.app_name} {APP_VERSION}"]
        exit_code = 0
    lines.append(f"Informe: {report}")

    for line in lines:
        print(line, file=sys.stderr if exit_code else sys.stdout)
    try:
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass
    return exit_code


def _smoke_test(app: QApplication) -> int:
    """Prueba de arranque completa: Qt ya está levantada."""
    return _finish_smoke_test(_smoke_problems(app))


def _smoke_test_headless() -> int:
    """Prueba de arranque sin Qt, para los runners de macOS sin sesión gráfica."""
    return _finish_smoke_test(_smoke_problems(None))


def _prepare_database() -> tuple[sessionmaker[Session], str]:
    """Abre la base que toque (real o demo), migra y devuelve también el idioma elegido."""
    url = resolve_database_url()
    try:
        upgrade_database(url)
    except Exception as error:  # noqa: BLE001 - se registra y se deja fallar igual
        log_failure("aplicar las migraciones", error)
        raise
    engine = create_db_engine(url)
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        chosen_language = language(session)
        recalculate_stored_totals(session, tax_settings(session))
        # Las contraseñas de equipos anteriores a este bloque estaban en claro.
        encrypt_legacy_passwords(session)
        # Se confirma siempre: aunque no cambie ninguna orden, hay que persistir el
        # fingerprint para que el próximo arranque no vuelva a recorrer la tabla.
        session.commit()
        # Respaldo automático (§15): si falla, el programa arranca igual y lo avisa el
        # diálogo de respaldos, pero no se impide trabajar. En modo demo el respaldo
        # también va a la carpeta aislada, porque `backup_service` usa `data_dir()`.
        try:
            maybe_automatic_backup(
                days=backup_days(session),
                keep=backups_to_keep(session),
                directory=backup_directory(session),
            )
        except (BackupError, OSError) as error:
            log_failure("crear el respaldo automático", error)
    return session_factory, chosen_language


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv if argv is None else argv)
    smoke_test = SMOKE_TEST_FLAG in arguments
    headless_smoke_test = SMOKE_TEST_HEADLESS_FLAG in arguments
    if smoke_test or headless_smoke_test:
        _prepare_smoke_test()
    # En macOS la QApplication no se puede crear sin sesión gráfica, así que la prueba de
    # arranque de ese sistema termina aquí, antes de tocar Qt.
    if headless_smoke_test:
        return _smoke_test_headless()
    # En Linux, permitir que el usuario configure el tema (claro/oscuro) y el tema
    # de iconos con Qt6Ct/Kvantum. La variable debe estar definida antes de crear
    # la QApplication para que el plugin de plataforma la lea. La prueba de arranque
    # no la usa: corre sin pantalla y con el tema por defecto.
    if (
        not smoke_test
        and sys.platform.startswith("linux")
        and "QT_QPA_PLATFORMTHEME" not in os.environ
    ):
        os.environ["QT_QPA_PLATFORMTHEME"] = "qt6ct"
    if DEMO_FLAG in arguments:
        set_demo_mode(True)
    app = QApplication(
        [
            argument
            for argument in arguments
            if argument not in (SMOKE_TEST_FLAG, SMOKE_TEST_HEADLESS_FLAG, DEMO_FLAG)
        ]
    )
    app.setApplicationName(APP_CONFIG.app_name)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_CONFIG.organization_name)
    app.setWindowIcon(QIcon(str(APP_ICON)))
    if smoke_test:
        return _smoke_test(app)
    # §20: el registro no se toca en la prueba de arranque (corre contra una base temporal
    # y no debe ensuciar el estado del usuario).
    configure_logging()
    install_exception_handler()
    register_shutdown_log()
    init_theme_state(app)
    init_accessibility_state(app)
    from PyQt6.QtCore import QSettings

    saved_theme = QSettings().value("theme", "system")
    apply_theme(str(saved_theme) if saved_theme else "system")

    # Cada vuelta es una sesión: al cerrar sesión o cambiar de modo se cierra la ventana
    # y se abre otra contra la base correspondiente, sin reiniciar el programa.
    translators: list[QTranslator] = []
    while True:
        demo = demo_mode_enabled()
        session_factory, chosen_language = _prepare_database()
        with session_factory() as session:
            apply_font_size(ui_font_size(session))
        # Los traductores se instalan antes de abrir el acceso para que la primera ventana
        # ya salga en el idioma elegido. Al cambiar de sesión se retiran los anteriores
        # para no acumular traducciones duplicadas en la aplicación.
        for previous in translators:
            app.removeTranslator(previous)
        translators = install_translations(app, chosen_language)
        if demo:
            ensure_demo_data(session_factory)
            user = demo_user()
        else:
            user = login_user(session_factory)
        if user is None:
            return 0
        window = MainWindow(session_factory, user, demo_mode=demo)
        window.show()
        # §16: como mucho una consulta al día, en un hilo aparte y sin bloquear la ventana.
        # En modo demo no se pregunta por actualizaciones: la demo no debe generar avisos.
        if not demo:
            schedule_startup_update_check(window)
        app.exec()
        if window.demo_toggle_requested:
            set_demo_mode(window.demo_toggle_enabled)
            window.deleteLater()
            continue
        if not window.logout_requested:
            return 0
        window.deleteLater()


if __name__ == "__main__":
    raise SystemExit(main())
