# QA UX/UI — Identificación por documento (issue #204)

Revisión de la función que reemplaza los campos de identificación por un componente
común con tipo de documento (cédula de ciudadanía, cédula de extranjería y pasaporte) y
recepción por el código del documento como método recomendado.

- **Rama:** `efsierraa/feat-identificacion-documentos`, apilada sobre la PR #203 ya
  mergeada en `main` (commit base `1a383bb`).
- **App:** `http://127.0.0.1:8131` con `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
  base copia `ignored/qa-identidad-204/vie_qa_identidad.db`. El «antes» se capturó en
  `http://127.0.0.1:8132` desde un worktree en el commit `1a383bb` con una copia de la
  misma base.
- **Navegador:** Chrome 159 headless vía CDP, perfiles propios en
  `ignored/qa-identidad-204/`, 390×844 con táctil emulado y 1100×900.

## Antes y después

| Pantalla | Antes | Después (estado inicial) | Después (estado de uso) |
|---|---|---|---|
| `/guarda` · entrada manual | `antes-guarda-manual-390.png`, `antes-guarda-manual-1100.png` | `despues-guarda-manual-390.png`, `despues-guarda-manual-1100.png` | `despues-guarda-pasaporte-390.png`, `despues-guarda-pasaporte-1100.png` |
| `/guarda/paquetes` · reclamo de no registrado | `antes-paquetes-reclamo-390.png`, `antes-paquetes-reclamo-1100.png` | `despues-paquetes-reclamo-390.png`, `despues-paquetes-reclamo-1100.png` | `despues-paquetes-coincide-390.png`, `despues-paquetes-coincide-1100.png` |
| `/residente` · nueva visita | `antes-residente-390.png`, `antes-residente-1100.png` | `despues-residente-390.png`, `despues-residente-1100.png` | — |
| `/admin/historial` · historial | `antes-historial-390.png`, `antes-historial-1100.png` | `despues-historial-390.png`, `despues-historial-1100.png` | — |
| `/guarda` · inicio | `antes-guarda-390.png`, `antes-guarda-1100.png` | `despues-guarda-390.png`, `despues-guarda-1100.png` | — |

Cambios visibles principales:

- Un solo `fieldset` «Identificación» (o «Documento de quien reclama») con selector de
  **Tipo de documento**, campo **Número**, botón primario **Escanear código de la
  cédula** y alternativa **Digitar número**.
- En modo código el número queda de solo lectura y con fondo gris; tras escanear la
  cédula amarilla se llena número y, si los campos de nombre están vacíos, también
  nombres y apellidos. El cotejo con la etiqueta o el formulario se muestra en una línea
  aparte (verde si coincide, ámbar si es parcial, rojo si no coincide).
- Con el QR de la cédula digital o de extranjería se muestra el aviso de que el QR queda
  guardado como evidencia (la app no lo valida con la Registraduría) y el foco pasa al
  número para escribirlo.
- Al elegir **Pasaporte** desaparecen los botones de escaneo y queda la explicación de
  que el chip NFC no se puede leer desde el navegador y hay que escribir el número.
- Sin desbordamiento horizontal (`scrollWidth - innerWidth = 0`) en 390 px en las dos
  pantallas medias; botones de al menos 44 px.

## UX/UI scouts: hallazgos y cambios aplicados

Se lanzaron tres revisores independientes (visual/accesibilidad, flujo/confianza y
robustez de código) sobre las capturas y el código. Hallazgos aplicados de forma
autónoma:

| Hallazgo | Cambio aplicado |
|---|---|
| La no coincidencia de nombres se pintaba con el verde de éxito | Línea de cotejo separada (`data-id-cotejo`) con estados verde/ámbar/rojo; la no coincidencia usa `role="alert"`. |
| El botón de escanear quedaba deshabilitado al abrir la cámara; ✕ medía ~34 px | El botón sigue habilitado y cambia a «Detener cámara»; ✕ a 44×44 px; Escape cierra también durante el arranque. |
| «Digitar número» no cambiaba nada visible | Modo manual real: el número deja de ser de solo lectura, se oculta la ayuda de escaneo y aparece la ayuda manual; el estado avisa «Método manual». |
| Jerga para el celador (PDF417, MRZ) | Textos visibles reescritos: «Escanear código de la cédula», «Código de la cédula leído», «QR guardado como evidencia». |
| Ayudas sin asociación accesible | `aria-describedby` en Número y en el botón de escaneo; ids por instancia y `data-ayuda` consumido. |
| En 390 px el botón secundario no ocupaba el ancho | Regla móvil con especificidad corregida; ambos botones apilados al 100 %. |
| Botones sin anillo de foco visible | `:focus-visible` con verde oscuro y `outline-offset: 2px` en escanear, digitar y cerrar cámara. |
| Editar una visita podía convertir en manual la evidencia del código | Los botones Editar llevan `data-id-metodo` y `data-id-firma`; el componente los precarga y los envía. El servidor también conserva la evidencia si número y tipo no cambian. |
| El diálogo de entrega a no registrado decía «sin evidencia verificable» aunque se acabara de leer la cédula | El diálogo usa un texto propio: «Documento recibido por código de la cédula: C.C. 1150940755 (firma guardada como evidencia)…». Con número manual conserva el aviso de entrega sin QR. |
| Un lector USB podía «secuestrar» tokens largos de paquete como documento | Solo se consumen códigos que se identifican como documento (PDF417 con `PubDSK_` o MRZ con `<<`) y solo con el foco en el campo Número. Un token opaco sigue su flujo de pase/paquete. |
| Cámara huérfana al reemplazar una tarjeta | `Identificacion.destruir(raiz)` detiene la cámara y quita la instancia; se llama al rehacer resultados en `/guarda/paquetes`. |
| Respuestas de análisis en vuelo pisaban ediciones nuevas | Token por petición; un cambio de tipo, «Digitar número», reinicio o destrucción invalida la respuesta pendiente. |
| El QR de la cédula no podía leerse por lector USB en la misma forma que la cámara | Se mantiene la cámara como vía del QR opaco; el lector USB 2D se usa para PDF417 y MRZ (texto), que son los formatos con firma reconocible en texto. |

