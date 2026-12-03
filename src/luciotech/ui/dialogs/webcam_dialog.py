"""Captura opcional de fotografías con la cámara web (§5.4).

QtMultimedia viene con PyQt6, pero un equipo puede no tener cámara o Qt puede no haber
compilado el soporte. En ese caso el diálogo lo dice y devuelve `None`: el botón de
cámara no impide importar imágenes desde archivo, portapapeles o arrastrar y soltar.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QEventLoop, QTimer
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

# QtMultimedia necesita bibliotecas del sistema (libpulse en Linux) que no están en todas
# las instalaciones. Se importa con try/except para que el módulo se pueda cargar igual y el
# diálogo avise de que no hay cámara, en vez de tumbar la aplicación o la suite de pruebas.
try:
    from PyQt6.QtMultimedia import (
        QCamera,
        QImageCapture,
        QMediaCaptureSession,
        QMediaDevices,
    )
    from PyQt6.QtMultimediaWidgets import QVideoWidget
except ImportError:  # pragma: no cover - depende del sistema
    QCamera = None
    QImageCapture = None
    QMediaCaptureSession = None
    QMediaDevices = None
    QVideoWidget = None


def capture_image(image: QImage) -> Path | None:
    """Guarda una imagen capturada en un archivo temporal con nombre único."""
    if image.isNull():
        return None
    folder = Path(tempfile.mkdtemp(prefix="luciotech-webcam-"))
    target = folder / "capture.jpg"
    return target if image.save(str(target), "JPEG") else None


class WebcamDialog(QDialog):
    """Elige la cámara, muestra la vista previa y devuelve la foto capturada."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Camera"))
        self._devices = (
            list(QMediaDevices.videoInputs()) if QMediaDevices is not None else []
        )
        self._camera: QCamera | None = None
        self._session: QMediaCaptureSession | None = None
        self._image_capture: QImageCapture | None = None
        self.captured_path: Path | None = None

        layout = QVBoxLayout(self)
        self._selector = QComboBox()
        for device in self._devices:
            self._selector.addItem(device.description(), device)
        layout.addWidget(self._selector)

        if self._devices:
            self._preview = QVideoWidget()
            self._preview.setMinimumSize(480, 320)
            layout.addWidget(self._preview, 1)
            self._session = QMediaCaptureSession()
            self._image_capture = QImageCapture(self)
            self._session.setImageCapture(self._image_capture)
            self._session.setVideoOutput(self._preview)
        else:
            message = QLabel(
                QCoreApplication.translate("LucioTech", "No camera was found on this computer.")
            )
            message.setWordWrap(True)
            layout.addWidget(message)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setEnabled(bool(self._devices))
            ok.setText(self.tr("Capture"))
        self._buttons.accepted.connect(self._capture)
        self._buttons.rejected.connect(self.reject)
        layout.addWidget(self._buttons)

    def showEvent(self, event) -> None:  # noqa: N802 - nombre de Qt
        super().showEvent(event)
        if not self._devices or self._camera is not None or self._session is None:
            return
        self._camera = QCamera(self._selector.currentData(), self)
        self._session.setCamera(self._camera)
        self._camera.start()

    def closeEvent(self, event) -> None:  # noqa: N802 - nombre de Qt
        if self._camera is not None:
            self._camera.stop()
        super().closeEvent(event)

    def _capture(self) -> None:
        """Toma la foto y la guarda; sin cámara no hace nada."""
        if self._image_capture is None:
            return
        loop = QEventLoop()
        captured: list[QImage] = []

        def on_captured(_id: int, image: QImage) -> None:
            captured.append(image)
            loop.quit()

        self._image_capture.imageCaptured.connect(on_captured)
        self._image_capture.capture()
        if not captured:
            # Si la cámara no llega a emitir la imagen, el diálogo no debe quedarse
            # esperando para siempre: se cierra solo y no se importa nada.
            QTimer.singleShot(10_000, loop.quit)
            loop.exec()
        self._image_capture.imageCaptured.disconnect(on_captured)
        if captured:
            self.captured_path = capture_image(captured[0])
        if self.captured_path is not None:
            self.accept()
