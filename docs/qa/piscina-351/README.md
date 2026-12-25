# QA visual: acceso a piscina por grupos (issue #351)

Revalidación local de `/piscina` sobre la rama `efsierraa/piscina-ux-351`, después
del commit de correcciones `bbf2a75e63` (sobre la rama de implementación
`3a629813`/`febfb712` y la QA anterior `4efbc2ff`), contra la decisión y la
especificación de implementación del issue [#351](https://github.com/efsierraa/VIE/issues/351).

**Resultado:** pasan los 12 bloques obligatorios originales y el criterio adicional de
H3 en los cuatro idiomas. Los tres hallazgos de la QA anterior (H1, H2 y H3) quedan
**resueltos** con evidencia en [Incidencias y revalidación](#incidencias-y-revalidación).
No quedan hallazgos abiertos.

## Entorno seguro

- **Aplicación:** `uvicorn app.main:app --host 127.0.0.1 --port 8011` para la base
  principal y el mismo comando con `--port 8012` para la base de paginación y
  rendimiento.
- **Bases:** `ignored/qa-351/qa.db` y `ignored/qa-351/qa_perf.db`, SQLite aisladas,
  creadas al iniciar la corrida y borradas al terminar. Nunca se usó `.env`,
  `VIE_DATABASE_URL` del host ni una base de producción.
- **Variables de QA:** `VIE_SECRET`, `VIE_PII_KEY` y `VIE_CREDENTIALS_KEY` con valores
  de prueba; `VIE_RATE_LIMIT=0`, `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`,
  `VIE_DEV=1`; las variables de SMTP, WhatsApp, Mercado Pago, GitHub y agentes quedaron
  vacías. No se envió ningún correo ni mensaje.
- **Navegador:** Chrome headless (`--headless=new --hide-scrollbars`) manejado por CDP.
  Los anchos fueron 1280×900, 390×844 y 320×844. Todas las capturas usan DPR 1 (las
  móviles a DPR 1 con ancho 390 o 320 para contener el peso de los PNG).
- **Scripts temporales:** `ignored/qa-351/qa_env.py`, `ignored/qa-351/seed_qa.py` y
  `ignored/qa-351/run_qa.py`, no versionados. Las evidencias versionadas viven solo
  en `docs/qa/piscina-351/`.
- **Idioma de esta QA:** español, porque `docs/qa/` queda fuera del alcance traducido
  según [`docs/idiomas.md`](../../idiomas.md).

## Datos sintéticos

Conjunto `qa351`, con torre activa y las etiquetas por defecto `Torre` y
`Apartamento`. Cuentas `admin_qa351` y `piscina_qa351` (rol `piscina`, clave de prueba
`clave123`).

| Persona | Destino | Situación inicial |
|---|---|---|
| Mariana Gómez (`mariana_qa`) | Torre 4, Apartamento 1005 | Abierta hace 10 min con dos niños: Sofía Gómez (7 años) y Mateo Gómez (sin edad) |
| Carlos Pérez (invitado de Mariana) | Torre 4, Apartamento 1005 | Abierto hace 20 min con Lucía Pérez (4 años) |
| Laura Martínez (`laura_qa`) | Torre 1, Apartamento 101-A | Abierta hace 30 min, sin niños |
| Tomás Salazar | Torre 2, Apartamento 301 | Niño abierto cuyo `acompanante_acceso_id` apunta a la cabecera ya cerrada de Carlos Salazar; es el grupo huérfano |
| Carlos Salazar (`carlos_qa`) y Diego Salazar (6 años) | Torre 2, Apartamento 301 | Entraron hace 3 h y salieron hace 2 h 10 min; duración de 50 min en «Ingresos de hoy» |

Los residentes `elena_qa` (Torre 3, 202), `ricardo_qa` (Torre 5, 501) y `paola_qa`
(Torre 2, 204) se usaron para los registros reales por interfaz. La segunda base tiene
120 grupos abiertos de un adulto con 3 niños (480 filas abiertas): residentes
`ResidenteNNN Familiar`, con hijos `HijoNNNUno`, `HijaNNNDos` y `BebéNNNTres`
`Familiar`.

## Resultados por criterio

| # | Criterio | Resultado | Evidencia |
|---|---|---|---|
| 1 | Inicio escritorio 1280×900 y móvil 390×844 | **Pasa** | `docOverflow=0` en ambos anchos y 0 errores de consola en las 19 fases medidas. El botón «Salir con 2 niños» de Mariana ocupa `x=49.8–343.2`, `y=547.3–591.3` (293.4×44 px), dentro del viewport de 390 px sin scroll horizontal. Capturas 01–04. |
| 2 | Tarjetas de grupo | **Pasa** | Mariana muestra «Sofía Gómez · 7 años» y después «Mateo Gómez» sin edad, con un solo botón «Salir con 2 niños». Carlos Pérez es otra tarjeta, con «Invitado de Mariana Gómez» y su botón «Salir con 1 niño». Laura muestra «Salir» y ningún niño. Los grupos no mezclan hijos. Capturas 01, 03 y 04. |
| 3 | Huérfano | **Pasa** | Aparece «Tomás Salazar» con chip Niño, vínculo «con Carlos Salazar», el aviso «Sin acompañante abierto: no puede salir solo. Avisa a administración.» y sin `data-salir`. Captura 05. |
| 4 | Búsqueda superior | **Pasa** | `q=Sofía` devuelve 1 tarjeta (Mariana con Sofía y «Salir con 2 niños»). `q=Torre 4 1005` devuelve 2 tarjetas (Mariana y Carlos Pérez) y excluye a Laura y al huérfano. `q=202` devuelve 0 grupos y «Sin coincidencias para "202"». Los labels de `#piscina-q` y `#pis-residente` existen y son visibles. El placeholder cabe a 390 (`188.5 px` de texto en `283.8 px` disponibles) y a 320 (`188.5` en `213.8`). Captura 06. |
| 5 | Registro guiado | **Pasa** | Antes de seleccionar: botón principal deshabilitado y sin selección; pulsar «Entra solo» no lo habilita. Al seleccionar Mariana se muestran el resumen «Seleccionado: Mariana Gómez · Torre 4 · Apartamento 1005», el botón «Cambiar» y el botón principal habilitado. «Con niños» crea 1 fila; con 10 filas `#btn-mas-nino` queda deshabilitado y se ve «Máximo 10 niños por registro»; al quitar una fila se rehabilita y el aviso se oculta. «Invitado» muestra el padrino derivado «Invitado de Mariana Gómez», sin `#pis-padrino-muestra` y sin inputs `readonly`. Al editar o borrar la búsqueda se limpian en el mismo evento id, resumen, padrino, resultados y estado; una consulta pendiente y `q<2` no repintan resultados; «Cambiar» deja todo vacío y enfoca `#pis-residente`. Capturas 07–09. |
| 6 | Registro real por UI | **Pasa** | Tres POST por interfaz con respuesta 200: `POST /api/piscina/ingreso` (Elena Ríos), `POST /api/piscina/ingreso-nino` (Ricardo Mora con Valentina Mora, 8, y Santiago Mora sin edad) y `POST /api/piscina/ingreso-invitado` (Felipe Duarte con Camila Duarte, 5, padrino Paola Duarte). La tarjeta de Ricardo conserva el orden de registro: «Valentina Mora · 8 años» y luego «Santiago Mora». Las tres tarjetas aparecen en «En la piscina ahora» con el texto de botón correcto y las tres filas están en «Ingresos de hoy». En la base aislada: adulto 10 (Elena), adulto 11 (Ricardo), niños 12 y 13 con `acompanante_acceso_id=11`, invitado 14 (Felipe) y niño 15 con `acompanante_acceso_id=14`. |
| 7 | Validaciones sin mover vista ni foco | **Pasa** | Los errores de campo se muestran solo inline con `role="alert"`, `aria-invalid="true"` y `#pis-error` oculto; los valores escritos se conservan y no hay POST. En los seis casos medidos `scrollY` queda idéntico y `rectTop` del campo enfocado varía 0 px (tolerancia 0.5 px). El aviso de formulario con `#pis-error` («Agrega al menos un niño con nombres y apellidos») usa `.piscina-error-flotante` fija: no cambia `scrollY`, no tapa el FAB a 390 ni 320 px, deja 16 px horizontales y 8.02 px sobre el FAB, y mide 4.92:1. Detalle en H2. Capturas 10, 16 y 17. |
| 8 | Diálogo de salida | **Pasa** | «Salir con 2 niños» abre un `<dialog>` con `:modal`, clase `dialogo-entrega`, `aria-labelledby`/`aria-describedby` resueltos y la lista ordenada «Mariana Gómez», «Sofía Gómez», «Mateo Gómez». El foco inicial queda en `#salida-cancelar`. Escape, Cancelar, clic en backdrop y Enter con Cancelar enfocado cierran sin POST y devuelven el foco al botón que abrió. Tab lleva a «Aceptar», Shift+Tab vuelve a «Cancelar»; con teclado se ve `outline: 2px solid` (`:focus-visible=true`). Confirmar envía un solo POST 200, elimina la tarjeta de Mariana, muestra y enfoca `#piscina-aviso` («Salió de la piscina: Mariana Gómez, Sofía Gómez, Mateo Gómez») con 0 errores de consola. La salida del invitado Carlos Pérez con Lucía también deja el grupo fuera y muestra el aviso. Captura 11. |
| 9 | Ingresos de hoy | **Pasa** | Lista semántica `ul.piscina-hoy` sin tabla y con `docOverflow=0` a 390 px. Las 15 filas muestran «Aún dentro» en los grupos abiertos, «Salida» y duración «50min» en Carlos y Diego Salazar, y «Registró: Diana Ríos» como dato secundario. Captura 12. |
| 10 | Paginación por grupos | **Pasa** | En la base de 120 grupos × 3 niños: página 1 con 25 grupos (001–025) y página 2 con 25 (026–050), sin solaparse; los 25 grupos de cada página tienen 3 niños y los 3 nombres comparten el número de su cabecera. El resumen es «120 grupos · 480 personas dentro». Con `q=Familiar`, el enlace siguiente es `/piscina?q=Familiar&pagina_a=2`; la página 2 conserva `q` en Anterior y Siguiente y sigue trayendo 25 grupos sin partir. Captura 13. |
| 11 | Idioma francés a 390 px | **Pasa** | `<html lang="fr-CA">`, `docOverflow=0`. Botones de salida «Sortir avec 2 enfants», «Sortir avec 1 enfant» y «Sortir»; tipos «Entre seul», «Avec enfants» e «Invité»; «Encore à l’intérieur» en Ingresos de hoy; diálogo «Confirmer la sortie», «Quittent la piscine :», «Annuler», «Oui, enregistrer la sortie». Escape cierra el diálogo. Captura 14. |
| 12 | 320 px | **Pasa** | `docOverflow=0`; placeholder de búsqueda de `188.5 px` en `213.8 px` disponibles; los tres segmentos de tipo miden 254×44 px y quedan dentro de la tarjeta y del viewport. Captura 15. |
| 13 | H3: vínculo capitalizado en es, en, pt y fr | **Pasa** | La tarjeta del invitado y `#pis-padrino-resumen` muestran «Invitado de Mariana Gómez» (es), «Guest of Mariana Gómez» (en), «Convidado de Mariana Gómez» (pt) e «Invité de Mariana Gómez» (fr), con `lang` `es`, `en-US`, `pt-BR` y `fr-CA` y 0 errores de consola. Detalle en H3. |

## Capturas

Todas las imágenes están en esta carpeta, son PNG a DPR 1 y pesan menos de
500 KB (la mayor es `02-escritorio-1280-completa.png`, de 150,280 bytes). Las 17
capturas se regeneraron en esta revalidación.

| Captura | Qué muestra |
|---|---|
| [`01-escritorio-1280-inicio.png`](01-escritorio-1280-inicio.png) | `/piscina` a 1280×900: buscador, resumen, Mariana con Sofía antes que Mateo, Carlos con «Invitado de Mariana Gómez», Laura y el aviso del huérfano. |
| [`02-escritorio-1280-completa.png`](02-escritorio-1280-completa.png) | La página completa a 1280×900 con los tres bloques y el diálogo cerrado. |
| [`03-movil-390-inicio.png`](03-movil-390-inicio.png) | Inicio móvil a 390×844: Mariana muestra primero a Sofía y luego a Mateo; Carlos muestra «Invitado de Mariana Gómez». |
| [`04-movil-390-completa.png`](04-movil-390-completa.png) | Página completa a 390 px antes de registrar entradas. |
| [`05-huerfano-movil.png`](05-huerfano-movil.png) | Tarjeta del huérfano Tomás Salazar con el aviso «Sin acompañante abierto…» y sin botón de salida. |
| [`06-busqueda-sofia-movil.png`](06-busqueda-sofia-movil.png) | Resultado de `q=Sofía`: tarjeta de Mariana con Sofía y el botón «Salir con 2 niños». |
| [`07-registro-solo-movil.png`](07-registro-solo-movil.png) | Tarjeta de registro tras seleccionar a Mariana: resumen fijo, botón Cambiar y tipo «Entra solo». |
| [`08-registro-ninos-movil.png`](08-registro-ninos-movil.png) | Tipo «Con niños» con dos filas, campos Nombres/Apellidos/Edad y botón quitar de 44×44. |
| [`09-registro-invitado-movil.png`](09-registro-invitado-movil.png) | Tipo «Invitado» con el padrino derivado «Invitado de Mariana Gómez» y sin campo readonly. |
| [`10-registro-error-movil.png`](10-registro-error-movil.png) | Error de edad `abc` solo junto al campo (`.piscina-error-campo` con `role="alert"`), sin `#pis-error` duplicado arriba. |
| [`11-dialogo-salida-movil.png`](11-dialogo-salida-movil.png) | Diálogo modal de salida con la lista ordenada Mariana, Sofía y Mateo; detrás, la tarjeta de Ricardo con Valentina antes que Santiago. |
| [`12-ingresos-hoy-movil.png`](12-ingresos-hoy-movil.png) | Lista completa de «Ingresos de hoy» a 390 px con «Aún dentro», duración de 50min y «Registró: Diana Ríos». |
| [`13-paginacion-escritorio.png`](13-paginacion-escritorio.png) | Base de rendimiento a 1280×900: últimas tarjetas de la página 1 y paginador «Página 1 · Siguiente →». |
| [`14-idioma-fr-movil.png`](14-idioma-fr-movil.png) | Página completa en francés a 390 px con «Invité de Mariana Gómez», botones, tipos y lista de hoy traducidos. |
| [`15-movil-320.png`](15-movil-320.png) | Página completa a 320 px: buscador, placeholder y segmentos de tipo sin desbordamiento horizontal. |
| [`16-aviso-flotante-390.png`](16-aviso-flotante-390.png) | Aviso flotante de `#pis-error` a 390 px: 358 px de ancho, 16 px por lado, 8.02 px sobre el FAB y texto legible en dos líneas. |
| [`17-aviso-flotante-320.png`](17-aviso-flotante-320.png) | El mismo aviso flotante a 320 px: 288 px de ancho, 16 px por lado, 8.02 px sobre el FAB. |

## Accesibilidad, DOM y contraste

- **Overflow documental:** 0 px en 1280×900, 390×844, 320×844 y francés a 390. En
  «Ingresos de hoy» a 390 también 0.
- **Objetivos táctiles a 390 px:** salida de grupo 293.4×44; `#btn-mas-nino`
  148.4×44; quitar niño 44×44; `#btn-registrar` 186.4×44; «Cambiar» 97.7×44; segmentos
  de tipo 158.8×44. A 320 px los segmentos miden 254×44.
- **Etiquetas:** `label[for="piscina-q"]` y `label[for="pis-residente"]` existen, son
  visibles y contienen el texto esperado en 1280, 390 y 320.
- **Diálogo:** `<dialog id="dialogo-salida" class="dialogo-entrega">`; `open=true`,
  `:modal=true`; foco inicial en `#salida-cancelar`; foco devuelto a
  `.piscina-salir` (el botón que abrió) al cerrar con Escape, Cancelar, backdrop o
  Enter sobre Cancelar. Tras confirmar, el foco queda en `#piscina-aviso`.
- **Foco visible:** con teclado (Tab y Shift+Tab) los botones del diálogo tienen
  `:focus-visible=true` y `outline: 2px solid rgb(46, 125, 50)`; al volver al botón
  de salida también es visible. Tras abrir el diálogo con clic de puntero, el foco
  inicial programático en Cancelar tiene `outline-style: none` y
  `:focus-visible=false`; con la primera pulsación de Tab ya se muestra el anillo.
- **Errores de campo:** `role="alert"` y texto visible en `.piscina-error-campo` y
  `#pis-error-invitado`; `aria-invalid="true"` en edad, apellidos del niño, nombres y
  apellidos del invitado; `#pis-error` queda oculto (`hidden=true`, 0 px de alto); sin
  POST y con los valores escritos conservados.
- **Aviso flotante de formulario/API:** `#pis-error` visible con
  `class="alert piscina-error-flotante error"`, `role="alert"`,
  `position: fixed`, `z-index: 40`, `font-size: 16px` y texto completo sin recorte
  (`scrollWidth=clientWidth`, `scrollHeight=clientHeight`). No se superpone con el FAB
  `#menu-toggle` y queda dentro del viewport a 390 y 320 px.
- **DOM y privacidad:** 0 elementos `[data-persona]`, 0 `[data-ninos]`, 0 atributos
  `data-*` con nombres de menores, 0 atributos `style` y 0 ` style="` en el HTML
  renderizado. En `app/static/js/piscina.js` no hay `alert(`, `confirm(` ni
  `innerHTML`; en `app/templates/piscina.html` no hay `style=`, `data-persona`,
  `data-ninos` ni `readonly`.
- **Errores de consola:** 0 en las 19 fases (`Runtime.exceptionThrown`,
  `Runtime.consoleAPICalled` de error y `Log.entryAdded` de error).

Contraste medido con luminancia relativa sRGB (WCAG 2.x). Todos los pares superan
4.5:1 para texto normal:

| Elemento | Color texto | Fondo | Ratio | AA |
|---|---|---|---|---|
| Chip `tipo-adulto` | `#1b5e20` | `#e8f5e9` | 7.00:1 | Sí |
| Chip `tipo-nino` | `#8d6e00` | `#fff8e1` | 4.53:1 | Sí |
| Chip `tipo-invitado` | `#4527a0` | `#ede7f6` | 8.47:1 | Sí |
| Aviso huérfano (`.alert.alerta`) | `#8d6e00` | `#fff8e1` | 4.53:1 | Sí |
| Error de campo (`.piscina-error-campo`) | `#c62828` | `#ffffff` | 5.62:1 | Sí |
| Error de invitado (`#pis-error-invitado`) | `#c62828` | `#ffffff` | 5.62:1 | Sí |
| Aviso flotante (`#pis-error`) | `#c62828` | `#ffebee` | 4.92:1 | Sí |
| Aviso de éxito (`#piscina-aviso`) | `#2e7d32` | `#e8f5e9` | 4.56:1 | Sí |

## Rendimiento

Base de 120 grupos abiertos con 3 niños cada uno (480 filas abiertas), SQLite local,
sesión autenticada como `piscina_qa351` con `httpx`. Se hizo una petición de
calentamiento (18.8 ms) y luego 3 mediciones de `GET /piscina`; se reporta mediana y
rango.

| Petición | Muestras (ms) | Mediana | Rango | HTML | Umbral <500 ms |
|---|---|---|---|---|---|
| `GET /piscina` sin `q` | 26.9, 21.6, 33.0 | 26.9 ms | 11.4 ms | 62,610 bytes | Cumple |
| `GET /piscina?q=Hijo060Uno` (niño único) | 22.0, 23.9, 23.4 | 23.4 ms | 1.9 ms | 42,340 bytes | Cumple |
| `GET /piscina?q=Familiar` (los 120 grupos) | 34.9, 22.7, 20.8 | 22.7 ms | 14.1 ms | 62,644 bytes | Cumple |

La búsqueda por niño único devuelve la tarjeta 060 con `Hijo060Uno` en el HTML. Los
tiempos quedan muy por debajo del umbral acordado de 500 ms en local.

## Incidencias y revalidación

Los tres hallazgos de la QA anterior quedaron resueltos en `bbf2a75e63`. La tabla
resume la revalidación de esta corrida; no queda ningún hallazgo abierto.

| ID | Severidad | Hallazgo original | Estado tras la revalidación |
|---|---|---|---|
| H1 | **Baja** | Orden de niños descendente en tarjetas y diálogo, contrario a `entry_at ASC, id ASC`. | **Resuelto** |
| H2 | **Media** | La validación movía la vista al mostrar `#pis-error` arriba de la tarjeta. | **Resuelto** |
| H3 | **Observación** | Vínculo del invitado en minúscula («invitado de Mariana Gómez»). | **Resuelto** |

### H1 — Orden de niños (resuelto)

- **Tarjeta de Mariana:** el DOM muestra `["Sofía Gómez", "Mateo Gómez"]`, con «Sofía
  Gómez · 7 años» primero. Se ve en las capturas 01, 03 y 04.
- **Diálogo de salida:** `#salida-lista` muestra en orden «Mariana Gómez», «Sofía
  Gómez» y «Mateo Gómez» (captura 11).
- **Grupo registrado con dos niños:** Ricardo Mora conserva el orden de registro
  «Valentina Mora · 8 años» y «Santiago Mora» en la tarjeta tras el POST.
- La evidencia cruda está en `medidas.json` → `hallazgos[H1].evidencia` y
  `resultados.registros.adulto_con_dos_ninos`.

### H2 — Validaciones y aviso flotante (resuelto)

**Errores de campo (390×844).** Los seis casos medidos dejan `#pis-error` oculto,
muestran solo el error inline con `role="alert"` y `aria-invalid="true"`, conservan
los valores escritos y no envían POST. `scrollY` y `rectTop` del campo enfocado
quedan idénticos (variación 0 px, dentro de la tolerancia de 0.5 px):

| Caso | `scrollY` antes → después | `rectTop` antes → después | Error inline visible |
|---|---|---|---|
| Edad `abc` | 1448 → 1448 | 399.828 → 399.828 | «La edad del niño 1 debe ser un número entero entre 0 y 17» |
| Edad `18` | 1421 → 1421 | 426.828 → 426.828 | Error de edad, `aria-invalid="true"` |
| Edad `7abc` | 1421 → 1421 | 426.828 → 426.828 | Error de edad, valor `7abc` conservado |
| Fila a medias (Ana, sin apellido) | 1421 → 1421 | 278.828 → 278.828 | Error de apellido, `aria-invalid="true"` en apellidos |
| Invitado sin nombres ni apellidos | 1267 → 1267 | 400.234 → 400.234 | «Escribe los nombres del invitado» en `#pis-error-invitado` |
| Invitado con «Felipe» y sin apellidos | 1267 → 1267 | 400.234 → 400.234 | «Escribe los apellidos del invitado»; nombres conservados |

La captura [10-registro-error-movil.png](10-registro-error-movil.png) muestra el
error de edad únicamente junto al campo, sin el aviso rojo duplicado arriba.

**Aviso de formulario/API con `#pis-error`.** Con Mariana seleccionada, tipo «Con
niños», una fila vacía y el foco en `#btn-registrar`, pulsar «Registrar con 1 niño»
muestra `#pis-error` con el texto «Agrega al menos un niño con nombres y apellidos».
Mediciones:

| Dato | 390×844 | 320×844 |
|---|---|---|
| `scrollY` antes → después | 1621 → 1621 | 1783 → 1783 |
| Botón enfocado `rectTop` antes → después | 399.813 → 399.813 | 400.297 → 400.297 |
| Rect del aviso | left 16, top 701.219, width 358, height 61.188 | left 16, top 701.219, width 288, height 61.188 |
| Rect del FAB `#menu-toggle` | left 316.422, top 770.422, bottom 824.812 | left 246.422, top 770.422, bottom 824.812 |
| Hueco sobre el FAB | 8.02 px | 8.02 px |
| Márgenes horizontales | 16 px por lado | 16 px por lado |
| Solape con el FAB | No | No |
| Posición y clase | `fixed`, `.piscina-error-flotante` | `fixed`, `.piscina-error-flotante` |
| Contraste | 4.92:1 (AA) | 4.92:1 (AA) |
| Texto recortado | No (`scrollHeight=clientHeight=61`) | No (`scrollHeight=clientHeight=61`) |
| POST enviados | 0 | 0 |

Capturas [16-aviso-flotante-390.png](16-aviso-flotante-390.png) y
[17-aviso-flotante-320.png](17-aviso-flotante-320.png). La evidencia cruda está en
`medidas.json` → `hallazgos[H2].evidencia` y `resultados.aviso_flotante`.

### H3 — Vínculo del invitado capitalizado (resuelto)

Comprobado en el DOM de `/piscina` a 390 px y en la tarjeta de Carlos Pérez; ambos
textos coinciden en los cuatro idiomas:

| Idioma | `lang` | Tarjeta del invitado | `#pis-padrino-resumen` |
|---|---|---|---|
| es | `es` | `Invitado de Mariana Gómez` | `Invitado de Mariana Gómez` |
| en | `en-US` | `Guest of Mariana Gómez` | `Guest of Mariana Gómez` |
| pt | `pt-BR` | `Convidado de Mariana Gómez` | `Convidado de Mariana Gómez` |
| fr | `fr-CA` | `Invité de Mariana Gómez` | `Invité de Mariana Gómez` |

Las capturas 01, 03, 04 y 14 muestran el texto en español y francés; en inglés y
portugués la comprobación fue por DOM. Evidencia en `medidas.json` →
`resultados.vinculos_idioma` y `hallazgos[H3]`.

## Pruebas automáticas

- `node --check app/static/js/piscina.js`: **exit 0**.
- `python -m pytest tests/test_piscina.py tests/test_idiomas.py tests/test_wiki.py tests/test_sintaxis_js.py tests/test_torre_configurable.py -q`: **154 passed**, 1 warning (StarletteDeprecationWarning por `httpx` en `TestClient`), en 21.83 s.

## Límites

- No se probó con lector de pantalla real (NVDA, JAWS, VoiceOver ni TalkBack). La
  revisión de accesibilidad fue por DOM, foco, teclado vía CDP y capturas.
- No se ejecutó PostgreSQL; la QA corrió sobre SQLite aislada. Los tiempos de
  rendimiento son locales y no representan producción.
- La emulación móvil es Chrome headless a DPR 1, no un dispositivo físico; las
  capturas se tomaron con `--hide-scrollbars`.
- No se probó la carrera concurrente entre `POST /piscina/salida/{id}` y
  `POST /piscina/ingreso-nino` (riesgo conocido del issue #352); las salidas de esta
  QA fueron secuenciales.
- El idioma francés se verificó en la página a 390 px y en el diálogo por DOM; la
  captura 14 muestra la página en francés, no el diálogo abierto. Los vínculos en
  inglés y portugués se verificaron por DOM, sin captura dedicada.
- El aviso flotante `#piscina-error` comparte la clase `.piscina-error-flotante`, pero
  esta corrida probó el flujo visible con `#pis-error`; no se provocó un fallo de
  salida para capturar `#piscina-error`.

## Limpieza y alcance

- Los dos servidores locales se detuvieron al terminar y no quedó ningún proceso
  escuchando en 8011 ni 8012. El perfil temporal de Chrome se eliminó.
- Las bases `ignored/qa-351/qa.db` y `ignored/qa-351/qa_perf.db` se borraron. Los
  scripts temporales quedan en `ignored/qa-351/` y no están versionados.
- No se leyó `.env` ni secretos reales; no se usaron datos de producción.
- El único cambio versionado es `docs/qa/piscina-351/` (capturas, `medidas.json` y
  este README). No se modificó código de la app, pruebas ni documentación fuera de
  esta carpeta.
