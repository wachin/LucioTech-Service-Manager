"""Pruebas de los metadatos de empaquetado (§24).

No compilan el paquete: comprueban que el `.desktop`, el AppStream, los iconos, el
instalador MSI de Windows y los scripts existen, son coherentes con `config.py` y están bien
formados, para que una compilación futura no falle por un detalle tonto.
"""

from __future__ import annotations

import configparser
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from luciotech.config import APP_CONFIG
from luciotech.utils.compat import read_toml

ROOT = Path(__file__).resolve().parent.parent
PACKAGING = ROOT / "packaging"
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
WORKFLOW = ROOT / ".github" / "workflows" / "build.yml"
# AppStream exige un ID invertido (service manager de wachin en GitHub). El primer
# AppImage no se publicó porque el id «luciotech-service-manager.desktop» no lo era.
DESKTOP_ID = "io.github.wachin.LucioTechServiceManager.desktop"
DESKTOP_FILE = DESKTOP_ID


def test_the_desktop_entry_is_valid_and_matches_the_app() -> None:
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(PACKAGING / DESKTOP_FILE, encoding="utf-8")
    entry = parser["Desktop Entry"]

    assert entry["Type"] == "Application"
    assert entry["Name"] == APP_CONFIG.app_name
    assert entry["Exec"] == APP_CONFIG.executable_name
    assert entry["Icon"] == APP_CONFIG.app_id
    assert entry["Terminal"] == "false"
    # Una sola categoría principal: con dos, appimagetool avisa de que el programa
    # podría aparecer dos veces en el menú.
    assert entry["Categories"] == "Office;"


def test_the_desktop_entry_has_spanish_comment() -> None:
    text = (PACKAGING / DESKTOP_FILE).read_text(encoding="utf-8")
    assert "Comment[es]=" in text
    assert "Comment[en]=" in text


def test_appstream_metadata_is_well_formed() -> None:
    tree = ET.parse(PACKAGING / "luciotech-service-manager.appdata.xml")
    root = tree.getroot()
    assert root.tag == "component"
    assert root.get("type") == "desktop-application"

    ident = root.findtext("id")
    name = root.findtext("name")
    summary = root.findtext("summary")
    license_text = root.findtext("project_license")
    launchable = root.find("launchable")

    assert ident == DESKTOP_ID
    assert ident.startswith("io.github.")
    assert name == APP_CONFIG.app_name
    assert summary
    assert license_text
    assert launchable is not None and launchable.text == ident
    # appimagetool ejecuta appstreamcli: sin developer_name avisa y falla la validación.
    assert root.findtext("developer_name")
    assert [category.text for category in root.findall("categories/category")] == ["Office"]


def test_every_icon_size_exists_and_is_a_png() -> None:
    for size in ICON_SIZES:
        icon = (
            PACKAGING
            / "icons"
            / "hicolor"
            / f"{size}x{size}"
            / "apps"
            / f"{APP_CONFIG.app_id}.png"
        )
        assert icon.is_file(), f"falta el icono de {size}px"
        assert icon.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", f"{icon} no es un PNG"
        assert icon.stat().st_size > 100


@pytest.mark.parametrize("script", ["build-linux.sh", "build-macos.sh", "build-windows.ps1"])
def test_build_scripts_exist_and_are_not_empty(script: str) -> None:
    path = PACKAGING / script
    assert path.is_file()
    assert len(path.read_text(encoding="utf-8").strip()) > 200


def test_the_manual_page_exists() -> None:
    manual = PACKAGING / "luciotech-service-manager.1"
    text = manual.read_text(encoding="utf-8")
    assert text.startswith(".TH LUCIOTECH-SERVICE-MANAGER")
    assert ".SH NAME" in text and ".SH FILES" in text


def test_the_build_scripts_reference_the_project_files() -> None:
    linux = (PACKAGING / "build-linux.sh").read_text(encoding="utf-8")
    assert "dpkg-deb" in linux
    assert DESKTOP_FILE in linux
    assert "appimagetool" in linux
    assert "AppRun" in linux
    # Los cuatro formatos salen de la misma distribución de Nuitka.
    assert "nfpm" in linux
    assert ".rpm" in linux
    assert ".tar.gz" in linux
    # La arquitectura se puede fijar para el runner ARM.
    assert 'arch="${ARCH:-$(uname -m)}"' in linux
    # Los metadatos de AppStream deben viajar dentro del AppDir: sin ellos appimagetool
    # avisa y la aplicación no aparece en las tiendas.
    assert "luciotech-service-manager.appdata.xml" in linux
    assert "usr/share/metainfo" in linux


