"""Genera el arte del instalador de Windows y el RTF de la licencia GPLv3 (§24).

WiX usa dos mapas de bits de 24 bits en el asistente: `WixUIBannerBmp` (493x58,
la franja superior de las paginas interiores; el titulo se dibuja encima del lado
izquierdo, que por eso queda claro) y `WixUIDialogBmp` (493x312, el fondo de
Bienvenida y Final; las palabras estan a la derecha y los 164 px de la izquierda
son libres). Ambos se dibujan aqui desde el icono de la aplicacion, igual que
hace VectorCraft, para que el instalador no muestre el arte generico de WiX.

El RTF de la licencia se deriva de LICENSE, que sigue siendo la unica fuente del
texto legal: el asistente muestra la GPL completa y ademas se instala el .txt.

Uso:
    python packaging/make_installer_art.py --out build/tmp/installer
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

from PyQt6.QtCore import QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath

ROOT = Path(__file__).resolve().parent.parent
ICON = ROOT / "packaging" / "icons" / "hicolor" / "256x256" / "apps" / "luciotech-service-manager.png"
LICENSE = ROOT / "LICENSE"

BANNER_SIZE = (493, 58)
DIALOG_SIZE = (493, 312)
PANEL_WIDTH = 164
STRIPE_WIDTH = 4

NAVY_TOP = "#0D2838"
NAVY_BOTTOM = "#14384B"
AMBER = "#C59F54"
EDGE = "#E4E9EC"


def _smooth_icon(path: Path, side: int) -> QImage:
    return QImage(str(path)).scaled(
        side,
        side,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def _save_bmp(image: QImage, target: Path) -> None:
    """WiX exige BMP de 24 bits: RGB888, no el RGB32 por defecto de Qt."""
    target.parent.mkdir(parents=True, exist_ok=True)
    final = image.convertToFormat(QImage.Format.Format_RGB888)
    if not final.save(str(target), "BMP"):
        raise RuntimeError(f"No se pudo escribir {target}")
    with target.open("rb") as stream:
        header = stream.read(30)
    if header[:2] != b"BM" or struct.unpack_from("<H", header, 28)[0] != 24:
        raise RuntimeError(f"{target} no es un BMP de 24 bits")


def create_banner(icon_path: Path, target: Path) -> None:
    """Franja superior blanca con el icono pequeno en la esquina derecha."""
    width, height = BANNER_SIZE
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("#FFFFFF"))
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(QRect(width - 52, 7, 44, 44), _smooth_icon(icon_path, 44))
        painter.setPen(QColor(EDGE))
        painter.drawLine(0, height - 1, width, height - 1)
    finally:
        painter.end()
    _save_bmp(image, target)


def create_dialog(icon_path: Path, target: Path) -> None:
    """Fondo de Bienvenida/Final: panel de marca a la izquierda y resto blanco."""
    width, height = DIALOG_SIZE
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("#FFFFFF"))
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        gradient = QLinearGradient(0, 0, 0, height)
        gradient.setColorAt(0.0, QColor(NAVY_TOP))
        gradient.setColorAt(1.0, QColor(NAVY_BOTTOM))
        painter.fillRect(QRect(0, 0, PANEL_WIDTH, height), gradient)
        painter.fillRect(QRect(PANEL_WIDTH - STRIPE_WIDTH, 0, STRIPE_WIDTH, height), QColor(AMBER))

        # Una tarjeta blanca redondeada da contraste al icono sobre el azul marino.
        card = QRect(19, 83, 126, 126)
        path = QPainterPath()
        path.addRoundedRect(QRectF(card), 22, 22)
        painter.fillPath(path, QColor("#FFFFFF"))
        painter.drawImage(QRect(30, 94, 104, 104), _smooth_icon(icon_path, 104))
    finally:
        painter.end()
    _save_bmp(image, target)


def _rtf_escape(line: str) -> str:
    """Escapa los caracteres con significado en RTF y los no ASCII."""
    out: list[str] = []
    for char in line:
        code = ord(char)
        if char in "\\{}":
            out.append("\\" + char)
        elif code < 32:
            out.append(" ")
        elif code < 128:
            out.append(char)
        else:
            out.append(f"\\u{code}?")
    return "".join(out)


def license_rtf(text: str) -> str:
    """Convierte LICENSE en el RTF que muestra la pagina de licencia del MSI."""
    lines = "\n".join(_rtf_escape(line) for line in text.splitlines())
    return (
        "{\\rtf1\\ansi\\ansicpg1252\\deff0"
        "{\\fonttbl{\\f0\\fswiss Segoe UI;}{\\f1\\fmodern Consolas;}}"
        "\\viewkind4\\uc1\\pard\\f0\\fs18"
        "\\b LucioTech Service Manager - Licencia GPLv3\\b0\\par\\par"
        f"\\f1\\fs16{lines}\\par"
        "}"
    )


def write_license_rtf(license_path: Path, target: Path) -> None:
    text = license_path.read_text(encoding="utf-8")
    if "GNU GENERAL PUBLIC LICENSE" not in text.upper():
        raise RuntimeError(f"{license_path} no parece la GPLv3")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(license_rtf(text), encoding="ascii")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--icon", type=Path, default=ICON)
    parser.add_argument("--license", type=Path, default=LICENSE)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    create_banner(args.icon, args.out / "installer-banner.bmp")
    create_dialog(args.icon, args.out / "installer-dialog.bmp")
    write_license_rtf(args.license, args.out / "license-gpl3.rtf")
    print(f"Arte del instalador en {args.out}")


if __name__ == "__main__":
    main()
