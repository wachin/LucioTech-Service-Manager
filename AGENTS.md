# AGENTS.md

Instrucciones para agentes de IA que trabajen en este repositorio. Léelas antes de tocar código.

## Proyecto

**LucioTech Service Manager**: aplicación de escritorio en Python 3 y PyQt6 para registrar recepción, diagnóstico, reparación y entrega de equipos del servicio técnico del Ing. Lucio. Debe funcionar sin conexión y no enviar datos a servidores externos.

La especificación completa está en `ROADMAP.md`. Es la fuente de verdad para requisitos, esquema y estados de avance.

## Reglas obligatorias

1. **No instalar paquetes sin permiso explícito.** Si el usuario autoriza la instalación en el mensaje, instala dentro del `.venv` del proyecto (nunca en el Python global) y di al terminar qué quedó instalado y en qué versión. Si no hay autorización, detente y da el comando exacto (`pip install <paquete>`). Las consultas de solo lectura (`pip show`, `python -c "import ..."`) están siempre permitidas. El motivo de la regla: el 2026-12-01 un `pip install -r requirements.txt` sin `.venv` activado aterrizó en el Python global y rebajó PyQt6, SQLAlchemy, reportlab, pytest y alembic sin avisar, lo que puede romper otros proyectos del usuario.
2. **Trabajar siempre dentro del `.venv`.** Ejecuta pruebas con `.venv/bin/python -m pytest`.
3. **Haz commit y push de cada bloque cuando la suite completa pase.** El usuario delegó esto el 2026-10-12. Antes de commitear, revisa `git status` y añade solo los archivos del bloque; nunca incluyas secretos ni datos reales. Nunca reescribas el historial ni hagas push forzado.
4. **Un bloque por respuesta.** Escribe código, pruebas y ejecuta la suite completa en la misma respuesta.
5. **No marcar casillas `[x]` del ROADMAP** hasta que la tarea esté implementada, probada y ejecutada. Si está incompleta, usa `[~]`.
6. **No avanzar de fase** si quedan casillas pendientes en la anterior (ROADMAP §0).
7. **No registrar contraseñas ni PIN** en logs, mensajes ni salidas de comandos.
8. **Ocultar secretos al inspeccionar configuración.** Nunca imprimir API keys ni contraseñas completas.

## Comandos

```bash
# Activar el entorno (desde la raíz del proyecto)
source .venv/bin/activate

# Ejecutar la aplicación en Linux (usa el .venv y PYTHONPATH=src)
./run.sh

# Ejecutar con los paquetes de Debian/Ubuntu, sin .venv (Python del sistema)
PYTHONPATH=src python3 -m luciotech.main

# Pruebas completas
.venv/bin/python -m pytest

# Traducciones: extrae los textos y compila cada .ts (pylupdate6 + lrelease)
./tools/update-translations.sh

# Migraciones (la base por defecto está en ~/.local/share/luciotech-service-manager/)
.venv/bin/alembic upgrade head

# Base temporal para pruebas manuales (no toca datos reales)
LUCIOTECH_DATABASE_URL=sqlite:////tmp/luciotech-test.sqlite3 .venv/bin/alembic upgrade head
```

## Estructura