def test_every_package_carries_the_license() -> None:
    """El `.deb`, el AppImage, el instalador y el ZIP deben incluir LICENSE (§24)."""
    linux = (PACKAGING / "build-linux.sh").read_text(encoding="utf-8")
    assert linux.count("cp LICENSE") == 3  # .deb, .tar.gz y AppDir

    windows = (PACKAGING / "build-windows.ps1").read_text(encoding="utf-8")
    assert "Copy-Item (Join-Path $root \"LICENSE\")" in windows
    assert '"$distDir\\LICENSE"' in windows

    wxs = (PACKAGING / "luciotech-service-manager.wxs").read_text(encoding="utf-8")
    assert 'Id="LicenseFile"' in wxs
    assert '$(var.LicensePath)' in wxs

    macos = (PACKAGING / "build-macos.sh").read_text(encoding="utf-8")
    assert macos.count("cp LICENSE") == 2  # bundle .app y DMG


# --------------------------------------------------------------------------------------
# Versión única
# --------------------------------------------------------------------------------------


def test_the_version_file_matches_config_and_pyproject() -> None:
    """`VERSION` es lo que leen los instaladores; no puede separarse del código."""
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()

    assert version == APP_CONFIG.application_version
    assert read_toml(ROOT / "pyproject.toml")["project"]["version"] == version


@pytest.mark.parametrize("script", ["build-linux.sh", "build-macos.sh", "build-windows.ps1"])
def test_the_build_scripts_read_the_version_file(script: str) -> None:
    text = (PACKAGING / script).read_text(encoding="utf-8")
    assert "VERSION" in text
    # La versión ya no se extrae con un `sed` sobre config.py.
    assert "config.py" not in text


def test_the_macos_build_creates_a_notarizable_app_bundle() -> None:
    """El DMG lleva un .app real, con icono .icns generado y prueba de arranque."""
    text = (PACKAGING / "build-macos.sh").read_text(encoding="utf-8")

    assert "--standalone" in text
    assert "--macos-create-app-bundle" in text
    assert "--macos-app-icon" in text
    assert "--include-raw-dir=src/luciotech/database/migrations" in text
    assert "iconutil" in text and "sips" in text
    assert "hdiutil create" in text
    # La prueba de arranque de macOS va sin Qt: en el runner no hay sesión gráfica y
    # crear la QApplication revienta con SIGSEGV (fallan igual offscreen y minimal).
    assert "--smoke-test-headless" in text
    assert "--smoke-test " not in text
    # La prueba usa datos temporales: no debe tocar ~/Library del runner.
    assert 'XDG_DATA_HOME="$smoke_data/data"' in text
    assert 'XDG_STATE_HOME="$smoke_data/state"' in text


def test_the_macos_bundle_is_checked_structurally() -> None:
    """Sin poder arrancar la GUI, la estructura del .app es lo que se puede verificar."""
    text = (PACKAGING / "build-macos.sh").read_text(encoding="utf-8")

    assert "Contents/Info.plist" in text
    assert "plutil -extract CFBundleIdentifier" in text
    assert "plutil -extract CFBundleShortVersionString" in text
    # Un @rpath roto deja el .app sin abrir y no se nota hasta que un usuario lo prueba.
    assert 'otool -L "$app_exe" | grep -q "not found"' in text
    assert "*.icns" in text
    # Los datos de ejecución tienen que viajar dentro del bundle.
    for required in (
        "luciotech_es.qm",
        "0001_initial_schema.py",
        "app-icon.svg",
        "IBM_Thinkpad_R51.jpg",
    ):
        assert f'"{required}"' in text


def test_the_macos_smoke_test_only_tolerates_a_signal() -> None:
    """En el runner sin sesión gráfica el binario muere por señal y no hay nada que probar.

    Lo que no se puede tolerar es un código 1: eso significa que la prueba sí corrió y
    encontró algo mal (icono, traducción o migraciones), y el DMG no debe publicarse.
    """
    text = (PACKAGING / "build-macos.sh").read_text(encoding="utf-8")

    assert "smoke_status=$?" in text
    assert "set +e" in text and "set -e" in text
    assert 'if [[ $smoke_status -ge 128 ]]' in text
    assert 'exit "$smoke_status"' in text


