"""Ventana principal con pestañas Inicio, Órdenes, Clientes, Equipos y Papelera (§6, §9, §17 y §18).

La ventana sabe quién tiene la sesión abierta (`CurrentUser`): ese nombre es el que va a la
barra de estado, al historial de cada orden y al pie de los documentos que se imprimen.
"""

from __future__ import annotations

from time import monotonic

from PyQt6.QtCore import QByteArray, QEvent, QObject, QSettings, QTimer, Qt
from PyQt6.QtGui import QAction, QCloseEvent, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QWidget,
)
from sqlalchemy.orm import Session, sessionmaker

from luciotech.config import APP_CONFIG, INACTIVITY_LOCK_MINUTES
from luciotech.services.order_query_service import OrderFilter
from luciotech.services.settings_service import (
    backup_directory,
    tax_settings,
    ui_font_size,
)
from luciotech.services.totals_service import recalculate_stored_totals
from luciotech.services.user_service import DEFAULT_CURRENT_USER, CurrentUser
from luciotech.ui.accessibility import apply_font_size
from luciotech.ui.dialogs.about_dialog import AboutDialog
from luciotech.ui.dialogs.backup_dialog import BackupDialog
from luciotech.ui.dialogs.login_dialog import ChangePasswordDialog
from luciotech.ui.dialogs.settings_dialog import SettingsDialog
from luciotech.ui.dialogs.unlock_dialog import UnlockDialog
from luciotech.ui.dialogs.users_dialog import UsersDialog
from luciotech.ui.labels import role_label
from luciotech.ui.theme import apply_theme
from luciotech.ui.update_check import check_for_updates
from luciotech.ui.pages.customers_page import CustomersPage
from luciotech.ui.pages.equipment_page import EquipmentPage
from luciotech.ui.pages.home_page import HomePage
from luciotech.ui.pages.orders_page import OrdersPage
from luciotech.ui.pages.reports_page import ReportsPage
from luciotech.ui.pages.trash_page import TrashPage

MIN_WIDTH = 800
MIN_HEIGHT = 560

SETTINGS_GEOMETRY = "main_window/geometry"
SETTINGS_TAB = "main_window/current_tab"

# Cada segundo se compara el reloj con la última vez que hubo teclado o ratón. El evento
# que cuenta como actividad se filtra en toda la aplicación, así que escribir en un diálogo
# también mantiene la sesión despierta.
ACTIVITY_CHECK_MS = 1000
ACTIVITY_EVENTS = frozenset(
    {
        QEvent.Type.KeyPress,
        QEvent.Type.MouseButtonPress,
        QEvent.Type.MouseButtonDblClick,
        QEvent.Type.MouseMove,
        QEvent.Type.Wheel,
    }
)