```text
src/luciotech/
├── main.py                   # Punto de entrada: migraciones y ventana principal
├── config.py                 # Nombre, app_id, organización, versión, IVA y textos por defecto
├── database/
│   ├── connection.py         # Motor SQLite, PRAGMA foreign_keys=ON
│   ├── enums.py              # Estados, prioridades, tipos (una sola definición)
│   ├── models.py             # Modelos SQLAlchemy
│   ├── repositories.py       # CRUD por entidad (solo flush, sin commit)
│   ├── migrate.py            # Aplica migraciones al arrancar
│   └── migrations/           # Alembic; versiones en versions/
├── services/                 # Reglas de negocio; reciben la sesión, no hacen commit
│   ├── order_number_service.py    # OT-AAAA-NNNNNN con tabla secuencias
│   ├── totals_service.py          # Fórmula única de totales, IVA y saldo (incluye líneas)
│   ├── state_service.py           # Cambio de estado con historial automático
│   ├── order_service.py           # Creación y borrado lógico de órdenes
│   ├── reception_service.py       # Recepción en una transacción (cliente, equipo, orden)
│   ├── order_query_service.py     # Lista de órdenes con filtros
│   ├── order_detail_service.py    # Pagos, notas y entrega de una orden
│   ├── order_view_service.py      # Datos del cliente y del equipo de la orden
│   ├── clinical_text_service.py   # Diagnóstico, trabajo y recomendaciones (HTML)
│   ├── predefined_text_service.py # Textos predefinidos del editor
│   ├── budget_service.py          # Líneas de presupuesto (§12)
│   ├── photo_service.py           # Fotografías: importación con UUID y EXIF
│   ├── dashboard_service.py       # Conteos del panel de inicio
│   ├── settings_service.py        # Tabla configuracion (clave/valor)
│   ├── user_service.py            # Cuentas, contraseñas PBKDF2 y roles (§19)
│   ├── customer_service.py        # Validación y duplicados de clientes
│   └── equipment_service.py       # Equipos y advertencia por serie repetida
├── ui/
│   ├── main_window.py        # Ventana principal maximizada con pestañas
│   ├── formatting.py         # Formatos de fecha e importe
│   ├── validation_texts.py   # Mensajes de error y nombres de campo
│   ├── documents.py          # Los cinco documentos imprimibles (§13.1)
│   ├── order_actions.py      # Siguiente paso de una orden según su estado (§9)
│   ├── print_support.py      # Tamaño de la vista previa, hoja, encabezado, pie y PDF (§13.2)
│   ├── translations.py       # Carga el idioma elegido y las traducciones de Qt (§21)
│   ├── labels.py             # Etiquetas traducidas de los valores que la base guarda en español
│   ├── translations/         # Catálogos compilados (luciotech_es.qm)
│   ├── dialogs/about_dialog.py   # Créditos del programa (Ayuda ▸ Acerca de…)
│   ├── dialogs/login_dialog.py   # Acceso y creación del primer usuario (§19)
│   ├── dialogs/users_dialog.py   # Alta, edición, contraseña y baja de cuentas
│   ├── dialogs/unlock_dialog.py  # Desbloqueo de la sesión tras la inactividad
│   ├── dialogs/settings_dialog.py # Configuración: taller, documentos, términos y garantía
│   ├── pages/                # Inicio, órdenes, clientes y equipos
│   ├── dialogs/              # Recepción, detalle de orden, fotos, buscar y reemplazar
│   ├── widgets/              # Editor de texto enriquecido (§8)
│   └── resources/            # Iconos Breeze (con CREDITS.md) y fotos de los créditos
└── utils/
    ├── paths.py              # Rutas XDG de datos, adjuntos y logs
    └── validators.py         # Cédula (módulo 10), teléfono y correo
translations/                 # Catálogos .ts editables en Qt Linguist
tools/update-translations.sh  # pylupdate6 + lrelease
tests/                        # pytest y pytest-qt; base temporal por prueba
```

## Convenciones de código

- Usar `from __future__ import annotations` y anotaciones de tipo.
- **Python soportado: 3.10, 3.11, 3.12, 3.13 y 3.14** (`requires-python = ">=3.10,<3.15"`). Debian 13 trae 3.13 por defecto, por eso el rango llega hasta la 3.14. No uses sintaxis ni módulos que solo existan en versiones posteriores a 3.10 sin un sustituto. En particular: importa `StrEnum` desde `luciotech.utils.compat`, nunca desde `enum`; `tomllib` solo se usa a través de `luciotech.utils.compat.read_toml`. Las cadenas f anidadas con la misma comilla, los `except*` y `typing.Self` no están disponibles en 3.10. Además, **SQLAlchemy no puede bajar de 2.0.58**: con 2.0.40 el registro declarativo falla en Python 3.14.
- Docstrings en español en módulos y funciones públicas.
- Importes monetarios con `Decimal`, nunca `float`. Redondeo a centavos con `ROUND_HALF_UP`.
- Consultas solo con SQLAlchemy. No concatenar SQL.
- La UI nunca escribe SQL directamente; pasa por servicios o repositorios.
- El **inglés es el idioma fuente** del código. Los textos visibles van en inglés y envueltos en `self.tr(...)` (o `QCoreApplication.translate` en servicios y documentos). El español vive en `translations/luciotech_es.ts`; no se escriben textos visibles en español directamente en el código (§21).
- Los valores del dominio que se guardan en español en la base (estados, prioridades, tipos de pago…) se traducen al mostrarlos con `ui/labels.py`. No se cambian los valores guardados sin una migración.
- Sin comentarios salvo que expliquen un porqué no evidente.