def test_the_arm64_windows_jobs_read_the_version() -> None:
    """Sin `APP_VERSION`, el MSI se llama `...--windows-arm64.msi` y no se encuentra.

    Fue el fallo de la primera ejecución del trabajo arm64: compilaba bien y luego no
    subía nada porque la ruta del artefacto llevaba la versión vacía.
    """
    text = WORKFLOW.read_text(encoding="utf-8")

    for job in ("windows-arm64", "windows-arm64-smoke"):
        # El bloque del trabajo llega hasta la siguiente clave de dos espacios.
        match = re.search(
            rf"^  {re.escape(job)}:\n(.*?)(?=^  [A-Za-z0-9_-]+:|\Z)", text, re.S | re.M
        )
        assert match is not None, job
        assert 'echo "APP_VERSION=$(cat VERSION)"' in match.group(1), job


def test_the_linux_build_compiles_with_nuitka_instead_of_copying_a_venv() -> None:
    """Un entorno virtual copiado no es reubicable: sus binarios guardan la ruta de origen.

    Era el fallo del primer AppImage, que solo arrancaba en la máquina que lo compiló.
    """
    text = (PACKAGING / "build-linux.sh").read_text(encoding="utf-8")

    assert "--standalone" in text
    assert "--enable-plugin=pyqt6" in text
    assert "--include-package=luciotech" in text
    assert "--include-raw-dir=src/luciotech/database/migrations" in text
    assert "-m venv" not in text
    # La distribución compilada se prueba antes de empaquetarla.
    assert "--smoke-test" in text


# --------------------------------------------------------------------------------------
# Recursos dentro de la versión instalada
# --------------------------------------------------------------------------------------


def test_the_resources_are_found_from_the_package_not_the_entry_point() -> None:
    """Nuitka compila `main.py` como programa principal, en la raíz de la distribución.

    Su `__file__` deja de estar dentro del paquete, así que los iconos hay que pedírselos
    al paquete ya importado. Era el motivo de que el ejecutable instalado no encontrara el
    icono y fallara la prueba de arranque.
    """
    from luciotech import main as entry_point
    from luciotech.utils.paths import package_dir

    assert entry_point.APP_ICON.is_file()
    assert package_dir() in entry_point.APP_ICON.parents

    source = (ROOT / "src" / "luciotech" / "main.py").read_text(encoding="utf-8")
    assert 'Path(__file__).resolve().parent / "ui"' not in source


# --------------------------------------------------------------------------------------
# Instalador de Windows: icono, MSI de WiX y compilación con Nuitka
# --------------------------------------------------------------------------------------


def test_the_windows_icon_contains_every_size() -> None:
    """Un .ico es un contenedor: cada entrada debe ser un PNG completo y estar en su sitio."""
    data = (PACKAGING / "icons" / f"{APP_CONFIG.app_id}.ico").read_bytes()

    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind) == (0, 1), "no es un archivo ICO"
    assert count == 7

    sizes: list[int] = []
    for index in range(count):
        width, height, _, _, planes, bpp, length, offset = struct.unpack(
            "<BBBBHHII", data[6 + 16 * index : 22 + 16 * index]
        )
        sizes.append(width or 256)
        assert width == height
        assert planes == 1
        assert bpp == 32
        assert data[offset : offset + 8] == PNG_MAGIC, f"la entrada {index} no es un PNG"
        assert offset + length <= len(data)

    assert sizes == [16, 24, 32, 48, 64, 128, 256]


def test_the_msi_authoring_is_complete() -> None:
    text = (PACKAGING / f"{APP_CONFIG.app_id}.wxs").read_text(encoding="utf-8")

    # Un paquete para los dos alcances: por usuario no pide UAC y se instala bajo
    # %LOCALAPPDATA%; para todos se instala bajo Program Files.
    assert 'Scope="perUserOrMachine"' in text
    assert "[LocalAppDataFolder]Programs\\LucioTechServiceManager\\" in text
    assert 'Name="LucioTechServiceManager"' in text
    assert 'Id="ProgramFiles6432Folder"' in text
    # Actualizaciones: el UpgradeCode fijo permite que una versión reemplace a otra.
    assert re.search(r'UpgradeCode="[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}"', text)
    assert "<MajorUpgrade" in text
    # La versión y la ruta de la compilación las inyecta build-windows.ps1.
    assert "$(var.Version)" in text
    assert "$(var.BinDir)" in text
    assert "$(var.IconPath)" in text
    assert "luciotech-service-manager.exe" in text
    # Accesos y desinstalación estándar de MSI: no hay las páginas de NSIS.
    assert 'Id="StartMenuShortcut"' in text
    assert 'Id="DesktopShortcut"' in text
    assert "WixUI_InstallDir" in text


