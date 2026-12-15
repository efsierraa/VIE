# QA móvil: selector de cámara en portería (issue #164)

Comprobación funcional, táctil y de teclado del menú **Configuración de cámara** en
`/guarda` y `/guarda/paquetes` a **390 × 844 CSS** (DPR 2, emulación móvil y táctil de
Chromium). Quinta pasada ejecutada el 2026-12-15 sobre el commit `a80fdc4`
(`fix(porteria): cierra hallazgos de accesibilidad y foco del selector`), con las
correcciones de los hallazgos móviles y regresiones anteriores. Esta pasada confirma que
los recorridos previos se mantienen y añade la verificación de los ajustes de `a80fdc4`:
cierre del menú con foco dentro del panel devuelto al FAB, submit bloqueado con selector
deshabilitado o `aria-busy=true`, «Reintentar» tras conceder permiso sin cámaras, limpieza
de `aviso-camara` al cerrar un visor, `aria-current="page"` en la pestaña activa, selector
descrito solo por la ayuda fija y estado inicial vacío en el template.

## Entorno de la prueba

- Rama: `efsierraa/selector-camara` (con los cambios del issue sin editar).
- Navegador: **Google Chrome 159.0.8154.59 headless**, controlado por CDP en el puerto
  `9377` (perfil propio `ignored/qa-config-camara/chrome-perfil-movil`; las comprobaciones
  extra usaron `9378` y `chrome-perfil-extra`).
- App: `http://127.0.0.1:8130` con una copia fresca de `vie_qa.db` en
  `ignored/qa-config-camara/vie_qa.db` (la base original no se tocó). Variables:
  `VIE_DATABASE_URL=sqlite:///./ignored/qa-config-camara/vie_qa.db`,
  `VIE_SECRET=qa-selector-camara-164`, `VIE_ENFORCE_ADMIN_2FA=0`,
  `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`.
- Sesión: conjunto `norte`, usuario `guarda_norte` (clave `clave123`), login real por
  formulario contra el backend local.
- Emulación: `Emulation.setDeviceMetricsOverride` 390 × 844, DPR 2, `mobile: true`;
  `Emulation.setTouchEmulationEnabled`; user agent Android 14 / Pixel 8. El script de
  stubs se inyecta antes de cada documento y el HTML/CSS/JS de la app se ejecuta tal cual.
- El script CDN de `html5-qrcode` se responde desde `ignored/html5-qrcode.min.js` por
  intercepción CDP para no depender de la red. No se pulsó «Iniciar cámara» en los
  visores; esta prueba cubre el menú, el diálogo y la preferencia guardada.

## Qué fue real y qué fue simulado

**Real (navegador y backend):**

- Login por formulario y páginas reales de `/guarda` y `/guarda/paquetes`.
- Apertura/cierre del menú flotante con teclado real (`Input.dispatchKeyEvent`: Enter,
  Espacio, Escape, Tab, ArrowDown), con clic de ratón (`Input.dispatchMouseEvent`) y con
  toque real (`Input.dispatchTouchEvent`, `pointerType` táctil).
- Diálogo nativo `<dialog>` con `showModal()`: foco inicial, cierre con ✕, Cancelar,
  Escape y clic en el backdrop; `aria-expanded`, foco devuelto al FAB.
- Selección con teclado sobre el `<select>`, Guardar, `localStorage` (`vie_camara_id`),
  recarga real de la página y reapertura del diálogo.
- Layout, fuentes, desbordes, objetivos táctiles y capturas a 390 px.
- `window.isSecureContext` es `true` en la página real (`http://127.0.0.1`).

**Simulado (API de cámara):**

- `navigator.mediaDevices.enumerateDevices()` se sustituyó en la página para devolver
  2 `videoinput` (`cam-frontal-qa`, `cam-trasera-qa`) y 1 `audioinput` (`mic-qa`), con las
  etiquetas vacías o con nombre según el estado.
- `navigator.mediaDevices.getUserMedia()` devuelve un stream real de canvas
  (`canvas.captureStream(10)`, 320 × 240, pista `video` viva) y registra las restricciones
  recibidas; para los estados de error rechaza con `DOMException` (`NotAllowedError` o
  `NotFoundError`).
