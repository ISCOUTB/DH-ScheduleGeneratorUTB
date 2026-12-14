# Documentacion del Frontend

## 1. Vision General

El frontend es una aplicacion web construida con **Flutter 3**, optimizada para navegadores web. Implementa autenticacion con **Microsoft Entra ID** (Azure AD) y utiliza el patron **Provider** para manejo de estado.

### Tecnologias Principales

| Tecnologia | Proposito |
|------------|-----------|
| **Flutter 3.38+** | Framework de UI multiplataforma |
| **Dart** | Lenguaje de programacion |
| **Provider** | Manejo de estado reactivo |
| **Firebase Analytics** | Analisis de uso |
| **BrowserClient** | Peticiones HTTP con soporte de cookies |
| **Nginx** | Servidor web para produccion |

## 2. Estructura del Proyecto

```
frontend/lib/
+-- main.dart                 # Punto de entrada, autenticacion y configuracion
+-- firebase_options.dart     # Configuracion de Firebase (autogenerado)
|
+-- config/                   # Configuracion global
|   +-- constants.dart        # Constantes (colores, breakpoints, URLs)
|   +-- theme.dart            # Tema visual (AppTheme, WebScrollBehavior)
|
+-- models/                   # Modelos de datos
|   +-- user.dart             # Usuario autenticado (Microsoft Entra ID)
|   +-- subject.dart          # Materia con opciones de clase
|   +-- subject_summary.dart  # Resumen ligero de materia
|   +-- class_option.dart     # Opcion de clase individual
|   +-- schedule.dart         # Bloque horario (dia + hora)
|   +-- course_status.dart    # Estado de cupos (CourseStatus) y umbrales
|
+-- providers/                # Proveedores de estado (ChangeNotifier)
|   +-- schedule_provider.dart # Estado global de materias, horarios y filtros
|
+-- screens/                  # Pantallas principales
|   +-- home_screen.dart      # Pantalla principal con toda la funcionalidad
|   +-- favorites_screen.dart # Pantalla de horarios destacados (sidebar + grilla)
|
+-- services/                 # Servicios para comunicacion externa
|   +-- auth_service.dart     # Autenticacion OAuth con Microsoft Entra ID
|   +-- api_service.dart      # Comunicacion con API del backend
|
+-- utils/                    # Utilidades y helpers
|   +-- time_utils.dart       # Conversion de tiempos (militar a AM/PM)
|   +-- file_utils*.dart      # Exportacion de archivos (web/mobile/stub)
|   +-- platform_service*.dart # Deteccion de plataforma (web/stub)
|   +-- storage_permissions.dart # Permisos de almacenamiento
|
+-- widgets/                  # Componentes de UI
    +-- search_widget.dart           # Buscador de materias
    +-- filter_widget.dart           # Panel de filtros
    +-- subjects_panel.dart          # Panel de materias seleccionadas
    +-- main_actions_panel.dart      # Acciones principales (buscar, filtrar, destacados)
    +-- schedule_grid_widget.dart    # Grilla visual del horario (paginacion, fillParent, colorResolver)
    +-- schedule_preview_card.dart   # Tarjeta de un horario (preview + estrella), reutilizable
    +-- color_mode_toggle.dart       # Toggle Materia/Estado (compartido)
    +-- schedule_overview_widget.dart # Resumen del horario (modal)
    +-- schedule_sort_widget.dart    # Ordenamiento de horarios
    +-- professor_filter_widget.dart # Filtro por profesor
    +-- nrc_filter_widget.dart       # Filtro por NRC
    |
    +-- common/               # Widgets comunes reutilizables
    |   +-- common.dart       # Barrel export
    |   +-- nav_link.dart     # Enlaces de navegacion
    |   +-- loading_overlay.dart # Overlay de carga
    |   +-- custom_notification.dart # Notificaciones
    |
    +-- dialogs/              # Dialogos modales
    |   +-- dialogs.dart      # Barrel export
    |   +-- creators_dialog.dart  # Dialogo de creadores
    |   +-- clear_confirmation_dialog.dart # Confirmacion
    |   +-- important_notice_dialog.dart   # Avisos
    |
    +-- layout/               # Componentes de layout
        +-- layout.dart       # Barrel export
        +-- mobile_menu.dart  # Menu para movil
        +-- speed_dial_menu.dart   # Menu flotante (FAB)
        +-- user_info_badge.dart   # Badge de usuario
        +-- pagination_control.dart # Paginacion
        +-- schedule_counter_badge.dart # Contador
```