def test_the_msi_does_not_delete_user_data() -> None:
    """La base, las fotos y los respaldos viven fuera de INSTALLFOLDER y sobreviven."""
    text = (PACKAGING / f"{APP_CONFIG.app_id}.wxs").read_text(encoding="utf-8")

    assert "$APPDATA" not in text
    assert "RemoveFile" not in text
    assert "RemoveFolder" not in text


def test_the_windows_signing_script_is_ready() -> None:
    """Firma Authenticode opcional: sin secretos avisa, con certificado usa signtool."""
    text = (PACKAGING / "sign-windows.ps1").read_text(encoding="utf-8")

    assert "WINDOWS_CERTIFICATE" in text
    assert "AZURE_TENANT_ID" in text
    assert "signtool" in text
    assert "/fd" in text and "SHA256" in text
    assert "/tr" in text
    assert "-Required" in text
    # Un certificado propio no sirve: no daría reputación a antivirus ni a SmartScreen.
    assert "autofirmado" in text.lower()


def test_the_windows_build_uses_nuitka_standalone() -> None:
    text = (PACKAGING / "build-windows.ps1").read_text(encoding="utf-8")

    for flag in (
        "--standalone",
        "--enable-plugin=pyqt6",
        "--windows-console-mode=disable",
        "--windows-icon-from-ico",
        "--include-package=luciotech",
        "--msvc=latest",
        "--file-version=",
    ):
        assert flag in text, f"falta {flag} en la compilación de Windows"

    # --onefile descomprime en cada arranque y dispara los falsos positivos de los antivirus.
    # Se mira solo en los argumentos, porque el comentario del script lo menciona para explicarlo.
    arguments = [line.strip() for line in text.splitlines() if line.strip().startswith('"--')]
    assert not any(argument.startswith('"--onefile') for argument in arguments)


def test_the_windows_build_includes_the_alembic_migrations() -> None:
    """Alembic lee los .py de las migraciones del disco, y `--include-data-dir` los salta.

    Nuitka considera los `.py` código y no los copia como datos: la carpeta tal cual solo
    dejaría el `script.py.mako`. Por eso se usa `--include-raw-dir`, que copia todo.
    """
    text = (PACKAGING / "build-windows.ps1").read_text(encoding="utf-8")

    assert r"--include-raw-dir=$(Join-Path $root 'src\luciotech\database\migrations')" in text
    assert r"=luciotech\database\migrations" in text
    # La variante normal no serviría: se quedaría sin env.py ni las revisiones.
    assert "include-data-dir=$(Join-Path $root 'src\\luciotech\\database" not in text


def test_the_windows_build_produces_installer_and_portable_zip() -> None:
    text = (PACKAGING / "build-windows.ps1").read_text(encoding="utf-8")

    assert 'throw "wix build' in text  # Mensaje de error, no una llamada makensis.
    assert "'build'" in text
    assert "WixToolset.UI.wixext" in text
    assert "makensis" not in text
    assert ".wxs" in text
    assert "-windows-$archTag.msi" in text
    assert "Compress-Archive" in text
    assert "-Windows-$archTag-portable.zip" in text
    assert 'ValidateSet("x64", "arm64")' in text
    assert "--smoke-test" in text
    # Se firma el ejecutable antes de meterlo en el ZIP y el MSI después de crearlo.
    assert text.count("& (Join-Path $PSScriptRoot 'sign-windows.ps1')") == 2
    # El .exe se compila sin consola: hay que esperarlo con Start-Process para leer el código.
    assert "Start-Process" in text


def test_the_build_requirements_include_the_compiler() -> None:
    text = (PACKAGING / "requirements-build.txt").read_text(encoding="utf-8")
    lowered = text.lower()

    assert "nuitka>=4.4.1" in lowered
    assert "pyqt6" in lowered
    assert "sqlalchemy" in lowered