class MainWindow(QMainWindow):
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        user: CurrentUser | None = None,
        parent: QWidget | None = None,
        *,
        demo_mode: bool = False,
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        self._user = user or DEFAULT_CURRENT_USER
        self.logout_requested = False
        self.demo_mode = demo_mode
        # La ventana solo pide el cambio; `main` decide cuándo soltar la base anterior.
        self.demo_toggle_requested = False
        self.demo_toggle_enabled = False
        self.setWindowTitle(
            f"{APP_CONFIG.app_name} — {self.tr('Demo data')}"
            if demo_mode
            else APP_CONFIG.app_name
        )
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        # Primera apertura: maximizada, como siempre. En las siguientes se recupera
        # el tamaño, la posición y el estado (maximizada o no) que dejó el usuario.
        settings = QSettings()
        saved_geometry = settings.value(SETTINGS_GEOMETRY)
        if isinstance(saved_geometry, bytes):
            saved_geometry = QByteArray(saved_geometry)
        if not (
            isinstance(saved_geometry, QByteArray)
            and not saved_geometry.isEmpty()
            and self.restoreGeometry(saved_geometry)
        ):
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

        self._home = HomePage(session_factory)
        self._customers = CustomersPage(
            session_factory, usuario=self._user.display_name
        )
        self._equipment = EquipmentPage(session_factory)
        self._orders = OrdersPage(session_factory, usuario=self._user.display_name)
        self._trash = TrashPage(session_factory, usuario=self._user.display_name)
        self._reports = ReportsPage(session_factory)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._home, self.tr("Home"))
        self._tabs.addTab(self._orders, self.tr("Orders"))
        self._tabs.addTab(self._customers, self.tr("Customers"))
        self._tabs.addTab(self._equipment, self.tr("Equipment"))
        self._tabs.addTab(self._reports, self.tr("Reports"))
        self._tabs.addTab(self._trash, self.tr("Trash"))
        self.setCentralWidget(self._tabs)

        self._home.filter_requested.connect(self._show_orders_filter)
        self._home.order_requested.connect(self._show_order_from_home)
        self._customers.data_changed.connect(self.refresh_all)
        self._equipment.data_changed.connect(self.refresh_all)
        self._orders.data_changed.connect(self.refresh_all)
        self._trash.data_changed.connect(self.refresh_all)
        self._tabs.currentChanged.connect(lambda _index: self.refresh_all())

        self._build_menu()
        self._show_session()
        refresh_shortcut = QShortcut(QKeySequence("F5"), self)
        refresh_shortcut.activated.connect(self.refresh_all)

        self._last_activity = monotonic()
        self._unlocking = False
        self._lock_pending = False
        self._lock_check_scheduled = False
        self._lock_timer = QTimer(self)
        self._lock_timer.setInterval(ACTIVITY_CHECK_MS)
        self._lock_timer.timeout.connect(self._check_inactivity)
        # La cuenta de respaldo de las pruebas y del arranque sin sesión no tiene contraseña
        # que pedir, así que no se bloquea.
        if self._user.id is not None:
            app = QApplication.instance()
            if app is not None:
                app.installEventFilter(self)
            self._lock_timer.start()

        saved_tab = settings.value(SETTINGS_TAB)
        if isinstance(saved_tab, int) and 0 <= saved_tab < self._tabs.count():
            self._tabs.blockSignals(True)
            self._tabs.setCurrentIndex(saved_tab)
            self._tabs.blockSignals(False)

    @property
    def user(self) -> CurrentUser:
        return self._user

    @property
    def home_page(self) -> HomePage:
        return self._home

    @property
    def customers_page(self) -> CustomersPage:
        return self._customers

    @property
    def equipment_page(self) -> EquipmentPage:
        return self._equipment

    @property
    def orders_page(self) -> OrdersPage:
        return self._orders

    @property
    def trash_page(self) -> TrashPage:
        return self._trash

    def refresh_all(self) -> None:
        self._home.refresh()
        self._orders.refresh()
        self._customers.refresh()
        self._equipment.refresh()
        self._reports.refresh()
        self._trash.refresh()

    def _show_orders_filter(self, flt: OrderFilter) -> None:
        """Las tarjetas del Inicio llevan a la lista ya filtrada (§6)."""
        self._orders.apply_filter(flt)
        self._tabs.setCurrentWidget(self._orders)

    def _show_order_from_home(self, order_id: int) -> None:
        """Una lista del Inicio abre directamente la orden elegida (§6)."""
        self._tabs.setCurrentWidget(self._orders)
        self._orders.open_order(order_id)

    def _focus_search(self) -> None:
        """Ctrl+F lleva el foco al buscador de la pestaña visible (§22)."""
        widget = self._tabs.currentWidget()
        focus_search = getattr(widget, "focus_search", None)
        if callable(focus_search):
            focus_search()

    def _print_current(self) -> None:
        """Ctrl+P imprime el listado de órdenes de la pestaña activa (§22)."""
        self._tabs.setCurrentWidget(self._orders)
        self._orders._print_list()

    def _show_session(self) -> None:
        """Quién está dentro, a la vista y sin ocupar sitio en la barra de pestañas."""
        label = QLabel(
            self.tr("Signed in: %1 · %2")
            .replace("%1", self._user.display_name)
            .replace("%2", role_label(self._user.role))
        )
        label.setToolTip(
            self.tr(
                "This name appears in the order history and in the footer of the documents "
                "you print."
            )
        )
        self.statusBar().addPermanentWidget(label)
        if self.demo_mode:
            banner = QLabel(self.tr("Demo data: changes stay out of your real data."))
            banner.setObjectName("demoBanner")
            self.statusBar().addPermanentWidget(banner)

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu(self.tr("&File"))
        reception_action = QAction(self.tr("&New reception"), self)
        reception_action.setShortcut(QKeySequence("Ctrl+N"))
        reception_action.triggered.connect(self._orders._new_reception)
        file_menu.addAction(reception_action)
        print_action = QAction(self.tr("&Print list"), self)
        print_action.setShortcut(QKeySequence("Ctrl+P"))
        print_action.triggered.connect(self._print_current)
        file_menu.addAction(print_action)
        file_menu.addSeparator()
        if self._user.id is not None:
            password_action = QAction(self.tr("Change &my password…"), self)
            password_action.triggered.connect(self._change_password)
            file_menu.addAction(password_action)
        if self._user.is_admin:
            settings_action = QAction(self.tr("&Settings…"), self)
            settings_action.triggered.connect(self._open_settings)
            file_menu.addAction(settings_action)
            users_action = QAction(self.tr("&Users…"), self)
            users_action.setShortcut(QKeySequence("Ctrl+U"))
            users_action.triggered.connect(self._open_users)
            file_menu.addAction(users_action)
            backups_action = QAction(self.tr("&Backups…"), self)
            backups_action.triggered.connect(self._open_backups)
            file_menu.addAction(backups_action)
        if self._user.id is not None:
            logout_action = QAction(self.tr("&Sign out"), self)
            logout_action.triggered.connect(self._logout)
            file_menu.addAction(logout_action)
        demo_action = QAction(
            self.tr("Return to &my data") if self.demo_mode else self.tr("Try &demo data…"),
            self,
        )
        demo_action.setObjectName("demoDataAction")
        demo_action.triggered.connect(self._leave_demo if self.demo_mode else self._enter_demo)
        file_menu.addAction(demo_action)
        file_menu.addSeparator()
        quit_action = QAction(self.tr("&Quit"), self)
        quit_action.setShortcut(QKeySequence("Ctrl+Q"))
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        view_menu = self.menuBar().addMenu(self.tr("&View"))
        from PyQt6.QtGui import QActionGroup

        search_action = QAction(self.tr("&Search"), self)
        search_action.setShortcut(QKeySequence("Ctrl+F"))
        search_action.triggered.connect(self._focus_search)
        view_menu.addAction(search_action)
        view_menu.addSeparator()
        self._theme_group = QActionGroup(self)
        self._theme_group.setExclusive(True)
        system_action = QAction(self.tr("System theme"), self)
        system_action.setCheckable(True)
        system_action.setChecked(True)
        system_action.triggered.connect(lambda: self._set_theme("system"))
        self._theme_group.addAction(system_action)
        view_menu.addAction(system_action)
        light_action = QAction(self.tr("Light theme"), self)
        light_action.setCheckable(True)
        light_action.triggered.connect(lambda: self._set_theme("light"))
        self._theme_group.addAction(light_action)
        view_menu.addAction(light_action)
        dark_action = QAction(self.tr("Dark theme"), self)
        dark_action.setCheckable(True)
        dark_action.triggered.connect(lambda: self._set_theme("dark"))
        self._theme_group.addAction(dark_action)
        view_menu.addAction(dark_action)

        help_menu = self.menuBar().addMenu(self.tr("&Help"))
        updates_action = QAction(self.tr("Check for &updates…"), self)
        updates_action.triggered.connect(self._check_updates)
        help_menu.addAction(updates_action)
        help_menu.addSeparator()
        about_action = QAction(self.tr("&About…"), self)
        about_action.triggered.connect(self._open_about)
        help_menu.addAction(about_action)

    def _set_theme(self, mode: str) -> None:
        """Aplica el tema elegido a toda la aplicación y lo recuerda."""
        apply_theme(mode)
        from PyQt6.QtCore import QSettings

        QSettings().setValue("theme", mode)

    def _open_about(self) -> None:
        AboutDialog(self).exec()

    def _check_updates(self) -> None:
        """Comprobación pedida desde el menú: siempre informa del resultado."""
        check_for_updates(self, silent=False)

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self._session_factory, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        # Cambiar el IVA desde aquí debe recalcular las columnas guardadas igual que al arrancar.
        with self._session_factory() as session:
            recalculate_stored_totals(session, tax_settings(session))
            apply_font_size(ui_font_size(session))
            session.commit()
        self.refresh_all()

    def _open_users(self) -> None:
        UsersDialog(self._session_factory, self._user, parent=self).exec()
        self.refresh_all()

    def _open_backups(self) -> None:
        with self._session_factory() as session:
            directory = backup_directory(session)
        dialog = BackupDialog(self._session_factory, parent=self, directory=directory)
        dialog.exec()
        if dialog.restored:
            # La base en disco cambió: la única forma segura de seguir es volver a abrirla.
            QApplication.quit()

    def _change_password(self) -> None:
        if self._user.id is None:
            return
        ChangePasswordDialog(self._session_factory, self._user.id, parent=self).exec()

    def _enter_demo(self) -> None:
        """Pide confirmación y abre la base ficticia en otra ventana."""
        answer = QMessageBox.question(
            self,
            self.tr("Try demo data?"),
            self.tr(
                "A separate database with fictional customers and orders will open. "
                "Your own data stays untouched and you can return to it at any time."
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.demo_toggle_requested = True
        self.demo_toggle_enabled = True
        self.close()

    def _leave_demo(self) -> None:
        """Vuelve a los datos reales; lo hecho en la demo se queda en su base."""
        answer = QMessageBox.question(
            self,
            self.tr("Return to your data?"),
            self.tr(
                "Changes made while trying the demo stay in the demo database. "
                "Your own data was never changed."
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.demo_toggle_requested = True
        self.demo_toggle_enabled = False
        self.close()

    def _logout(self) -> None:
        self.logout_requested = True
        self.close()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Cada tecla, clic o rueda reinicia la cuenta atrás de la inactividad."""
        if event.type() in ACTIVITY_EVENTS:
            self._last_activity = monotonic()
            # Si el usuario vuelve a tocar algo, el bloqueo aplazado queda cancelado.
            self._lock_pending = False
        # Un diálogo modal acaba de cerrarse: si el plazo ya había vencido, se bloquea
        # en cuanto sea posible, sin esperar al siguiente tick del temporizador.
        app = QApplication.instance()
        modal_open = app is not None and (
            app.activeModalWidget() is not None or app.activePopupWidget() is not None
        )
        if (
            self._lock_pending
            and not modal_open
            and not self._unlocking
            and not self._lock_check_scheduled
        ):
            self._lock_check_scheduled = True
            QTimer.singleShot(0, self._run_deferred_lock_check)
        return super().eventFilter(watched, event)

    def _can_lock(self) -> bool:
        """No se bloquea encima de un diálogo modal ni con un menú desplegable abierto."""
        if not self.isVisible() or self._unlocking:
            return False
        app = QApplication.instance()
        if app is None:
            return True
        return (
            app.activeModalWidget() is None
            and app.activePopupWidget() is None
        )

    def _run_deferred_lock_check(self) -> None:
        """Ejecuta la comprobación aplazada que pidió el filtro de eventos."""
        self._lock_check_scheduled = False
        self._check_inactivity()

    def _check_inactivity(self) -> None:
        """La cuenta sigue corriendo aunque haya un diálogo abierto; se bloquea al cerrarlo."""
        # La cuenta de respaldo (sin id) no se bloquea nunca.
        if self._user.id is None:
            return
        app = QApplication.instance()
        modal_open = app is not None and (
            app.activeModalWidget() is not None or app.activePopupWidget() is not None
        )
        # Si el plazo ya venció mientras había un diálogo abierto, se bloquea en
        # cuanto no quede ningún modal ni menú en pantalla.
        if self._lock_pending and not modal_open and not self._unlocking:
            self._lock_pending = False
            self._lock_session()
            return
        if not self._can_lock():
            if self._unlocking:
                return
            # Exención por ventana no visible sin diálogo real abierto.
            if not self.isVisible() and not modal_open:
                return
            # Un diálogo modal (o un menú) aplaza el bloqueo, pero no reinicia el
            # reloj: si el plazo ya venció, queda marcado para bloquear al cerrarse.
            if monotonic() - self._last_activity >= INACTIVITY_LOCK_MINUTES * 60:
                self._lock_pending = True
            return
        if monotonic() - self._last_activity >= INACTIVITY_LOCK_MINUTES * 60:
            self._lock_pending = False
            self._lock_session()
            return

    def _lock_session(self) -> None:
        """Tapa la ventana con el diálogo de desbloqueo y no sigue hasta la contraseña."""
        self._unlocking = True
        self._lock_timer.stop()
        try:
            UnlockDialog(
                self._session_factory,
                self._user,
                INACTIVITY_LOCK_MINUTES,
                parent=self,
            ).exec()
        finally:
            self._last_activity = monotonic()
            self._lock_pending = False
            self._unlocking = False
            if self._user.id is not None and self.isVisible():
                self._lock_timer.start()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (nombre de Qt)
        """Al cerrar la ventana se deja de escuchar la actividad de toda la aplicación."""
        self._lock_timer.stop()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        settings = QSettings()
        settings.setValue(SETTINGS_GEOMETRY, self.saveGeometry())
        settings.setValue(SETTINGS_TAB, self._tabs.currentIndex())
        super().closeEvent(event)
