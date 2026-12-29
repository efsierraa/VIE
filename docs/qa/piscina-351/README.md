# QA visual: acceso a piscina por grupos (issue #351)

Revalidación final de `/piscina` sobre la rama `efsierraa/piscina-ux-351`, después
del commit de app `854e87c2` (revisión UX) y del commit de docs `5a6227b5`, encima de
la QA anterior `683f11d4`. Contraste contra la decisión y la especificación de
implementación del issue [#351](https://github.com/mapacho314/VIE/issues/351).

**Resultado:** pasan los 20 criterios medidos: los 12 bloques originales, el criterio
H3 y siete criterios nuevos para la revisión UX (`UX-01` a `UX-08`, `UX-13` y
`UX-14`). No quedan hallazgos abiertos ni errores de consola en las 19 fases medidas.
La única observación no bloqueante es que, a 390 px, inglés y portugués saltan a dos
líneas en algunos segmentos de tipo y los tres crecen a la misma altura sin recorte.

`medidas.json` es evidencia cruda de la corrida local, sin esquema estable ni consumidor
versionado; mezcla nombres en `snake_case` y `camelCase` heredados de los guiones de
medición y no debe usarse como contrato de API.

## Entorno seguro

- **Aplicación:** `uvicorn app.main:app --host 127.0.0.1 --port 8011` para la base
  principal y el mismo comando con `--port 8012` para la base de paginación y
  rendimiento.
- **Bases:** `ignored/qa-351/qa.db` y `ignored/qa-351/qa_perf.db`, SQLite aisladas,
  creadas al iniciar la corrida y borradas al terminar. No se usó `.env`,
  `VIE_DATABASE_URL` del host ni una base de producción.
- **Variables de QA:** `VIE_SECRET`, `VIE_PII_KEY` y `VIE_CREDENTIALS_KEY` con valores
  de prueba; `VIE_RATE_LIMIT=0`, `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`,
  `VIE_DEV=1`; SMTP, WhatsApp, Mercado Pago, GitHub y agentes vacíos. No se envió
  ningún correo ni mensaje.
- **Navegador:** Chrome headless (`--headless=new --hide-scrollbars`) controlado por
  CDP. Viewports: 1280×900, 390×844 y 320×844. Capturas a DPR 1.
- **Scripts temporales:** `ignored/qa-351/qa_env.py`, `ignored/qa-351/seed_qa.py` y
  `ignored/qa-351/run_qa.py`, no versionados. Las evidencias versionadas viven solo en
  `docs/qa/piscina-351/`.
- **Corrida medida:** `2026-12-25T18:32:33+00:00`; puertos 8011 y 8012, ambos cerrados
  al terminar.
- **Idioma de esta QA:** español, porque `docs/qa/` queda fuera del alcance traducido
  según [`docs/idiomas.md`](../../idiomas.md).

## Datos sintéticos

Conjunto `qa351`, con torre activa y etiquetas `Torre` y `Apartamento`. Cuentas
`admin_qa351` y `piscina_qa351` (rol `piscina`, clave de prueba `clave123`).

| Persona | Destino | Situación inicial |
|---|---|---|
| Mariana Gómez (`mariana_qa`) | Torre 4, Apartamento 1005 | Abierta hace 10 min con Sofía Gómez (7 años) y Mateo Gómez (sin edad) |
| Carlos Pérez (invitado de Mariana) | Torre 4, Apartamento 1005 | Abierto hace 20 min con Lucía Pérez (4 años) |
| Laura Martínez (`laura_qa`) | Torre 1, Apartamento 101-A | Abierta hace 30 min, sin niños |
| Tomás Salazar | Torre 2, Apartamento 301 | Niño abierto cuyo `acompanante_acceso_id` apunta a la cabecera cerrada de Carlos Salazar; grupo huérfano |
| Carlos Salazar (`carlos_qa`) y Diego Salazar (6 años) | Torre 2, Apartamento 301 | Entraron hace 3 h y salieron hace 2 h 10 min; duración «50min» en «Ingresos de hoy» |

Los residentes `elena_qa` (Torre 3, 202), `ricardo_qa` (Torre 5, 501) y `paola_qa`
(Torre 2, 204) se usaron para los registros reales por interfaz. La base de rendimiento
tiene 120 grupos abiertos de un adulto con 3 niños (480 filas abiertas).

## Resultados de bloques 1–13

| # | Criterio | Resultado | Evidencia principal |
|---|---|---|---|
| 1 | Inicio escritorio 1280×900 y móvil 390×844 | **Pasa** | `docOverflow=0` en 1280, 390 y 320; botón «Salir con 2 niños» de Mariana 293.4×44 px, con `right <= 390`. Capturas 01–04. |
| 2 | Tarjetas de grupo | **Pasa** | Sofía antes que Mateo; botón «Salir con 2 niños»; Carlos Pérez separado con «Invitado de Mariana Gómez» y «Salir con 1 niño»; Laura sin niños y con «Salir». Capturas 01, 03 y 04. |
| 3 | Huérfano visible sin `data-salir` | **Pasa** | Tomás Salazar muestra «Sin acompañante abierto: no puede salir por su cuenta. Avisa a administración.», sin `data-salir` y sin la frase antigua «no puede salir solo». Captura 05. |
| 4 | Búsqueda superior por niño, destino y `q=202` | **Pasa** | `q=Sofía` devuelve Mariana con su grupo; `q=Torre 4 1005` devuelve Mariana y Carlos Pérez; `q=202` muestra solo «Sin coincidencias para "202". Limpiar búsqueda», enlace `/piscina`, 0 grupos y ningún «Piscina vacía». Placeholder cabe a 390 y 320. Capturas 06 y 19. |
| 5 | Registro guiado | **Pasa** | Selección fija, foco en `#pis-seleccionado`, tipos, máximo 10 con botón deshabilitado, limpieza inmediata de selección, padrino y resultados, y `q<2` sin repintar. Detalle de UX-03 y UX-05 abajo. Capturas 07, 08 y 20. |
| 6 | Registro real de adulto solo, con 2 niños e invitado con 1 niño | **Pasa** | Un POST 200 por flujo, aviso visible, tarjeta y fila en «Ingresos de hoy». Base aislada: adulto 10 (Elena), adulto 11 (Ricardo), niños 12 y 13 con `acompanante_acceso_id=11`, invitado 14 (Felipe) y niño 15 con `acompanante_acceso_id=14`. El orden de niños es Valentina (8 años) y Santiago. |
| 7 | Validaciones sin mover vista ni foco, inline y aviso flotante | **Pasa** | Seis casos sin variación de `scrollY` ni `rectTop` (tolerancia 0.5 px), `#pis-error` oculto, `aria-describedby` válido y aviso flotante con contraste 4.92:1. Detalle en UX-04 y UX-05. Capturas 10, 16 y 17. |
| 8 | Diálogo de salida accesible | **Pasa** | Modal, `dialogo-entrega`, título y texto resueltos en `aria-labelledby`/`aria-describedby`, foco inicial en Cancelar, Escape/Cancelar/backdrop/Enter sin POST, retorno de foco y confirmación con un solo POST 200. Plural en Mariana y singular en Laura. Capturas 11 y 18. |
| 9 | Ingresos de hoy | **Pasa** | `<ul class="piscina-hoy">`, 15 filas tras los registros, «Aún dentro», «50min» en Carlos y Diego Salazar, «Registró: Diana Ríos» y `docOverflow=0` a 390 px. Captura 12. |
| 10 | Paginación por grupos | **Pasa** | Página 1: 25 grupos (001–025); página 2: 25 grupos (026–050), disjuntos, los 25 con 3 niños y con el número de la cabecera repetido en los hijos. Resumen «120 grupos · 480 personas dentro». Con `q=Familiar`, siguiente `/piscina?q=Familiar&pagina_a=2`; página 2 conserva `q` y otros 25 grupos sin partir. Captura 13. |
| 11 | Idioma francés a 390 px | **Pasa** | `lang="fr-CA"`, `docOverflow=0`, tipos `["Sans enfant", "Avec enfants", "Invité"]`, botones «Sortir avec 2 enfants» y «Sortir avec 1 enfant», aviso de huérfano neutro, placeholder de invitado «p. ex. Carlos», roles `status` y diálogo «Quittent la piscine :». Captura 14. |
| 12 | 320 px | **Pasa** | `docOverflow=0`; placeholder 188.5 px en 213.8 px disponibles; segmentos en una columna de 254 px, apilados, texto de una línea y sin recorte. Captura 15. |
| 13 | H3: vínculo capitalizado en es, en, pt y fr | **Pasa** | Tarjeta y `#pis-padrino-resumen` coinciden en los cuatro idiomas: `Invitado de Mariana Gómez`, `Guest of Mariana Gómez`, `Convidado de Mariana Gómez` e `Invité de Mariana Gómez`. |

## Revisión UX

| ID | Estado | Resumen medido |
|---|---|---|
| UX-01 | **Resuelto** | Diálogo singular y plural, título, lista y ARIA en es, en, pt y fr. |
| UX-02 | **Resuelto** | `q=202` solo muestra «Sin coincidencias…» y «Limpiar búsqueda»; sin «Piscina vacía». |
| UX-03 | **Resuelto** | La selección enfoca `#pis-seleccionado` fuera de `#pis-seleccion`, con `role="status"` y `tabindex="-1"`. |
| UX-04 | **Resuelto** | `aria-describedby` apunta a errores inline existentes; en invitado el error queda debajo de los inputs; ids únicos al renumerar. |
| UX-05 | **Resuelto** | El botón «Con niños» cuenta solo filas con datos y el aviso de mínimo usa el texto nuevo. |
| UX-06 | **Resuelto** | Francés: «Sans enfant» y botón «Enregistrer avec des enfants». |
| UX-07 | **Resuelto** | Aviso de huérfano neutro en es, en, pt y fr. |
| UX-08 | **Resuelto** | Segmentos de tipo en 3 columnas iguales a 390 y 1 columna apilada a 320; sin desborde ni recorte. |
| UX-09 | Observación aceptada | Sin cambio de código en `854e87c2`; no se revalidó visualmente en este lote. |
| UX-10 | Observación aceptada | Sin cambio de código en `854e87c2`; no se revalidó visualmente en este lote. |
| UX-11 | Observación aceptada | Sin cambio de código en `854e87c2`; no se revalidó visualmente en este lote. |
| UX-12 | Observación aceptada | Sin cambio de código en `854e87c2`; no se revalidó visualmente en este lote. |
| UX-13 | **Resuelto** | Aviso de máximo con `role="status"` y `aria-describedby` en el botón al llegar a 10 filas. |
| UX-14 | **Resuelto** | Placeholder de invitado en portugués «Ex.: Carlos» y paridad de textos por idioma. |

### UX-01: salida singular y plural

Se abrió el diálogo con un clic real en el botón de salida.

| Caso | Título | Texto | Lista | ARIA resuelto | Cierre con Escape |
|---|---|---|---|---|---|
| Laura Martínez (1 persona) | `Confirmar salida` | `Sale de la piscina:` | `Laura Martínez` | `aria-labelledby="salida-titulo"` y `aria-describedby="salida-texto"`, ambos con nodo y texto | Sin POST; `dialogo-salida.open=false` |
| Mariana Gómez (3 personas) | `Confirmar salida` | `Salen de la piscina:` | `Mariana Gómez`, `Sofía Gómez`, `Mateo Gómez` | `aria-labelledby="salida-titulo"` y `aria-describedby="salida-texto"`, ambos con nodo y texto | Sin POST; `dialogo-salida.open=false` |

En ambos casos `dialogo-entrega` está abierto con `:modal`, el foco inicial queda en
`#salida-cancelar`, el botón Aceptar no está deshabilitado y los errores de consola
son 0. Capturas [18-dialogo-salida-singular.png](18-dialogo-salida-singular.png) y
[11-dialogo-salida-movil.png](11-dialogo-salida-movil.png).

En los cuatro idiomas se comprobaron las dos variantes en el DOM:

| Idioma | Singular (Laura) | Plural (Mariana) | Título |
|---|---|---|---|
| es | `Sale de la piscina:` | `Salen de la piscina:` | `Confirmar salida` |
| en | `Leaving the pool:` | `Leaving the pool:` | `Confirm exit` |
| pt | `Sai da piscina:` | `Saem da piscina:` | `Confirmar saída` |
| fr | `Quitte la piscine :` | `Quittent la piscine :` | `Confirmer la sortie` |

### UX-02: estado vacío con filtro

`GET /piscina?q=202` devuelve 0 grupos. El texto visible dentro de
`#piscina-ahora` es `Buscar en la piscina / Buscar / Sin coincidencias para "202". Limpiar búsqueda`;
el `<p class="hint">` contiene exactamente «Sin coincidencias para "202". Limpiar búsqueda»,
el enlace tiene `href="/piscina"` y texto «Limpiar búsqueda». No aparecen grupos,
resumen ni «Piscina vacía». Sin errores de consola. Captura
[19-busqueda-202-movil.png](19-busqueda-202-movil.png).

### UX-03: foco en el resumen persistente

Tras seleccionar el resultado de Mariana con un clic real:

- `document.activeElement.id === "pis-seleccionado"` y `tagName="P"`.
- `#pis-seleccionado` está fuera de `#pis-seleccion` (`contains` es falso), no tiene
  ningún ancestro `[hidden]`, mide visible y contiene
  `Seleccionado: Mariana Gómez · Torre 4 · Apartamento 1005`.
- Tiene `role="status"`, `aria-live="polite"` y `tabindex="-1"`.
- `#pis-seleccion` muestra el botón «Cambiar» y `#pis-sin-seleccion` está oculto.
- Tras cambiar a «Con niños», `#pis-seleccionado` conserva el mismo texto y sigue
  fuera de `#pis-seleccion`; los errores de consola de la interacción son 0.

También se comprobó el mismo foco (`pis-seleccionado`), rol, `tabindex`, visibilidad y
texto con el nombre de Mariana en `es`, `en`, `pt` y `fr`. Captura de la selección en
español: [07-registro-solo-movil.png](07-registro-solo-movil.png).

### UX-04: errores asociados, junto al campo e ids únicos

Cada caso midió el campo enfocado, `window.scrollY`, `rectTop` del foco (tolerancia
0.5 px), `aria-invalid`, `aria-describedby`, existencia del nodo destino, su rol,
visibilidad, texto, relación con el campo y si `#pis-error` quedó oculto. No se envió
ningún POST.

| Caso | Campo inválido | `aria-describedby` | Texto visible | `scrollY` | `rectTop` del foco |
|---|---|---|---|---|---|
| Edad `abc` | `.nino-edad` | `pis-nino-error-res-1` | «La edad del niño 1 debe ser un número entero entre 0 y 17» | 1416 → 1416 | 400.031 → 400.031 |
| Edad `18` | `.nino-edad` | `pis-nino-error-res-1` | igual al anterior | 1415 → 1415 | 401.031 → 401.031 |
| Edad `7abc` | `.nino-edad` | `pis-nino-error-res-1` | igual al anterior | 1415 → 1415 | 401.031 → 401.031 |
| Fila a medias (Ana, sin apellido) | `.nino-apellidos` | `pis-nino-error-res-1` | «Escribe el apellido del niño 1» | 1415 → 1415 | 253.031 → 253.031 |
| Invitado sin nombres ni apellidos | ambos inputs | `pis-error-invitado` | «Escribe los nombres del invitado» | 1235 → 1235 | 400.438 → 400.438 |
| Invitado con Felipe y sin apellidos | `.pis-invitado-apellidos` | `pis-error-invitado` | «Escribe los apellidos del invitado» | 1235 → 1235 | 400.438 → 400.438 |

En todos los casos el destino de `aria-describedby` existe (`targetExiste=true`),
está visible, tiene `role="alert"` y contiene el mismo texto del error. En los errores
de niño el nodo destino está dentro de la misma fila y aparece después del campo
(`targetDespuesCampo=true`). En invitado está dentro de `#pis-bloque-invitado`, debajo
de ambos inputs: `rect.top=461.219`, `bottom=479.219`, `height=18`, con
`despuesDeInputs=true`. En «sin nombres» ambos campos tienen `aria-invalid="true"` y
`aria-describedby`; en «sin apellidos», nombres queda limpio y solo apellidos queda
marcado. En los tres casos de edad, nombres y apellidos quedan limpios.

Tras añadir una tercera fila y quitar la primera, las filas restantes tienen leyendas
`Niño 1` y `Niño 2`, botones `Quitar niño 1` y `Quitar niño 2`, y errores con ids
`pis-nino-error-res-2` y `pis-nino-error-res-3` (`idsErrorUnicos=true`). Captura del
error inline:
[10-registro-error-movil.png](10-registro-error-movil.png).

### UX-05: botón «Con niños» y aviso de mínimo

Con Mariana seleccionada y el tipo «Con niños», los estados medidos son:

| Estado | Filas | Filas con datos | Texto de `#btn-registrar` |
|---|---|---|---|
| Inicial, una fila vacía | 1 | 0 | `Registrar con niños` |
| Una fila solo con Nombres | 1 | 1 | `Registrar con 1 niño` |
| Dos filas: una con datos y una vacía | 2 | 1 | `Registrar con 1 niño` |
| Dos filas con datos | 2 | 2 | `Registrar con 2 niños` |

La captura [20-registro-ninos-parcial-vacio.png](20-registro-ninos-parcial-vacio.png)
muestra el estado con una fila parcialmente llena y la segunda vacía, con el botón
`Registrar con 1 niño`; [08-registro-ninos-movil.png](08-registro-ninos-movil.png)
muestra las dos filas con datos y `Registrar con 2 niños`.

Al pulsar «Registrar» con una fila vacía, `#pis-error` muestra «Completa nombres y
apellidos de al menos un niño» en el aviso flotante. Medición en 390 y 320:

| Dato | 390×844 | 320×844 |
|---|---|---|
| `scrollY` | 1589 → 1589 | 1802 → 1802 |
| `rectTop` del botón enfocado | 400.02 → 400.02 | 399.89 → 399.89 |
| Rect del aviso | left 16, top 701.219, 358×61.188 | left 16, top 701.219, 288×61.188 |
| Hueco sobre el FAB `#menu-toggle` | 8.02 px, sin solape | 8.02 px, sin solape |
| Contraste | 4.92:1 (AA) | 4.92:1 (AA) |
| Recorte de texto / POST | No / 0 | No / 0 |

El aviso usa `.piscina-error-flotante`, `position: fixed`, sin errores inline
duplicados. Capturas 16 y 17.

### UX-06, UX-07, UX-13 y UX-14: idiomas, aviso neutro y estados

Copy comprobado en el DOM a 390 px y con 0 errores de consola por idioma:

| Idioma | Tipos | Huérfano | Placeholder invitado | Botón con niños |
|---|---|---|---|---|
| es | `Entra solo`, `Con niños`, `Invitado` | «Sin acompañante abierto: no puede salir por su cuenta. Avisa a administración.» | `Ej: Carlos` | `Registrar con niños` |
| en | `Enters alone`, `With children`, `Guest` | «No open companion: cannot leave alone. Ask administration.» | `e.g. Carlos` | `Record with children` |
| pt | `Entra sozinho`, `Com crianças`, `Convidado` | «Sem acompanhante aberto: não pode sair por conta própria. Avise a administração.» | `Ex.: Carlos` | `Registrar com crianças` |
| fr | `Sans enfant`, `Avec enfants`, `Invité` | «Aucun accompagnateur ouvert : cette personne ne peut pas sortir seule. Prévenez l’administration.» | `p. ex. Carlos` | `Enregistrer avec des enfants` |

**UX-13:** `#pis-max-nino` y `#pis-max-inv-nino` tienen `role="status"` desde el HTML.
Con 10 filas de niños, `#btn-mas-nino` queda deshabilitado, el aviso se hace visible
con el texto «Máximo 10 niños por registro» y `aria-describedby="pis-max-nino"`. Al
quitar una fila vuelve a 9, el botón se habilita, el aviso se oculta y
`aria-describedby` se retira. No se añadió captura dedicada por el límite de 20
capturas; la medición está en `medidas.json` → `accesibilidad.registro_guiado`.

### UX-08: segmentos de tipo homogéneos

**390×844 (es):** grid resuelto en 3 columnas de `103.73`, `103.73` y `103.75` px;
tres etiquetas de 44 px de alto, misma fila (`top=1462.27`), huecos horizontales de
`6.39` px, texto de una línea y `scrollWidth <= clientWidth` en las tres. `docOverflow=0`.
En francés a 390: mismas medidas (`103.73 / 103.73 / 103.75`, 44 px, huecos 6.39 px,
una línea, sin recorte).

**320×844 (es):** grid en 1 columna de `254` px; tres etiquetas de 44 px de alto,
apiladas, `top` `1574.36 → 1624.75 → 1675.14`, huecos verticales de `6.39` px, texto de
una línea, todas dentro de la tarjeta y del viewport; `docOverflow=0`.

**Observación:** en inglés y portugués a 390 px, las etiquetas crecen a `51.69` px de
alto porque algunos textos («With children», «Entra sozinho», «Com crianças») saltan a
dos líneas; las tres etiquetas mantienen la misma altura y no hay recorte. Se registra
como observación visual aceptada, no como fallo.

## Accesibilidad, DOM y contraste

- **Overflow documental:** 0 px en 1280×900, 390×844, 320×844 y francés a 390;
  también 0 en «Ingresos de hoy» a 390.
- **Etiquetas:** `label[for="piscina-q"]` y `label[for="pis-residente"]` existen, son
  visibles y tienen texto esperado en 1280, 390 y 320.
- **Foco visible:** en el diálogo, Tab y Shift+Tab muestran `outline: 2px solid
  rgb(46, 125, 50)`; el retorno al botón de salida también es visible. El foco inicial
  programático en Cancelar tras abrir con puntero tiene `outline-style: none` y
  `:focus-visible=false`, igual que antes.
- **Etiquetas de validación:** `role="alert"` en `.piscina-error-campo` (edad, apellidos
  y errores de niño) y en `#pis-error-invitado`; `aria-invalid="true"` y
  `aria-describedby` solo en los campos inválidos. `#pis-error` queda oculto en las
  validaciones de campo.
- **Estado de avisos:** `role="status"` en `#pis-max-nino`, `#pis-max-inv-nino` y
  `#pis-seleccionado`; `aria-live="polite"` en `#pis-seleccionado`.
- **DOM y privacidad:** 0 `[data-persona]`, 0 `[data-ninos]`, 0 atributos `data-*` con
  nombres de menores, 0 atributos `style` y 0 ` style="` en el HTML renderizado; en
  `piscina.js` no hay `alert(`, `confirm(` ni `innerHTML`; en `piscina.html` no hay
  `style=`, `data-persona`, `data-ninos` ni `readonly`.
- **Errores de consola:** 0 en las 19 fases (`Runtime.exceptionThrown`,
  `Runtime.consoleAPICalled` de tipo error y `Log.entryAdded` de error).

Contraste medido con luminancia relativa sRGB (WCAG 2.x); todos superan 4.5:1:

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
sesión autenticada como `piscina_qa351` con `httpx`. Una petición de calentamiento
(17.8 ms) y 3 muestras por ruta:

| Petición | Muestras (ms) | Mediana | Rango | HTML | Umbral <500 ms |
|---|---|---|---|---|---|
| `GET /piscina` sin `q` | 17.7, 17.6, 20.6 | 17.7 ms | 3.0 ms | 62,650 bytes | Cumple |
| `GET /piscina?q=Hijo060Uno` (niño único) | 20.0, 26.3, 19.2 | 20.0 ms | 7.1 ms | 42,380 bytes | Cumple |
| `GET /piscina?q=Familiar` (120 grupos) | 20.7, 18.6, 19.2 | 19.2 ms | 2.1 ms | 62,684 bytes | Cumple |

La búsqueda por niño único devuelve el grupo 060 con `Hijo060Uno` en el HTML.

## Capturas

Veinte PNG a DPR 1 en esta carpeta; la mayor es
`02-escritorio-1280-completa.png` con 150,294 bytes. Todas se regeneraron en esta
revalidación.

| Captura | Qué muestra |
|---|---|
| [`01-escritorio-1280-inicio.png`](01-escritorio-1280-inicio.png) | `/piscina` a 1280×900: buscador, resumen, Mariana con Sofía y Mateo, Carlos con vínculo, Laura y huérfano con aviso neutro. |
| [`02-escritorio-1280-completa.png`](02-escritorio-1280-completa.png) | Página completa a 1280×900 con los tres bloques. |
| [`03-movil-390-inicio.png`](03-movil-390-inicio.png) | Inicio a 390×844: tarjetas de grupo, orden de niños y aviso neutro. |
| [`04-movil-390-completa.png`](04-movil-390-completa.png) | Página completa a 390 px con segmentos de tipo en tres columnas y el texto neutro. |
| [`05-huerfano-movil.png`](05-huerfano-movil.png) | Tarjeta de Tomás Salazar con «no puede salir por su cuenta» y sin botón de salida. |
| [`06-busqueda-sofia-movil.png`](06-busqueda-sofia-movil.png) | Resultado de `q=Sofía`: Mariana con su grupo y «Salir con 2 niños». |
| [`07-registro-solo-movil.png`](07-registro-solo-movil.png) | Mariana seleccionada: `#pis-seleccionado` con foco visible, «Cambiar» y tipo «Entra solo». |
| [`08-registro-ninos-movil.png`](08-registro-ninos-movil.png) | Dos filas con datos y botón «Registrar con 2 niños». |
| [`09-registro-invitado-movil.png`](09-registro-invitado-movil.png) | Tipo «Invitado» con padrino derivado «Invitado de Mariana Gómez». |
| [`10-registro-error-movil.png`](10-registro-error-movil.png) | Edad `abc`: error inline rojo junto al campo, `aria-describedby` resuelto y sin `#pis-error` duplicado. |
| [`11-dialogo-salida-movil.png`](11-dialogo-salida-movil.png) | Diálogo plural de Mariana: «Salen de la piscina:» y lista completa. |
| [`12-ingresos-hoy-movil.png`](12-ingresos-hoy-movil.png) | «Ingresos de hoy» a 390 px con estados, duración y «Registró». |
| [`13-paginacion-escritorio.png`](13-paginacion-escritorio.png) | Base de 120 grupos: últimas tarjetas de la página 1 y paginador. |
| [`14-idioma-fr-movil.png`](14-idioma-fr-movil.png) | Página en francés a 390 px: «Sans enfant», tipos, vínculo, botón y textos traducidos. |
| [`15-movil-320.png`](15-movil-320.png) | Página completa a 320 px con segmentos de tipo apilados a ancho completo. |
| [`16-aviso-flotante-390.png`](16-aviso-flotante-390.png) | `#pis-error` flotante a 390 px con el texto nuevo de mínimo, sin tapar el FAB. |
| [`17-aviso-flotante-320.png`](17-aviso-flotante-320.png) | El mismo aviso flotante a 320 px, 288 px de ancho y 8.02 px sobre el FAB. |
| [`18-dialogo-salida-singular.png`](18-dialogo-salida-singular.png) | Diálogo singular de Laura: «Sale de la piscina:» y lista de una persona. |
| [`19-busqueda-202-movil.png`](19-busqueda-202-movil.png) | `q=202`: solo «Sin coincidencias para "202". Limpiar búsqueda», sin «Piscina vacía». |
| [`20-registro-ninos-parcial-vacio.png`](20-registro-ninos-parcial-vacio.png) | Una fila parcial con Nombres y una fila vacía; botón «Registrar con 1 niño». |

## Pruebas automáticas

- `node --check app/static/js/piscina.js`: **exit 0**.
- `python -m pytest tests/test_piscina.py tests/test_idiomas.py tests/test_wiki.py tests/test_sintaxis_js.py tests/test_torre_configurable.py -q`: **154 passed**, 1 warning (`StarletteDeprecationWarning` por `httpx` en `TestClient`), en **17.27 s**.

## Límites

- No se probó con lector de pantalla real (NVDA, JAWS, VoiceOver ni TalkBack). La
  revisión de accesibilidad fue por DOM, foco, teclado vía CDP y capturas.
- No se ejecutó PostgreSQL; la QA corrió sobre SQLite aislada. Los tiempos son locales
  y no representan producción.
- La emulación móvil es Chrome headless a DPR 1, no un dispositivo físico; las
  capturas se tomaron con `--hide-scrollbars`.
- No se probó la carrera concurrente entre `POST /piscina/salida/{id}` y
  `POST /piscina/ingreso-nino` (riesgo conocido del issue #352); las salidas fueron
  secuenciales.
- El idioma francés se verificó en página y diálogo por DOM; la captura 14 muestra la
  página en francés, no el diálogo abierto. Los diálogos en en y pt también se
  verificaron por DOM, sin captura dedicada.
- El estado de 10 filas se midió por DOM; no hay captura dedicada para respetar el
  límite de 20 capturas.
- `UX-09` a `UX-12` no tienen cambio de código en `854e87c2`; se registran como
  observaciones aceptadas sin revalidación visual en este lote.

## Limpieza y alcance

- Los servidores locales se detuvieron y 8011/8012 no responden. El perfil temporal
  de Chrome se eliminó.
- Las bases `ignored/qa-351/qa.db` y `ignored/qa-351/qa_perf.db` se borraron. Los
  scripts temporales quedan en `ignored/qa-351/` y no están versionados.
- No se leyó `.env` ni secretos reales; no se usaron datos de producción.
- El único cambio versionado es `docs/qa/piscina-351/` (20 capturas, `medidas.json` y
  este README). No se modificó código de la app, pruebas ni documentación fuera de
  esta carpeta.