## 3. Flujo de Autenticacion

La autenticacion utiliza **Microsoft Entra ID** con flujo OAuth manejado por el backend:

1. Flutter llama a `/api/auth/me` para verificar sesion
2. Si no hay sesion (401), redirige a `/api/auth/login`
3. Backend redirige a Microsoft para autenticacion
4. Microsoft retorna con codigo de autorizacion
5. Backend intercambia codigo por tokens
6. Backend crea sesion y establece cookie `session_id`
7. Flutter recibe cookie y accede a la aplicacion

### Consideraciones Importantes

1. **BrowserClient con withCredentials**: En Flutter Web, `http.get/post` no envia cookies automaticamente. Se usa `BrowserClient` con `withCredentials = true`.

2. **Un solo MaterialApp**: Se mantiene un unico `MaterialApp` para evitar problemas de reconstruccion del arbol de widgets.

3. **Tipo de ID**: El ID de Microsoft Entra es un UUID (String), no un entero.

## 4. Manejo de Estado con Provider

El estado global se maneja con `ScheduleProvider`:

```dart
class ScheduleProvider extends ChangeNotifier {
  // Materias
  List<SubjectSummary> _allSubjectsList = [];
  List<Subject> _addedSubjects = [];
  
  // Horarios generados
  List<List<ClassOption>> _allSchedules = [];
  List<List<ClassOption>> _baseSchedulesForNrcCalculation = [];
  int? _selectedScheduleIndex;
  
  // Filtros
  Map<String, dynamic> _appliedFilters = {};
  Map<String, dynamic> _apiFiltersForGeneration = {};
  Map<String, dynamic> _currentOptimizations = {
    'optimizeGaps': false,
    'optimizeFreeDays': false,
  };
  
  // Estados de UI
  bool _isLoading = false;
  bool _isSearchOpen = false;
  bool _isFilterOpen = false;
  bool _isOverviewOpen = false;
  bool _isExpandedView = false;
}
```

## 5. Servicios

### AuthService
Maneja autenticacion OAuth:
- `checkSession()`: Verifica sesion activa via cookie
- `login()`: Redirige a Microsoft para autenticacion
- `logout()`: Cierra sesion y redirige

### ApiService
Comunicacion con el backend:
- `getAllSubjects()`: Lista de materias disponibles
- `getSubjectDetails(code, name)`: Detalles de una materia
- `generateSchedules(subjects, filters, creditLimit, isMobile)`: Genera horarios; devuelve `GenerateSchedulesResult` (lista + `truncated`)
- `getFavoritesStatus(nrcs)`: Estado de cupos actuales (Fase 2)

Ambos servicios usan `BrowserClient` con `withCredentials = true`.

### Diagnóstico de "no hay horarios"
Cuando el backend devuelve 0 horarios manda un `diagnosis` explicando por qué (ver `docs/issues/17-07-2026-rfc-diagnostico-sin-horarios.md` y `docs/backend.md`). El front solo **compone el mensaje**; la lógica vive en el backend.
- `models/schedule_diagnosis.dart`: `ScheduleDiagnosis` (ejes `shape` = dónde vive el conflicto, `blame` = de quién es la culpa) y `DiagnosisFilter.label`, que traduce el filtro señalado a texto ("las horas no disponibles del martes").
- `ScheduleProvider._messageForDiagnosis`: arma el texto. Dos reglas: con `blame=estructural` **no se mencionan los filtros** (son irrelevantes y solo confunden), y con `blame=filtros` siempre se dan **las dos salidas** —relajar el filtro **o** quitar la materia—, porque hay usuarios que no piensan ceder el filtro. Las opciones de quitado se unen con "o" (son alternativas, basta una), no con "y".
- `ScheduleProvider.isBlockedByConflict`: con materias agregadas y 0 horarios, `addSubject` rechaza agregar más. No es solo UX: garantiza que el estado anterior siempre fue satisfacible, que es la invariante que permite señalar culpables (RFC §3). Se desbloquea solo, porque quitar una materia o relajar un filtro regenera al instante.
- `home_screen._handleAddSubject` decide si la materia entró comparando la **cantidad de materias antes/después**, no por el texto del mensaje: `addSubject` devuelve tanto rechazos como avisos de una materia que sí entró, y distinguirlos con `contains` hacía que cualquier rechazo no contemplado terminara anunciando "Materia agregada" sin haberla agregado.