def test_the_translation_script_writes_into_the_package() -> None:
    text = (PACKAGING / "compile-translations.ps1").read_text(encoding="utf-8")

    assert "lrelease" in text
    assert r"src\luciotech\ui\translations" in text
    # Sin lrelease se sigue adelante con el .qm ya compilado que está en el repositorio.
    assert "exit 0" in text


# --------------------------------------------------------------------------------------
# Integración continua: un único SHA256SUMS.txt para toda la release
# --------------------------------------------------------------------------------------


def _workflow_jobs() -> dict[str, str]:
    """Separa el workflow por trabajos para poder revisarlos uno a uno."""
    text = WORKFLOW.read_text(encoding="utf-8")
    jobs_section = text.split("\njobs:\n", 1)[1]

    blocks: dict[str, list[str]] = {}
    current: str | None = None
    for line in jobs_section.splitlines():
        header = re.match(r"^  ([a-z0-9-]+):$", line)
        if header:
            current = header.group(1)
            blocks[current] = []
        elif current is not None:
            blocks[current].append(line)
    return {name: "\n".join(lines) for name, lines in blocks.items()}


def test_the_workflow_has_the_expected_jobs() -> None:
    jobs = _workflow_jobs()
    for name in (
        "tests",
        "windows",
        "windows-smoke",
        "windows-arm64",
        "windows-arm64-smoke",
        "linux",
        "linux-smoke",
        "linux-arm",
        "linux-arm-smoke",
        "macos",
        "release",
    ):
        assert name in jobs, f"falta el trabajo {name}"


def _without_comments(text: str) -> str:
    """Quita las líneas de comentario: un comentario no sube nada a la release."""
    return "\n".join(
        line for line in text.splitlines() if not line.strip().startswith("#")
    )


def test_the_build_jobs_do_not_upload_their_own_checksum() -> None:
    """Un SHA256SUMS.txt por plataforma choca al aplanar los artefactos."""
    for name, body in _workflow_jobs().items():
        if name == "release":
            continue
        assert "SHA256SUMS" not in _without_comments(body), (
            f"el trabajo {name} no debe publicar checksums"
        )


def test_the_release_job_flattens_and_writes_a_single_checksum_file() -> None:
    release = _workflow_jobs()["release"]

    assert "merge-multiple: true" in release
    assert "working-directory: artifacts" in release
    assert "sha256sum -- * | tee SHA256SUMS.txt" in release
    assert "files: artifacts/*" in release


def test_the_workflow_does_not_write_a_checksum_per_platform() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "dist/SHA256SUMS.txt" not in text
    # El comando debe ejecutarse una sola vez, en el trabajo de release.
    assert text.count("sha256sum -- *") == 1


def test_the_windows_build_job_installs_wix_and_the_qt_tools() -> None:
    windows = _workflow_jobs()["windows"]

    assert "choco install nsis" not in windows
    assert "dotnet tool install --global wix --version 5.0.2" in windows
    assert "WixToolset.UI.wixext" in windows
    assert "setup-dotnet" in windows
    assert "install-qt-action" in windows
    assert "packaging/requirements-build.txt" in windows
    assert "build-windows.ps1" in windows
    # Los secretos de firma se pasan al script, nunca se escriben en el repositorio.
    assert "WINDOWS_CERTIFICATE: ${{ secrets.WINDOWS_CERTIFICATE }}" in windows


def test_python_is_pinned_after_install_qt_action() -> None:
    """install-qt-action cambia el Python activo a 3.15; hay que volver a fijar 3.12.

    En el primer run Nuitka compiló con 3.15 aunque el workflow pedía 3.12, porque el
    action de Qt se ejecutaba después del `setup-python`.
    """
    windows = _workflow_jobs()["windows"]

    qt_step = windows.index("install-qt-action")
    python_step = windows.index("python-version: ${{ env.PYTHON_VERSION }}")
    build_step = windows.index("packaging\\build-windows.ps1")

    assert qt_step < python_step < build_step


def test_the_linux_build_job_compiles_with_nuitka() -> None:
    linux = _workflow_jobs()["linux"]

    assert "packaging/requirements-build.txt" in linux
    assert "build-linux.sh" in linux
    # patchelf es obligatorio para que Nuitka deje una distribución reubicable.
    assert "patchelf" in linux
    for pattern in ("dist/*.deb", "dist/*.AppImage", "dist/*.rpm", "dist/*.tar.gz"):
        assert pattern in linux


