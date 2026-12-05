"""Diálogo de respaldos: crear, listar, restaurar y ajustar la copia automática (§15)."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from luciotech.services.backup_service import (
    BackupError,
    BackupInfo,
    create_backup,
    list_backups,
    restore_backup,
)
from luciotech.services.settings_service import (
    backup_days,
    backups_to_keep,
    set_backup_days,
    set_backups_to_keep,
)
from luciotech.ui.formatting import format_datetime
from luciotech.utils.paths import backups_dir


def human_size(size: int) -> str:
    """Tamaño legible: 850 B, 12.4 KB, 3.1 MB."""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


class BackupDialog(QDialog):
    """Lista los respaldos de la carpeta, permite crear uno nuevo y restaurar."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        parent: QWidget | None = None,
        directory: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        self._directory = Path(directory) if directory is not None else backups_dir()
        self._backups: list[BackupInfo] = []
        self.restored = False
        self.setWindowTitle(self.tr("Backups"))
        self.setMinimumSize(720, 460)

        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(
            [self.tr("Date"), self.tr("Size"), self.tr("File")]
        )
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.verticalHeader().setVisible(False)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)

        create_button = QPushButton(self.tr("Create backup…"))
        create_button.clicked.connect(self._create)
        restore_button = QPushButton(self.tr("Restore…"))
        restore_button.clicked.connect(self._restore)
        open_button = QPushButton(self.tr("Open folder"))
        open_button.clicked.connect(self._open_folder)

        buttons_row = QHBoxLayout()
        buttons_row.addWidget(create_button)
        buttons_row.addWidget(restore_button)
        buttons_row.addWidget(open_button)
        buttons_row.addStretch(1)

        with self._session_factory() as session:
            days = backup_days(session)
            keep = backups_to_keep(session)
        self._days = QSpinBox()
        self._days.setRange(0, 365)
        self._days.setValue(days)
        self._days.setSuffix(self.tr(" days"))
        self._days.valueChanged.connect(self._save_settings)
        self._keep = QSpinBox()
        self._keep.setRange(1, 100)
        self._keep.setValue(keep)
        self._keep.valueChanged.connect(self._save_settings)

        settings_group = QGroupBox(self.tr("Automatic backup"))
        settings_form = QFormLayout(settings_group)
        settings_form.addRow(self.tr("Make a backup every"), self._days)
        settings_form.addRow(self.tr("Backups to keep"), self._keep)

        note = QLabel(
            self.tr(
                "A backup includes the database, the photographs and the encryption key. "
                "Keep it somewhere safe: it contains customer data."
            )
        )
        note.setWordWrap(True)

        close_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self._table, 1)
        layout.addLayout(buttons_row)
        layout.addWidget(settings_group)
        layout.addWidget(note)
        layout.addWidget(close_buttons)

        self.refresh()

    # API para las pruebas

    def row_count(self) -> int:
        return self._table.rowCount()

    def cell_text(self, row: int, column: int) -> str:
        item = self._table.item(row, column)
        return item.text() if item is not None else ""

    def select_row(self, row: int) -> None:
        self._table.selectRow(row)

    # Comportamiento

    def refresh(self) -> None:
        self._backups = list_backups(self._directory)
        self._table.setRowCount(len(self._backups))
        for row, info in enumerate(self._backups):
            self._table.setItem(row, 0, QTableWidgetItem(format_datetime(info.created)))
            self._table.setItem(row, 1, QTableWidgetItem(human_size(info.size)))
            self._table.setItem(row, 2, QTableWidgetItem(info.name))

    def _save_settings(self) -> None:
        with self._session_factory() as session:
            set_backup_days(session, self._days.value())
            set_backups_to_keep(session, self._keep.value())
            session.commit()

    def _create(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, self.tr("Choose the folder for the backup"), str(self._directory)
        )
        if not chosen:
            return
        try:
            info = create_backup(Path(chosen))
        except (BackupError, OSError):
            QMessageBox.critical(
                self, self.windowTitle(), self.tr("The backup could not be created.")
            )
            return
        self.refresh()
        QMessageBox.information(
            self,
            self.windowTitle(),
            self.tr("Backup created: %1").replace("%1", info.name),
        )

    def _selected(self) -> BackupInfo | None:
        row = self._table.currentRow()
        if 0 <= row < len(self._backups):
            return self._backups[row]
        return None

    def _restore(self) -> None:
        info = self._selected()
        if info is None:
            QMessageBox.information(
                self, self.windowTitle(), self.tr("Select a backup first.")
            )
            return
        answer = QMessageBox.warning(
            self,
            self.windowTitle(),
            self.tr(
                "Restoring replaces the current database and photographs with the ones in "
                "the backup. A backup of the current state will be created first.\n\n"
                "Do you want to continue?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            restore_backup(
                info.path, engine=self._engine(), pre_restore_dir=self._directory
            )
        except (BackupError, OSError) as exc:
            QMessageBox.critical(
                self,
                self.windowTitle(),
                self.tr("The backup could not be restored: %1").replace("%1", str(exc)),
            )
            return
        self.restored = True
        QMessageBox.information(
            self,
            self.windowTitle(),
            self.tr("Backup restored. The application will close so it can reopen the data."),
        )
        self.accept()

    def _engine(self) -> Engine | None:
        bind = self._session_factory.kw.get("bind")
        return bind if isinstance(bind, Engine) else None

    def _open_folder(self) -> None:
        target = self._directory
        target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