### Período actual (en ScheduleProvider)
- `loadCurrentTerm()`: al entrar, `HomeScreen` consulta `GET /api/term` (pública, sin sesión) y guarda el `CURRENT_TERM` del servidor en `currentTerm`.
- `SubjectsPanel` muestra ese período con `formatTermLabel` (`utils/term_utils.dart`): `202620` → `2026-2P`, `202710` → `2027-1P`. Mientras no carga no muestra nada. La etiqueta **no está escrita en el código**: para cambiar de semestre basta con actualizar `CURRENT_TERM` en `backend/.env`.

### Favoritos (en ScheduleProvider)
Gestión de horarios destacados:
- `loadFavorites()` / `loadFavoriteTerms()`: Carga favoritos y términos del usuario desde el backend
- `toggleFavorite(schedule)`: Marca o desmarca un horario como destacado
- `removeFavoriteAt(index)`: Elimina un horario destacado por índice
- `isFavorite(schedule)`: Verifica si un horario ya está marcado (por `signature`)
- **Selector de periodos:** al entrar a la pantalla de destacados se reconsultan **siempre** los términos (`loadFavoriteTerms` → `GET /api/favorites/terms`, que hace `SELECT DISTINCT term`). Usar `availableTerms.isEmpty` como guardián no basta: `HomeScreen` solo llama a `loadFavorites`, que por *fallback* deja `availableTerms` con **solo** el término actual, así que los periodos anteriores no se descubrían y el selector se quedaba con un único periodo. Reconsultar términos no toca la lista de horarios → sin parpadeo.

### Estado visual de cupos (Fase 2)
Colorea la grilla de horarios destacados según los cupos **actuales** de cada curso:
- `models/course_status.dart`: enum `CourseStatus` (safe/caution/atRisk/eliminated), `computeCourseStatus`, `statusForClass` y colores/etiquetas. Umbrales: >50% seguro, 20–50% precaución, <20% en riesgo, 0 eliminado.
- `api_service.getFavoritesStatus(nrcs)`: consulta `GET /api/favorites/status`.
- `ScheduleProvider`: `statusColorMode`, `loadStatusForSchedule()` (solo término actual), `selectedScheduleStatus`.
- `widgets/color_mode_toggle.dart`: toggle compartido "Materia ↔ Estado".
- `ScheduleGridWidget`: parámetro opcional `colorResolver` para colorear por estado sin romper el coloreo por materia.
- El detalle (`ScheduleOverviewWidget`) tiene su propio toggle semi-independiente: hereda el modo al abrir y luego cambia por su cuenta. El texto `Cupos: X de Y` del detalle usa los cupos **en vivo** (de `/status`) cuando hay datos cargados; si no, el valor tal cual (snapshot / generación).
- Solo aplica al término actual; en periodos pasados el toggle queda deshabilitado (la tabla `Curso` solo tiene el periodo vigente). Ver `docs/issues/12-05-2026-rfc-estados-cursos-notificaciones.md`.

#### Aviso de horario con problemas (sidebar y header)
Cada tarjeta del sidebar de destacados marca con un ⚠️ (esquina superior **izquierda**, espejo del basurero) si ese horario tiene clases **sin cupos** o **fuera de la oferta**; el header del contenido muestra además el conteo (`N clases con problema`). El hover dice qué y cuántas: *"1 clase sin cupos y 1 clase que ya no está en la oferta. Abre el detalle para ver cuáles."*
- La lógica es pura y vive en `models/course_status.dart`: `ScheduleIssues`, `issuesForSchedule(schedule, seatsByNrc)` y `scheduleIssuesMessage(issues)`.
- **Requiere los cupos de TODOS los favoritos**, no solo del abierto: `selectedScheduleStatus` solo cubre el horario que se está viendo. Por eso `ScheduleProvider.loadStatusForAllFavorites()` junta los NRC de todos los favoritos (en un `Set`, varios comparten NRC) y hace **una sola** llamada a `/api/favorites/status`. El resultado vive en `allFavoritesStatus`.
- Solo aplica al **término actual** (§2.6): en periodos pasados el mapa queda vacío y no se marca nada.
- **Con el mapa vacío no se avisa nada.** Mismo criterio que el detalle: si no se pudo consultar el estado, no se alarma con datos que no se tienen. Ojo con la ambigüedad: un mapa vacío también podría significar "todos los NRC se cayeron de la oferta", caso en el que tampoco se avisa. Se acepta a cambio de no mentir cuando Banner está caído.

