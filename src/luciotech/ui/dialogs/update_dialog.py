"""Aviso de nueva versión con las notas de la release (§16)."""

from __future__ import annotations

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from luciotech.services.update_service import ReleaseInfo


class UpdateDialog(QDialog):
    """Muestra la versión instalada, la publicada y las notas de la release."""

    def __init__(
        self,
        current_version: str,
        release: ReleaseInfo,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._release = release
        self.setWindowTitle(self.tr("Update available"))
        self.setMinimumSize(620, 460)

        title = QLabel(self.tr("A new version is available: %1").replace("%1", release.tag))
        font = title.font()
        font.setPointSize(font.pointSize() + 2)
        font.setBold(True)
        title.setFont(font)
        subtitle = QLabel(
            self.tr("You are using version %1.").replace("%1", current_version)
        )

        self._notes = QTextBrowser()
        self._notes.setOpenExternalLinks(False)
        if release.notes.strip():
            self._notes.setMarkdown(release.notes)
        else:
            self._notes.setPlainText(self.tr("This release has no notes."))

        open_button = QPushButton(self.tr("Open release page"))
        open_button.clicked.connect(self._open_release_page)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.addButton(open_button, QDialogButtonBox.ButtonRole.ActionRole)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self._notes, 1)
        layout.addWidget(buttons)

    def notes_text(self) -> str:
        return self._notes.toPlainText()

    def _open_release_page(self) -> None:
        QDesktopServices.openUrl(QUrl(self._release.url))