## Resultados

### Comprobaciones funcionales en navegador (`resultados-funcionales.json`)

**30 de 30 en verde** en dos instancias de Chrome headless:

- `/guarda` · entrada manual: estado por defecto (CC, botón «Escanear código de la
  cédula», Número de solo lectura, ayuda asociada); «Digitar número» activa el modo
  manual; lectura de PDF417 como ráfaga de lector 2D; autocompletado de nombres;
  persistencia en la visita (número, tipo, método `pdf417`, firma HMAC de 64 hex);
  reinicio del formulario; código dañado con error y `role="alert"`; edición manual del
  número descarta la firma con aviso; Pasaporte sin escaneo y con explicación del NFC;
  CE con botón específico y teclado alfanumérico.
- `/guarda/paquetes` · reclamo de no registrado: cotejo contra la etiqueta en verde;
  diálogo de confirmación con el documento recibido por código; entrega con
  `tipo_doc_tercero=CC`, `metodo_doc_tercero=pdf417` y firma guardada; caso de nombres
  distintos marcado en rojo con `role="alert"`.
- Cámara: el visor abre, el botón cambia a «Detener cámara» y sigue habilitado, ✕ mide
  44 px, el clic en el botón cierra y restaura el texto, Escape cierra.
- Flujo QR con cámara simulada por video Y4M: el QR se decodifica con `html5-qrcode`, se
  guarda como evidencia (`metodo=qr`, firma de 64 hex), el número queda editable y
  enfocado, el mensaje aclara que no se valida con la Registraduría, escribir el número
  conserva la firma y la visita se guarda con `id_metodo=qr`.
- Sin errores de consola inesperados en ninguno de los dos navegadores.

### Capturas y desbordamiento (`resultados-capturas.json`)

- 10 capturas «antes» y 14 «después» a 390×844 y 1100×900.
- `overflow` horizontal 0 en `/guarda` (entrada manual) y `/guarda/paquetes` (reclamo) a
  390 px.
- Errores de consola: 0.

### Pruebas automáticas

- `tests/test_documentos_identidad.py`: 48 pruebas (parser PDF417 con NUL, colapsado y
  sin NUL; MRZ TD1/TD3 con ruido y dígitos de control; normalización de tipos y
  métodos; API; persistencia; edición conservando evidencia; cambio de tipo).
- Suite completa local: ver el cuerpo de la PR.
- `bench.py` del ciclo de autoresearch: 16/16 tras las dos mejoras registradas en
  `docs/experimentos-restauracion.md`.

## Límites conocidos

- La app no descifra el QR de la cédula digital ni consulta a la Registraduría o
  Migración Colombia; la palabra «firma» en los mensajes se refiere a la evidencia HMAC
  interna y así se explica en la ayuda y en el estado.
- El OCR de la MRZ no se hace en el navegador: la MRZ se valida cuando llega como texto
  (por ejemplo, pegada o desde un lector que la envíe). La cámara lee QR y PDF417.
- El chip NFC del pasaporte no se puede leer desde un navegador web; la interfaz lo dice
  al elegir Pasaporte.
- No se probó con documentos físicos reales ni con un lector 2D físico; se usaron
  payloads PDF417/MRZ construidos según la estructura documentada y un video QR
  sintético para la cámara. Tampoco se verificó si el `rawValue` de `BarcodeDetector`
  conserva todos los bytes de control que exigen los offsets del PDF417; es una prueba
  pendiente con cédulas reales.
- No se añadió protección contra doble clic en los formularios de visita/manual (comportamiento
  anterior); las entregas de paquetes ya deshabilitan su botón.