#### Cómo se enlaza y cuándo se pide (flujo)
- **Llave = `NRC`.** Cada clase del `schedule_json` tiene su `nrc`. El endpoint recibe NRCs y consulta `Curso` (PK `NRC`) → `{ nrc: {available, total} }`. `statusForClass(clase, mapa)` busca `mapa[clase.nrc]`: presente → calcula estado; ausente → `eliminado`.
- **Petición bajo demanda, por horario** (no al entrar, no masiva). `loadStatusForSchedule(horario)` toma los NRCs de **ese** horario y pide `/status` solo de esos. Se dispara al: activar "Estado", seleccionar otro horario en modo estado, abrir detalles, o cambiar de período. Solo si `selectedTerm == currentTerm`.
- El resultado se guarda en `selectedScheduleStatus`; la grilla (`colorResolver`) y el detalle leen de ahí. Al cambiar de horario se pide de nuevo para sus NRCs.
- **Alerta por materia (⚠️):** en la lista del detalle, junto al nombre de la materia aparece un ícono de alerta rojo cuando alguna de sus opciones (NRC) no está disponible (`_optionUnavailable`). Dos causas: **sin cupos** (`available ≤ 0` en vivo, o snapshot en 0 en generación/término pasado) o **ya no aparece en la oferta** (término actual con datos cargados pero el NRC no está en `Curso`). Ojo: Banner normalmente **saca** de la oferta las secciones llenas en vez de mostrar "0 cupos", así que en la práctica el caso real casi siempre es el segundo (y "ya no aparece" suele significar que se llenó). El check de `available ≤ 0` se mantiene igual, como defensa. El ícono tiene un `Tooltip` (hover en escritorio, long-press en móvil) que explica el motivo concreto vía `_unavailableReason`. Si el estado no se pudo consultar (mapa vacío en el término actual) no se marca en rojo: no se sabe.

### Exportación a PDF y Excel (`services/schedule_export.dart`)
`buildSchedulePdf()` y `buildScheduleExcel()` generan los archivos que descarga el detalle del horario. Ambos parten del mismo layout (`_buildLayout`), que decide **qué dibujar**:
- Rango horario fijo **07:00–20:00** (igual que la grilla de la app), ampliado hacia afuera solo si hay alguna clase fuera de ese rango, para no recortarla.
- Días: Lunes–Viernes siempre; sábado y domingo solo si tienen clase.
- Un bloque por franja, con las clases solapadas agrupadas (antes se perdía una de las dos).

Cada archivo reproduce la grilla semanal con el color de la materia, una **leyenda** (chip por materia con su color y créditos, con el mismo estilo del bloque para que el color se reconozca entre leyenda, grilla y tabla) y una tabla con el detalle de cada clase (NRC, profesor, campus, créditos, horario) y el total de créditos. El fondo de los bloques usa el color de la materia aclarado (`_tint`, opacidad ~0.36) para que el texto en negro se lea también al imprimir.
- **PDF:** A4 apaisada. La grilla se dibuja con `pw.Stack` + `pw.Positioned` (bloques del alto de su duración, como en la app); el detalle va en su propia página (`pw.NewPage()`) para que el título no quede huérfano al pie de la grilla. Ojo: el paquete `pdf` no admite `borderRadius` con bordes no uniformes; el bold es un asset aparte (`Roboto-Bold.ttf`) que degrada a la regular si no está empaquetado.
- **Excel:** hoja `Horario` (grilla, con los bloques como celdas **fusionadas** verticalmente) + hoja `Detalle`. Ojo: `Sheet.merge()` descarta contenido y estilo de las celdas del rango, así que hay que **fusionar primero y escribir después** (`updateCell` reconoce la fusión y escribe en la celda ancla).