- Modos de stub usados:
  - `etiquetadas`: 2 cámaras con nombre visible.
  - `permitir`: etiquetas vacías al abrir; tras `getUserMedia` concede y enumera los
    nombres.
  - `sin_permiso`: etiquetas vacías y `getUserMedia` rechaza con `NotAllowedError`.
  - `sin_camaras`: solo `audioinput` y `getUserMedia` rechaza con `NotFoundError`.
  - `permiso_sin_camaras`: 2 `videoinput` sin etiqueta al abrir; `getUserMedia` concede y
    devuelve un stream de canvas, pero tras el permiso `enumerateDevices` solo devuelve
    `audioinput` (ninguna cámara de video).
  - `error_enumerar`: `enumerateDevices` rechaza con `NotSupportedError`; en la prueba de
    recuperación se cambia el stub a `etiquetadas` antes de pulsar «Reintentar».

No se probó hardware físico ni el diálogo de permisos del sistema operativo. Tampoco se
probó el caso de Chrome real donde `deviceId` también llega vacío antes de conceder
permiso; esa rama sin opciones se ejercitó con `sin_camaras`. Las llamadas al backend
para registrar visitas/paquetes no forman parte de esta prueba.

## Recorrido comprobado (pasada actual)

| Comprobación | Resultado |
|---|---|
| Menú con Enter y Espacio (FAB enfocado) | `#menu-toggle` pasa a `aria-expanded="true"`, aparece `.menu-panel`; Enter de nuevo lo cierra y `aria-expanded` vuelve a `false`. |
| Menú con clic y con toque | Abre igual y actualiza `aria-expanded`; la entrada «Configuración de cámara» existe en ambos. |
| Escape con menú abierto | Cierra el menú, `aria-expanded="false"` y el foco vuelve a `#menu-toggle`. Con el foco en el panel (p. ej. Tab sobre «Paquetes»), Escape cierra y devuelve el foco al FAB (`activoDespues = menu-toggle`). |
| Pestaña activa | El enlace activo del menú lleva `aria-current="page"` en ambas páginas: «Ingresos» en `/guarda` y «Paquetes» en `/guarda/paquetes`. |
| Entrada «Configuración de cámara» con teclado | Con Tab se llega a la entrada (acción después de las secciones) y Enter abre el diálogo; el menú se cierra (`aria-expanded="false"`). |
| Panel del menú | Mide 208 × 179 px (13 rem); «Configuración de cámara» ocupa 206 × 44 px en una sola línea. Queda entre x=162,8 y x=370,8: cabe en 390 px. |
| Apertura del diálogo | `<dialog>` abierto en modo modal (`:modal`), `aria-labelledby` → «Configuración de cámara», `aria-describedby` → texto de ayuda; selector etiquetado «Cámara para escanear» y `aria-describedby` solo con `config-camara-ayuda`. El texto inicial de `#config-camara-estado` en el HTML está vacío; «Comprobando cámaras…» se pinta al abrir. |
| Foco inicial | Con cámaras disponibles el foco queda en `#config-camara-select`; con permiso pendiente/sin cámaras queda en `#config-camara-permitir`; si falla la enumeración queda en `#config-camara-cerrar` (foco nativo inicial). |
| Selector | Opciones: «Automática (la que elija el navegador)» + las 2 cámaras de video; el `audioinput` se filtra. Selector deshabilitado mientras carga y con «Comprobando cámaras…». |
| Cambio de selección con teclado real | `ArrowDown` desde Automática pasa a `cam-frontal-qa` y luego a `cam-trasera-qa`; `change` nativo actualiza el control. Antes de Guardar, `localStorage` sigue sin clave. |
| Guardar con toque | Guarda `vie_camara_id=cam-trasera-qa`, cierra el diálogo, devuelve el foco a `#menu-toggle`; `restriccionesVideoCamara()` devuelve `{deviceId:{exact:"cam-trasera-qa"}}`. |
| Persistencia tras recargar | En `/guarda` y `/guarda/paquetes`, tras `Page.reload()`, la clave sigue y al reabrir el diálogo el selector aparece preseleccionado en la cámara guardada. |
| Guardar «Automática» | Elimina `vie_camara_id`; `restriccionesVideoCamara()` devuelve `{facingMode:"environment"}`. |
| Cancelar | No cambia la preferencia guardada (`vie_camara_id` conserva `cam-trasera-qa`); devuelve foco al FAB. |
| Cierre con ✕, Cancelar, Escape y backdrop | Los cuatro cierran el diálogo; el foco vuelve a `#menu-toggle`; `aria-expanded` queda en `false`. El clic en backdrop se probó con ratón real en (3, 3), fuera del rectángulo del diálogo. |
| Submit bloqueado | Con `select.disabled=true` o `form[aria-busy="true"]`, pulsar Guardar no cierra el diálogo ni escribe `vie_camara_id` (queda `null`); el evento `submit` es ignorado por el manejador. |
| Cámara guardada inexistente | El selector cae en Automática y aparece `role="alert"` visible: «La cámara guardada ya no está disponible. Elige otra o usa la automática.»; el foco queda en el selector. |
| «Permitir cámara» cuando corresponde | Con etiquetas vacías el botón está visible a ancho completo (318 × 44); al pulsarlo se llama `getUserMedia({video:true})`, el stream de canvas tiene pista `video`, se enumeran de nuevo los nombres (`Cámara frontal (QA)` / `Cámara trasera (QA)`), el botón se oculta y el estado pasa a «Se encontraron 2 cámaras.». **El foco pasa al selector** (corregido). |
| Permiso denegado | Tras `NotAllowedError` el estado muestra «No hay permiso para usar la cámara. Actívalo en los ajustes del navegador y vuelve a intentar.»; «Permitir cámara» vuelve a estar habilitado y conserva el foco. |
| Sin cámaras | Select deshabilitado con solo «Automática» y **Guardar deshabilitado**; estado «Permite el uso de la cámara para ver las cámaras disponibles.»; «Permitir cámara» visible y enfocado. Tras `NotFoundError`: «No se encontró ninguna cámara en este dispositivo.», «Permitir cámara» se oculta, Guardar sigue deshabilitado y **el foco pasa a `#config-camara-cerrar`** (corregido). |
| Permiso concedido sin cámaras | Con `getUserMedia` resuelto pero `enumerateDevices` sin `videoinput`: estado «No se encontró ninguna cámara en este dispositivo.», selector y Guardar deshabilitados, y aparece **Reintentar** (318 × 44) con el foco en el botón. Al restablecer la enumeración y pulsar Reintentar, carga las 2 cámaras, oculta el botón y enfoca el selector. |
| Aviso de cámara | `cerrarEscaner(null, {contenedor:'#reader'})` con `#aviso-camara` visible deja `hidden=true` y texto vacío: el aviso se limpia al cerrar el visor. |
| Error al enumerar | Estado «No se pudo acceder a la cámara. Intenta de nuevo.»; selector y Guardar deshabilitados; aparece el botón **Reintentar** (318 × 44). Al cambiar el stub a `etiquetadas` y pulsar Reintentar, carga las 2 cámaras, pasa a «Se encontraron 2 cámaras.», oculta el botón y enfoca el selector. |
| Desborde horizontal a 390 px | `documentElement.scrollWidth = clientWidth = 390` y `body.scrollWidth = 390` en todos los estados de `/guarda` y `/guarda/paquetes` (menú abierto, diálogo abierto y estados de permiso/error). El diálogo mide 352 px y queda entre x=19 y x=371; el panel del menú queda entre x=162,8 y x=370,8. |
| Consola/errores | Sin excepciones JavaScript. Los únicos `console.error` fueron los provocados por los stubs de rechazo (`permiso de cámara: NotAllowedError/NotFoundError`, `enumerar cámaras: NotSupportedError`). |