def test_the_macos_job_builds_arm64_and_intel() -> None:
    macos = _workflow_jobs()["macos"]

    assert "macos-15" in macos
    assert "macos-15-intel" in macos
    assert "build-macos.sh" in macos
    assert "dist/*.dmg" in macos


def test_the_arm_jobs_use_arm_runners() -> None:
    jobs = _workflow_jobs()

    assert "windows-11-arm" in jobs["windows-arm64"]
    assert "-Arch arm64" in jobs["windows-arm64"]
    assert "windows-arm64.msi" in jobs["windows-arm64"]

    assert "ubuntu-24.04-arm" in jobs["linux-arm"]
    assert "build-linux.sh" in jobs["linux-arm"]
    assert "dist/*.rpm" in jobs["linux-arm"]


def test_the_windows_smoke_test_runs_the_packaged_program() -> None:
    smoke = _workflow_jobs()["windows-smoke"]

    assert "--smoke-test" in smoke
    # El MSI se prueba en silencio: en el servidor nadie puede pulsar Siguiente.
    assert "msiexec.exe" in smoke
    assert '"/qn"' in smoke
    assert "windows-x64.msi" in smoke
    assert "Expand-Archive" in smoke


def test_the_tests_job_covers_every_supported_python() -> None:
    tests_job = _workflow_jobs()["tests"]
    assert '"3.10", "3.11", "3.12", "3.13", "3.14"' in tests_job
    assert "QT_QPA_PLATFORM: offscreen" in tests_job



# --------------------------------------------------------------------------------------
# Instalador de Windows: alcance, licencia y arte (§24)
# --------------------------------------------------------------------------------------

WIX_NS = "http://wixtoolset.org/schemas/v4/wxs"


def _wxs() -> tuple[ET.Element, str]:
    path = PACKAGING / "luciotech-service-manager.wxs"
    return ET.parse(path).getroot(), path.read_text(encoding="utf-8")


def _find(root: ET.Element, tag: str, **attrs: str) -> list[ET.Element]:
    return [
        element
        for element in root.iter(f"{{{WIX_NS}}}{tag}")
        if all(element.get(key) == value for key, value in attrs.items())
    ]


def test_windows_msi_can_install_for_one_user_or_everyone() -> None:
    root, text = _wxs()
    package = root.find(f"{{{WIX_NS}}}Package")
    assert package is not None
    assert package.get("Scope") == "perUserOrMachine"

    for name in ("INSTALLFOLDER", "LT_SCOPE"):
        assert _find(root, "Property", Id=name), f"falta la propiedad {name}"

    # Scope="perUserOrMachine" genera ALLUSERS y MSIINSTALLPERUSER; declararlas
    # a mano produce WIX0091 en WiX 5.
    for name in ("ALLUSERS", "MSIINSTALLPERUSER"):
        assert not _find(root, "Property", Id=name), f"propiedad {name} duplicada"

    dialog = _find(root, "Dialog", Id="LTScopeDlg")
    assert len(dialog) == 1
    radios = [
        radio.get("Value")
        for group in dialog[0].iter(f"{{{WIX_NS}}}RadioButton")
        for radio in [group]
    ]
    assert radios == ["user", "machine"]

    # El botón Siguiente fija las dos propiedades que decide Windows Installer.
    publishes = _find(root, "Publish")
    for value in ("1", "{}"):
        assert any(p.get("Property") == "ALLUSERS" and p.get("Value") == value for p in publishes)
        assert any(
            p.get("Property") == "MSIINSTALLPERUSER" and p.get("Value") == value
            for p in publishes
        )
    assert "ALLUSERS &lt;&gt; 1" in text  # instalación silenciosa por usuario

    # El alcance se elige antes de buscar la copia anterior.
    assert _find(root, "FindRelatedProducts", After="LTScopeDlg")
    assert _find(root, "Launch")