#### Descarga en web (`utils/file_utils_web.dart`)
`saveAndOpenFile` arma un `Blob` y dispara un `<a download>`. Tres detalles que importan (los tres salieron de un bug en **Safari iOS**, donde el PDF se abría en línea y se llevaba la página mientras el Excel sí se descargaba):
- **MIME `application/octet-stream` a propósito**, no `application/pdf`: Safari sabe renderizar PDF y lo previsualiza en vez de descargarlo. Con octet-stream no puede, y respeta la descarga. El Excel nunca falló justamente porque Safari no sabe renderizar `.xlsx`. El tipo real lo deduce el sistema por la extensión del archivo.
- **El `<a>` debe estar en el DOM** (`document.body.append`) antes del `click()`; Safari ignora el atributo `download` si el ancla está suelta.
- **`revokeObjectUrl` se difiere** (~1 s): revocarlo justo después del `click()` corta la descarga por carrera.

### Comportamiento responsivo / UX
- **Generación en móvil:** la grilla pagina por páginas (`paginateOnMobile` en `ScheduleGridWidget`) con barra `Página X de Y`; al cambiar de página vuelve al inicio de los horarios (`Scrollable.ensureVisible`). El backend limita los resultados solo en móvil (cap `MAX_SCHEDULES`); el contador muestra "N+" si se truncó.
- **Generación en escritorio:** aquí la grilla es la que scrollea (`isScrollable`, controlador interno de `ScheduleGridWidget`) y pagina con `PaginationControl`. Al cambiar de página, `didUpdateWidget` resetea el scroll al inicio (`jumpTo(0)`); sin esto la página siguiente aparecía desplazada al punto donde quedó la anterior (a diferencia de móvil, donde el reset lo hace el padre sobre el ListView externo).
- **Navegación en el detalle (generación, escritorio) — panel de paginación:** toda la navegación vive en un panel al **pie de la columna derecha** del detalle (la de la lista de materias). `ScheduleOverviewWidget` recibe un `footer` opcional que se pinta ahí; lo arma `home_screen._buildOverviewPaginationPanel` y **solo** se pasa en generación y escritorio (en destacados y en móvil va `null`). El panel tiene:
  - **Centro:** flechas ◀ ▶ que pasan de horario en horario **dentro de la página** (`selectPrevInPage` / `selectNextInPage`, acotadas a `[_pageStartIndex, _pageEndIndex)`; se deshabilitan en los extremos vía `canSelectPrevInPage` / `canSelectNextInPage`), con el texto `Horario N de M` (índice global).
  - **Extremos:** "Página anterior" / "Página siguiente" (rótulo en dos líneas para no comerse el ancho). **Siempre activos** mientras exista página en ese sentido — no dependen de estar en el primer/último horario (`canGoToPrevPageFromOverview` / `canGoToNextPageFromOverview` solo miran `currentPage` vs `totalPages`). Saltan a la página destino y seleccionan su **primer** horario; el detalle sigue abierto.
  - **Debajo:** indicador `Página X de Y`, para ubicarse.
  - Las teclas ← → siguen moviendo horario a horario: un `Focus` ancestro las captura aunque el foco esté en un botón interno (el evento sube antes del traversal direccional). El detalle se reconstruye con `Key: ValueKey(selectedScheduleIndex)` para recalcular su estado (numeración de materias, etc.).