## Medidas a 390 × 844 (CSS px)

| Control | Tamaño | Observación |
|---|---:|---|
| FAB `#menu-toggle` | 54,39 × 54,39 | Correcto |
| Enlaces del panel (`Paquetes`, `Ingresos`, `Acerca de`) | 206 × 44 | Correcto |
| Acción «Configuración de cámara» | 206 × 44 | Una sola línea (corregido) |
| Separador del menú | 206 × 1 | Correcto |
| Cerrar diálogo `#config-camara-cerrar` (✕) | 44 × 44 | Correcto (corregido desde 30,39 px) |
| Selector `#config-camara-select` | 318 × 44 | Correcto, `font-size: 16px` |
| «Permitir cámara» | 318 × 44 | Ancho completo (corregido desde 150,09 px) |
| Cancelar / Guardar | 318 × 44 | Correctos, apilados a ancho completo |
| Diálogo | 352 × 379,56 (estado normal) | Cabe en 390 px con 19 px de margen a cada lado |

## Estado de los hallazgos anteriores

1. **Foco perdido al conceder permiso → corregido.** Tras pulsar «Permitir cámara» y
   concederse el permiso, `activeElement` es `#config-camara-select` y sigue dentro del
   diálogo (`porteria.js:250-258`). En permiso denegado el foco permanece en el botón
   Permitir. Tras `NotFoundError` el foco pasa a `#config-camara-cerrar` (ver regresión A
   corregida).