## Reglas de dominio que no se deben romper

- **Cédula:** módulo 10. No aplicar módulo 11 (eso es para la clave de acceso de facturas).
- **Número de orden:** formato `OT-AAAA-NNNNNN`, generado con la tabla `secuencias` dentro de la transacción. No usar `MAX(id)+1`.
- **Totales:** solo en `totals_service.py`. Fórmula en ROADMAP §5.3.
- **IVA:** **desactivado por defecto** desde `config.py` (los precios del taller ya lo llevan incluido, así que el total es el subtotal); el 15 % sigue configurable y se reactiva con `impuesto_activo`. No dejar el 15 fijo en la lógica.
- **Totales guardados:** al cambiar el IVA hay que recalcular las columnas guardadas de las órdenes (`totals_service.recalculate_stored_totals`, ya se llama al arrancar). Si no, la lista, la papelera y el panel de inicio muestran cifras viejas.
- **Historial de estados:** se crea automáticamente en cada cambio y nunca se borra al editar.
- **Borrado:** lógico (`activo=False`, `fecha_eliminacion`). Cancelar un servicio no es borrarlo.
- **Número de serie repetido:** advertencia no bloqueante.
- **Usuarios:** las contraseñas **nunca** se guardan en claro ni se registran en logs; solo el hash PBKDF2 de `user_service.hash_password`. Las cuentas no se borran, se desactivan, y el último administrador activo no se puede desactivar ni degradar. Desactivar o degradar a otro administrador exige la contraseña de quien lo hace (`set_active(..., actor_password=...)` y `update_user(..., actor_password=...)`). El `nombre_usuario` no se cambia una vez creado porque es la firma del historial.
- **Textos legales:** los términos y la garantía salen de `settings_service` (`service_conditions` y `warranty_conditions`), nunca de literales en `documents.py`. Los cuatro documentos al cliente los imprimen con `_legal_html`; el historial completo, interno, no. Los marcadores se sustituyen al imprimir y el texto se escapa. `garantia_dias` se copia a la orden al crearla y `effective_warranty_days` lo usa como respaldo cuando la orden tiene 0 días (las anteriores al bloque 13); ponerlo en 0 apaga la garantía para todas las órdenes. Solo un administrador abre **Archivo ▸ Configuración…**.

## Datos y ficheros locales

Las rutas de datos son XDG (`~/.local/share/...` y `~/.local/state/.../logs/`). Nunca commitear datos reales de clientes.

### Reglas de `.gitignore` que conviene conocer

- `logs/` ignora **cualquier carpeta llamada `logs`** en el proyecto, no solo la raíz. Si se crea un paquete o módulo con ese nombre dentro de `src/`, cambia la regla a `/logs/` para no ignorarlo por error.
- `*.sqlite3`, `*.sqlite` y `*.db` impiden versionar bases de datos.
- `attachments/` y `backups/` impiden versionar fotos de equipos y copias de seguridad.
- Los temporales de Kate (`*~`, `*.kate-swp`, `.kateproject`, `.kateconfig`) están ignorados.
- Si un archivo ignorado ya estaba versionado, quítalo del índice con `git rm --cached`, sin borrarlo del disco. Si el archivo nuevo debe versionarse, revisa antes si una regla lo excluye (`git check-ignore -v <ruta>`)

## Empaquetado

