"""Pantalla de Configuración (§5.8): taller, documentos y textos legales.

Aquí se editan **todos** los términos y condiciones y la garantía. Se guardan en la tabla
`configuracion` y los documentos de §13.1 los leen al imprimir, así que un cambio alcanza a
todos los papeles sin tocar el código ni reimprimir con una plantilla vieja.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QSettings, Qt, QTimer
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from luciotech.config import (
    DEFAULT_LANGUAGE,
    MAX_PAGE_MARGIN_MM,
    MAX_PHOTO_MAX_SIDE,
    MAX_PHOTO_QUALITY,
    MAX_UI_FONT_SIZE,
    MIN_PAGE_MARGIN_MM,
    MIN_PHOTO_MAX_SIDE,
    MIN_PHOTO_QUALITY,
    MIN_UI_FONT_SIZE,
    PAPER_SIZES,
)
from luciotech.services.predefined_text_service import (
    default_predefined_texts,
    predefined_texts,
    save_predefined_texts,
)
from luciotech.services.settings_service import (
    backup_directory,
    budget_validity_days,
    default_service_terms,
    default_warranty_terms,
    language,
    equipment_types,
    logo_path,
    order_number_format,
    order_number_prefix,
    page_margin_mm,
    paper_size,
    photo_compression,
    retention_months,
    service_terms,
    set_backup_directory,
    set_budget_validity_days,
    set_equipment_types,
    set_language,
    set_logo_path,
    set_order_number_format,
    set_order_number_prefix,
    set_page_margin_mm,
    set_paper_size,
    set_photo_compression,
    set_retention_months,
    set_service_terms,
    set_tax_settings,
    set_warranty_days,
    set_warranty_terms,
    set_workshop_details,
    tax_settings,
    set_ui_font_size,
    ui_font_size,
    warranty_days,
    warranty_terms,
    workshop_address,
    workshop_email,
    workshop_name,
    workshop_phone,
)
from luciotech.services.order_number_service import peek_next_order_number
from luciotech.ui.accessibility import install_dialog_shortcuts
from luciotech.ui.labels import equipment_type_label, equipment_type_value
from luciotech.ui.translations import available_languages
from luciotech.ui.update_check import SETTINGS_CHECK_ON_STARTUP, check_on_startup_enabled

ERROR_STYLE = "color: #b00020;"
TAB_TALLER = "Workshop"
TAB_DOCUMENTOS = "Documents"
TAB_NUMERACION = "Order numbers"
TAB_FOTOGRAFIAS = "Photographs"
TAB_LEGAL = "Terms and warranty"
TAB_TEXTOS = "Predefined texts"
TAB_ACCESIBILIDAD = "Accessibility"


class SettingsDialog(QDialog):
    """Edita la configuración de negocio; solo escribe al pulsar Guardar."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        self._language_changed = False
        self._saved_language = DEFAULT_LANGUAGE
        self.setWindowTitle(self.tr("Settings"))
        self.setMinimumSize(720, 580)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._workshop_tab(), self.tr(TAB_TALLER))
        self._tabs.addTab(self._documents_tab(), self.tr(TAB_DOCUMENTOS))
        self._tabs.addTab(self._numbering_tab(), self.tr(TAB_NUMERACION))
        self._tabs.addTab(self._photographs_tab(), self.tr(TAB_FOTOGRAFIAS))
        self._tabs.addTab(self._legal_tab(), self.tr(TAB_LEGAL))
        self._tabs.addTab(self._predefined_texts_tab(), self.tr(TAB_TEXTOS))
        self._tabs.addTab(self._accessibility_tab(), self.tr(TAB_ACCESIBILIDAD))

        self._message = QLabel()
        self._message.setWordWrap(True)
        self._message.setStyleSheet(ERROR_STYLE)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self._buttons.accepted.connect(self._save)
        self._buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self._tabs)
        layout.addWidget(self._message)
        layout.addWidget(self._buttons)
        install_dialog_shortcuts(self, self._save)

        self._load()

    def _workshop_tab(self) -> QWidget:
        self._name = QLineEdit()
        self._phone = QLineEdit()
        self._email = QLineEdit()
        self._address = QLineEdit()
        self._tax_percent = QDoubleSpinBox()
        self._tax_percent.setRange(0, 100)
        self._tax_percent.setDecimals(2)
        self._tax_percent.setSuffix(" %")
        self._tax_enabled = QCheckBox(self.tr("Tax enabled"))
        self._language = QComboBox()
        for code, name in available_languages().items():
            self._language.addItem(name, code)

        # El logo se copia a la carpeta de datos al guardar, no al elegirlo: así Cancelar
        # deja la configuración como estaba.
        self._logo = QLineEdit()
        self._logo.setReadOnly(True)
        self._logo.setPlaceholderText(self.tr("No logo"))
        self._logo_changed = False
        self._logo_pending: Path | None = None
        choose_logo = QPushButton(self.tr("Choose…"))
        choose_logo.clicked.connect(self._choose_logo)
        remove_logo = QPushButton(self.tr("Remove"))
        remove_logo.clicked.connect(self._remove_logo)
        logo_row = QHBoxLayout()
        logo_row.addWidget(self._logo, 1)
        logo_row.addWidget(choose_logo)
        logo_row.addWidget(remove_logo)

        self._check_updates = QCheckBox(
            self.tr("Check for updates when the application starts")
        )

        self._backup_folder = QLineEdit()
        choose_backup = QPushButton(self.tr("Choose…"))
        choose_backup.clicked.connect(self._choose_backup_folder)
        backup_row = QHBoxLayout()
        backup_row.addWidget(self._backup_folder, 1)
        backup_row.addWidget(choose_backup)

        form = QFormLayout()
        form.addRow(self.tr("Workshop name"), self._name)
        form.addRow(self.tr("Phone"), self._phone)
        form.addRow(self.tr("Email"), self._email)
        form.addRow(self.tr("Address"), self._address)
        form.addRow(self.tr("Workshop logo"), logo_row)
        form.addRow(self.tr("Tax percentage"), self._tax_percent)
        form.addRow("", self._tax_enabled)
        form.addRow(self.tr("Language"), self._language)
        form.addRow("", self._check_updates)
        form.addRow(self.tr("Backup folder"), backup_row)

        note = QLabel(
            self.tr(
                "These details appear in the header of every document. Workshop prices "
                "already include tax, so tax starts disabled. The logo must be a PNG, JPEG, "
                "WebP or BMP image."
            )
        )
        note.setWordWrap(True)
        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addStretch(1)
        return _tab(layout)

    def _choose_logo(self) -> None:
        chosen, _filter = QFileDialog.getOpenFileName(
            self,
            self.tr("Choose the workshop logo"),
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if not chosen:
            return
        self._logo_pending = Path(chosen)
        self._logo_changed = True
        self._logo.setText(chosen)

    def _remove_logo(self) -> None:
        self._logo_pending = None
        self._logo_changed = True
        self._logo.clear()

    def _choose_backup_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            self.tr("Choose the backup folder"),
            self._backup_folder.text(),
        )
        if chosen:
            self._backup_folder.setText(chosen)

    def _documents_tab(self) -> QWidget:
        self._paper = QComboBox()
        for name in PAPER_SIZES:
            self._paper.addItem(name, name)
        self._margin = QSpinBox()
        self._margin.setRange(MIN_PAGE_MARGIN_MM, MAX_PAGE_MARGIN_MM)
        self._margin.setSuffix(" mm")
        self._budget_days = QSpinBox()
        self._budget_days.setRange(1, 365)
        self._budget_days.setSuffix(self.tr(" days"))
        self._retention = QSpinBox()
        self._retention.setRange(1, 120)
        self._retention.setSuffix(self.tr(" months"))
        self._equipment_types = QPlainTextEdit()
        self._equipment_types.setMaximumHeight(110)

        form = QFormLayout()
        form.addRow(self.tr("Paper size"), self._paper)
        form.addRow(self.tr("Page margins"), self._margin)
        form.addRow(self.tr("Budget validity"), self._budget_days)
        form.addRow(self.tr("Deadline to collect equipment"), self._retention)
        form.addRow(self.tr("Equipment types (one per line)"), self._equipment_types)

        note = QLabel(
            self.tr(
                "The collection deadline replaces the {meses} placeholder in the terms and "
                "conditions. If the type list is left empty, the default values return."
            )
        )
        note.setWordWrap(True)
        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addStretch(1)
        return _tab(layout)

    def _numbering_tab(self) -> QWidget:
        """Prefijo y plantilla del número de orden, con vista previa del siguiente (§5.3)."""
        self._order_prefix = QLineEdit()
        self._order_format = QLineEdit()
        self._number_preview = QLabel()
        self._number_preview.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._number_preview_timer = QTimer(self)
        self._number_preview_timer.setSingleShot(True)
        self._number_preview_timer.setInterval(200)
        self._number_preview_timer.timeout.connect(self._refresh_number_preview)
        self._order_prefix.textChanged.connect(self._schedule_number_preview)
        self._order_format.textChanged.connect(self._schedule_number_preview)

        form = QFormLayout()
        form.addRow(self.tr("Prefix"), self._order_prefix)
        form.addRow(self.tr("Format"), self._order_format)
        form.addRow(self.tr("Next order number"), self._number_preview)

        hint = QLabel(
            self.tr(
                "Placeholders: {prefix} is the prefix, {year} the year of receipt and "
                "{number} the counter for that year. Use {number:06d} to pad it with "
                "zeros. Changing the format does not rename orders that already exist."
            )
        )
        hint.setWordWrap(True)
        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addWidget(hint)
        layout.addStretch(1)
        return _tab(layout)

    def _photographs_tab(self) -> QWidget:
        """Compresión opcional al importar fotografías (§7.4)."""
        self._photo_compress = QCheckBox(
            self.tr("Compress photographs when importing them")
        )
        self._photo_max_side = QSpinBox()
        self._photo_max_side.setRange(MIN_PHOTO_MAX_SIDE, MAX_PHOTO_MAX_SIDE)
        self._photo_max_side.setSingleStep(160)
        self._photo_max_side.setSuffix(self.tr(" px"))
        self._photo_quality = QSpinBox()
        self._photo_quality.setRange(MIN_PHOTO_QUALITY, MAX_PHOTO_QUALITY)
        self._photo_quality.setSuffix(" %")
        self._photo_compress.toggled.connect(self._sync_photo_controls)

        form = QFormLayout()
        form.addRow("", self._photo_compress)
        form.addRow(self.tr("Longest side"), self._photo_max_side)
        form.addRow(self.tr("JPEG quality"), self._photo_quality)

        note = QLabel(
            self.tr(
                "Compression only applies to photographs imported from now on; the ones "
                "already attached keep their original file. It is off by default."
            )
        )
        note.setWordWrap(True)
        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addStretch(1)
        return _tab(layout)

    def _sync_photo_controls(self) -> None:
        enabled = self._photo_compress.isChecked()
        self._photo_max_side.setEnabled(enabled)
        self._photo_quality.setEnabled(enabled)

    def _schedule_number_preview(self) -> None:
        self._number_preview_timer.start()

    def _refresh_number_preview(self) -> None:
        """Muestra el número que saldría con lo que hay escrito ahora mismo."""
        prefix = self._order_prefix.text()
        template = self._order_format.text()
        try:
            with self._session_factory() as session:
                number = peek_next_order_number(
                    session, datetime.now().year, prefix=prefix, template=template
                )
        except (ValueError, SQLAlchemyError) as exc:
            self._number_preview.setText(
                self.tr("Invalid format: %1").replace("%1", str(exc))
            )
            self._number_preview.setStyleSheet(ERROR_STYLE)
            return
        self._number_preview.setText(number)
        self._number_preview.setStyleSheet("")

    def _legal_tab(self) -> QWidget:
        self._warranty_days = QSpinBox()
        self._warranty_days.setRange(0, 3650)
        self._warranty_days.setSuffix(self.tr(" days"))

        self._service_terms = QPlainTextEdit()
        self._service_terms.setMinimumHeight(150)
        self._warranty_terms = QPlainTextEdit()
        self._warranty_terms.setMinimumHeight(150)

        self._reset_terms = QPushButton(self.tr("Restore default text"))
        self._reset_terms.clicked.connect(self._restore_service_terms)
        self._reset_warranty = QPushButton(self.tr("Restore default text"))
        self._reset_warranty.clicked.connect(self._restore_warranty_terms)

        days_form = QFormLayout()
        days_form.addRow(
            self.tr("Warranty days (new orders and orders without their own warranty)"),
            self._warranty_days,
        )

        terms_hint = QLabel(
            self.tr(
                "Terms and conditions: printed on the four documents handed to the customer. "
                "The {meses} placeholder is replaced by the deadline from Documents."
            )
        )
        warranty_hint = QLabel(
            self.tr(
                "Warranty conditions: same documents, placeholders {dias}, {orden} and "
                "{meses}. Leaving the text empty removes the section."
            )
        )
        note = QLabel(
            self.tr(
                "An order with its own days keeps its warranty; one without uses the value "
                "here. Setting 0 days removes the warranty from every document."
            )
        )
        for label in (terms_hint, warranty_hint, note):
            label.setWordWrap(True)

        layout = QVBoxLayout()
        layout.addLayout(days_form)
        layout.addWidget(terms_hint)
        layout.addLayout(_with_button(self._service_terms, self._reset_terms))
        layout.addWidget(warranty_hint)
        layout.addLayout(_with_button(self._warranty_terms, self._reset_warranty))
        layout.addWidget(note)
        return _tab(layout)

    def _accessibility_tab(self) -> QWidget:
        """Tamaño de letra de toda la interfaz (§22)."""
        self._font_size = QSpinBox()
        self._font_size.setRange(MIN_UI_FONT_SIZE, MAX_UI_FONT_SIZE)
        self._font_size.setSpecialValueText(self.tr("System default"))
        self._font_size.setSuffix(self.tr(" pt"))
        self._font_size.setToolTip(
            self.tr("0 uses the font configured in the operating system")
        )
        hint = QLabel(
            self.tr(
                "A larger font makes labels and tables easier to read. "
                "The change applies as soon as you save."
            )
        )
        hint.setWordWrap(True)
        form = QFormLayout()
        form.addRow(self.tr("Interface font size"), self._font_size)
        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addWidget(hint)
        layout.addStretch(1)
        return _tab(layout)

    def _predefined_texts_tab(self) -> QWidget:
        """Frases que el técnico puede insertar en diagnóstico, trabajo y recomendaciones."""
        self._predefined = QPlainTextEdit()
        self._predefined.setMinimumHeight(220)
        self._reset_predefined = QPushButton(self.tr("Restore default text"))
        self._reset_predefined.clicked.connect(self._restore_predefined_texts)

        hint = QLabel(
            self.tr(
                "One phrase per line. They appear in the text editor toolbar of every order. "
                "Keep at least one phrase."
            )
        )
        hint.setWordWrap(True)

        layout = QVBoxLayout()
        layout.addWidget(hint)
        layout.addLayout(_with_button(self._predefined, self._reset_predefined))
        layout.addStretch(1)
        return _tab(layout)

    def _load(self) -> None:
        """Trae a la pantalla lo que hay guardado; lo que falta sale de `config.py`."""
        try:
            with self._session_factory() as session:
                tax = tax_settings(session)
                self._name.setText(workshop_name(session))
                self._phone.setText(workshop_phone(session))
                self._email.setText(workshop_email(session))
                self._address.setText(workshop_address(session))
                saved_logo = logo_path(session)
                self._logo_pending = None
                self._logo_changed = False
                self._logo.setText(str(saved_logo) if saved_logo else "")
                self._backup_folder.setText(str(backup_directory(session)))
                self._check_updates.setChecked(check_on_startup_enabled(QSettings()))
                self._tax_percent.setValue(float(tax.percent))
                self._tax_enabled.setChecked(tax.enabled)
                index = self._paper.findData(paper_size(session))
                self._paper.setCurrentIndex(max(index, 0))
                self._margin.setValue(page_margin_mm(session))
                self._budget_days.setValue(budget_validity_days(session))
                self._retention.setValue(retention_months(session))
                self._equipment_types.setPlainText(
                    "\n".join(equipment_type_label(tipo) for tipo in equipment_types(session))
                )
                self._warranty_days.setValue(warranty_days(session))
                self._service_terms.setPlainText(service_terms(session))
                self._warranty_terms.setPlainText(warranty_terms(session))
                self._predefined.setPlainText("\n".join(predefined_texts(session)))
                self._order_prefix.setText(order_number_prefix(session))
                self._order_format.setText(order_number_format(session))
                compression = photo_compression(session)
                self._photo_compress.setChecked(compression.enabled)
                self._photo_max_side.setValue(compression.max_side)
                self._photo_quality.setValue(compression.quality)
                self._sync_photo_controls()
                self._refresh_number_preview()
                self._saved_language = language(session)
                self._font_size.setValue(ui_font_size(session))
                index = self._language.findData(self._saved_language)
                if index >= 0:
                    self._language.setCurrentIndex(index)
        except (ValueError, SQLAlchemyError) as exc:
            self._message.setText(
                self.tr("The settings could not be read: %1").replace("%1", str(exc))
            )

    def _save(self) -> None:
        try:
            with self._session_factory() as session:
                set_workshop_details(
                    session,
                    name=self._name.text(),
                    phone=self._phone.text(),
                    email=self._email.text(),
                    address=self._address.text(),
                )
                if self._logo_changed:
                    set_logo_path(session, self._logo_pending)
                set_backup_directory(session, self._backup_folder.text())
                set_tax_settings(
                    session,
                    Decimal(str(self._tax_percent.value())),
                    self._tax_enabled.isChecked(),
                )
                set_paper_size(session, self._paper.currentData())
                set_page_margin_mm(session, self._margin.value())
                set_budget_validity_days(session, self._budget_days.value())
                set_retention_months(session, self._retention.value())
                set_equipment_types(
                    session,
                    "\n".join(
                        equipment_type_value(line)
                        for line in self._equipment_types.toPlainText().splitlines()
                    ),
                )
                set_warranty_days(session, self._warranty_days.value())
                set_service_terms(session, self._service_terms.toPlainText())
                set_warranty_terms(session, self._warranty_terms.toPlainText())
                save_predefined_texts(
                    session, self._predefined.toPlainText().splitlines()
                )
                # El prefijo va primero: la plantilla se valida contra él.
                set_order_number_prefix(session, self._order_prefix.text())
                set_order_number_format(session, self._order_format.text())
                set_photo_compression(
                    session,
                    enabled=self._photo_compress.isChecked(),
                    max_side=self._photo_max_side.value(),
                    quality=self._photo_quality.value(),
                )
                set_language(session, self._language.currentData())
                set_ui_font_size(session, self._font_size.value())
                QSettings().setValue(
                    SETTINGS_CHECK_ON_STARTUP, self._check_updates.isChecked()
                )
                session.commit()
        except (ValueError, SQLAlchemyError) as exc:
            self._message.setText(
                self.tr("The settings could not be saved: %1").replace("%1", str(exc))
            )
            return
        self._language_changed = self._language.currentData() != self._saved_language
        if self._language_changed:
            QMessageBox.information(
                self,
                self.windowTitle(),
                self.tr("The language takes effect the next time the application starts."),
            )
        self.accept()

    def _restore_service_terms(self) -> None:
        self._service_terms.setPlainText(default_service_terms())

    def _restore_warranty_terms(self) -> None:
        self._warranty_terms.setPlainText(default_warranty_terms())

    def _restore_predefined_texts(self) -> None:
        self._predefined.setPlainText("\n".join(default_predefined_texts()))


def _tab(layout: QVBoxLayout) -> QWidget:
    widget = QWidget()
    widget.setLayout(layout)
    return widget


def _with_button(editor: QPlainTextEdit, button: QPushButton) -> QHBoxLayout:
    """El editor de texto legal con su botón de restablecer a la derecha."""
    row = QHBoxLayout()
    row.addWidget(editor, 1)
    row.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
    return row


def _catalog() -> None:
    """Mantiene los nombres de las pestañas en el catálogo; no se ejecuta nunca.

    Las pestañas se crean con `self.tr(TAB_...)`, y pylupdate6 no puede extraer un texto
    que llega por variable: sin estas llamadas literales, los títulos se quedaban en inglés.
    """
    QCoreApplication.translate("SettingsDialog", "Workshop")
    QCoreApplication.translate("SettingsDialog", "Documents")
    QCoreApplication.translate("SettingsDialog", "Order numbers")
    QCoreApplication.translate("SettingsDialog", "Photographs")
    QCoreApplication.translate("SettingsDialog", "Terms and warranty")
    QCoreApplication.translate("SettingsDialog", "Predefined texts")