def test_windows_msi_registration_follows_the_chosen_scope() -> None:
    root, _text = _wxs()
    roots = {value.get("Root") for value in _find(root, "RegistryValue")}
    assert roots == {"HKMU"}

    searches = _find(root, "RegistrySearch")
    assert {search.get("Root") for search in searches} == {"HKCU", "HKLM"}

    # Las dos carpetas siguen al alcance:usuario -> LOCALAPPDATA; todos -> Program Files.
    text = (PACKAGING / "luciotech-service-manager.wxs").read_text(encoding="utf-8")
    assert "[LocalAppDataFolder]Programs\\LucioTechServiceManager\\" in text
    assert _find(root, "Directory", Id="INSTALLFOLDER")
    assert _find(root, "StandardDirectory", Id="ProgramFiles6432Folder")


def test_windows_msi_shows_the_gpl_and_uses_custom_art() -> None:
    root, text = _wxs()
    variables = {variable.get("Id"): variable.get("Value") for variable in _find(root, "WixVariable")}
    assert variables["WixUILicenseRtf"] == "$(var.LicenseRtf)"
    assert variables["WixUIBannerBmp"] == "$(var.BannerBmp)"
    assert variables["WixUIDialogBmp"] == "$(var.DialogBmp)"

    # El diálogo de alcance lleva su propio Binary: el de WixUI no alcanza a los
    # diálogos definidos aquí (WIX0094 en WiX 5).
    assert _find(root, "Binary", Id="LTScopeBanner")
    assert any(control.get("Text") == "LTScopeBanner" for control in _find(root, "Control"))

    # Ya no se salta la página de licencia de WixUI_InstallDir.
    assert not any(
        p.get("Dialog") == "WelcomeDlg"
        and p.get("Control") == "Next"
        and p.get("Value") == "InstallDirDlg"
        for p in _find(root, "Publish")
    )
    assert "GNU GENERAL PUBLIC LICENSE" in (ROOT / "LICENSE").read_text(encoding="utf-8")

    windows = (PACKAGING / "build-windows.ps1").read_text(encoding="utf-8")
    assert "make_installer_art.py" in windows
    for name in ("LicenseRtf", "BannerBmp", "DialogBmp"):
        assert f"-d\", \"{name}=" in windows or f"\"{name}=" in windows


def _installer_art_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "make_installer_art", PACKAGING / "make_installer_art.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_installer_art_is_24bit_bmp_with_the_logo_on_the_right(tmp_path: Path) -> None:
    module = _installer_art_module()
    banner = tmp_path / "banner.bmp"
    dialog = tmp_path / "dialog.bmp"

    module.create_banner(module.ICON, banner)
    module.create_dialog(module.ICON, dialog)

    for path, size in ((banner, module.BANNER_SIZE), (dialog, module.DIALOG_SIZE)):
        data = path.read_bytes()
        assert data[:2] == b"BM"
        assert struct.unpack_from("<H", data, 28)[0] == 24
        assert struct.unpack_from("<I", data, 18)[0] == size[0]
        assert struct.unpack_from("<I", data, 22)[0] == size[1]

    from PyQt6.QtGui import QImage, QColor

    banner_image = QImage(str(banner))
    # La izquierda queda limpia para el título; el logo va pequeño a la derecha.
    for x in range(0, 300):
        for y in range(0, 55):
            assert banner_image.pixelColor(x, y) == QColor("#FFFFFF")
    assert any(
        banner_image.pixelColor(x, y) != QColor("#FFFFFF")
        for x in range(440, 493)
        for y in range(0, 55)
    )

    dialog_image = QImage(str(dialog))
    assert dialog_image.pixelColor(10, 10) != QColor("#FFFFFF")
    assert dialog_image.pixelColor(300, 100) == QColor("#FFFFFF")


def test_license_rtf_comes_from_the_project_license(tmp_path: Path) -> None:
    module = _installer_art_module()
    target = tmp_path / "license.rtf"

    module.write_license_rtf(module.LICENSE, target)
    content = target.read_text(encoding="ascii")

    assert content.startswith("{\\rtf1")
    assert content.endswith("}")
    assert "GNU GENERAL PUBLIC LICENSE" in content
    assert "\\par" in content
    assert 20_000 < target.stat().st_size < 200_000


def test_macos_dmg_creation_retries_a_busy_volume() -> None:
    script = (PACKAGING / "build-macos.sh").read_text(encoding="utf-8")
    assert "for attempt in 1 2 3" in script
    assert 'hdiutil detach "/Volumes/$app_name" -force' in script
    assert 'No se pudo crear el DMG despues de $attempt intentos.' in script