2. **✕ de 30,4 px → corregido.** Mide 44 × 44 px en la apertura del diálogo
   (`style.css:519`), coherente con `docs/configuracion-camara.md`.
3. **«Permitir cámara» a media anchura → corregido.** Mide 318 × 44 px, alineado con
   Cancelar y Guardar (`style.css:1194-1196`).
4. **Error de enumeración sin reintento → corregido.** Aparece «Reintentar» (318 × 44),
   recupera la lista cuando la enumeración vuelve a funcionar, enfoca el selector y deja
   Guardar deshabilitado durante el error.
5. **Panel del menú partía «Configuración de cámara» → corregido.** Panel a 13 rem y
   `white-space: nowrap`; la acción ocupa una línea y cabe en 390 px
   (`style.css:1042`, `1070`).
6. **Anillo de foco del FAB de bajo contraste → corregido.** El estilo calculado es
   `outline: 2px solid rgb(27, 94, 32)`, `outline-offset: 2px` y
   `box-shadow: rgb(255, 255, 255) 0 0 0 2px`; en `movil-15-guarda-fab-foco-390.png` se
   distingue el doble anillo claro/oscuro (`style.css:1032`).

## Regresiones corregidas en la tercera pasada

### A. Foco tras `NotFoundError` al ocultar «Permitir cámara» → corregido

En el `catch` de `getUserMedia` (`app/static/js/porteria.js:311-320`) ahora se oculta
Permitir, se deshabilitan selector y Guardar y se enfoca `#config-camara-cerrar`
(líneas 319-320). Verificado en `sin_camaras_tras_permitir`: el diálogo sigue abierto,
`document.activeElement` es `BUTTON#config-camara-cerrar` dentro del diálogo, Permitir
está oculto y Guardar deshabilitado (captura
`movil-10-guarda-sin-camaras-tras-permitir-390.png`).

### B. Guardar habilitado en error de enumeración → corregido

Se eliminó la habilitación de Guardar en el `catch` de `enumerateDevices`
(`app/static/js/porteria.js:213-224`) y en la rama sin API (`205-208`); Guardar conserva el
`disabled = true` inicial. Verificado en `error_enumerar`: `select.disabled=true`,
`guardar.disabled=true` y «Reintentar» visible. Verificado además en
`movil-extra.json` (`error_con_guardada`) con `vie_camara_id = "cam-trasera-qa"` y stub
`error_enumerar`: el diálogo abre con `guardar.disabled=true`, no permite pulsar Guardar
y `localStorage` conserva `"cam-trasera-qa"`. La captura
`movil-13-guarda-error-reintentar-390.png` muestra Guardar deshabilitado junto a
Reintentar.

## Observaciones menores

- En el estado de error de enumeración el foco inicial queda en ✕, no en Reintentar; el
  botón nuevo es visible y accesible por Tab, pero mover el foco a Reintentar haría más
  directo el reintento. El foco en ✕ es coherente con el estado inicial nativo del
  diálogo y no es un fallo. En cambio, tras conceder permiso sin cámaras el foco sí queda
  en Reintentar.
- Tras Guardar no hay acuse visible; el diálogo se cierra, el foco vuelve al FAB y no se
  muestra qué cámara quedó activa hasta reabrir el diálogo o iniciar la cámara. Es
  coherente con «el cambio se aplica la próxima vez», pero sigue siendo una mejora de UX
  posible.
