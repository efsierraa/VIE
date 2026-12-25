# QA visual: acceso a piscina por grupos (issue #351)

Revisión local de `/piscina` sobre la rama `efsierraa/piscina-ux-351` (commits
`3a629813` y `febfb712`), contra la decisión y la especificación de implementación
del issue [#351](https://github.com/efsierraa/VIE/issues/351).

**Resultado:** 11 de los 12 bloques obligatorios pasan. Falla el bloque 7
(validaciones) porque al mostrar el aviso `#pis-error` cambia `window.scrollY` y, en
el flujo de invitado, el campo enfocado se desplaza en pantalla. Se encontró también
una desviación menor de orden de niños y una observación de texto. Ningún hallazgo
bloquea el registro, la salida por grupos ni la navegación; el detalle está en
[Incidencias](#incidencias).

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
| 1 | Inicio escritorio 1280×900 y móvil 390×844 | **Pasa** | `docOverflow=0` en ambos anchos y 0 errores de consola en las 13 fases medidas. El botón «Salir con 2 niños» de Mariana ocupa `x=49.8–343.2`, `y=547.3–591.3` (293.4×44 px), dentro del viewport de 390 px sin scroll horizontal. Capturas 01–04. |
| 2 | Tarjetas de grupo | **Pasa** | Mariana muestra sus 2 niños con edad («Sofía Gómez · 7 años», «Mateo Gómez» sin edad) y un solo botón «Salir con 2 niños». Carlos Pérez es otra tarjeta, con su vínculo y su botón «Salir con 1 niño». Laura muestra «Salir» y ningún niño. Los grupos no mezclan hijos. El orden de niños está invertido frente a la especificación: ver H1. Capturas 03–04. |
| 3 | Huérfano | **Pasa** | Aparece «Tomás Salazar» con chip Niño, vínculo «con Carlos Salazar», el aviso «Sin acompañante abierto: no puede salir solo. Avisa a administración.» y sin `data-salir`. Captura 05. |
| 4 | Búsqueda superior | **Pasa** | `q=Sofía` devuelve 1 tarjeta (Mariana con Sofía y «Salir con 2 niños»). `q=Torre 4 1005` devuelve 2 tarjetas (Mariana y Carlos Pérez) y excluye a Laura y al huérfano. `q=202` devuelve 0 grupos y «Sin coincidencias para "202"». Los labels de `#piscina-q` y `#pis-residente` existen y son visibles. El placeholder cabe a 390 (`188.5 px` de texto en `283.8 px` disponibles) y a 320 (`188.5` en `213.8`). Captura 06. |
| 5 | Registro guiado | **Pasa** | Antes de seleccionar: botón principal deshabilitado y sin selección; pulsar «Entra solo» no lo habilita. Al seleccionar Mariana se muestran el resumen «Seleccionado: Mariana Gómez · Torre 4 · Apartamento 1005», el botón «Cambiar» y el botón principal habilitado. «Con niños» crea 1 fila; con 10 filas `#btn-mas-nino` queda deshabilitado y se ve «Máximo 10 niños por registro»; al quitar una fila se rehabilita y el aviso se oculta. «Invitado» muestra el padrino derivado «invitado de Mariana Gómez», sin `#pis-padrino-muestra` y sin inputs `readonly`. Al editar o borrar la búsqueda se limpian en el mismo evento id, resumen, padrino, resultados y estado; una consulta pendiente y `q<2` no repintan resultados; «Cambiar» deja todo vacío y enfoca `#pis-residente`. Capturas 07–09. |
| 6 | Registro real por UI | **Pasa** | Tres POST por interfaz con respuesta 200: `POST /api/piscina/ingreso` (Elena Ríos), `POST /api/piscina/ingreso-nino` (Ricardo Mora con Valentina Mora, 8, y Santiago Mora sin edad) y `POST /api/piscina/ingreso-invitado` (Felipe Duarte con Camila Duarte, 5, padrino Paola Duarte). Las tres tarjetas aparecen en «En la piscina ahora» con el texto de botón correcto y las tres filas están en «Ingresos de hoy». En la base aislada: adulto 10 (Elena), adulto 11 (Ricardo), niños 12 y 13 con `acompanante_acceso_id=11`, invitado 14 (Felipe) y niño 15 con `acompanante_acceso_id=14`. |
| 7 | Validaciones sin mover vista ni foco | **Falla (parcial)** | Pasan el texto junto al campo, `aria-invalid`, `#pis-error` visible con `role="alert"`, la conservación de lo escrito, el foco y la ausencia de POST. Falla el requisito de que `window.scrollY` no cambie: con «Con niños» pasa de 1448 a 1528 px con edad `abc` (+80 px), de 1420 a 1500 px con `18` y `7abc` (+80 px), y de 1420 a 1479 px con la fila a medias (+59 px). En «Invitado» `scrollY` queda en 1267, pero el campo enfocado se desplaza de `rectTop=400.2` a `458.8` (+58.6 px). Ver H2 y captura 10. |
| 8 | Diálogo de salida | **Pasa** | «Salir con 2 niños» abre un `<dialog>` con `:modal`, clase `dialogo-entrega`, `aria-labelledby`/`aria-describedby` resueltos y la lista completa Mariana, Sofía y Mateo (orden en H1). El foco inicial queda en `#salida-cancelar`. Escape, Cancelar, clic en backdrop y Enter con Cancelar enfocado cierran sin POST y devuelven el foco al botón que abrió. Tab lleva a «Aceptar», Shift+Tab vuelve a «Cancelar»; con teclado se ve `outline: 2px solid` (`:focus-visible=true`). Confirmar envía un solo POST 200, elimina la tarjeta de Mariana, muestra y enfoca `#piscina-aviso` («Salió de la piscina: Mariana Gómez, Sofía Gómez, Mateo Gómez») con 0 errores de consola. La salida del invitado Carlos Pérez con Lucía también deja el grupo fuera y muestra el aviso. Captura 11. |
| 9 | Ingresos de hoy | **Pasa** | Lista semántica `ul.piscina-hoy` sin tabla y con `docOverflow=0` a 390 px. Las 15 filas muestran «Aún dentro» en los grupos abiertos, «Salida» y duración «50min» en Carlos y Diego Salazar, y «Registró: Diana Ríos» como dato secundario. Captura 12. |
| 10 | Paginación por grupos | **Pasa** | En la base de 120 grupos × 3 niños: página 1 con 25 grupos (001–025) y página 2 con 25 (026–050), sin solaparse; los 25 grupos de cada página tienen 3 niños y los 3 nombres comparten el número de su cabecera. El resumen es «120 grupos · 480 personas dentro». Con `q=Familiar`, el enlace siguiente es `/piscina?q=Familiar&pagina_a=2`; la página 2 conserva `q` en Anterior y Siguiente y sigue trayendo 25 grupos sin partir. Captura 13. |
| 11 | Idioma francés a 390 px | **Pasa** | `<html lang="fr-CA">`, `docOverflow=0`. Botones de salida «Sortir avec 2 enfants», «Sortir avec 1 enfant» y «Sortir»; tipos «Entre seul», «Avec enfants» e «Invité»; «Encore à l’intérieur» en Ingresos de hoy; diálogo «Confirmer la sortie», «Quittent la piscine :», «Annuler», «Oui, enregistrer la sortie». Escape cierra el diálogo. Captura 14. |
| 12 | 320 px | **Pasa** | `docOverflow=0`; placeholder de búsqueda de `188.5 px` en `213.8 px` disponibles; los tres segmentos de tipo miden 254×44 px y quedan dentro de la tarjeta y del viewport. Captura 15. |

## Capturas

Todas las imágenes están en esta carpeta, son PNG a DPR 1 y pesan menos de
500 KB (la mayor es de 149,849 bytes).

| Captura | Qué muestra |
|---|---|
| [`01-escritorio-1280-inicio.png`](01-escritorio-1280-inicio.png) | `/piscina` a 1280×900 en el primer viewport: buscador, resumen, tarjetas de Mariana, Carlos Pérez, Laura y el aviso del huérfano. |
| [`02-escritorio-1280-completa.png`](02-escritorio-1280-completa.png) | La página completa a 1280×900 con los tres bloques y el diálogo cerrado. |
| [`03-movil-390-inicio.png`](03-movil-390-inicio.png) | Inicio móvil a 390×844 con la tarjeta de Mariana y el botón «Salir con 2 niños» visibles dentro del viewport. |
| [`04-movil-390-completa.png`](04-movil-390-completa.png) | Página completa a 390 px antes de registrar entradas. |
| [`05-huerfano-movil.png`](05-huerfano-movil.png) | Tarjeta del huérfano Tomás Salazar con el aviso «Sin acompañante abierto…» y sin botón de salida. |
| [`06-busqueda-sofia-movil.png`](06-busqueda-sofia-movil.png) | Resultado de `q=Sofía`: tarjeta de Mariana con Sofía y el botón «Salir con 2 niños». |
| [`07-registro-solo-movil.png`](07-registro-solo-movil.png) | Tarjeta de registro tras seleccionar a Mariana: resumen fijo, botón Cambiar y tipo «Entra solo». |
| [`08-registro-ninos-movil.png`](08-registro-ninos-movil.png) | Tipo «Con niños» con dos filas, campos Nombres/Apellidos/Edad y botón quitar de 44×44. |
| [`09-registro-invitado-movil.png`](09-registro-invitado-movil.png) | Tipo «Invitado» con el padrino derivado del residente y sin campo readonly. |
| [`10-registro-error-movil.png`](10-registro-error-movil.png) | Error de edad `abc` en la fila del niño, `aria-invalid`, texto junto al campo y `#pis-error` visible. |
| [`11-dialogo-salida-movil.png`](11-dialogo-salida-movil.png) | Diálogo modal de salida de Mariana con la lista de las tres personas y los botones Cancelar/Sí, marcar salida. |
| [`12-ingresos-hoy-movil.png`](12-ingresos-hoy-movil.png) | Lista completa de «Ingresos de hoy» a 390 px con «Aún dentro», duración de 50min y «Registró: Diana Ríos». |
| [`13-paginacion-escritorio.png`](13-paginacion-escritorio.png) | Base de rendimiento a 1280×900: últimas tarjetas de la página 1 y paginador «Página 1 · Siguiente →». |
| [`14-idioma-fr-movil.png`](14-idioma-fr-movil.png) | Página completa en francés a 390 px con botones, tipos, vínculo y lista de hoy traducidos. |
| [`15-movil-320.png`](15-movil-320.png) | Página completa a 320 px: buscador, placeholder y segmentos de tipo sin desbordamiento horizontal. |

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
- **Errores de formulario:** `aria-invalid="true"` en edad, apellidos del niño,
  nombres y apellidos del invitado; `role="alert"` en `#pis-error` y
  `#pis-error-invitado`; texto junto al campo en `.piscina-error-campo`; sin POST y
  con los valores escritos conservados.
- **DOM y privacidad:** 0 elementos `[data-persona]`, 0 `[data-ninos]`, 0 atributos
  `data-*` con nombres de menores, 0 atributos `style` y 0 ` style="` en el HTML
  renderizado. En `app/static/js/piscina.js` no hay `alert(`, `confirm(` ni
  `innerHTML`; en `app/templates/piscina.html` no hay `style=`, `data-persona`,
  `data-ninos` ni `readonly`.
- **Errores de consola:** 0 en las 13 fases (`Runtime.exceptionThrown`,
  `Runtime.consoleAPICalled` de error y `Log.entryAdded` de error).

Contraste medido con luminancia relativa sRGB (WCAG 2.x). Todos los pares superan
4.5:1 para texto normal:

| Elemento | Color texto | Fondo | Ratio | AA |
|---|---|---|---|---|
| Chip `tipo-adulto` | `#1b5e20` | `#e8f5e9` | 7.00:1 | Sí |
| Chip `tipo-nino` | `#8d6e00` | `#fff8e1` | 4.53:1 | Sí |
| Chip `tipo-invitado` | `#4527a0` | `#ede7f6` | 8.47:1 | Sí |
| Aviso huérfano (`.alert.alerta`) | `#8d6e00` | `#fff8e1` | 4.53:1 | Sí |
| Aviso de error (`#pis-error`) | `#c62828` | `#ffebee` | 4.92:1 | Sí |
| Error junto al campo | `#c62828` | `#ffffff` | 5.62:1 | Sí |
| Aviso de éxito (`#piscina-aviso`) | `#2e7d32` | `#e8f5e9` | 4.56:1 | Sí |

## Rendimiento

Base de 120 grupos abiertos con 3 niños cada uno (480 filas abiertas), SQLite local,
sesión autenticada como `piscina_qa351` con `httpx`. Se hizo una petición de
calentamiento (24.7 ms) y luego 3 mediciones de `GET /piscina`; se reporta mediana y
rango.

| Petición | Muestras (ms) | Mediana | Rango | HTML | Umbral <500 ms |
|---|---|---|---|---|---|
| `GET /piscina` sin `q` | 26.0, 26.1, 26.5 | 26.1 ms | 0.5 ms | 62,564 bytes | Cumple |
| `GET /piscina?q=Hijo060Uno` (niño único) | 29.0, 32.0, 45.6 | 32.0 ms | 16.6 ms | 42,294 bytes | Cumple |
| `GET /piscina?q=Familiar` (los 120 grupos) | 36.8, 27.9, 28.9 | 28.9 ms | 8.9 ms | 62,598 bytes | Cumple |

La búsqueda por niño único devuelve la tarjeta 060 con `Hijo060Uno` en el HTML. Los
tiempos quedan muy por debajo del umbral acordado de 500 ms en local.

## Incidencias

| ID | Severidad | Hallazgo | Estado |
|---|---|---|---|
| H2 | **Media** | La validación mueve la vista al mostrar `#pis-error`: cambia `window.scrollY` en «Con niños» y desplaza el campo enfocado en «Invitado». | Abierta; no corregida |
| H1 | **Baja** | El orden de los niños en tarjetas y diálogo es descendente y no el `entry_at ASC, id ASC` de la especificación. | Abierta; no corregida |
| H3 | **Observación** | El vínculo del invitado se muestra en minúscula («invitado de Mariana Gómez») al inicio de línea. | Abierta; no corregida |

### H2 — La validación mueve la vista (severidad Media)

**Pasos para reproducir «Con niños»:**

1. Con la base principal sembrada, entrar como `piscina_qa351` y abrir `/piscina` a
   390×844.
2. En «Registrar ingreso», buscar «Mariana», seleccionar el resultado y elegir
   «Con niños».
3. Escribir Nombres `Ana`, Apellidos `López` y Edad `abc`; desplazar la página hasta
   centrar el campo Edad y enfocarlo.
4. Anotar `window.scrollY` (1448) y la posición del campo (`rectTop` 399.8). Pulsar
   el botón «Registrar con 1 niño».

**Observado:** aparece el error «La edad del niño 1 debe ser un número entero entre 0
y 17» junto al campo, `aria-invalid="true"` y `#pis-error` visible; el foco sigue en
Edad, los valores se conservan y no hay POST. Sin embargo `window.scrollY` pasa a
1528 (+80 px); el campo enfocado queda en `rectTop=399.4`, es decir el navegador
compensó el crecimiento del aviso con anclaje de scroll. Con `18` y `7abc` ocurre lo
mismo (1420 → 1500). Con la fila a medias (Ana / sin apellido) pasa de 1420 a 1479
(+59 px). La captura [10-registro-error-movil.png](10-registro-error-movil.png) es el
estado de error tras `abc`.

**Pasos para reproducir «Invitado»:**

1. En la misma tarjeta, seleccionar «Invitado», enfocar `#pis-invitado-nombres` y
   centrarlo.
2. Anotar `scrollY=1267` y `rectTop=400.2`; pulsar «Registrar invitado» sin llenar
   nombres ni apellidos.

**Observado:** el error se anuncia (`#pis-error-invitado` y `#pis-error`), el foco y
los valores se conservan y no hay POST; `scrollY` queda en 1267, pero el campo
enfocado se desplaza a `rectTop=458.8` (+58.6 px) porque el aviso ubicado arriba
empuja el contenido. Repite igual con nombres `Felipe` y apellidos vacíos.

**Esperado:** según `AGENTS.md` y la especificación, el error no debe mover la vista
ni el foco. El foco se conserva; la vista no. No se corrigió código.

### H1 — Orden de niños invertido (severidad Baja)

**Pasos para reproducir:**

1. Con la base principal sembrada, abrir `/piscina` y mirar la tarjeta de Mariana
   Gómez. Sofía se sembró antes que Mateo, con el mismo `entry_at` y menor `id`.
2. **Observado:** la tarjeta lista primero «Mateo Gómez» y después «Sofía Gómez · 7
   años». El diálogo de salida lista «Mariana Gómez, Mateo Gómez, Sofía Gómez».
3. En el registro real de Ricardo Mora se enviaron Valentina (id 12) y Santiago
   (id 13); la tarjeta muestra primero «Santiago Mora» y luego «Valentina Mora · 8
   años».

**Esperado:** orden `entry_at ASC, id ASC` dentro de cada grupo, según la
especificación de implementación. `app/routers/web.py:3441` llama a
`grupo["filas"][1:].sort(...)`, que ordena una copia temporal del slice y no modifica
la lista que se recorre al renderizar. No se corrigió código.

### H3 — Vínculo del invitado en minúscula (Observación)

En `/piscina`, la tarjeta de Carlos Pérez muestra «invitado de Mariana Gómez» y
`#pis-padrino-resumen` muestra «invitado de Mariana Gómez»; en francés,
«invité de Mariana Gómez». La tarea describe «Invitado de Mariana…». La clave
existente `piscina.invitado_de` trae el texto en minúscula en los cuatro catálogos y
se usa como línea independiente, no dentro de una frase (evidencia en
`medidas.json` → `hallazgos` H3). No se corrigió.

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
  captura 14 muestra la página en francés, no el diálogo abierto.

## Limpieza y alcance

- Los dos servidores locales se detuvieron al terminar y no quedó ningún proceso
  escuchando en 8011 ni 8012. El perfil temporal de Chrome se eliminó.
- Las bases `ignored/qa-351/qa.db` y `ignored/qa-351/qa_perf.db` se borraron. Los
  scripts temporales quedan en `ignored/qa-351/` y no están versionados.
- No se leyó `.env` ni secretos reales; no se usaron datos de producción.
- El único cambio versionado es `docs/qa/piscina-351/` (capturas, `medidas.json` y
  este README). No se modificó código de la app, pruebas ni documentación fuera de
  esta carpeta.
