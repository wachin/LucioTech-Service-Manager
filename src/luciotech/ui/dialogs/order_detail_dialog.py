"""Detalle de una orden: resumen, trabajo del técnico, dinero e historial (§9).

El diálogo se lee de izquierda a derecha en cuatro pestañas, no en las nueve del borrador de
§9: **Resumen** (siguiente paso, ficha de la orden, cliente y equipo), **Trabajo**
(diagnóstico, reparación, recomendaciones y fotografías), **Dinero** (presupuesto y pagos) e
**Historial** (cambios de estado y notas, con el alto entero de la ventana). Nueve pestañas del
mismo peso obligaban a buscar cada cosa en una fila de botones; con cuatro áreas la pregunta
«¿dónde está esto?» se contesta sola.

El cobro no vive aquí: los pagos se registran en la pestaña «Dinero», que es el único sitio
donde se mueve el dinero de la orden (§5.7).
"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QCoreApplication, Qt, QTimer
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from luciotech.database.enums import OrderState
from luciotech.database.models import ServiceOrder
from luciotech.utils.paths import attachments_dir
from luciotech.services.order_detail_service import (
    PaymentValidationError,
    add_note,
    mark_delivered,
    order_timeline,
)
from luciotech.services.order_service import soft_delete_order
from luciotech.services.order_view_service import (
    CustomerView,
    EquipmentView,
    customer_view,
    equipment_view,
)
from luciotech.services.clinical_text_service import (
    ClinicalTexts,
    get_clinical_texts,
    save_clinical_texts,
)
from luciotech.services.predefined_text_service import predefined_texts
from luciotech.services.settings_service import tax_settings
from luciotech.services.state_service import change_order_state
from luciotech.services.totals_service import OrderTotals, order_totals
from luciotech.ui.accessibility import install_dialog_shortcuts
from luciotech.ui.dialogs.budget_payments_tab import BudgetPaymentsTab
from luciotech.ui.dialogs.document_chooser_dialog import DocumentChooserDialog
from luciotech.ui.dialogs.photographs_tab import PhotographsTab
from luciotech.ui.documents import DocumentKind, document_label, print_order_document
from luciotech.ui.formatting import format_datetime, format_money
from luciotech.ui.labels import (
    accessories_label,
    equipment_type_label,
    event_title_label,
    history_detail_label,
    priority_label,
    state_label,
)
from luciotech.ui.order_actions import NextAction, next_action
from luciotech.ui.widgets.rich_text_editor import RichTextEditor
from luciotech.ui.validation_texts import error_text

HISTORY_COLUMNS = ("Date", "Type", "Detail", "User")
AUTOSAVE_DELAY_MS = 1500

# El diálogo se abre con el mayor tamaño cómodo de la pantalla: la pestaña de presupuesto tiene
# que enseñar el desglose completo sin recortarlo (§12).
PRIMARY_BUTTON_HEIGHT = 38
SCREEN_RATIO = 0.92
MAX_WIDTH = 1180
MAX_HEIGHT = 1000


class OrderDetailDialog(QDialog):
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        order_id: int,
        usuario: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        self._order_id = order_id
        self._usuario = usuario
        self.setWindowTitle(self.tr("Service order"))

        self._summary = QLabel()
        self._summary.setWordWrap(True)
        self._state_combo = QComboBox()
        for state in OrderState:
            self._state_combo.addItem(state_label(state.value), state.value)
        self._state_comment = QLineEdit()
        self._state_comment.setPlaceholderText(self.tr("Change comment (optional)"))
        change_button = QPushButton(self.tr("Change status"))
        change_button.clicked.connect(self._change_state)

        self._note_title = QLineEdit()
        self._note_title.setPlaceholderText(self.tr("Note title"))
        self._note_body = QLineEdit()
        self._note_body.setPlaceholderText(self.tr("Detail (optional)"))
        note_button = QPushButton(self.tr("Add note"))
        note_button.clicked.connect(self._add_note)

        self._history = QTableWidget(0, len(HISTORY_COLUMNS))
        self._history.setHorizontalHeaderLabels([self.tr(c) for c in HISTORY_COLUMNS])
        self._history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._history.verticalHeader().setVisible(False)
        # La pestaña es ancha: «Detalle» se lleva el espacio sobrante y las otras tres se ajustan
        # a su contenido, que si no «Cambio de estado» salía cortado.
        header = self._history.horizontalHeader()
        header.setStretchLastSection(False)
        for column in range(len(HISTORY_COLUMNS)):
            mode = (
                QHeaderView.ResizeMode.Stretch
                if HISTORY_COLUMNS[column] == "Detail"
                else QHeaderView.ResizeMode.ResizeToContents
            )
            header.setSectionResizeMode(column, mode)

        self._message = QLabel()
        self._message.setWordWrap(True)

        state_row = QHBoxLayout()
        state_row.addWidget(self._state_combo)
        state_row.addWidget(self._state_comment, 1)
        state_row.addWidget(change_button)

        note_row = QHBoxLayout()
        note_row.addWidget(self._note_title, 1)
        note_row.addWidget(self._note_body, 2)
        note_row.addWidget(note_button)

        actions = QGroupBox(self.tr("Actions"))
        actions_layout = QVBoxLayout(actions)
        actions_layout.addLayout(state_row)
        actions_layout.addLayout(note_row)

        self._next_action = next_action(OrderState.RECIBIDO)
        self._primary_button = QPushButton(_action_label(self._next_action))
        self._primary_button.setMinimumHeight(PRIMARY_BUTTON_HEIGHT)
        primary_font = self._primary_button.font()
        primary_font.setBold(True)
        self._primary_button.setFont(primary_font)
        self._primary_button.clicked.connect(self._run_primary)
        self._primary_hint = QLabel(_action_hint(self._next_action))
        self._primary_hint.setWordWrap(True)

        primary_box = QGroupBox(self.tr("Next step"))
        primary_layout = QVBoxLayout(primary_box)
        primary_layout.addWidget(self._primary_button)
        primary_layout.addWidget(self._primary_hint)

        self._customer_text = QLabel()
        self._customer_text.setWordWrap(True)
        self._equipment_text = QLabel()
        self._equipment_text.setWordWrap(True)
        self._toggle_password = QPushButton(self.tr("Show password"))
        self._toggle_password.setCheckable(True)
        self._toggle_password.toggled.connect(self._on_toggle_password)

        # Resumen: el siguiente paso y la ficha de la orden, con el cliente y el equipo, que
        # solo se consultan. Va en una sola página con scroll, por secciones.
        summary_tab = QWidget()
        summary_layout = QVBoxLayout(summary_tab)
        summary_layout.setContentsMargins(0, 0, 0, 0)
        summary_layout.addWidget(primary_box)
        summary_layout.addWidget(_section(self.tr("Order"), self._summary))
        summary_layout.addWidget(_section(self.tr("Customer"), self._customer_text))
        summary_layout.addWidget(
            _section(self.tr("Equipment"), self._equipment_text, self._toggle_password)
        )
        summary_layout.addStretch(1)

        with self._session_factory() as session:
            predefined = predefined_texts(session)
            order = session.get(ServiceOrder, self._order_id)
            order_number = order.numero_orden if order is not None else str(self._order_id)
        image_dir = attachments_dir() / order_number / "text"
        self._diagnosis = RichTextEditor(predefined=predefined, image_dir=image_dir)
        self._recommendations = RichTextEditor(predefined=predefined, image_dir=image_dir)
        self._work_performed = RichTextEditor(predefined=predefined, image_dir=image_dir)

        # Trabajo: lo que escribe el técnico (diagnóstico, reparación y recomendaciones) más
        # las fotografías. Son cuatro superficies grandes, así que se turnan dentro de la
        # pestaña en vez de apilarse: ninguna se queda con un par de líneas visibles.
        self._work_tabs = QTabWidget()
        self._work_tabs.addTab(
            _editor_page(self.tr("Technical diagnosis"), self._diagnosis), self.tr("Diagnosis")
        )
        self._work_tabs.addTab(
            _editor_page(self.tr("Work performed"), self._work_performed), self.tr("Repair")
        )
        self._work_tabs.addTab(
            _editor_page(self.tr("Customer recommendations"), self._recommendations),
            self.tr("Recommendations"),
        )
        self._photos = PhotographsTab(session_factory)
        self._photos.set_order(self._order_id)
        self._work_tabs.addTab(self._photos, self.tr("Photographs"))

        self._budget_payments = BudgetPaymentsTab(session_factory, usuario=self._usuario)
        self._budget_payments.set_order(self._order_id)
        self._budget_payments.changed.connect(self.refresh)

        self._tabs = QTabWidget()
        self._tabs.addTab(_scrollable(summary_tab), self.tr("Summary"))
        self._tabs.addTab(self._work_tabs, self.tr("Work"))
        # El dinero no cabe entero en pantallas de 768 px de alto: sin scroll la ventana se
        # queda corta y Qt comprime las filas de totales hasta aplastar el campo del descuento.
        # Con la página desplazable, el desglose conserva su alto natural y se recorre.
        self._tabs.addTab(_scrollable(self._budget_payments), self.tr("Money"))
        # El historial va al lado del dinero y con el alto entero de la ventana: es lo que se
        # mira cuando se duda de un cobro, y en una sección del resumen se quedaba con cuatro
        # filas visibles y una barra de scroll dentro de otra.
        history_tab = QWidget()
        history_layout = QVBoxLayout(history_tab)
        history_layout.setContentsMargins(0, 0, 0, 0)
        history_layout.addWidget(self._history, 1)
        self._tabs.addTab(history_tab, self.tr("History"))

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)

        self._documents_button = QPushButton(self.tr("Documents…"))
        self._documents_button.setToolTip(
            self.tr("Print or save the order documents as PDF")
        )
        self._documents_button.clicked.connect(self._print_document)
        self._delete_button = QPushButton(self.tr("Delete order"))
        self._delete_button.clicked.connect(self._delete_order)

        save_texts_button = QPushButton(self.tr("Save texts"))
        save_texts_button.clicked.connect(self._save_clinical_texts)

        bottom_row = QHBoxLayout()
        bottom_row.addWidget(self._documents_button)
        bottom_row.addWidget(save_texts_button)
        bottom_row.addStretch(1)
        bottom_row.addWidget(self._delete_button)
        bottom_row.addWidget(buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(self._tabs, 1)
        layout.addWidget(actions)
        layout.addWidget(self._message)
        layout.addLayout(bottom_row)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.setInterval(AUTOSAVE_DELAY_MS)
        self._autosave_timer.timeout.connect(self._autosave_clinical_texts)
        self._saved_clinical_html: tuple[str, str, str] = ("", "", "")
        self._load_clinical_texts()
        for editor in self._clinical_editors():
            editor.editor.document().contentsChanged.connect(self._schedule_autosave)
        self.refresh()
        self._fit_to_screen()
        install_dialog_shortcuts(
            self, self._save_clinical_texts, self._print_document
        )

    def _fit_to_screen(self) -> None:
        """Abre el diálogo con el mayor tamaño cómodo de la pantalla.

        El tamaño mínimo lo fija el propio contenido (`SetMinimumSize`), así que la ventana no
        puede encogerse hasta recortar el panel de totales; aquí solo se decide con cuánto
        espacio se abre y se centra.
        """
        screen = self.screen() or QApplication.primaryScreen()
        needed = self.layout().minimumSize()
        self.setMinimumSize(needed)
        if screen is None:
            self.resize(max(MAX_WIDTH, needed.width()), max(MAX_HEIGHT, needed.height()))
            return
        available = screen.availableGeometry()
        width = max(min(MAX_WIDTH, int(available.width() * SCREEN_RATIO)), needed.width())
        height = max(min(MAX_HEIGHT, int(available.height() * SCREEN_RATIO)), needed.height())
        self.resize(width, height)
        self.move(
            available.x() + max(0, (available.width() - width) // 2),
            available.y() + max(0, (available.height() - height) // 2),
        )

    def refresh(self) -> None:
        with self._session_factory() as session:
            order = session.get(ServiceOrder, self._order_id)
            if order is None:
                self._message.setText(self.tr("The order no longer exists."))
                return
            self.setWindowTitle(f"{self.tr('Order')} {order.numero_orden}")
            self._summary.setText(
                _summary_html(order, order_totals(order, tax_settings(session)))
            )
            self._customer_text.setText(_customer_html(customer_view(session, order)))
            self._equipment_text.setText(
                _equipment_html(equipment_view(order), reveal=self._toggle_password.isChecked())
            )
            self._show_next_action(order.estado)
            index = self._state_combo.findData(order.estado)
            if index >= 0:
                self._state_combo.setCurrentIndex(index)
            self._delete_button.setEnabled(order.activo)
            self._fill_history(order)
        self._budget_payments.refresh()

    def _on_toggle_password(self, shown: bool) -> None:
        self._toggle_password.setText(
            self.tr("Hide password") if shown else self.tr("Show password")
        )
        self.refresh()

    def _clinical_editors(self) -> tuple[RichTextEditor, RichTextEditor, RichTextEditor]:
        return self._diagnosis, self._work_performed, self._recommendations

    def _current_clinical_html(self) -> tuple[str, str, str]:
        diagnosis, work, recommendations = self._clinical_editors()
        return diagnosis.html(), work.html(), recommendations.html()

    def _load_clinical_texts(self) -> None:
        """Carga los textos guardados. refresh() no los recarga, para no pisar lo que se escribe."""
        with self._session_factory() as session:
            order = session.get(ServiceOrder, self._order_id)
            if order is None:
                return
            texts = get_clinical_texts(order)
        self._diagnosis.set_html(texts.diagnostico_html)
        self._recommendations.set_html(texts.recomendaciones_html)
        self._work_performed.set_html(texts.trabajo_realizado_html)
        self._saved_clinical_html = self._current_clinical_html()

    def _schedule_autosave(self) -> None:
        self._autosave_timer.start()

    def _autosave_clinical_texts(self) -> None:
        self._persist_clinical_texts(show_message=False)

    def _save_clinical_texts(self) -> None:
        self._persist_clinical_texts(show_message=True)

    def _persist_clinical_texts(self, show_message: bool) -> bool:
        """Guarda los textos solo si cambiaron desde el último guardado. Devuelve True si quedaron guardados."""
        current = self._current_clinical_html()
        if current == self._saved_clinical_html:
            if show_message:
                self._message.setText(self.tr("Saved."))
            return True
        self._autosave_timer.stop()
        diagnosis, work, recommendations = current
        texts = ClinicalTexts(
            diagnostico_html=diagnosis,
            trabajo_realizado_html=work,
            recomendaciones_html=recommendations,
        )
        try:
            with self._session_factory() as session:
                order = session.get(ServiceOrder, self._order_id)
                if order is None:
                    raise ValueError(self.tr("The order no longer exists."))
                save_clinical_texts(session, order, texts)
                session.commit()
        except (SQLAlchemyError, ValueError) as exc:
            self._message.setText(
                self.tr("The texts could not be saved: %1").replace("%1", str(exc))
            )
            if not show_message:
                self._autosave_timer.start()
            return False
        self._saved_clinical_html = current
        self._message.setText(
            self.tr("Texts saved.") if show_message else self.tr("Changes saved automatically.")
        )
        self._refresh_history_only()
        return True

    def _refresh_history_only(self) -> None:
        with self._session_factory() as session:
            order = session.get(ServiceOrder, self._order_id)
            if order is not None:
                self._fill_history(order)

    def reject(self) -> None:
        """Al cerrar, guarda lo pendiente. Si no se puede guardar, pide confirmación antes de descartarlo."""
        if not self._persist_clinical_texts(show_message=False):
            answer = QMessageBox.question(
                self,
                self.windowTitle(),
                self.tr("The clinical texts could not be saved. Close anyway?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._autosave_timer.stop()
        super().reject()

    def _fill_history(self, order: ServiceOrder) -> None:
        entries = order_timeline(order)
        self._history.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            cells = [
                format_datetime(entry.fecha),
                event_title_label(entry.titulo),
                history_detail_label(entry.detalle),
                entry.usuario,
            ]
            for column, value in enumerate(cells):
                self._history.setItem(row, column, QTableWidgetItem(value))

    def _run(self, action: Callable[[Session, ServiceOrder], object]) -> bool:
        """Ejecuta una acción dentro de una sesión, la confirma y refresca la vista."""
        try:
            with self._session_factory() as session:
                order = session.get(ServiceOrder, self._order_id)
                if order is None:
                    raise ValueError(self.tr("The order no longer exists."))
                action(session, order)
                session.commit()
        except PaymentValidationError as exc:
            self._message.setText("\n".join(error_text(code) for code in exc.errors.values()))
            return False
        except ValueError as exc:
            self._message.setText(str(exc))
            return False
        except SQLAlchemyError:
            QMessageBox.critical(
                self, self.windowTitle(), self.tr("Could not save. Please try again.")
            )
            return False
        self._message.setText(self.tr("Saved."))
        self.refresh()
        return True

    def _change_state(self) -> None:
        nuevo = self._state_combo.currentData()
        if nuevo == OrderState.ENTREGADO.value:
            self._deliver()
            return
        comment = self._state_comment.text().strip() or None
        self._run(
            lambda session, order: change_order_state(
                session, order, nuevo, usuario=self._usuario, comentario=comment
            )
        )

    def _add_note(self) -> None:
        title = self._note_title.text()
        body = self._note_body.text()
        self._run(
            lambda session, order: add_note(
                session, order, titulo=title, descripcion=body, usuario=self._usuario
            )
        )

    def _show_next_action(self, state: str) -> None:
        """Pinta el siguiente paso que propone el estado de la orden (§9)."""
        self._next_action = next_action(state)
        self._primary_button.setText(_action_label(self._next_action))
        self._primary_hint.setText(_action_hint(self._next_action))
        self._primary_hint.setVisible(bool(self._next_action.hint))
        self._primary_button.setEnabled(self._next_action.available)

    def _run_primary(self) -> None:
        """Ejecuta el siguiente paso: cambia el estado y, si toca, abre el documento."""
        action: NextAction = self._next_action
        if not action.available:
            return
        if action.delivers:
            if not self._confirm_delivery():
                return
            if not self._run(
                lambda session, order: mark_delivered(session, order, usuario=self._usuario)
            ):
                return
        elif action.state is not None:
            if not self._run(
                lambda session, order: change_order_state(
                    session, order, action.state, usuario=self._usuario
                )
            ):
                return
        if action.document is not None:
            self._open_document(action.document)

    def _confirm_delivery(self) -> bool:
        answer = QMessageBox.question(
            self,
            self.windowTitle(),
            self.tr("Mark the order as delivered?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _deliver(self) -> None:
        if not self._confirm_delivery():
            return
        self._run(lambda session, order: mark_delivered(session, order, usuario=self._usuario))

    def _open_document(self, kind: DocumentKind) -> None:
        """Abre la vista previa del documento pedido y lo anota en el mensaje.

        El pie de cada hoja lleva el nombre del usuario que tiene la sesión abierta, para que
        el papel diga quién lo imprimió.
        """
        if print_order_document(
            self._session_factory, self._order_id, kind, self, printed_by=self._usuario
        ):
            self._message.setText(
                self.tr("Preview: {document}.").format(document=document_label(kind))
            )

    def _print_document(self) -> None:
        """Pide qué documento imprimir y abre su vista previa (§13.1 y §13.3)."""
        kind = DocumentChooserDialog.choose(self)
        if kind is not None:
            self._open_document(kind)

    def _delete_order(self) -> None:
        """Borra lógicamente la orden: se pide confirmación y se envía a la papelera (§18)."""
        answer = QMessageBox.warning(
            self,
            self.windowTitle(),
            self.tr(
                "The order will be sent to the trash and will no longer appear in the list. "
                "You can restore it from the Trash tab.\n\nDo you want to continue?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            with self._session_factory() as session:
                order = session.get(ServiceOrder, self._order_id)
                if order is None:
                    raise ValueError(self.tr("The order no longer exists."))
                soft_delete_order(session, order, usuario=self._usuario)
                session.commit()
        except ValueError as exc:
            self._message.setText(str(exc))
            return
        except SQLAlchemyError:
            QMessageBox.critical(
                self, self.windowTitle(), self.tr("The order could not be deleted. Please try again.")
            )
            return
        self._autosave_timer.stop()
        super().reject()


def _action_label(action: NextAction) -> str:
    return QCoreApplication.translate("NextAction", action.label)


def _action_hint(action: NextAction) -> str:
    return QCoreApplication.translate("NextAction", action.hint) if action.hint else ""


def _table(rows: list[tuple[str, str]]) -> str:
    body = "".join(
        f"<tr><td><b>{_escape(label)}</b></td><td>{_escape(value)}</td></tr>" for label, value in rows
    )
    return f"<table cellspacing='4'>{body}</table>"


def _customer_html(view: CustomerView) -> str:
    rows = [
        (QCoreApplication.translate("LucioTech", "Name"), view.nombre_completo),
        (QCoreApplication.translate("LucioTech", "ID number"), view.numero_identificacion or "-"),
        (QCoreApplication.translate("LucioTech", "Primary phone"), view.telefono_principal or "-"),
        (
            QCoreApplication.translate("LucioTech", "Secondary phone"),
            view.telefono_secundario or "-",
        ),
        (QCoreApplication.translate("LucioTech", "Email"), view.correo_electronico or "-"),
        (QCoreApplication.translate("LucioTech", "Address"), view.direccion or "-"),
        (QCoreApplication.translate("LucioTech", "Notes"), view.notas or "-"),
        (QCoreApplication.translate("LucioTech", "Other orders"), ", ".join(view.otras_ordenes) or "-"),
        (
            QCoreApplication.translate("LucioTech", "Total outstanding balance"),
            format_money(view.saldo_pendiente_total),
        ),
    ]
    return _table(rows)


def _equipment_html(view: EquipmentView, reveal: bool) -> str:
    password = view.contrasena_equipo or "-"
    if view.contrasena_equipo and not reveal:
        password = "••••••"
    rows = [
        (
            QCoreApplication.translate("LucioTech", "Type"),
            equipment_type_label(view.tipo_equipo),
        ),
        (QCoreApplication.translate("LucioTech", "Brand"), view.marca or "-"),
        (QCoreApplication.translate("LucioTech", "Model"), view.modelo or "-"),
        (QCoreApplication.translate("LucioTech", "Serial number"), view.numero_serie or "-"),
        (QCoreApplication.translate("LucioTech", "Colour"), view.color or "-"),
        (QCoreApplication.translate("LucioTech", "Operating system"), view.sistema_operativo or "-"),
        (QCoreApplication.translate("LucioTech", "Password or PIN"), password),
        (
            QCoreApplication.translate("LucioTech", "Accessories received"),
            accessories_label(view.accesorios_recibidos) or "-",
        ),
        (QCoreApplication.translate("LucioTech", "Physical condition"), view.estado_fisico or "-"),
        (QCoreApplication.translate("LucioTech", "Reported problem"), view.problema_reportado_cliente or "-"),
        (QCoreApplication.translate("LucioTech", "Intake notes"), view.observaciones_ingreso or "-"),
    ]
    return _table(rows)


def _section(title: str, content: QWidget, *extra: QWidget) -> QGroupBox:
    """Agrupa un bloque de consulta bajo un título, para que el resumen se lea por secciones."""
    box = QGroupBox(title)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(8, 6, 8, 6)
    layout.addWidget(content)
    for widget in extra:
        layout.addWidget(widget, alignment=Qt.AlignmentFlag.AlignLeft)
    return box


def _editor_page(title: str, editor: RichTextEditor) -> QWidget:
    """Página de un editor de texto clínico: su título encima y el editor ocupando el resto."""
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    layout.addWidget(QLabel(title))
    layout.addWidget(editor, 1)
    return page


def _scrollable(content: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(content)
    return area


def _summary_html(order: ServiceOrder, totals: OrderTotals) -> str:
    """Resumen de la orden con los importes calculados, igual que la pestaña de presupuesto."""
    equipment = order.equipment
    customer = order.customer
    rows = [
        (QCoreApplication.translate("LucioTech", "Order number"), order.numero_orden),
        (QCoreApplication.translate("LucioTech", "Status"), state_label(order.estado)),
        (QCoreApplication.translate("LucioTech", "Priority"), priority_label(order.prioridad)),
        (
            QCoreApplication.translate("LucioTech", "Customer"),
            f"{customer.nombre_completo} ({customer.telefono_principal or '-'})",
        ),
        (
            QCoreApplication.translate("LucioTech", "Equipment"),
            f"{equipment_type_label(equipment.tipo_equipo)} {equipment.marca or ''} "
            f"{equipment.modelo or ''}".strip(),
        ),
        (QCoreApplication.translate("LucioTech", "Serial number"), equipment.numero_serie or "-"),
        (QCoreApplication.translate("LucioTech", "Received on"), format_datetime(order.fecha_ingreso)),
        (QCoreApplication.translate("LucioTech", "Estimated date"), format_datetime(order.fecha_estimada_entrega) or "-"),
        (QCoreApplication.translate("LucioTech", "Delivery date"), format_datetime(order.fecha_entrega) or "-"),
        (QCoreApplication.translate("LucioTech", "Technician in charge"), order.tecnico_responsable or "-"),
        (QCoreApplication.translate("LucioTech", "Reported problem"), order.problema_reportado or "-"),
        (QCoreApplication.translate("LucioTech", "Total"), format_money(totals.total)),
        (QCoreApplication.translate("LucioTech", "Deposit"), format_money(order.anticipo)),
        (QCoreApplication.translate("LucioTech", "Outstanding balance"), format_money(totals.saldo_pendiente)),
    ]
    return _table(rows)


def _escape(value: str) -> str:
    return (
        value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )
