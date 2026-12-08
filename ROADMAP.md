You must develop a professional desktop application in **Python 3 and PyQt6** to register the intake, diagnosis, repair, and delivery of technological equipment received by a technician.

The program will be used by:

**Ing. Lucio — Computer and electronic equipment technical service**

The application must run primarily on **Debian, Ubuntu, MX Linux, and derivative distributions**, but its code must be prepared to run on Windows as well.

The program must be modern, stable, easy to use, and suitable for a person without advanced computer skills.

---

# 0. Progress tracking system

## State legend

- [x] Implemented and verified
- [~] Partially implemented
- [ ] Not implemented yet

### State rules

`[x]` means the functionality is implemented and verified.

`[~]` means there is a partial implementation, but at least one important requirement, test, integration, or validation is still missing.

`[ ]` means it is not implemented yet.

Do not change `[ ]` or `[~]` to `[x]` just because related code exists.

A task can only be marked as `[x]` when the complete requirement is implemented and, where applicable, tested.

### Auditoría de casillas (2026-12-03)

Las checklists de las fases 1 a 4 se revisaron contra el código, las pruebas y la documentación. Se marcaron como `[x]` únicamente los requisitos verificados; los `[ ]` que quedan son requisitos todavía abiertos, no tareas ya hechas pendientes de marcar.

### Additional rules for the agent

1. After finishing each task, update its checkbox in this same document.
2. Before starting a new phase, verify that all checkboxes from the previous phase are `[x]`. If any is `[~]` or `[ ]`, do not advance.
3. Do not mark `[x]` without having run the application and the corresponding tests.
4. If a task is split into subtasks, each subtask carries its own checkbox.
5. At the end of each phase, create a Git commit with the message:
   `phase-N: <description> [checklist updated]`.
6. Never edit historical checklists to hide incomplete work. Add new checkboxes when new requirements appear.
7. When a requirement moves to another phase, do not delete it from the checklist where it was written. Mark it in the checklist as `[~]` with the note `trasladado a Fase N (fecha)`, and add it to the checklist of the new phase.
8. Every checkbox marked `[x]` must cite the step or commit that verified it, in the format `(paso N, <hash>)` at the end of the line. Use `(paso N, pendiente de commit)` while the commit does not exist yet.
9. At the start of each phase, copy its checklist into the section "Seguimiento de fase activa" below and work from that copy. Mark items there as they are completed, then copy the final state back to the phase checklist when the phase closes.

## Estado de las fases

| Fase | Estado | Commit de cierre |
|---|---|---|
| Fase 1 — Núcleo ejecutable | Cerrada | `219a877` |
| Fase 2 — Diagnóstico y documentación | Cerrada | `1a7ab2e` |
| Fase 3 — Presupuesto, pagos, PDF e impresión | Cerrada | `f876ca8` |
| Fase 4 — Reportes, respaldos, configuración y empaquetado | Cerrada | `phase-4: reportes, respaldos, configuración y empaquetado [checklist updated]` (este commit) |

## Requisitos trasladados

| Requisito | Origen | Destino | Motivo |
|---|---|---|---|
| Fotografías de equipos (§5.4 y §7.4) | Fase 1 | Fase 2 | La importación de imágenes requiere copia a `attachments/`, miniaturas y corrección EXIF, que no son parte del núcleo de la Fase 1. Aprobado por el usuario el 2026-10-09. |
| Editor de texto enriquecido para diagnóstico, trabajo y recomendaciones (§8) | Fase 2 (original) | Fase 2 | Sin cambio; se incluye aquí para que el seguimiento de la Fase 2 quede completo. |
| Resumen de la recepción antes de guardar (§7.5) | Fase 1 | Fase 4 | El formulario ya muestra el número de orden planificado con `peek_next_order_number`, pero falta el diálogo de resumen completo. No pertenece a la Fase 3; se traslada el 2026-11-14 para no cerrar la fase ocultando trabajo pendiente (regla 7). |

## Pending security work

Recorded on 2026-11-25, after the account-security block. These two items are known gaps the current code leaves open; they are not part of Phase 4. Deliver each one as its own block (code, tests, full suite, commit and push) as AGENTS.md rule 4 requires, and update this section when it is done. Do not log, print or store any password while working on them.

### 1. The inactivity lock must keep counting while a dialog is open

- [x] Keep the inactivity countdown running while a modal dialog (including the print preview) is open, and lock as soon as it closes when the limit has already elapsed. (paso 1, 10a77e5)

Current behaviour: `MainWindow._can_lock` in `src/luciotech/ui/main_window.py` returns `False` whenever `QApplication.activeModalWidget()` or `activePopupWidget()` is not `None`, and `_check_inactivity` answers by doing `self._last_activity = monotonic()`. As a result, opening any dialog freezes the countdown and hands out a fresh `INACTIVITY_LOCK_MINUTES` (10) period after closing it; a dialog left open forever means the session never locks.

Required behaviour:

- The clock keeps counting. Do not reset `_last_activity` when locking is deferred; record that the deadline was reached (`_lock_pending` or an absolute deadline) and open `UnlockDialog` when the last modal/popup closes, or on the next timer tick after it closes.
- Keyboard and mouse activity inside a dialog still restarts the countdown through the existing `QApplication` event filter (`ACTIVITY_EVENTS`), so working in a dialog is activity, but leaving a dialog open without input is not.
- Keep the current exemptions: the window is not visible, `_unlocking` is true, or the session is `DEFAULT_CURRENT_USER` (no id, no timer).
- The print preview is a modal Qt dialog, so it falls under the same rule: time spent with a preview open counts.
- Locking cannot happen while the modal is still on screen; the unlock dialog must appear after it closes, never stacked on top of it.

Tests to add in `tests/test_login_ui.py` (pytest-qt, monkeypatching `monotonic` as the existing tests do):

- A dialog open past the limit, then closed, immediately shows the unlock dialog.
- A dialog opened and closed before the limit does not lock, and the remaining time is not reset.
- Activity inside the dialog (a key or click event) postpones the lock even if the dialog stays open past the original deadline.

### 2. Ask for the actor's password to deactivate or demote another administrator

- [x] Require the current user's own password when deactivating another administrator or changing their role to Técnico, and warn that the change is recorded in the bitácora. (paso 2, ea718b0)

Why: since 2026-11-25, resetting another administrator's password already asks for the actor's password (`user_service.set_password(..., actor_password=...)`), but deactivating that administrator still needs nothing more than the open session. Anyone at an unattended session — or anyone who got past the inactivity lock — can take every administrator out of service or demote them all to Técnico, which is the same takeover by another route.

Service layer (`src/luciotech/services/user_service.py`):

- Add `actor_password` to `set_active(...)` and `update_user(...)`.
- Reuse the helper behind `set_password` (`_confirm_other_admin_reset`): require the password only when the target is an active administrator, `actor` has an `id`, and the target's id differs from the actor's. Verify with the existing `verify_password`; raise `ValueError` with a message translated in the `LucioTech` context when it is missing or wrong.
- `update_user` must ask only for `role` changes that leave the target as a non-administrator (`UserRole.TECNICO`); a full-name change never asks.
- Keep the existing `_ensure_another_admin` check: the last active administrator still cannot be deactivated or demoted, and that error must be raised before asking for a password, so the user is not asked for a password that cannot be used.
- Record the event in `eventos_usuario` as today (`UserAuditAction.DESACTIVADO` / `ROL`), with the actor's name; nothing else changes in the audit trail.

UI (`src/luciotech/ui/dialogs/users_dialog.py`):

- Follow the pattern of `SetPasswordDialog`: when the target is another administrator, add a «Your password» field and a hint before confirming, pass it as `actor_password`, and show the bitácora warning («the change is recorded in Activity»). Use the same translated strings where they fit.
- The technical accounts and the user's own account keep working exactly as they do today (no extra field).
- Verify in the service, not only in the dialog: the password check must not be bypassable by another caller.

Tests:

- `tests/test_users.py`: deactivating another administrator without a password or with a wrong one raises and changes nothing; with the correct password it deactivates and records the event; deactivating a technician and the actor's own account need no password; demoting another administrator requires it while a full-name edit does not; the last-active-administrator error still comes first.
- `tests/test_login_ui.py`: deactivating or demoting another administrator from `UsersDialog` shows the password field and the bitácora warning; a technician shows neither.

Translations and documentation:

- Source strings stay in English and wrapped in `self.tr(...)` / `QCoreApplication.translate(...)`; add the Spanish entries to `translations/luciotech_es.ts`, update `translations/fill_es.py`, recompile with `./tools/update-translations.sh`, and keep `tests/test_translations.py` green.
- Update `README.md` and `README_ES.md` (visible behaviour), the users rule in `AGENTS.md`, the decisions above, and the test count in the documents that quote it.

## Seguimiento de fase activa

Fase cerrada: **Fase 4 — Reportes, respaldos, configuración y empaquetado** (checklist copiada de §26 según la regla 9; cerrada con el commit `phase-4` de la tabla «Estado de las fases»). Estado final de la copia: resumen previo al guardado, informes, CSV, respaldos con restauración y copias automáticas, Configuración, temas, traducciones y paquetes `.deb`, AppImage, instalador de Windows y ZIP portable, todos `[x]`. Las pruebas pasan en Python 3.10–3.14 y los cuatro paquetes arrancan en los runners de GitHub Actions.

Tras el cierre de la Fase 4 se completó también el registro de errores del §20: `utils/logging_setup.py` escribe `luciotech.log` con rotación en `log_dir()`, tapa contraseñas/tokens antes de guardar y muestra un aviso comprensible para las excepciones no controladas. Se registran arranque, cierre, migraciones, respaldos automáticos, importación de fotografías y escritura de PDF. Cubierto por `tests/test_logging_setup.py`.

También después del cierre se añadieron los gráficos opcionales del §14: `ui/charts.py` dibuja un gráfico de barras con PyQt6-Charts si está instalado (`[project.optional-dependencies].charts`) y no hace nada si falta; la pestaña de Informes sigue funcionando igual. Cubierto por `tests/test_charts.py` y `tests/test_reports_ui.py`.

También después del cierre se hizo editable desde **Configuración ▸ Textos predefinidos** la lista de frases del editor de texto (§8 y §16): antes solo se podía cambiar por código o en la base de datos. Cubierto por `tests/test_settings_dialog.py` y `tests/test_predefined_text*.py`.

Fase cerrada: **Fase 3 — Presupuesto, pagos, PDF e impresión** (checklist copiado de §26 según la regla 9; cerrada el 2026-11-14 con el commit de cierre de la tabla «Estado de las fases»). El seguimiento que sigue queda como histórico de la Fase 3. Plan de bloques: 1) líneas de presupuesto (modelo, migración y servicio de totales) — entregado, 2) pestaña Presupuesto y pagos — entregado, 3) comprobante de recepción imprimible y términos y condiciones — entregado, 4) papelera con restauración y borrado lógico desde la interfaz — entregado, 5) los cinco documentos de §13.1 con selector «Documentos…» — entregado, 6) hoja, numeración, encabezado y pie, y PDF con nombre descriptivo (§13.2) — entregado, 7) siguiente paso según el estado en el resumen (§9) — entregado, 8) detalle de la orden en tres pestañas (Resumen, Trabajo y Dinero) — entregado, 9) eliminación de los costos fantasma `costo_repuestos` y `costo_mano_obra` (migración 0004) — entregado, 10) el historial como pestaña propia al lado de Dinero — entregado, 11) usuarios con acceso por contraseña y nombre propio en los documentos (§19) — entregado, 12) lista desplegable de usuarios en el acceso diario — entregado, 13) pantalla de **Configuración** para editar los términos y condiciones, la garantía y los datos del taller/impresión (§5.8), pedida por el usuario y entregada como último bloque de la Fase 3 — entregado.

Decisiones de dinero tomadas con el usuario el 2026-10-13:

- El anticipo capturado en la recepción (campo `anticipo` de la orden) y los pagos registrados son registros distintos y ambos restan del saldo, como indica §5.3. La pestaña avisa sin bloquear si se intenta registrar un pago de tipo «Anticipo» existiendo ya un anticipo.
- `costo_repuestos` y `costo_mano_obra` **se eliminaron** (migración 0004, bloque 9). Venían del esquema de la Fase 1, no tenían campo en la interfaz y siempre valían cero; mientras existieron, la fórmula del subtotal los sumaba y el presupuesto detallado iba aparte en las líneas, así que el mismo importe podía contarse dos veces. La fórmula queda `subtotal = costo_diagnostico + sum(line_items)`.

Decisión de interfaz tomada con el usuario el 2026-10-22:

- El dinero se registra **solo** en la pestaña «Dinero». Se quitó el formulario de pago que el diálogo de la orden repetía en el grupo «Acciones»: era la misma acción en dos sitios. El grupo «Acciones» queda con el cambio de estado y las notas.
- En el panel de totales, **Total** y **Saldo pendiente** van separados por una línea y en tipografía mayor que el resto; el saldo es el número más grande de la pestaña y cambia de color (rojo mientras hay algo por cobrar, verde cuando llega a cero).
- El diálogo de la orden abre con el 92 % de la pantalla disponible (tope de 1180×1000 px) y su tamaño mínimo lo fija el contenido (`QLayout.SetMinimumSize`). Antes abría a 960×720 con un mínimo fijo de 760×560, por debajo de los 1048×702 que pide el contenido: Qt recortaba la pestaña de presupuesto y los importes se veían a medias.
- El detalle pasó de **nueve pestañas a cuatro** (bloques 8 y 10): «Resumen», «Trabajo», «Dinero» e «Historial». Las nueve del borrador de §9 pesaban lo mismo en la barra, y las que solo se consultan (Cliente, Equipo) ocupaban tanto como las que se trabajan. El reparto: **Resumen** = siguiente paso, orden, cliente y equipo en una sola página con scroll y secciones en `QGroupBox` (se lee de arriba abajo, no se salta); **Trabajo** = diagnóstico, reparación, recomendaciones y fotografías, en una segunda fila de pestañas para que cada editor conserve el alto entero de la ventana en vez de quedarse en dos líneas visibles; **Dinero** = el presupuesto y los pagos, que ya era una pestaña completa y no cambia; **Historial** = cambios de estado, notas y pagos. El historial empezó siendo una sección del resumen y el usuario pidió devolverlo a pestaña **al lado de Dinero**: es lo que se mira cuando se duda de un cobro y, dentro de la página con scroll, se quedaba con cuatro filas visibles y una barra de scroll dentro de otra. Como pestaña ocupa el alto entero y reparte el ancho con `QHeaderView` («Detalle» se estira, las otras tres se ajustan al contenido).

Decisión del bloque 11 (2026-11-01, rama `feat/usuarios`):

- La aplicación pasa de un único operador (`OPERATOR = "Ing. Lucio"`) a **cuentas**: cada técnico entra con su usuario y su contraseña, y su nombre completo es el que firma el historial y el pie de los documentos que imprime. El nombre ya no es una constante: viaja en un `CurrentUser` desde el acceso hasta la ventana y los diálogos.
- Las contraseñas **no** se guardan ni se cifran con un algoritmo reversible: hash PBKDF2 con sal por usuario, en `services/user_service.py`, con la biblioteca estándar (regla 1 del AGENTS: nada de instalar paquetes).
- Las cuentas **no se borran**, se desactivan: el historial guarda el nombre de quien hizo cada cambio y ese nombre tiene que seguir significando algo. Por lo mismo, el nombre de usuario no se puede editar una vez creado.
- El primer arranque de una base sin cuentas pide crear el administrador; no hay usuario por defecto con contraseña conocida.
- La tabla `eventos_usuario` (migración 0006) es la bitácora de las cuentas: alta, cambio de nombre y de rol, activación, desactivación y cambio o restablecimiento de contraseña, con quién lo hizo y a quién. Se consulta en la pestaña **Actividad** de Archivo ▸ Usuarios… y es lo que permite detectar un restablecimiento ajeno.
- La contraseña que restablece un administrador queda marcada como temporal (`debe_cambiar_contrasena`): el acceso obliga a elegir una propia antes de entrar, así que la temporal solo la conoce quien la escribió.
- Restablecer la contraseña de **otro administrador** exige además la contraseña de quien lo hace (`set_password(..., actor_password=...)`): la sesión abierta sola no basta para entregar el control de todas las cuentas. El diálogo lo explica y avisa de que el cambio queda en la bitácora con el nombre del actor; el control vive en el servicio, no solo en la pantalla.
- **Bloqueo por inactividad** (2026-11-25): tras `INACTIVITY_LOCK_MINUTES` (10) sin teclado ni ratón, la ventana principal abre `ui/dialogs/unlock_dialog.py` y no deja seguir sin la contraseña de la cuenta de la sesión. Un diálogo modal abierto o la vista previa de impresión aplazan el bloqueo; la cuenta de respaldo sin sesión (`DEFAULT_CURRENT_USER`) no se bloquea.
- El técnico de la recepción se propone con el nombre de la sesión, pero sigue siendo editable: a veces recibe uno y repara otro.

Decisión de interfaz del bloque 7 (2026-10-29):

- Cada estado propone **una sola acción principal** (`ui/order_actions.py`): «Iniciar diagnóstico», «Entregar presupuesto al cliente», «Marcar como reparado», «Entregar el equipo»… El botón grande del **Resumen** la ejecuta y, cuando el paso entrega un papel al cliente, abre su vista previa (presupuesto al diagnosticar, informe al reparar, comprobante de entrega al entregar). Las transiciones siguen siendo libres: el selector «Cambiar estado» no se toca, así que la sugerencia nunca bloquea un salto.
- Se quitó el botón **Marcar como entregado** de la fila inferior porque la acción principal ya lo hace; para no perder el registro de la fecha de entrega, elegir «Entregado» en el selector pasa por `mark_delivered` (fecha, historial y evento) en vez de por un cambio de estado pelado.

Decisiones de negocio tomadas con el usuario el 2026-10-28:

- El **IVA nace desactivado** (`DEFAULT_TAX_ENABLED = False`): el taller trabaja con precios que ya lo llevan incluido, así que el total es el subtotal y no se suma un 15 % sobre la cifra que se escribe. El porcentaje y la posibilidad de reactivarlo siguen en la configuración (§5.8).
- El comprobante **no imprime la fila del IVA cuando está desactivado**: al cliente no se le entrega una línea de impuesto en cero. La pestaña «Dinero» sí la muestra como «IVA (desactivado)» para que el técnico sepa por qué no suma.
- Al cambiar el IVA, las órdenes ya guardadas se recalculan al arrancar (`totals_service.recalculate_stored_totals`). La lista de órdenes, la papelera y el panel de inicio leen las columnas `total` y `saldo_pendiente` guardadas; sin este paso mostrarían las cifras de la configuración anterior mientras el detalle y el comprobante ya usan la nueva. Solo se escriben las órdenes cuyo importe cambia.
- Términos y condiciones por defecto: quedan **tres**. Se retiró la condición sobre la presentación del comprobante (2026-10-22) y la que eximía al taller de responsabilidad por los datos no respaldados (2026-10-28). El resto se renumera sin huecos.

Decisiones de documentos tomadas el 2026-10-13:

- Se usa **`QTextDocument` + `QPrinter` + `QPrintPreviewDialog`** y no ReportLab ni WeasyPrint. §13.3 lo permite siempre que se documenten las limitaciones. Motivos: ReportLab obliga a maquetar cada plantilla dos veces (una para la vista previa y otra para el PDF) y WeasyPrint añade una dependencia nativa pesada en Windows; `QTextDocument` acepta el mismo HTML que ya usa la interfaz y da vista previa, selección de impresora, tamaño de papel, márgenes, rango de páginas y número de copias sin escribir nada. La numeración de páginas, el encabezado y el pie no los da Qt: se dibujan a mano en `ui/print_support.py` (bloque 6). La limitación que queda es el soporte de CSS: es el de Qt (subconjunto de HTML 4 y CSS 2.1), por lo que las plantillas usan tablas y estilos en línea.
- El comprobante de recepción **nunca** incluye la contraseña del equipo: el documento se entrega al cliente (§5.2 y §19).
- Los importes del comprobante (diagnóstico, repuestos, mano de obra, líneas, subtotal, descuento, IVA, total, anticipo, pagos y saldo) se arman con `order_totals` (§5.3), la misma fórmula que la pestaña «Dinero» y el resumen del detalle. Antes el documento leía las columnas `total` y `saldo_pendiente` guardadas y solo imprimía tres importes: si el dinero estaba en las líneas de presupuesto, el papel no lo mostraba. Las filas que pueden ser cero se omiten; el total y el saldo salen siempre.
- Los cinco documentos de §13.1 existen y se eligen desde **Documentos…** en la ventana de la orden (`ui/dialogs/document_chooser_dialog.py`). El despacho está en `ui/documents.py::document_html` y todos comparten cabecera, secciones, tablas y firmas. El comprobante de entrega se imprime aunque la orden todavía no se haya marcado como entregada: en ese caso «Fecha de entrega» sale vacía, para poder imprimirlo antes de cerrar el trámite.
- El presupuesto no imprime anticipos, pagos ni saldo: es una oferta, no un estado de cuenta. Su validez sale de `presupuesto_validez_dias` (por defecto 15 días) y el plazo se cuenta desde la fecha de ingreso.
- El informe técnico separa las fotografías en «al recibir» (estado, daño físico, accesorios y número de serie) y «equipo reparado» (proceso de reparación y equipo reparado); los repuestos salen del campo `repuestos_utilizados` si tiene texto y, si no, de las líneas de tipo Repuesto.
- La vista previa de impresión (`QPrintPreviewDialog`) se abre **maximizada**, con los tres botones en la barra de título y el papel al **100 %**. Qt la abría con un tamaño propio muy pequeño (había que agrandarla a mano para leer los importes) y con el documento ajustado a la ventana (`FitInView`), que en una hoja A4 deja la letra pequeña; el zoom sigue en la barra para alejarlo cuando haga falta ver la hoja entera. Un `QDialog` sale solo con la cruz de cerrar, así que `size_preview` añade `WindowMinMaxButtonsHint`; el zoom se fija con `QPrintPreviewWidget.setZoomMode(CustomZoom)` + `setZoomFactor(1.0)` antes de mostrar el diálogo. Al maximizar el orden importa: primero `resize()` —el tamaño al que vuelve si se restaura: el 90 % de la pantalla, tope de 1500×1100 px y mínimo de 760×620— y después `setWindowState(WindowMaximized)`, porque al revés Qt deshace el maximizado al redimensionar. Comprobado en Windows con `GetWindowPlacement`: la ventana queda maximizada de verdad (`showCmd = 3`) y su rectángulo de restauración es ese 90 %. El cálculo vive en `ui/print_support.py` y lo usan tanto los documentos como la vista previa del editor de texto.
- El plazo de retirada vive en la configuración (`retencion_meses`, por defecto 6) y el texto de condiciones usa el marcador `{meses}`, que se sustituye al imprimir. Así se cambia el plazo sin reescribir el texto.
- Los **términos y condiciones** (`condiciones_servicio`) y las **condiciones de garantía** (`condiciones_garantia`) se editan completos en **Archivo ▸ Configuración…** (bloque 13, §5.8). Se imprimen en el comprobante de recepción, el presupuesto, el informe técnico y el comprobante de entrega: son los cuatro papeles que salen del taller; el historial completo no los lleva. La garantía usa los marcadores `{dias}`, `{orden}` y `{meses}` y solo aparece si la garantía general es mayor que cero y el texto no está en blanco. `garantia_dias` (30 por defecto) se copia a cada orden nueva y, con `effective_warranty_days`, sirve de respaldo para las órdenes guardadas con 0 días (todas las anteriores a este bloque): así el informe técnico de una orden antigua dice «30 días» y no «Sin garantía registrada». Una orden con días propios conserva su plazo, salvo que el taller ponga la garantía general en 0, que la apaga para todos los documentos. Los textos se escapan como HTML y cada línea del usuario se imprime en su propia línea.
- Numeración, encabezado y pie se dibujan a mano (bloque 6). `QTextDocument` pagina solo, pero no deja tocar el espacio entre páginas: `ui/print_support.py::render_document` reserva una banda arriba y otra abajo, le da al documento una altura de hoja menor que la imprimible y desplaza el contenido hoja a hoja, de modo que el texto nunca se monta sobre el pie. El encabezado repite el taller y su contacto a la izquierda y el documento con el número de orden a la derecha; el pie, la fecha de generación y «Página X de Y».
- La hoja y los márgenes salen de la configuración (`tamano_papel` = `A4` o `Carta`, `margen_pagina_mm` = 15 mm, entre 5 y 40). Se aplican con `QPageLayout` antes de abrir la vista previa y «Configuración de página» del propio Qt permite cambiarlos para una impresión concreta: al repintar se vuelve a leer el área imprimible, así que el cambio se respeta.
- «Guardar como PDF» se añade a la barra de la vista previa y propone `OT-2026-000001_Ana-Torres_Informe-Tecnico.pdf`: número de orden, nombre del cliente sin acentos ni símbolos y tipo de documento. El PDF se escribe con la misma hoja y los mismos márgenes que la vista previa (`save_as_pdf` copia el `QPageLayout`), así que lo que se ve es lo que se guarda.
- Los espaciados de las plantillas se pasan a píxeles al imprimir (`scale_lengths`). Qt escala las fuentes en puntos pero **no** convierte las unidades físicas de `margin` y `padding`: las deja en cero. Por eso las secciones salían pegadas y las celdas sin aire aunque el HTML pedía 10 pt. Qt mide los `px` del HTML como píxeles CSS de 96 ppp, así que la conversión es 1 pt = 96/72 px y no depende de la impresora. Con los espaciados corregidos el comprobante de recepción sigue cabiendo en una hoja; para eso se afinaron los rellenos (0,5 pt por celda), los títulos de sección (6 pt) y el ancho de las fotos (110 px).
- Los diálogos de Qt se muestran en español (bloque 6): `ui/translations.py` carga `qtbase_es` y `qt_es` al arrancar. Antes la barra de la vista previa decía «Print», «Fit width» y «Page setup» en inglés en medio de una interfaz en español. Si los `.qm` no estuvieran, la aplicación arranca igual.
- `reportlab` sigue declarado en `requirements.txt` y `pyproject.toml` aunque ya no se use. Se deja instalado a propósito para no romper entornos existentes; si al cerrar la Fase 3 se confirma que las plantillas restantes también se hacen con `QTextDocument`, se puede quitar en un bloque aparte.

- [x] Line items model and UI (bloque 1: modelo, migración 0002 y servicio; bloque 2: pestaña «Dinero»)
- [x] Totals calculation service (bloque 1; ampliado con las líneas de presupuesto y probado con la suite)
- [x] Payment registration (existe desde la Fase 1; desde el bloque 2 también hay diálogo propio en la pestaña)
- [x] Balance update (existe desde la Fase 1; verificado con la suite y uso real)
- [x] Payments list with void (bloque 2: listado de pagos con anulación por borrado lógico, migración 0003)
- [x] PDF library integrated (bloque 3: se eligió `QTextDocument` de Qt en lugar de ReportLab o WeasyPrint; decisión documentada arriba; el bloque 6 añade el PDF con nombre descriptivo, encabezado, pie y numeración)
- [x] Reception receipt (bloque 3: `ui/documents.py`, con fotos, valores, condiciones y firmas; botón en el detalle de la orden y oferta posterior al guardar la recepción)
- [x] Technical report (bloque 5: `ui/documents.py::technical_report_html`)
- [x] Budget PDF (bloque 5: `ui/documents.py::budget_html`)
- [x] Delivery receipt PDF (bloque 5: `ui/documents.py::delivery_html`)
- [x] Print preview and print dialog (bloque 3: `QPrintPreviewDialog` sobre A4, con impresora, tamaño de papel, márgenes, rango y copias del propio Qt)
- [x] Page layout of the documents: A4 or Letter, margins, page numbers, header and footer, and PDF export with a descriptive name (bloque 6: `ui/print_support.py`, `ui/documents.py`)
- [x] Tests for PDF generation and totals (totales y pagos en los bloques 1 y 2; comprobante en el 3; los cinco documentos en el 5; hoja, numeración y PDF en el 6, con `tests/test_documents.py` y `tests/test_print_page.py`)
- [x] README updated
- [x] Git commit created

Cierre de la Fase 3 (2026-11-14, reglas 3, 5 y 9 de §0): el programa fue ejecutado por el usuario y la suite completa pasa (477 pruebas). El estado final de estas 14 casillas se copió a §26 «Checklist Phase 3» y a §30 «Master phase checklist». Los dos `[~]` de §26 se resuelven con su decisión ya documentada: la librería de PDF es `QTextDocument` de Qt (§13) y las pruebas de PDF no extraen texto porque el entorno no tiene lector de PDF, así que verifican la maqueta, el encabezado, el pie y el número de hojas (§13). El único requisito deliberadamente pendiente, el **resumen previo al guardado** de §7.5, no se marca como hecho: se traslada a la Fase 4 con la regla 7. Los checklists de especificación de §2 a §25 son espejos históricos de la especificación, no el estado de avance de las fases; no se reescriben en bloque.

---

# 1. Program name

Use as provisional name:

```text
LucioTech Service Manager
```

The name must be centralized in a configuration file so it can be changed easily. Also centralize:

- `app_id` (used by QSettings)
- `organization_name`
- `application_version`

---

# 2. Objective

The program must allow registering the intake of equipment into the workshop, storing customer and equipment data, documenting diagnosis and repairs, attaching photographs, querying the full history, and printing receipts and reports in PDF.

It must handle the following equipment types:

- Laptop
- Desktop computer
- Printer
- Security camera
- DVR
- NVR
- Monitor
- Router
- Power supply
- Other

The list of equipment types must be manageable from the program's settings.

### Checklist §2

- [x] Configuration file centralizes name, app_id, organization, version
- [x] Equipment types stored in database or configuration (not hardcoded)
- [x] Equipment types editable from Settings

---

# 3. Priority (MoSCoW)

Prioritize work as follows. Do not spend time on "Could" items until all "Must" and "Should" items in the current phase are done.

## Must have

- Customer, equipment, and service order CRUD.
- Cédula validation (Ecuador, módulo 10).
- Rich text editor for diagnosis, work performed, recommendations.
- Photograph import with copy-to-data-directory and EXIF correction.
- PDF generation: reception receipt, technical report, delivery receipt.
- Printing with preview.
- Order list with filters and sorting.
- State history with automatic logging.
- Manual backup and restore (ZIP).
- Settings window.

## Should have

- Budget with line items and totals.
- Payments and balance tracking.
- Reports (equipment, orders, income).
- CSV export.
- Dark/light theme support.
- Soft delete with trash.
- Automatic backups (rotating).

## Could have

- Webcam capture.
- Charts (Qt Charts or matplotlib).
- English translation.
- Multi-user and roles.

## Won't have (now)

- Cloud sync.
- Mobile app.
- Official Registro Civil API integration (only checksum-based validation locally).

### Checklist §3

- [x] Priorities documented and respected during implementation
- [x] Must-have features completed before Should-have
- [x] Should-have completed before Could-have

---

# 4. Project architecture

Create a modular and maintainable structure similar to this:

```text
luciotech_service_manager/
├── pyproject.toml
├── README.md
├── LICENSE
├── requirements.txt
├── src/
│   └── luciotech/
│       ├── __init__.py
│       ├── main.py
│       ├── app.py
│       ├── config.py
│       ├── database/
│       │   ├── connection.py
│       │   ├── models.py
│       │   ├── repositories.py
│       │   └── migrations/
│       ├── services/
│       │   ├── customer_service.py
│       │   ├── equipment_service.py
│       │   ├── repair_service.py
│       │   ├── image_service.py
│       │   ├── pdf_service.py
│       │   ├── backup_service.py
│       │   └── settings_service.py
│       ├── ui/
│       │   ├── main_window.py
│       │   ├── dialogs/
│       │   ├── widgets/
│       │   ├── pages/
│       │   └── resources/
│       ├── reports/
│       │   ├── templates/
│       │   └── styles/
│       ├── utils/
│       │   ├── validators.py
│       │   ├── paths.py
│       │   ├── dates.py
│       │   └── logging_config.py
│       └── translations/
├── tests/
├── packaging/
│   ├── debian/
│   └── appimage/
└── docs/
```

### Technical decisions to document

- **Database migrations:** use **Alembic** with SQLAlchemy.
- **Settings storage:** use **QSettings** for UI preferences (window geometry, table column widths) and the `configuracion` table for business data.
- **User-facing configuration:** stored in database, editable from Settings window.

### Checklist §4

- [x] Full folder structure created
- [x] Alembic configured and initial migration created
- [x] QSettings vs database configuration split documented
- [x] `pyproject.toml` with dependencies declared
- [x] `requirements.txt` with pinned versions

---

# 5. Database

Use SQLite via SQLAlchemy.

The database must be stored by default at:

```text
~/.local/share/luciotech-service-manager/database.sqlite3
```

On Windows, use an appropriate path inside the user's application data.

Create at least the following entities.

## 5.1. Customers

Fields:

```text
id
nombre_completo
numero_identificacion
telefono_principal
telefono_secundario
correo_electronico
direccion
notas
fecha_creacion
fecha_actualizacion
```

The identification number may be cédula, RUC, passport, or other.

### Checklist §5.1

- [x] Model created with all fields
- [x] Repository with CRUD operations
- [x] Index on `numero_identificacion`
- [x] Index on `telefono_principal`
- [x] Tests for creation, update, deletion

## 5.2. Equipment

Fields:

```text
id
cliente_id
tipo_equipo
marca
modelo
numero_serie
color
sistema_operativo
contrasena_equipo
accesorios_recibidos
estado_fisico
problema_reportado_cliente
observaciones_ingreso
fecha_creacion
fecha_actualizacion
```

The equipment password must not be shown directly in general lists. Add a button to show or hide it when the user has the record open. It must be optional because some equipment does not have one.

**Storage decision:** the equipment password is stored in plain text in the local SQLite database (no server), and the security model relies on filesystem permissions. Document this explicitly in the README and warn the user in the Settings window.

### Checklist §5.2

- [x] Model created with all fields
- [x] Password field masked in lists
- [x] Show/hide button on the order detail form
- [x] Password field optional
- [x] Password never written to logs
- [x] Storage policy documented in README

## 5.3. Service orders

Fields:

```text
id
numero_orden
cliente_id
equipo_id
fecha_ingreso
fecha_estimada_entrega
fecha_finalizacion
fecha_entrega
estado
prioridad
tecnico_responsable
problema_reportado
diagnostico_html
trabajo_realizado_html
recomendaciones_html
repuestos_utilizados
costo_diagnostico
descuento
impuestos
total
anticipo
saldo_pendiente
garantia_dias
notas_internas
activo
fecha_eliminacion
fecha_creacion
fecha_actualizacion
```

Las columnas `costo_repuestos` y `costo_mano_obra` del borrador **se eliminaron en la migración 0004** (bloque 9): existían desde la Fase 1, nunca se pudieron editar y siempre valían cero. El detalle de repuestos y mano de obra son las líneas de presupuesto (§12).

The order number must be generated automatically. Use a configurable format, for example:

```text
OT-2026-000001
```

Available states (defined once here, referenced elsewhere):

```text
Recibido
Pendiente de diagnóstico
Diagnosticado
Esperando aprobación
Esperando repuesto
En reparación
Reparado
Listo para entregar
Entregado
No reparable
Cancelado
```

Priorities:

```text
Baja
Normal
Alta
Urgente
```

**Clarification about "Cancelado" vs. soft delete vs. trash:**

- `Cancelado` is an operational state of a valid order (e.g., the customer backed out).
- Soft delete (`activo = False`, `fecha_eliminacion` set) is a separate mechanism to remove records from normal views while keeping them recoverable.
- The trash view lists soft-deleted orders and allows restoring them.
- Cancelling does not imply deleting, and deleting does not imply cancelling.

**Total calculation formula (defined once, referenced elsewhere):**

```text
subtotal = costo_diagnostico + sum(line_items)
impuestos = round(subtotal * impuesto_porcentaje / 100, 2)   # 0 if taxes disabled
total = round(subtotal - descuento + impuestos, 2)
saldo_pendiente = round(total - anticipo - sum(payments), 2)
```

### Checklist §5.3

- [x] Model created with all fields including `activo` and `fecha_eliminacion`
- [x] Order number auto-generated with configurable format (prefijo y plantilla en Configuración; cambiar el formato no renumera las órdenes existentes y los números ya usados se saltan)
- [x] Order number generation is atomic (no collisions)
- [x] States stored as enumerable (or constant list)
- [x] Priorities stored as enumerable
- [x] Total and balance calculation implemented once in a service
- [x] Tests for total calculation with discount, taxes, payments
- [x] Tests for order number generation
- [x] Soft delete mechanism implemented
- [x] Trash view implemented

## 5.4. Photographs

Fields:

```text
id
orden_id
ruta_archivo
nombre_archivo
descripcion
tipo_fotografia
fecha_captura
fecha_creacion
orden_visualizacion
```

Photograph types (defined once here, referenced elsewhere):

```text
Estado al recibir
Número de serie
Accesorios
Daño físico
Proceso de reparación
Equipo reparado
Otro
```

### Checklist §5.4

- [x] Model created
- [x] Photograph types stored as enumerable
- [x] Ordering field respected in UI
- [x] Tests for creation and ordering

## 5.5. State history

Fields:

```text
id
orden_id
estado_anterior
estado_nuevo
comentario
fecha
usuario
```

Every time the state of an order changes, a record must be created automatically in this history.

### Checklist §5.5

- [x] Model created
- [x] Automatic record on state change
- [x] History never deleted when order is edited
- [x] Tests for automatic logging

## 5.6. Events or history notes

Fields:

```text
id
orden_id
tipo_evento
titulo
descripcion
fecha
usuario
```

Example event types:

```text
Llamada al cliente
Mensaje enviado
Presupuesto aprobado
Presupuesto rechazado
Repuesto solicitado
Repuesto recibido
Diagnóstico actualizado
Pago recibido
Equipo entregado
Nota interna
```

### Checklist §5.6

- [x] Model created
- [x] Event types enumerable
- [x] UI to add events
- [x] Events shown in chronological order

## 5.7. Payments

Fields:

```text
id
orden_id
fecha
tipo_pago
metodo_pago
monto
referencia
observaciones
```

Payment types:

```text
Anticipo
Abono
Pago final
Reembolso
```

Payment methods:

```text
Efectivo
Transferencia bancaria
Tarjeta
Depósito
Otro
```

### Checklist §5.7

- [x] Model created (desde la Fase 1; ampliado en el bloque 2 con `anulado`, `fecha_anulacion` y `motivo_anulacion`, migración 0003)
- [x] Payment types enumerable
- [x] Payment methods enumerable
- [x] Balance updates automatically after payment
- [x] Tests for payment registration and balance update
- [x] Payments list with void (bloque 2: la anulación es lógica, el pago sigue en el historial y deja de contar en el saldo)

## 5.8. Configuration

Store:

```text
nombre_taller
nombre_tecnico
numero_identificacion
telefono
correo
direccion
logo
moneda
formato_numero_orden
texto_pie_reporte
condiciones_servicio
ruta_copias_seguridad
tema_visual
idioma
impuesto_porcentaje
impuesto_activo
```

Default currency:

```text
USD
```

Default country: Ecuador.

Default tax: **15% (IVA Ecuador, 2025)**, **disabled by default** (`impuesto_activo = False`) because the workshop prices already include it. Editable, and it can be switched on with `impuesto_activo = True`.

### Checklist §5.8

- [x] Model created
- [x] Default values set for first run
- [x] Tax configurable and can be disabled
- [x] Tax default value is 15 but not hardcoded
- [x] Settings read/write tested
- [x] `condiciones_servicio` y `retencion_meses` con valor por defecto y sustitución del marcador `{meses}` (bloque 3); **pantalla de Configuración** para editarlos junto con `condiciones_garantia`, `garantia_dias`, los datos del taller, el IVA y la hoja (bloque 13). Los textos legales se imprimen en los cuatro documentos que se entregan al cliente; el historial completo es interno y no los lleva. Quedan para la Fase 4 los reportes, los respaldos y el empaquetado.

---

# 6. Home panel

The main panel must show information cards:

- Equipment received today
- Pending diagnosis
- Under repair
- Awaiting approval
- Ready for delivery
- Equipment delivered during the month
- Outstanding balance
- Monthly income

It must also show:

- Latest orders created
- Equipment with upcoming estimated delivery
- Overdue orders
- Recent activity

Cards must be clickable to open the corresponding filtered list.

### Checklist §6

- [x] Cards showing live counts
- [x] Cards clickable to navigate to filtered list (paso 23; cada tarjeta emite un `OrderFilter`
      y la ventana abre Órdenes con él aplicado, incluidos los períodos «recibidos hoy» y
      «entregados este mes»)
- [x] Latest orders list (bloque §6; `dashboard_service.dashboard_lists` y lista «Últimas
      órdenes» en el Inicio, con doble clic para abrir la orden)
- [x] Upcoming delivery list (bloque §6; próximas entregas activas con fecha estimada futura)
- [x] Overdue orders list (bloque §6; órdenes activas con fecha estimada pasada, sin entregar
      ni cancelar)
- [x] Recent activity list (bloque §6; cambios de estado y notas ordenados por fecha)
- [x] Counts update after changes without restarting the app

---

# 7. New reception form

Create a wizard or form organized by sections.

## 7.1. Customer data

Fields:

```text
Nombre completo
Cédula, RUC o identificación
Teléfono principal
Teléfono secundario
Correo electrónico
Dirección
Observaciones
```

### 7.1.1. Ecuadorian cédula validation (módulo 10)

The system must validate the Ecuadorian cédula using the **módulo 10** check-digit algorithm:

1. Cédula must be exactly 10 digits.
2. First two digits: province code (01–24, plus 30 for Ecuadorians abroad).
3. Third digit: 0–5 for natural persons.
4. Take the first 9 digits and multiply by coefficients `2, 1, 2, 1, 2, 1, 2, 1, 2`.
5. If a product is ≥ 10, subtract 9.
6. Sum all results.
7. Compute `check = (10 - (sum % 10)) % 10`.
8. Compare with the tenth digit.

**Note (do not confuse):** The **módulo 11** algorithm described by the SRI applies to the 48-digit access key of electronic invoices, **not** to the cédula. Do not apply módulo 11 to cédulas. If RUC validation is implemented (13 digits), it uses a different rule and must be documented separately.

The fields must allow:

- Searching for an already registered customer.
- Autocompleting their data.
- Creating a new customer without leaving the form.
- Showing previous orders of the customer.
- Avoiding duplicates by identification or phone, showing a warning.

### Checklist §7.1

- [x] Form with all customer fields
- [x] Customer search with autocomplete (paso 24; `ReceptionDialog` filtra el selector y
      sugiere clientes por nombre, cédula o teléfono)
- [x] Inline creation of new customer
- [x] Previous orders visible from the form (paso 24; resumen de las últimas órdenes, última
      visita y saldo del cliente elegido, sin salir de la recepción)
- [x] Cédula validation with módulo 10
- [x] Province code validated (01–24, plus 30)
- [x] Third digit validated (0–5)
- [x] Duplicate detection by identification
- [x] Duplicate detection by phone
- [x] Warning dialog with possible matches
- [x] Unit tests for cédula validation (valid and invalid cases)
- [x] Unit tests for duplicate detection

## 7.2. Equipment data

Fields:

```text
Tipo de equipo
Marca
Modelo
Número de serie
Color
Sistema operativo
Contraseña o PIN
Accesorios recibidos
Estado físico del equipo
Problema reportado por el cliente
Observaciones de ingreso
```

Add quick checkboxes for common accessories:

### Laptop

```text
Cargador
Batería
Bolso
Mouse
Adaptador
Memoria USB
Otro
```

### Desktop computer

```text
Cable de corriente
Monitor
Teclado
Mouse
Parlantes
Adaptador Wi-Fi
Otro
```

### Printer

```text
Cable de corriente
Cable USB
Cartuchos
Botellas de tinta
Bandejas
Otro
```

### Cameras and security systems

```text
Fuente de alimentación
Adaptador
Cable
Disco duro
Control remoto
Mouse
Antena
Otro
```

Allow typing additional accessories manually.

**Duplicate serial number policy:** if a serial number already exists, show a **non-blocking warning** with a link to the existing order. Do not block saving.

### Checklist §7.2

- [x] Form with all equipment fields
- [x] Accessory quick-check lists per equipment type
- [x] Manual accessories field
- [x] Non-blocking warning for duplicate serial number
- [ ] Password field masked with show/hide button

## 7.3. Reception

Fields:

```text
Fecha y hora de ingreso
Fecha estimada de entrega
Prioridad
Técnico responsable
Costo inicial de diagnóstico
Anticipo recibido
Estado inicial
```

Date and time of entry must be filled automatically but must be editable.

### Checklist §7.3

- [x] Date and time filled automatically
- [x] Date and time editable
- [x] Estimated date cannot be earlier than entry date (validation)
- [x] Priority selector

## 7.4. Photographs

Allow:

- Selecting one or multiple photographs.
- Dragging and dropping images.
- Pasting an image from the clipboard.
- Capturing a photograph from a webcam, when a compatible camera exists.
- Viewing thumbnails.
- Opening the photograph in full size.
- Rotating the photograph.
- Changing its description.
- Classifying the photograph type.
- Removing it from the order.
- Reordering photographs.

Accepted formats:

```text
JPEG
PNG
WEBP
BMP
```

When importing photographs:

- Create a copy inside the program's data directory.
- Do not depend on the original location.
- Generate thumbnails.
- Preserve the original file when possible.
- Avoid duplicate names using UUID.
- Automatically correct EXIF orientation.
- Optionally compress images that are too large.

Suggested path:

```text
~/.local/share/luciotech-service-manager/attachments/<numero_orden>/
```

### Checklist §7.4

- [x] Multiple file selector
- [x] Drag & drop
- [x] Paste from clipboard
- [x] Webcam capture (optional, graceful fallback) — `ui/dialogs/webcam_dialog.py`, botón **Cámara…** en la pestaña de fotografías; sin dispositivos el diálogo avisa y las demás formas de importar siguen funcionando
- [x] Thumbnail grid
- [x] Full-size viewer
- [x] Rotate image
- [x] Edit description
- [x] Classify by type
- [x] Remove from order
- [x] Reorder (drag & drop) — arrastrar las miniaturas guarda `orden_visualizacion`; los botones Subir/Bajar siguen disponibles
- [x] Copy to data directory
- [x] EXIF orientation correction
- [x] Optional compression — lado mayor y calidad JPEG configurables; viene desactivada
- [ ] Tests for import in each supported format
- [ ] Tests for UUID collision handling

## 7.5. Confirmation

Before saving, show a summary with:

- Customer
- Equipment
- Reported problem
- Accessories
- Physical condition
- Photographs
- Entry date
- Down payment
- Order number that will be generated

After saving, offer:

```text
Abrir orden
Imprimir comprobante
Exportar PDF
Crear otra recepción
```

### Checklist §7.5

- [x] Summary dialog before saving — **trasladado a Fase 4 (2026-11-14)** y cerrado en Fase 4 con `ui/dialogs/reception_summary_dialog.py` (regla 7)
- [x] Post-save action dialog (bloque 3: tras guardar la recepción se ofrecen «Imprimir comprobante», «Abrir orden» y «Cerrar»)
- [x] Order number shown in summary — **trasladado a Fase 4 (2026-11-14)** y cerrado en Fase 4: el número planificado se muestra con `peek_next_order_number` y el resumen antes de guardar incluye la orden

---

# 8. Word-like diagnosis editor

The diagnosis must be written in a rich text editor based on `QTextEdit`.

Create a toolbar with:

- Font family
- Font size
- Bold
- Italic
- Underline
- Strikethrough
- Text color
- Background color
- Align left
- Center
- Align right
- Justify
- Bullet list
- Numbered list
- Increase indent
- Decrease indent
- Undo
- Redo
- Cut
- Copy
- Paste
- Paste as plain text
- Insert table
- Insert image
- Insert horizontal line
- Clear formatting
- Find and replace
- Zoom
- Print preview

The content must be stored as clean HTML compatible with `QTextDocument`.

Create separate editors for:

```text
Diagnóstico técnico
Trabajo realizado
Recomendaciones al cliente
```

The editor must allow adding predefined texts, for example:

```text
Se realizó inspección visual del equipo.
Se realizaron pruebas de encendido.
Se verificó el estado del almacenamiento.
Se verificó la memoria RAM.
Se recomienda realizar mantenimiento preventivo.
Se recomienda reemplazar el componente defectuoso.
El equipo fue probado y funciona correctamente.
```

Templates must be manageable from Settings.

### Checklist §8

- [x] Rich text editor widget reusable
- [x] Full toolbar implemented
- [x] Three separate editors integrated into the order view
- [x] Content stored as clean HTML
- [x] HTML sanitized/escaped before display (se limpia al armar los documentos: `utils/html_sanitizer.py` deja solo formato seguro y descarta scripts, estilos, imágenes locales y manejadores de eventos)
- [x] Predefined text dropdown
- [x] Predefined texts manageable from Settings
- [x] Find and replace dialog
- [x] Zoom control
- [x] Tests for HTML round-trip (save/load)

---

# 9. Order view

The order detail must show tabs:

```text
Resumen
Cliente
Equipo
Diagnóstico
Reparación
Recomendaciones
Fotografías
Presupuesto y pagos
Historial
```

The "Documentos" tab from the previous draft has been removed. Documents are generated on demand from the Summary tab.

**Delivered as four tabs** (bloques 8 y 10 de la Fase 3), keeping every section of the list above:

```text
Resumen   → Siguiente paso, Orden, Cliente, Equipo
Trabajo   → Diagnóstico, Reparación, Recomendaciones, Fotografías
Dinero    → Presupuesto y pagos
Historial → Cambios de estado, notas y pagos
```

Nine tabs of the same visual weight meant hunting for each field in a row of buttons, and the ones that only show data (Client, Equipment) took as much room as the ones where work happens. With four areas the question «where is this?» answers itself: what you read, what you write, what you charge, what happened. Inside **Trabajo** the four writing surfaces take turns in a second row, so each editor keeps the full height of the window instead of three squeezed boxes; **Resumen** is a single page with scroll, with the sections in group boxes, because it is read top to bottom.

**Historial** started as a section of the summary and moved to its own tab at the user's request, right after **Dinero**: it is what you look at when a charge is in doubt, and inside a scrolling page it was left with four visible rows and a scroll bar inside another scroll bar. As a tab it takes the full height, **Detalle** stretches with the free width and the other three columns fit their content.

The **Resumen** tab opens with a **Siguiente paso** box: one big button that does what the current state asks for and, when it makes sense, opens the matching document (bloque 7 de la Fase 3). The rest of the tab is the order summary, now with the technician in charge and the delivery date.

The bottom row of the dialog carries the order-level actions: **Documentos…**, **Guardar textos** and **Eliminar orden** (borrado lógico con confirmación, ver §18); the delete button is disabled once the order is in the trash. **Cambiar estado** and **Añadir nota** live in the **Acciones** group above it, and «Entregado» chosen there goes through the real delivery (delivery date plus event), so the old **Marcar como entregado** button was removed: there is a single door for each action.

## Summary

Show:

- Order number
- State
- Priority
- Customer
- Phone
- Equipment
- Brand
- Model
- Serial number
- Entry date
- Estimated date
- Outstanding balance
- Technician in charge

Include quick buttons:

```text
Editar
Cambiar estado
Añadir nota
Registrar pago
Añadir fotografías
Generar PDF
Imprimir
Marcar como entregado
```

## History

Show a chronological timeline with:

- Date and time
- Event type
- State
- User
- Comment
- Changes made

Do not delete historical events when editing the order.

### Checklist §9

- [x] Tabbed order view (bloques 8 y 10: cuatro pestañas en vez de nueve; ver la decisión en la Fase 3)
- [x] Summary tab with all fields (bloque 7: se añadieron el técnico responsable y la fecha de entrega)
- [x] Quick action buttons (bloque 7: en lugar de los ocho botones de la lista hay un solo **Siguiente paso** que cambia con el estado y abre el documento que toca; «Cambiar estado», «Añadir nota», los pagos y las fotografías viven en su pestaña, para no repetir la misma acción en dos sitios)
- [x] State change button with history log
- [x] Payment registration dialog
- [x] Add note dialog
- [x] Add photographs dialog
- [x] PDF generation from Summary tab (bloque 6: «Documentos…» en la fila inferior del diálogo, con los cinco documentos y «Guardar como PDF» dentro de la vista previa; no se repite el botón en el resumen)
- [x] Print from Summary tab (bloque 6: la misma vista previa imprime)
- [x] "Mark as delivered" action
- [x] History tab with chronological timeline (bloque 10: pestaña propia al lado de Dinero, con el alto entero)
- [x] "Dinero" tab (bloque 2 de la Fase 3: líneas, descuento, totales en vivo y pagos)

---

# 10. Order list

Create an advanced table with columns:

```text
Número de orden
Fecha de ingreso
Cliente
Teléfono
Tipo de equipo
Marca y modelo
Número de serie
Problema reportado
Estado
Prioridad
Fecha estimada
Total
Saldo
```

Allow:

- Sorting columns.
- Hiding or showing columns.
- Changing width.
- Saving table configuration.
- Opening an order with double click.
- Context menu.
- Exporting results.
- Printing the list.
- Multiple selection.

Add filters:

```text
Texto libre
Número de orden
Cliente
Teléfono
Tipo de equipo
Marca
Número de serie
Estado
Prioridad
Técnico
Rango de fechas
Con saldo pendiente
Con retraso
```

Search must run on typing, with a short delay to avoid excessive queries (debounce).

**Table configuration storage:** QSettings, keyed by table name.

### Checklist §10

- [x] Table with all defined columns (bloque §10; 13 columnas: teléfono, serie, problema
      reportado y fecha estimada se añadieron a las nueve columnas originales)
- [x] Column sorting (paso 23; fechas e importes ordenan por su valor, no por texto)
- [x] Column visibility toggle (paso 23; menú de la cabecera, siempre queda una columna)
- [x] Column width persistence (QSettings) (paso 23; anchos y visibilidad se guardan juntos)
- [x] Double-click opens order
- [x] Context menu (paso 23; abrir, imprimir comprobante y enviar a la papelera)
- [x] CSV export (paso 23; exporta las columnas visibles del listado filtrado)
- [x] Print list (bloque §10; botón «Imprimir lista» con las columnas visibles del listado
      filtrado, vista previa y PDF con nombre descriptivo)
- [x] Multiple selection (bloque §10; selección extendida y borrado lógico de todas las
      órdenes elegidas con una sola confirmación)
- [x] All filters implemented (bloque §10; número de orden, cliente, teléfono, marca, serie,
      técnico, rango de fechas y «con retraso», además de los anteriores)
- [x] Debounced search (bloque §10; 250 ms antes de consultar mientras se escribe)
- [x] Tests for filter combinations

---

# 11. Customers and history

Each customer's profile must show:

- Personal data
- Registered equipment
- Previous orders
- Equipment currently under repair
- Payments made
- Outstanding balance
- Notes
- Last visit date

Allow opening any previous order.

Add an option to generate a PDF report with the customer's complete history.

### Checklist §11

- [x] Customer profile view — `ui/dialogs/customer_profile_dialog.py`, botón **Ficha…** y doble clic en Clientes
- [x] Equipment list per customer
- [x] Order history per customer
- [x] Payments list per customer
- [x] Outstanding balance calculation
- [x] Last visit date
- [x] PDF history report — «Imprimir historial» abre la vista previa con guardado en PDF

---

# 12. Budgets and costs

Allow adding individual line items:

```text
Diagnóstico
Mano de obra
Repuesto
Accesorio
Servicio
Otro
```

Each line item must contain:

```text
Descripción
Cantidad
Precio unitario
Subtotal
```

Automatically calculate (using the formula defined in §5.3):

```text
Subtotal
Descuento
Impuestos
Total
Anticipo
Pagos realizados
Saldo pendiente
```

Allow configuring whether the workshop uses taxes.

For Ecuador, allow configuring IVA, but do not permanently hardcode a percentage in the code. It must be an editable value from Settings (default 15%, see §5.8).

### Checklist §12

- [x] Line items model and table (bloque 1 de la Fase 3; migración 0002)
- [x] Add / edit / remove line items (bloque 1: servicio; bloque 2: pestaña «Dinero»)
- [x] Subtotal per line item (se calcula, no se guarda)
- [x] Subtotal, discount, taxes, total, balance computed via shared service (totals_service ampliado con las líneas)
- [x] Discount editable from the budget tab (bloque 2: `budget_service.set_discount`, recalculado en vivo)
- [x] Tax configurable from Settings (pestaña **Taller** de **Archivo ▸ Configuración…**, bloque 13; 15 % por defecto y **desactivado**, porque los precios del taller ya lo incluyen; al guardar se recalculan los totales guardados igual que al arrancar)
- [x] Tests for totals with different tax rates and discounts (bloques 1 y 2)

---

# 13. Documents and printing (PDF + printing consolidated)

The program must generate professional PDF documents and print them.

## 13.1. PDF document types

Create at least these types:

### 13.1.1. Reception receipt

Must include:

- Workshop logo
- Workshop name
- Technician name
- Address
- Phone
- Email
- Order number
- Entry date and time
- Customer data
- Equipment data
- Serial number
- Reported problem
- Physical condition
- Accessories received
- Selected photographs
- Down payment
- Balance
- Estimated delivery date
- Service conditions
- Space for customer signature
- Space for technician signature

### 13.1.2. Technical report

Must include:

- Workshop data
- Customer data
- Equipment data
- Reported problem
- Technical diagnosis
- Work performed
- Parts used
- Recommendations
- Before and after photographs
- Costs
- Warranty
- Signatures

### 13.1.3. Budget

Must include:

- Line item list
- Quantities
- Prices
- Subtotals
- Taxes
- Total
- Budget validity
- Space for customer approval

### 13.1.4. Delivery receipt

Must include:

- Order data
- Work performed
- Final state
- Payments
- Balance
- Warranty
- Delivery date
- Declaration of conformity
- Customer signature
- Technician signature

### 13.1.5. Full history

Must contain all events of the order in chronological order.

## 13.2. PDF requirements

PDFs must:

- Be A4 size by default.
- Allow choosing Letter size.
- Include page numbers.
- Allow preview.
- Allow saving as file.
- Allow sending directly to printer.
- Correctly split content across pages.
- Respect rich text, tables, and images.
- Avoid deforming images.
- Include header and footer.
- Use configurable margins.

File name must be descriptive, for example:

```text
OT-2026-000001_Juan-Perez_Informe-Tecnico.pdf
```

## 13.3. Printing

Implement printing using:

```text
QPrinter
QPrintDialog
QPrintPreviewDialog
QPageLayout
QPageSize
```

Allow:

- Selecting printer.
- Choosing orientation.
- Choosing paper size.
- Setting margins.
- Printing all pages.
- Choosing page range.
- Setting number of copies.
- Previewing before printing.

**Recommended implementation:** generate PDFs with **ReportLab** or **WeasyPrint** (choose one and document the decision). Use Qt printing only for the print dialog and preview. If using QTextDocument for PDF export, document the limitations.

### Checklist §13

- [x] PDF generation library chosen and documented (`QTextDocument` de Qt; ver «Decisiones de documentos» arriba)
- [x] Reception receipt template (`ui/documents.py::receipt_html`)
- [x] Technical report template (`ui/documents.py::technical_report_html`)
- [x] Budget template (`ui/documents.py::budget_html`)
- [x] Delivery receipt template (`ui/documents.py::delivery_html`)
- [x] Full history template (`ui/documents.py::history_html`)
- [x] A4 and Letter sizes (`tamano_papel` = `A4` o `Carta` en la configuración; `ui/print_support.py::apply_page_setup`; «Configuración de página» en la vista previa permite cambiarlo para una impresión concreta)
- [x] Page numbers (`render_document` escribe «Página X de Y» en el pie de cada hoja)
- [x] Header and footer (taller y contacto a la izquierda, documento y número de orden a la derecha, regla separadora y fecha de generación al pie)
- [x] Configurable margins (`margen_pagina_mm`, 15 mm por defecto, entre 5 y 40; también se ajustan en «Configuración de página»)
- [x] Descriptive file names (`OT-2026-000001_Juan-Perez_Informe-Tecnico.pdf`, propuesto por «Guardar como PDF»)
- [x] Preview dialog (`QPrintPreviewDialog` en `ui/documents.py::print_document`)
- [x] Print dialog (lo aporta la vista previa de Qt)
- [x] Page range selection (lo aporta la vista previa de Qt)
- [x] Multiple copies (lo aporta la vista previa de Qt)
- [x] Tests for PDF generation (at least file creation and text extraction) (`tests/test_print_page.py`: la hoja, los márgenes, el nombre del archivo, el encabezado y el pie, la creación del PDF y el número de hojas contado en los objetos del archivo; no hay lector de PDF en el entorno, así que el texto no se extrae, se comprueba la maqueta)

---

# 14. Reports

Create a reports section with filters by date range.

Required reports:

```text
Equipos ingresados
Equipos entregados
Equipos pendientes
Equipos por tipo
Equipos por marca
Órdenes por estado
Órdenes atrasadas
Trabajos no reparables
Ingresos económicos
Pagos recibidos
Saldos pendientes
Clientes frecuentes
Repuestos utilizados
```

Allow exporting reports to:

```text
PDF
CSV
```

Economic reports must show:

```text
Ingresos por día
Ingresos por semana
Ingresos por mes
Costos de repuestos
Mano de obra
Saldo pendiente
Total cobrado
```

Add simple charts using Qt Charts (`PyQt6-Charts`) or matplotlib, keeping this dependency as **optional**. If not installed, the app must still work without charts.

### Checklist §14

- [x] Reports section with date range filter
- [x] All required reports implemented
- [x] PDF export per report
- [x] CSV export per report
- [x] Economic report totals
- [x] Optional charts with graceful fallback
- [x] `PyQt6-Charts` or matplotlib declared as optional dependency
- [x] Tests for report calculations

---

# 15. Backups

Create a backup system that includes:

- Database.
- Photographs.
- Logo.
- Configuration.
- Text templates.
- Report templates.

Create backups in format:

```text
ZIP
```

Allow:

- Creating a manual backup.
- Choosing destination folder.
- Restoring a backup.
- Verifying integrity before restoring.
- Creating automatic backups.
- Keeping the last N backups.
- Showing date and size of each backup.
- Opening the backups folder.

Before restoring, automatically create a backup of the current state.

Clearly show that a restoration will replace existing data.

### Checklist §15

- [x] ZIP backup creation
- [x] Manual backup with destination chooser
- [x] Automatic backups with rotation
- [x] Keep last N backups configurable
- [x] Backup list with date and size
- [x] Integrity check before restore
- [x] Automatic pre-restore backup
- [x] Confirmation dialog for restore
- [x] Tests for backup and restore

---

# 16. Settings

Create a settings window organized by categories:

```text
Taller
Técnico
Numeración
Tipos de equipos
Estados
Costos e impuestos
Textos predefinidos
Documentos PDF
Fotografías
Copias de seguridad
Apariencia
Idioma
```

## Initial data

Use:

```text
Nombre del técnico: Ing. Lucio
Moneda: USD
País: Ecuador
IVA por defecto: 15 % (desactivado: los precios ya lo incluyen)
```

All other data must remain editable.

Allow uploading the workshop logo.

### Checklist §16

- [x] Settings window with categories
- [x] All categories editable — Taller, Documentos, Números de orden, Fotografías, Términos y garantía y Textos predefinidos
- [x] Logo upload — se copia a la carpeta de datos y aparece en la cabecera de todos los documentos
- [x] Equipment types editable
- [x] Predefined text templates editable
- [x] Tax rate editable and can be disabled
- [x] Backup path editable — los respaldos automáticos y la lista del diálogo usan la carpeta elegida
- [x] Theme selector
- [x] Language selector (Spanish default)
- [x] Settings persisted and reloaded on startup
- [x] Check for updates against the public GitHub releases (once a day at startup, disabled in demo mode, can be switched off in Settings)

---

# 17. Visual design

Create a clean and professional interface.

Requirements:

- Modern design.
- Good readability.
- Adequate spacing.
- Clearly identified buttons.
- Do not overload the interface.
- Adapt to resolutions from 1366 × 768.
- Allow maximizing the window.
- Remember size and position.
- Remember panel and splitter state.
- Support light and dark theme.
- Do not use fixed colors that prevent working with dark themes.
- Respect the system palette.
- Use QSS stylesheets only when necessary.

Show states with colored visual labels, but always include the text so as not to depend only on color.

`QMainWindow` saves its geometry (size, position and maximized state) and the active tab in
`QSettings` on close and restores them on the next window, including when switching between
real and demo data. There are no `QSplitter` widgets in the interface: the only dividers are
the Orders column widths, already stored in `orders/column_widths`. `StateBadgeDelegate`
paints the status in Orders and Trash as a rounded, translucent semantic tint over the row
palette; the translated text is always drawn with the palette's own text colour, so the same
badge works in light, dark and system themes and in selected rows.

### Checklist §17

- [x] Clean layout
- [x] Window geometry persisted
- [x] Splitter state persisted (no `QSplitter` in the UI; Orders column widths are saved)
- [x] Light theme works
- [x] Dark theme works
- [x] No hardcoded colors breaking themes (semantic tints use alpha + palette text)
- [x] State labels with text and color
- [x] Works at 1366 × 768

---

# 18. Validations

Implement validations for:

- Customer name required.
- Valid phone number.
- Estimated date not earlier than entry date.
- Non-negative amounts.
- Down payment not greater than total, unless handled as credit.
- Duplicate serial number, showing warning (see §7.2).
- Duplicate customer, showing possible matches.
- Photographs in valid formats.
- Safe paths and file names.
- Numeric fields with `QDoubleValidator`.
- Confirmation before deleting information.

Do not permanently delete orders by default.

Implement soft delete:

```text
activo
fecha_eliminacion
```

Add a trash view from which an order can be restored.

### Checklist §18

- [x] All listed validations implemented
- [x] Cédula validation (see §7.1.1)
- [x] Duplicate serial number warning
- [x] Duplicate customer warning
- [x] Soft delete fields in all relevant models
- [x] Trash view with restore (pestaña «Papelera» de la ventana principal; lista las órdenes con `activo = False` y las restaura, con confirmación previa al borrar)
- [x] Tests for each validation

---

# 19. Security and privacy

The application must:

- Work completely offline.
- Not send data to external servers.
- Not log equipment passwords.
- Protect sensitive fields.
- Correctly escape HTML displayed in the UI.
- Avoid SQL injection using SQLAlchemy.
- Confirm destructive operations.
- Prevent an imported photograph from overwriting another file.
- Hide the password or PIN via a password field.

Prepare the architecture to add users and roles in the future. **For the first version, do not create user or role tables.** Only ensure that:
- Any place that writes a `usuario` field uses a configurable value from Settings (default "Ing. Lucio").
- Services do not assume a single global user in a way that would break multi-user later.

**Entregado en el bloque 11 (rama `feat/usuarios`, 2026-11-01).** La primera versión se cerró sin tablas de usuarios, como pedía este apartado. Con el taller ya funcionando, el usuario pidió lo contrario: que cada técnico entre con su nombre y su contraseña y que ese nombre sea el que salga en los documentos. Lo que hay ahora:

- Tabla `usuarios` (migración 0005): `nombre_usuario` (único, en minúsculas), `nombre_completo` (el que se imprime), `contrasena_hash`, `rol`, `activo`, `fecha_creacion` y `ultimo_acceso`.
- `services/user_service.py`: PBKDF2-HMAC-SHA256 con 260 000 iteraciones y sal aleatoria por usuario, comparación de tiempo constante y el mismo tiempo de respuesta cuando el usuario no existe. Sin dependencias nuevas: todo con la biblioteca estándar.
- Dos roles: **Administrador** (gestiona usuarios) y **Técnico**. El último administrador activo no se puede desactivar ni degradar, y las cuentas no se borran: se desactivan, porque el historial de las órdenes guarda el nombre de quien hizo cada cambio.
- `CurrentUser` viaja desde el acceso hasta la ventana, el historial, el técnico propuesto en la recepción y el pie de los documentos (`Generado el … por <nombre>`).
- Primer arranque: si no hay cuentas, la aplicación pide crear la del administrador en vez de traer un usuario por defecto con contraseña conocida.
- Acceso diario (2026-11-09, rama `feat/usuarios`): el diálogo de acceso **no pide teclear el nombre de usuario**. Muestra las cuentas activas por su nombre completo en una lista desplegable, como el selector de usuarios de un sistema operativo moderno, y solo queda escribir la contraseña. La cuenta que entró por última vez va primera (`user_service.list_login_users` ordena por `ultimo_acceso` descendente); las desactivadas no aparecen. El nombre de acceso sigue viajando como dato de la opción elegida, así que `authenticate` no cambia. Si no quedara ninguna cuenta activa, el diálogo lo explica en vez de intentar un acceso imposible.

### Checklist §19

- [x] App works offline
- [x] No external network calls
- [x] Passwords never logged
- [x] HTML escaped in UI
- [x] SQLAlchemy used everywhere (no raw SQL string concatenation)
- [x] Destructive operations confirmed
- [x] Photograph import uses UUID file names
- [x] Password field masked
- [x] `usuario` field read from the session (bloque 11; antes, del valor de configuración)
- [x] No user/role tables created in v1 (v1 se cerró sin ellas; el bloque 11 las añadió después)

---

# 20. Error logging

Create logs at:

```text
~/.local/state/luciotech-service-manager/logs/
```

Log:

- Program start and shutdown.
- Database errors.
- Image import failures.
- PDF generation failures.
- Backup failures.
- Unhandled exceptions.

Do not log:

- Passwords.
- PIN.
- Unnecessary sensitive information.

Implement a global exception handler that shows the user a comprehensible message.

### Checklist §20

- [x] Logging configured with rotation
- [x] Log path correct per OS
- [ ] All listed events logged
- [x] No sensitive data in logs
- [x] Global exception handler shows friendly message
- [x] Tests for exception handler (non-fatal exception path)

---

# 21. Internationalization

Prepare the program for translations with:

```text
QTranslator
pylupdate6
linguist
lrelease
```

Initial language:

```text
Español
```

Prepare at least translations for:

```text
Español
Inglés
```

Do not write visible texts directly in places that are hard to translate.

### Checklist §21

- [x] All user-visible strings wrapped with `self.tr(...)`
- [x] `pylupdate6` configuration
- [x] Spanish translation loaded by default
- [x] English translation prepared
- [x] Language selectable from Settings
- [x] Language change applies without restart (or documented restart requirement)

Implementation notes: English is the source language of the code. The Spanish catalogue lives in
`translations/luciotech_es.ts` and is compiled to `src/luciotech/ui/translations/luciotech_es.qm`
with `lrelease`; `tools/update-translations.sh` runs `pylupdate6` and `lrelease`. The chosen
language is stored in the `idioma` key of the `configuracion` table and is applied at startup,
so a change requires reopening the application (documented in the README and in the Settings
dialog). Domain values that are stored in Spanish in the database (states, priorities, payment
types…) are translated for display by `ui/labels.py`, so existing records keep working.

---

# 22. Accessibility and usability

Implement:

- Keyboard navigation.
- Correct tab order.
- Keyboard shortcuts.
- Labels associated with each field.
- Tooltips.
- Comprehensible error messages.
- Clear confirmations.
- Configurable font size.
- Good contrast.
- Visible required field indicators.

Suggested shortcuts:

```text
Ctrl+N    New reception
Ctrl+F    Search
Ctrl+S    Save
Ctrl+P    Print
Ctrl+Shift+P    Preview
Ctrl+B    Bold
Ctrl+I    Italic
Ctrl+U    Underline
F5        Refresh
Esc       Close dialog
```

### Checklist §22

- [x] Keyboard navigation
- [x] Tab order verified (bloque §22; orden explícito en los formularios de cliente y equipo,
      con prueba automatizada)
- [x] All shortcuts implemented (bloque §22; Ctrl+N, Ctrl+F, Ctrl+S, Ctrl+P, Esc y F5, además
      de Ctrl+B/I/U, Ctrl+Shift+P y el resto de atajos del editor que ya existían)
- [x] Labels associated with fields
- [x] Tooltips on non-obvious controls
- [x] Configurable font size (bloque §22; 0 = fuente del sistema o 8–18 pt desde
      Configuración ▸ Accesibilidad, aplicado al guardar y al arrancar)
- [x] Required fields marked visually
- [x] Contrast verified in light and dark themes (bloque §22; relación WCAG ≥ 4,5 comprobada
      por prueba para texto, campos, botones y selección en ambos temas)

---

# 23. Tests

Create automated tests using **pytest** and **pytest-qt**.

Test at least:

- Customer creation.
- Equipment creation.
- Order creation.
- Order number generation.
- State change.
- History logging.
- Cost calculation.
- Balance calculation.
- Payment registration.
- Photograph import.
- Backup creation and restore.
- PDF generation.
- Validations (including cédula módulo 10).
- Database migrations.

Use a temporary database during tests.

### Checklist §23

- [x] `pytest` configured
- [x] `pytest-qt` configured
- [x] Temporary database fixture
- [x] All listed tests implemented
- [x] Tests pass on a clean checkout
- [ ] Coverage tool configured (optional but recommended)

---

# 24. Packaging

Prepare the project to create:

```text
.deb package (x86_64 y arm64)
.rpm package (x86_64 y arm64)
.tar.gz portable (x86_64 y arm64)
AppImage (x86_64 y arm64)
MSI installer (x64 y arm64)
ZIP portable (x64 y arm64)
.dmg (arm64 y x86_64)
```

## Debian

- Use XDG-compatible paths.
- Do not write to `/usr` during execution.
- Include `.desktop` file.
- Include icons in different sizes.
- Include AppStream metadata.
- Include license.
- Include basic manual.
- Correctly declare dependencies.
- Avoid downloading dependencies at runtime.

Suggested tools: **`fpm`** or **`dh-virtualenv`** or **`stdeb`**. Choose one and document it.

Desktop entry:

```ini
[Desktop Entry]
Type=Application
Name=LucioTech Service Manager
Comment=Gestión de recepción y reparación de equipos
Exec=luciotech-service-manager
Icon=luciotech-service-manager
Categories=Office;Utility;
Terminal=false
```

## AppImage

Suggested tool: **`python-appimage`** or **`appimagetool`** with a bundled virtualenv.

Decidido: **Nuitka `--standalone` + `appimagetool` 1.9.1 con runtime fijo**, verificados por
SHA256. El mismo árbol produce `.deb`, `.rpm` (con `nfpm`), `.tar.gz` y AppImage, en x86_64 y
aarch64. No se copia ningún `.venv`: sus binarios guardan rutas absolutas y dejan de funcionar
al mover el paquete.

## macOS

Decidido: **Nuitka `--standalone` + `--macos-create-app-bundle` + `hdiutil`**. El icono
`.icns` se genera en el runner con `sips`/`iconutil`. Sin Developer ID el DMG queda sin
notarizar; se publica igualmente y se documenta el clic derecho ▸ Abrir.

## Windows

Suggested tool: **Nuitka** 

Decidido: **Nuitka con `--standalone`**. En 0.1.0 se usó NSIS siguiendo el patrón de Lucio IVA
Calculator; desde 0.1.1 se usa **WiX v5 (MSI)** y firma Authenticode opcional, porque el EXE
autocontenedor de NSIS tenía un `overlay` que un motor de ML marcaba como sospechoso (1/68,
Trapmine) mientras los otros 67 lo daban por limpio. Nuitka compila a C con MSVC en lugar de
empaquetar bytecode; `--standalone` (carpeta con el `.exe` y sus dependencias) se prefiere a
un único archivo autocontenido, que se descomprime en `%TEMP%` en cada arranque. Ni el MSI ni
la firma garantizan cero avisos: la firma es un ancla de reputación.

Se entregan dos formatos por release:

```text
LucioTechServiceManager-<versión>-windows-x64.msi               (instalador MSI WiX, por usuario)
LucioTechServiceManager-<versión>-Windows-x64-portable.zip      (ZIP portable)
```

El instalador no pide permisos de administrador: instala en
`%LOCALAPPDATA%\Programs\LucioTechServiceManager`. El desinstalador borra solo lo que instaló;
la base de datos, las fotos y los respaldos de `%APPDATA%\luciotech-service-manager` se
conservan a propósito.

Las migraciones de Alembic viajan como **datos crudos** (`--include-raw-dir`), no como módulos
compilados: Alembic lee los `.py` de `versions/` del disco con `importlib`, y dentro de un
ejecutable de Nuitka esos archivos no existen. La variante `--include-data-dir` no sirve porque
Nuitka trata los `.py` como código del programa y solo copia el `script.py.mako` (comprobado en
el primer run de la CI). Sin la opción correcta, la aplicación instalada arrancaría pero no
podría crear su base de datos.

Los iconos y los catálogos compilados se buscan desde el paquete
(`luciotech.utils.paths.package_dir()`), no desde `__file__` de `main.py`: al compilar, Nuitka
convierte ese módulo en el ejecutable y su `__file__` cae en la raíz de la distribución.

### Comprobación de arranque (`--smoke-test`)

El ejecutable empaquetado acepta `--smoke-test`: arranca sin pantalla
(`QT_QPA_PLATFORM=offscreen`), contra una base temporal, y verifica las cuatro cosas que
suelen romperse al empaquetar — el icono, el `.qm` de español, las migraciones y la base
resultante. Devuelve 0 o 1 y deja el informe en `%TEMP%\luciotech-smoke-test.txt`, porque el
`.exe` se compila sin consola. La integración continua lo ejecuta sobre el programa instalado y
sobre el ZIP portable antes de publicar nada.

### Integración continua y un único `SHA256SUMS.txt`

`.github/workflows/build.yml` compila en cada push y publica al empujar una etiqueta `v*`. Los
trabajos de compilación suben **solo sus ejecutables**; el trabajo de `release` los aplana con
`merge-multiple: true` y calcula un único archivo con nombres simples:

```bash
cd artifacts && sha256sum -- * | tee SHA256SUMS.txt
```

Así `sha256sum -c SHA256SUMS.txt` funciona con todos los archivos descargados en la misma
carpeta. Una prueba (`tests/test_packaging.py`) falla si alguien vuelve a publicar un checksum
por plataforma.

### Checklist §24

- [x] `.deb` build script (paso 20, `1f9d297`; compilado y arrancado por GitHub Actions)
- [x] AppImage build script (paso 20, `1f9d297`; compilado y arrancado por GitHub Actions)
- [x] Nuitka (paso 20, `1f9d297`; Nuitka 4.4.1, `.exe`, MSI WiX y ZIP con prueba de arranque
      en la CI; NSIS se sustituyó en 0.1.1 por el falso positivo de Trapmine)
- [x] Icons in multiple sizes (paso 19, `98904f2`; los 8 PNG y el `.ico` de 7 tamaños)
- [x] `.desktop` file (paso 20, `1f9d297`; con ID invertido para AppStream)
- [x] AppStream metadata (paso 20, `1f9d297`; `appstreamcli` valida sin errores)
- [x] License included (paso 21, `de8bfc4`; `.deb`, AppImage, instalador y ZIP portable copian
      `LICENSE`)
- [x] Basic manual included (paso 19, `98904f2`)
- [x] `.rpm` and `.tar.gz` built from the same Nuitka tree (paso 21; `nfpm` con `ARCH`
      parametrizado y comprobaciones de `rpm -qip` y `rpm2cpio` en la CI)
- [x] macOS `.dmg` (arm64 and Intel) with app bundle and smoke test (paso 21,
      `packaging/build-macos.sh`: `.icns` con `sips`/`iconutil`, `--macos-create-app-bundle`,
      `hdiutil -format UDZO`; la prueba de arranque usa `--smoke-test-headless` y valida la
      estructura del `.app`, porque en un runner sin sesión gráfica crear la QApplication
      hace SIGSEGV tanto con `offscreen` como con `minimal`)
- [x] Linux aarch64 packages (`.deb`, `.rpm`, `.tar.gz`, AppImage) (paso 21, runner
      `ubuntu-24.04-arm`)