- La versión que se empaqueta sale **solo** de `VERSION`, en la raíz. Una prueba comprueba que coincide con `config.py` y `pyproject.toml`: si cambias la versión, cambia las tres.
- Los iconos se generan, no se editan a mano: `python tools/make-icons.py` reescribe los PNG de `packaging/icons/hicolor/` y el `.ico` de Windows desde `src/luciotech/ui/resources/icons/app-icon.svg`. El MSI dibuja su propio arte desde ese icono con `python packaging/make_installer_art.py` (BMP de 24 bits para la franja y el fondo del asistente, y RTF de la GPLv3 desde `LICENSE`), no usa los BMP genéricos de WiX ni los del antiguo NSIS.
- **Windows se empaqueta con Nuitka `--standalone` + WiX v5 (MSI)**, nunca con PyInstaller ni con `--onefile`. El MSI se firma con `packaging/sign-windows.ps1` cuando hay secretos (`WINDOWS_CERTIFICATE` o Azure Trusted Signing); sin secretos avisa y sigue. `--onefile` se descomprime en `%TEMP%` en cada arranque y dispara falsos positivos.
- Las migraciones de Alembic van como **datos crudos** (`--include-raw-dir`, en los dos scripts de compilación): Alembic lee los `.py` de `versions/` del disco y dentro del ejecutable no existen. `--include-data-dir` **no sirve**, porque Nuitka trata los `.py` como código y solo copia el `script.py.mako`. Si se quita esta opción, el programa instalado no puede crear la base de datos.
- Los iconos y los `.qm` se resuelven con `luciotech.utils.paths.package_dir()`, nunca desde `__file__` de `main.py`: al compilar, Nuitka lo convierte en el ejecutable y su `__file__` cae en la raíz de la distribución.
- En la CI de Windows, `install-qt-action` instala Python 3.15 y lo pone primero en `PATH`: `setup-python` con 3.12 debe ir **después**, o Nuitka compila con una versión fuera del rango soportado. `tests/test_packaging.py` fija el orden.
- `luciotech.main --smoke-test` debe seguir funcionando: la integración continua lo ejecuta sobre el programa instalado y sobre el ZIP portable. Comprueba el icono, el `.qm`, las migraciones y la base, sin pantalla y contra una base temporal. No lo rompas al tocar el arranque.
- En la CI, los trabajos de compilación suben **solo sus ejecutables**; el único `SHA256SUMS.txt` lo escribe el trabajo de `release` con `merge-multiple: true` y `sha256sum -- * | tee SHA256SUMS.txt`. `tests/test_packaging.py` falla si se vuelve a publicar un checksum por plataforma.
- Las compilaciones **no se ejecutan en el equipo de desarrollo**: Nuitka y NSIS están instalados desde el 2026-12-01, pero WiX no, y compilar PyQt6 ocupa cientos de MB y tarda 10–20 minutos, así que el camino normal es que lo haga GitHub Actions. Falta `dpkg-deb` y `appimagetool` para los paquetes de Linux.

## Documentación que debe mantenerse

- `README.md`: actualizar cuando cambie el comportamiento visible para el usuario.
- `ROADMAP.md`: actualizar casillas al terminar cada tarea y fase.
- Este archivo: actualizar cuando cambien comandos, estructura o reglas.

## Estado actual