- **Cerrar el detalle con `Esc` (escritorio):** funciona en los dos detalles. En generación lo maneja el mismo `Focus` del overlay (`closeScheduleOverview`); en destacados, el `Focus` que envuelve el body (`_handleDesktopKey`), que solo lo consume si el detalle está abierto y si no deja pasar la tecla. Complementa al clic sobre el fondo oscuro, que ya cerraba en escritorio.
- **Navegación en destacados (escritorio):** con las teclas ↑ ↓ se pasa entre los horarios destacados, **tanto en la lista como dentro del detalle** (mueve `_selectedIndex` en `FavoritesScreen`, clamp a la lista). En ambos casos se desplaza el sidebar para mantener centrada (visible) la tarjeta seleccionada (`Scrollable.ensureVisible` sobre una `GlobalKey` por tarjeta); dentro del detalle además se recargan los cupos del nuevo horario y el modal se reconstruye con `Key: ValueKey(_selectedIndex)`. Un `Focus` ancestro captura las teclas aunque el foco esté en una tarjeta. No hay flechas en pantalla en destacados.
- **Tarjeta de horario:** extraída a `widgets/schedule_preview_card.dart` (`SchedulePreview`, `SchedulePreviewCard`, `ScheduleFavoriteStar`), reutilizada por la grilla.
- **Modales (buscar/filtrar/detalle):** en escritorio se cierran al hacer clic fuera (sobre el fondo oscuro); en móvil solo con sus botones. El menú hamburguesa (móvil) se cierra al tocar fuera.
- **Jerarquía del panel de filtros (`filter_widget.dart`):** las secciones ("Filtros por Materia", "Filtro por NRC") son `ExpansionTile` con materias anidadas dentro, también `ExpansionTile`. Sin ayuda, esa anidación se lee **al revés**: el `leading` del padre le reserva ~56px y empuja su título, mientras que los hijos caen en el `tilePadding` por defecto (16), o sea **a la izquierda del título del padre**. Tres piezas lo corrigen, y conviene no quitarlas por separado:
  - `_sectionTitle` — el título de sección va en negrita; antes padre e hijos pesaban igual.
  - `_nestedGroup` — línea guía vertical a la izquierda del grupo. Es lo que realmente comunica la anidación: por más que se indente, el texto de un hijo nunca va a arrancar más a la derecha que el del padre sin comerse media pantalla, así que la agrupación se resuelve con la línea, no alineando.
  - `_sectionChildrenPadding` / `_nestedTilePadding` — meten a los hijos por **ambos** lados. La derecha lleva más que el default a propósito: deja el chevron del hijo por dentro del chevron del padre. Con la derecha al ras, el bloque hijo se leía desbordado en vez de contenido. Costo: la fila del hijo queda más angosta, o sea menos espacio para nombres de materia largos.
- **Pantalla de destacados (móvil):** appbar con perfil + hamburguesa; la flecha de "volver al generador" vive en la barra de período.
- **Búsqueda:** filtra por palabras (tokens), ignorando espacios extra; cada palabra debe coincidir (AND).

## 6. Modelos de Datos

### User
```dart
class User {
  final String id;    // UUID de Microsoft Entra ID
  final String email;
  final String? nombre;
  final bool authenticated;
}
```

### Subject
```dart
class Subject {
  final String code;
  final String name;
  final double credits;   // Decimal: hay materias de 0.5 creditos
  final List<ClassOption> classOptions;
}
```

### ClassOption
```dart
class ClassOption {
  final String subjectName;
  final String subjectCode;
  final String type;       // Teorico, Laboratorio, etc.
  final String nrc;
  final int groupId;
  final String professor;
  final String campus;
  final int seatsAvailable;
  final int seatsMaximum;
  final double credits;    // Decimal: hay materias de 0.5 creditos
  final List<Schedule> schedules;
}
```

## 7. Compilacion y Despliegue

### Desarrollo local:
```bash
flutter run -d chrome
```

### Produccion (Docker):
```bash
docker-compose up --build frontend -d
```

El Dockerfile usa multi-stage build:
1. **Stage 1 (builder)**: Imagen de Flutter para compilar
2. **Stage 2 (runtime)**: Imagen de Nginx para servir archivos

## 8. Refactorizacion Realizada

### Resumen del cambio
El archivo `main.dart` paso de **1677 lineas** a **112 lineas** mediante:

| Componente | Antes | Despues |
|------------|-------|---------|
| main.dart | 1677 lineas | 112 lineas |
| Estado | setState local | Provider global |
| Constantes | Inline | config/constants.dart |
| Tema | Inline | config/theme.dart |
| Widgets | Monolitico | Extraidos en widgets/ |

### Archivos nuevos creados:
- `config/constants.dart` - Colores, breakpoints, URLs
- `config/theme.dart` - Tema de la aplicacion
- `providers/schedule_provider.dart` - Estado global
- `widgets/common/*` - Widgets reutilizables
- `widgets/dialogs/*` - Dialogos modales
- `widgets/layout/*` - Componentes de layout
- `utils/time_utils.dart` - Utilidades de tiempo

### Correcciones de autenticacion:
- Cambiado `int id` a `String id` en modelo User
- Agregado `BrowserClient` con `withCredentials = true`
- Unificado a un solo `MaterialApp`
