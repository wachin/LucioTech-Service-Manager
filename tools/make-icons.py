"""Genera los iconos y las imágenes del instalador (§24).

El icono fuente es `src/luciotech/ui/resources/icons/app-icon.svg`. Se renderiza con
`QSvgRenderer` de PyQt6, así que no hace falta ImageMagick ni rsvg-convert.

Uso:

    .venv/bin/python tools/make-icons.py

Escribe:

- `packaging/icons/hicolor/<N>x<N>/apps/luciotech-service-manager.png` para el .deb y el AppImage;
- `packaging/icons/luciotech-service-manager.ico` para el ejecutable de Windows y el instalador NSIS;
- `packaging/icons/nsis-welcome.bmp` y `packaging/icons/nsis-header.bmp` para NSIS.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PyQt6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
)
from PyQt6.QtSvg import QSvgRenderer

SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
# Windows usa estos tamaños en el explorador, la barra de tareas y las vistas grandes.
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
APP_ID = "luciotech-service-manager"
ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src" / "luciotech" / "ui" / "resources" / "icons" / "app-icon.svg"
TARGET = ROOT / "packaging" / "icons" / "hicolor"
ICONS_DIR = ROOT / "packaging" / "icons"

# Tamaños que exige el MUI de NSIS: bienvenida 164x314 y cabecera 150x57.
WELCOME_SIZE = (164, 314)
HEADER_SIZE = (150, 57)

# Los mismos colores del icono, para que el instalador no desentone.
BACKDROP_START = "#0B1E2D"
BACKDROP_END = "#124356"
ACCENT = "#55E3AA"


def render(size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer = QSvgRenderer(str(SOURCE))
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return image


def png_bytes(image: QImage) -> bytes:
    """Serializa una imagen a PNG en memoria, sin pasar por el disco."""
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError("No se pudo serializar la imagen a PNG")
    data = bytes(buffer.data())
    buffer.close()
    return data


def write_ico(images: dict[int, QImage], target: Path) -> None:
    """Escribe un .ico con varios tamaños.

    Cada entrada va como PNG, que es lo que admite Windows desde Vista y lo que usa NSIS.
    Así un mismo archivo sirve para el ejecutable (Nuitka) y para el instalador.
    """
    entries = []
    for size in sorted(images):
        entries.append((size, png_bytes(images[size])))

    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = len(header) + 16 * len(entries)
    directory = b""
    payload = b""
    for size, data in entries:
        # En el formato ICO el valor 0 representa 256 px.
        dimension = 0 if size >= 256 else size
        directory += struct.pack(
            "<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(data), offset
        )
        offset += len(data)
        payload += data
    target.write_bytes(header + directory + payload)


def _gradient(width: int, height: int, horizontal: bool) -> QLinearGradient:
    gradient = QLinearGradient(0, 0, width if horizontal else 0, 0 if horizontal else height)
    gradient.setColorAt(0.0, QColor(BACKDROP_START))
    gradient.setColorAt(1.0, QColor(BACKDROP_END))
    return gradient


def backdrop(size: tuple[int, int], icon_size: int, horizontal: bool = False) -> QImage:
    """Fondo con el degradado de la aplicación y el icono centrado encima."""
    width, height = size
    image = QImage(width, height, QImage.Format.Format_RGB888)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.fillRect(0, 0, width, height, _gradient(width, height, horizontal))
    icon = render(icon_size)
    left = (width - icon_size) // 2
    top = (height - icon_size) // 2
    painter.drawImage(left, top, icon)
    painter.setPen(QColor(ACCENT))
    painter.drawRect(0, height - 1, width, 1)
    painter.end()
    return image


def write_bmp(image: QImage, target: Path) -> None:
    """NSIS solo acepta BMP de 24 bits sin canal alfa."""
    if not image.save(str(target), "BMP"):
        raise RuntimeError(f"No se pudo escribir {target}")


def main() -> int:
    app = QGuiApplication(sys.argv[:1])
    if not SOURCE.is_file():
        print(f"Falta el icono fuente: {SOURCE}", file=sys.stderr)
        return 1

    written = 0
    for size in SIZES:
        folder = TARGET / f"{size}x{size}" / "apps"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{APP_ID}.png"
        if not render(size).save(str(target), "PNG"):
            print(f"No se pudo escribir {target}", file=sys.stderr)
            return 1
        written += 1

    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    write_ico({size: render(size) for size in ICO_SIZES}, ICONS_DIR / f"{APP_ID}.ico")
    write_bmp(backdrop(WELCOME_SIZE, 96), ICONS_DIR / "nsis-welcome.bmp")
    write_bmp(backdrop(HEADER_SIZE, 40, horizontal=True), ICONS_DIR / "nsis-header.bmp")

    app.quit()
    print(f"{written} iconos escritos en {TARGET}")
    print(f"Instalador de Windows: {ICONS_DIR / (APP_ID + '.ico')}, nsis-welcome.bmp, nsis-header.bmp")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