- Fases 1 (núcleo), 2 (diagnóstico, textos predefinidos y fotografías), 3 (presupuesto, pagos, PDF e impresión, más cuentas de usuario y Configuración) y 4 (reportes, respaldos, temas, traducciones y empaquetado) **cerradas**. La Fase 4 se cerró con los cuatro paquetes construidos y arrancados en GitHub Actions.
- Bloques 1 a 10 de la Fase 3 entregados: líneas de presupuesto, pestaña Presupuesto y pagos, papelera, los cinco documentos de §13.1 (comprobante de recepción, presupuesto, informe técnico, comprobante de entrega e historial) con selector «Documentos…» en la ventana de la orden, §13.2 (A4/Carta, márgenes, numeración de páginas, encabezado y pie, PDF con nombre descriptivo en `ui/print_support.py`), el bloque 7 (siguiente paso según el estado en el resumen, `ui/order_actions.py`), el bloque 8 (detalle de la orden en pestañas), el bloque 9 (los costos fantasma `costo_repuestos` y `costo_mano_obra` fuera, migración 0004) y el bloque 10 (el historial como pestaña propia al lado de Dinero: cuatro pestañas, Resumen, Trabajo, Dinero e Historial).
- Bloque 11 (rama `feat/usuarios`): **cuentas de usuario**. Tabla `usuarios` (migración 0005), `services/user_service.py` (PBKDF2 con sal, roles Administrador/Técnico, cuentas que se desactivan y no se borran), diálogos de acceso (`ui/dialogs/login_dialog.py`) y de gestión (`ui/dialogs/users_dialog.py`), y el nombre de la sesión en la barra de estado, el historial y el pie de los documentos.
- Bloque 12 (rama `feat/usuarios`, 2026-11-09): el acceso diario **muestra los usuarios activos en una lista desplegable** por su nombre completo en vez de pedir teclear el nombre de usuario; la cuenta del último acceso va primera (`list_login_users`) y las desactivadas no aparecen. El primer arranque sigue pidiendo crear el administrador.
- Bloque 13 (rama `feat/usuarios`, 2026-11-10): **pantalla de Configuración** (`ui/dialogs/settings_dialog.py`, solo administradores) con tres pestañas. Nuevas claves `condiciones_garantia` y `garantia_dias` en `settings_service.py`, marcadores `{dias}`, `{orden}` y `{meses}`, y `_legal_html` en `ui/documents.py` para que los términos y la garantía salgan en los cuatro documentos al cliente. Las órdenes nuevas heredan los días de garantía configurados y las antiguas sin días propios los toman como respaldo (`effective_warranty_days`).
- Bloque de seguridad de cuentas (2026-11-24): bitácora `eventos_usuario` (migración 0006) con quién hizo cada alta, cambio de rol, activación, desactivación y cambio de contraseña, visible en la pestaña **Actividad** de Archivo ▸ Usuarios…; y contraseña temporal obligatoria (`debe_cambiar_contrasena`) cuando un administrador restablece la de otra cuenta.
- Bloque de seguridad de cuentas 2 (2026-11-25): restablecer la contraseña de **otro administrador** pide la contraseña del actor (`actor_password` en `user_service.set_password`) y el diálogo avisa de que el cambio queda en la bitácora; **bloqueo por inactividad** a los `INACTIVITY_LOCK_MINUTES` (10) minutos, con `ui/dialogs/unlock_dialog.py` y el `QTimer` de `ui/main_window.py` (aplazado con diálogos modales y vista previa de impresión abiertos; `DEFAULT_CURRENT_USER` no se bloquea).
- Cierre de la Fase 3 (2026-11-14): los checklists de §26 y §30 se copiaron desde «Seguimiento de fase activa» (regla 9 del ROADMAP). El **resumen previo al guardado** de §7.5 queda trasladado a la Fase 4 (regla 7), no se marca como hecho. Las pruebas de PDF no extraen texto porque el entorno no tiene lector de PDF: verifican la maqueta, el encabezado, el pie y el número de hojas (§13). Los checklists de §2 a §25 son espejos históricos de la especificación, no estado de avance.
- 645 pruebas pasan con `.venv311/Scripts/python.exe -m pytest` en Windows (`.venv/bin/python -m pytest` en Linux/macOS); la CI las repite en Python 3.10 a 3.14.
- La interfaz es multilingüe (§21): inglés como idioma fuente y español traducido en `translations/luciotech_es.ts`; el idioma se elige en Configuración y se aplica al reabrir.
- El punto de entrada es `luciotech.main`; ejecútalo con `PYTHONPATH=src` o con el paquete instalado. La aplicación migra la base al arrancar.
- Bloque de empaquetado (2026-12-01, corregido 2026-12-03): `VERSION` como fuente única de la versión; `packaging/` con los metadatos de Linux (`.desktop`, AppStream, manual, iconos), el instalador de Windows con Nuitka `--standalone` + WiX v5 (`luciotech-service-manager.wxs`, `build-windows.ps1`, `sign-windows.ps1`, `compile-translations.ps1`) y el `.ico` generado por `tools/make-icons.py`, `luciotech.main --smoke-test` para comprobar el paquete recién construido, y `.github/workflows/build.yml` con pruebas en 3.10–3.14, compilación de Windows y Linux, y una release con un único `SHA256SUMS.txt` aplanado. GitHub Actions ya compiló el `.exe` y el AppImage (run `46782129828`); las pruebas de arranque de esos paquetes fallaron por cuatro causas ya corregidas (Pillow no declarado en las pruebas, icono buscado desde `__file__`, migraciones copiadas con `--include-data-dir` y AppImage con un `.venv` no reubicable), además de un Python 3.15 impuesto por `install-qt-action`. Pendiente de un nuevo run que confirme los paquetes arrancan.