- La navegación con Tab dentro del `<dialog>` modal mantiene el comportamiento nativo de
  Chrome: desde el último control (Guardar) se pasa por `BODY`/barra del navegador y el
  siguiente Tab entra por ✕; los controles del fondo quedan inertes. No es una regresión.
- Las capturas actuales muestran jerarquía y alineación correctas: menú de una línea por
  entrada, diálogo con acciones apiladas a ancho completo, ✕ con área táctil amplia,
  Guardar deshabilitado en los estados sin cámara/error y foco del selector visible.
  Tras el toque en `movil-10` el anillo de foco del ✕ no resalta en la captura, pero
  `document.activeElement` sí es `#config-camara-cerrar`; el foco queda dentro del
  diálogo.

## Capturas

Todas a 390 × 844 CSS (archivos 780 × 1688 px por DPR 2).

| Archivo | Qué muestra |
|---|---|
| `movil-01-guarda-menu-abierto-390.png` | `/guarda`: menú abierto con teclado; panel de 13 rem, Configuración de cámara en una línea, FAB en ✕ con anillo de foco visible. |
| `movil-02-guarda-dialogo-camaras-390.png` | `/guarda`: diálogo con 2 cámaras, foco inicial en el selector y «Se encontraron 2 cámaras.». |
| `movil-03-guarda-dialogo-seleccion-390.png` | `/guarda`: selección de «Cámara trasera (QA)» con teclado real antes de Guardar. |
| `movil-04-guarda-reabierto-persistencia-390.png` | `/guarda`: diálogo reabierto tras recargar; la cámara guardada aparece preseleccionada. |
| `movil-05-guarda-camara-no-disponible-390.png` | `/guarda`: aviso `role="alert"` de cámara guardada desaparecida y selector en Automática. |
| `movil-06-guarda-permitir-camara-390.png` | `/guarda`: etiquetas vacías; estado «Permite…» y «Permitir cámara» a ancho completo. |
| `movil-07-guarda-permiso-concedido-390.png` | `/guarda`: permiso concedido; nombres visibles, botón Permitir oculto y foco en el selector. |
| `movil-08-guarda-permiso-denegado-390.png` | `/guarda`: `NotAllowedError`; mensaje de permiso y botón reutilizable con foco. |
| `movil-09-guarda-sin-camaras-390.png` | `/guarda`: sin `videoinput`; selector deshabilitado, Guardar deshabilitado y estado de permiso pendiente. |
| `movil-10-guarda-sin-camaras-tras-permitir-390.png` | `/guarda`: tras `NotFoundError`; Permitir oculto, Guardar deshabilitado y foco devuelto a ✕. |
| `movil-13-guarda-error-reintentar-390.png` | `/guarda`: error de enumeración con botón Reintentar y Guardar deshabilitado. |
| `movil-14-guarda-reintento-recuperado-390.png` | `/guarda`: tras pulsar Reintentar con la enumeración restablecida; cámaras cargadas. |
| `movil-11-paquetes-menu-abierto-390.png` | `/guarda/paquetes`: menú abierto con toque real, sección Paquetes activa. |
| `movil-12-paquetes-dialogo-camaras-390.png` | `/guarda/paquetes`: mismo diálogo compartido, foco en el selector y lista de cámaras. |
| `movil-16-guarda-reintentar-sin-camaras-390.png` | `/guarda`: permiso concedido sin cámaras; estado «No se encontró…», Guardar deshabilitado y botón Reintentar enfocado. |
| `movil-15-guarda-fab-foco-390.png` | `/guarda`: FAB enfocado con teclado; doble anillo de foco contrastado. |

## Artefactos de la prueba

- Script reproducible: `ignored/qa-config-camara/qa_movil.py` (recorrido principal y
  capturas) y `ignored/qa-config-camara/qa_extra.py` (foco/Tab/contexto seguro, estilos,
  error con preferencia guardada y captura del foco del FAB).
- Resultados crudos (quinta pasada): `ignored/qa-config-camara/movil-resultados.json` y
  `ignored/qa-config-camara/movil-extra.json`.
- Copia de base usada: `ignored/qa-config-camara/vie_qa.db` (descartable; no es la
  `vie_qa.db` de la raíz).
- No se modificó ninguno de los archivos rastreados de la aplicación.