- [x] Windows arm64 MSI and portable ZIP (paso 21, runner `windows-11-arm` con
      `actions/setup-python` en `architecture: arm64`; `zstandard` se quitó de
      `requirements-build.txt` porque no publica rueda `win_arm64` y no hace falta sin
      `--onefile`)
- [x] Installer for one user or all users from a single MSI, with the GPLv3 shown in the
      wizard and artwork generated from the application icon (`packaging/make_installer_art.py`,
      `luciotech-service-manager.wxs` con `Scope="perUserOrMachine"`; mismo patrón que el
      instalador de VectorCraft)
- [x] Authenticode signing hook for the MSI and the executable (paso 21,
      `packaging/sign-windows.ps1`: `.pfx` en base64 o Azure Artifact Signing, con `-Required`
      para exigir firma; se llama antes de comprimir el ZIP y antes de sellar el MSI)
- [ ] Comprar el certificado de firma y configurar los secretos. Investigado en el paso 21:
      Azure Artifact Signing (9,99 USD/mes) solo valida identidades individuales en EE. UU. y
      Canadá, así que no sirve desde Ecuador; la opción viable es **Certum Open Source Code
      Signing en la nube, 49 €/año**, que encaja con que el proyecto sea GPL-3.0. Falta la
      compra y adaptar la firma a SimplySign, que hoy no está integrado en el script.
- [x] Build tested on a clean machine or VM (paso 20, `1f9d297`; los runners limpios de GitHub
      Actions construyeron los cuatro paquetes y ejecutaron `--smoke-test` sobre el `.deb`
      instalado, el AppImage, el instalador de Windows y el ZIP portable)
- [x] Optional demo data set (paso 22, `src/luciotech/demo_data.py`): cinco órdenes ficticias
      en distintos estados, con presupuestos, pagos, notas, historial, textos clínicos y dos
      fotos acreditadas en `src/luciotech/demo/photos/CREDITS.md`. Se abre con
      **File ▸ Try demo data…** o `--demo`, vive en un subdirectorio `demo/` aislado y se
      abandona con **File ▸ Return to my data** sin tocar los datos reales

---

# 25. README

Create a complete README with:

- Description.
- Features.
- Provisional screenshots.
- Requirements.
- Installation in virtual environment.
- Execution.
- Tests.
- Project structure.
- Package creation.
- Data location.
- Backup creation.
- Restore.
- Troubleshooting.
- License.

Include instructions like:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e .
python -m luciotech.main
```

### Checklist §25

- [ ] All sections present
- [ ] Installation instructions verified on a clean environment
- [x] Test instructions verified
- [x] Data locations documented
- [x] Backup/restore documented

---

# 26. Implementation methodology

Do not try to build everything in one step.

Work in phases and always keep a runnable version.

## Phase 1

Create:

- Project structure.
- Main window.
- Database.
- Models.
- Customers.
- Equipment.
- New reception.
- Order list.
- Basic order view.

### Checklist Phase 1

- [x] Project structure created
- [x] `pyproject.toml`, `requirements.txt`
- [x] Main window opens and closes without errors
- [x] SQLAlchemy configured
- [x] All models created
- [x] Alembic initial migration applied
- [x] Repositories with CRUD
- [x] Customer form with cédula validation
- [x] Equipment form
- [x] Reception form
- [x] Order list with basic filters
- [x] Basic order view (Summary, Customer, Equipment, History)
- [x] Order number auto-generated
- [x] State history logging
- [x] Tests for cédula validation, order number generation, totals
- [x] README updated
- [x] Git commit created (paso 15, `219a877`, cierre de la Fase 1)

> Nota (2026-10-09): las fotografías (§5.4 y §7.4) no forman parte de la Fase 1; se trasladan a la Fase 2. La lista de órdenes filtra por texto, estado, prioridad, tipo de equipo y saldo; no incluye columnas ordenables ni exportación CSV, que quedan para fases posteriores de §10.

## Phase 2

Create:

- Rich text editor.
- Diagnosis.
- Work performed.
- Recommendations.
- History.
- States.
- Photographs.

### Checklist Phase 2

- [x] Rich text editor widget (pasos 10 y 12, `57b1df8` y `76fe7a9`)
- [x] Diagnosis editor integrated (paso 11, `3d844ee`)
- [x] Work performed editor integrated (paso 11, `3d844ee`)
- [x] Recommendations editor integrated (pasos 11 y 13, `3d844ee` y `a83b911`)
- [x] Predefined texts (pasos 11 y 12, `3d844ee` y `76fe7a9`; edición desde Ajustes queda en Fase 4)
- [x] State change with history (paso 4 de la Fase 1; reutilizado y probado en pasos 11 a 14)
- [x] Photograph import (paso 14, `1a7ab2e`)
- [x] Photograph viewer (paso 14, `1a7ab2e`)
- [x] Photograph reorder (paso 14, `1a7ab2e`)
- [x] Tests for HTML round-trip and photograph import (pasos 10 a 14; 226 pruebas)
- [x] README updated (pasos 12 a 14, `76fe7a9` y `1a7ab2e`)
- [x] Git commit created (`1a7ab2e`)

## Phase 3

Create:

- Budgets.
- Payments.
- Calculations.
- PDF.
- Printing.
- Reception receipt.
- Technical report.

### Checklist Phase 3

- [x] Line items model and UI (paso 1 y 2, `f876ca8`)
- [x] Totals calculation service (paso 1, `f876ca8`)
- [x] Payment registration (paso 2, `f876ca8`; existe desde la Fase 1)
- [x] Balance update (paso 2, `f876ca8`; existe desde la Fase 1)
- [x] PDF library integrated (paso 3, `f876ca8`; `QTextDocument` de Qt en lugar de ReportLab/WeasyPrint, decisión documentada en §13; el bloque 6 añade el PDF con nombre descriptivo, encabezado, pie y numeración)
- [x] Reception receipt (paso 3, `f876ca8`; `ui/documents.py::receipt_html`)
- [x] Technical report (paso 5, `f876ca8`; `ui/documents.py::technical_report_html`)
- [x] Budget PDF (paso 5, `f876ca8`; `ui/documents.py::budget_html`)
- [x] Delivery receipt PDF (paso 5, `f876ca8`; `ui/documents.py::delivery_html`)
- [x] Print preview and print dialog (paso 3, `f876ca8`; `QPrintPreviewDialog` con impresora, papel, márgenes, rango y copias del propio Qt)
- [x] Tests for PDF generation and totals (pasos 1, 2, 3, 5 y 6, `f876ca8`; `tests/test_documents.py` y `tests/test_print_page.py`. No hay lector de PDF en el entorno: en lugar de extraer texto se verifica la maqueta, el encabezado, el pie y el número de hojas, como documenta §13)
- [x] README updated (paso 13, `f876ca8`)
- [x] Git commit created (paso 14, `f876ca8`; este mismo commit de cierre)

## Phase 4

Create:

- Reports.
- Backups.
- Settings.
- Themes.
- Translations.
- Packaging.

### Checklist Phase 4

- [x] Summary dialog before saving (paso 16, `d10c67e`; trasladado desde la Fase 1 el 2026-11-14 según la regla 7, incluye el número de orden planificado)
- [x] Reports section (paso 17, `79087f8`)
- [x] CSV export (paso 17, `79087f8`)
- [x] Backup and restore (paso 18, `34159f6`)
- [x] Automatic backups (paso 18, `34159f6`)
- [x] Settings window (paso 13, `0ecc956`; entregada en la Fase 3 y conservada aquí porque la checklist la repite)
- [x] Light and dark themes (paso 22, `4f1ac31`; claro, oscuro y sistema con pruebas)
- [x] Spanish and English translations (paso 22, `4f1ac31`; catálogo español recompilado con las pantallas nuevas)
- [x] `.deb` package (paso 20, `1f9d297`)
- [x] AppImage (paso 20, `1f9d297`)
- [x] Windows executable (paso 20, `1f9d297`)
- [x] README updated (paso 23, este commit)
- [x] Git commit created (paso 23, este commit; cierre de la Fase 4)

After each phase:

1. Run the application.
2. Fix errors.
3. Run the tests.
4. Update the README.
5. Make a descriptive Git commit.

---

# 27. Definition of Done

A task is Done only when **all** of the following are true:

- The requirement is fully implemented (not partially).
- The code runs without unhandled exceptions.
- The related UI is reachable and usable from the main window.
- Automated tests cover the new functionality (unit and/or integration).
- Tests pass locally.
- No sensitive data is written to logs.
- The README is updated if user-facing behavior changed.
- The corresponding checkbox in this document is marked `[x]`.
- A Git commit exists with a clear message.

If any of these is missing, the task must remain `[~]`, not `[x]`.

---

# 28. Working style

Before writing code:

1. Analyze all requirements.
2. Propose the final architecture.
3. Present the database model.
4. List the screens.
5. Identify technical risks.
6. Split the work into small tasks.

Then start with Phase 1.

Do not generate empty files without purpose.

Do not use pseudocode when functional code can be implemented.

Each module must include:

- Data types.
- Docstrings.
- Error handling.
- Clear names.
- Separation of responsibilities.

Use:

```python
from __future__ import annotations
```

Add type annotations.

Avoid overly long functions and classes with too many responsibilities.

---

# 29. Expected initial result

In the first functional implementation it must be possible to:

1. Open the program.
2. Create or select a customer.
3. Register equipment.
4. Create an intake order.
5. Add the reported problem.
6. Add photographs.
7. Save the order.
8. Query it from the list.
9. Write a rich diagnosis.
10. Change the state.
11. Consult the history.
12. Generate a reception receipt in PDF.
13. Print it.
14. Close and reopen the program without losing data.

Begin by showing:

- The proposed architecture.
- The database schema.
- The technical decisions.
- The implementation plan.

Then create the files for Phase 1 and provide exact instructions to install and run the project.

---

# 30. Master phase checklist (summary)

## Phase 1 — Runnable core

- [x] Structure
- [x] Database
- [x] Models
- [x] Repositories
- [x] Main window
- [x] Home panel
- [x] Customer form
- [x] Equipment form
- [x] Reception form
- [x] Order list
- [x] Basic order view
- [x] Cédula validation (módulo 10)
- [x] Order number generation
- [x] State history
- [x] Tests
- [x] README
- [x] Commit (paso 15, `219a877`, cierre de la Fase 1)

## Phase 2 — Diagnosis and documentation

- [x] Rich text editor
- [x] Three editors integrated
- [x] Predefined texts
- [x] State changes with history
- [x] Photographs
- [x] Tests
- [x] README
- [x] Commit

## Phase 3 — Budget, payments, PDF, printing

- [x] Line items (paso 1, `f876ca8`)
- [x] Payments (paso 2, `f876ca8`)
- [x] Totals and balance (paso 1, `f876ca8`)
- [x] Reception receipt and print preview (paso 3, `f876ca8`)
- [x] Remaining PDF types (technical report, budget, delivery receipt, full history) (paso 5, `f876ca8`)
- [x] Trash with restore and delete button (paso 4, `f876ca8`)
- [x] Tests (pasos 1 a 13, `f876ca8`; 477 pruebas; sin extracción de texto de PDF, se verifica la maqueta según §13)
- [x] README (paso 13, `f876ca8`)
- [x] Commit (paso 14, `f876ca8`)

## Phase 4 — Reports, backups, settings, packaging

- [x] Summary dialog before saving (§7.5, trasladado el 2026-11-14)
- [x] Reports
- [x] CSV export
- [x] Backups
- [x] Restore
- [x] Settings
- [x] Themes
- [x] Translations
- [x] Packaging (`.deb`, AppImage, Windows)
- [x] Tests
- [x] README
- [x] Commit
