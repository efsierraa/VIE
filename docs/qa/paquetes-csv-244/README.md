# QA visual: importación de paquetes por CSV durante una caída (#244)

Comprobación real de `/admin/paquetes/csv` y de la tarjeta de acceso en `/admin`, en
español e inglés, a 390 × 844, 610 × 900 y 1100 × 900 px.

## Entorno

- App local en `http://127.0.0.1:8777` con una base SQLite aislada
  `ignored/qa244/qa_run.db`; no se usaron bases ni credenciales reales.
- Variables: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0` y
  canales SMTP/WhatsApp vacíos.
- Cuentas de QA: `admin_qa` (rol `admin`, conjunto `qa244`) y `residente_qa`
  (residente, torre `1`, apartamento `101`).
- Los valores `0` de `VIE_ENFORCE_ADMIN_2FA`, `VIE_COOKIE_SECURE` y
  `VIE_RATE_LIMIT` son solo de este entorno local de QA; no deben copiarse a
  producción.
- Navegador: Chrome headless controlado por CDP, DPR 1.
- El archivo de muestra es `muestra.csv`: 5 filas con 2 recepciones válidas, 1 duplicada
  por `marca_unica` y 2 rechazadas (fecha inválida y estado `entregado`). Se subió por el
  campo de archivo real de la página.
- Las capturas de vista previa se tomaron antes de importar. Para cada captura de
  resultado se limpió solo lo importado en la base SQLite de QA antes de repetir la subida
  y confirmación, de modo que el resultado mostrara la misma importación real en cada
  ancho e idioma.
- Las cifras crudas están en `resultado.json`; el script que las generó quedó en
  `ignored/qa244/run_qa.py` y no se versiona.

## Esquema de `resultado.json`

- `mediciones_pagina`, `mediciones_vista_previa` y `mediciones_resultado`: listas de seis
  mediciones (español/inglés × 390/610/1100 px). El ancho está en `viewport_ancho` y el
  idioma en `idioma`; las claves de medidas usan `snake_case` (`scroll_width`,
  `overflow_x`, `active_element`, `tarjeta_vista`, `vista_visible`, etc.).
- `mediciones_tarjeta_admin`: lista de tres mediciones solo con los campos aplicables a la
  tarjeta de `/admin` (`tarjeta_atajo`, `boton_abrir`, `boton_plantilla`), sin mezclar
  valores no aplicables con listas vacías.
- En `filas`, la vista previa usa `crear` para las filas que se crearían; el resultado
  usa `creado` para las ya creadas. Duplicados y errores conservan `duplicado` y `error` en
  ambas fases, tal como responde la API.
- `entorno`: datos de la ejecución (navegador, servidor, base aislada, variables, canales
  de notificación vacíos y `casos_negativos` declarados en la muestra).
- `filas[].texto` guarda el texto completo renderizado de cada fila; el recorte visual lo
  aplica solo el CSS.

## Capturas

| Pantalla | Español | English |
|---|---|---|
| Página inicial | `pagina-es-390.png`, `pagina-es-610.png`, `pagina-es-1100.png` | `pagina-en-390.png`, `pagina-en-610.png`, `pagina-en-1100.png` |
| Vista previa | `vista-previa-es-390.png`, `vista-previa-es-610.png`, `vista-previa-es-1100.png` | `vista-previa-en-390.png`, `vista-previa-en-610.png`, `vista-previa-en-1100.png` |
| Resultado | `resultado-es-390.png`, `resultado-es-610.png`, `resultado-es-1100.png` | `resultado-en-390.png`, `resultado-en-610.png`, `resultado-en-1100.png` |
| Tarjeta en `/admin` | `dashboard-es-390.png`, `dashboard-es-610.png`, `dashboard-es-1100.png` | — |

## Medidas reales

### Desbordamiento horizontal

`document.documentElement.scrollWidth` fue igual a `clientWidth` en las 21 vistas
(6 de página, 6 de vista previa, 6 de resultado y 3 de la tarjeta de admin), en ambos idiomas y en
los tres anchos. `overflowX` fue `false` en todas.

### Controles principales

Medidas de `getBoundingClientRect()` en la página inicial:

| Idioma | Ancho | Descargar plantilla | Revisar CSV | Input de archivo |
|---|---:|---|---|---|
| `es` | 390 | 198,56 × 44 px | 126,77 × 44 px | 324 × 43,59 px |
| `es` | 610 | 198,56 × 44 px | 126,77 × 44 px | 544 × 43,59 px |
| `es` | 1100 | 198,56 × 40,19 px | 126,77 × 37,19 px | 694 × 43,59 px |
| `en` | 390 | 207,11 × 44 px | 125 × 44 px | 324 × 43,59 px |
| `en` | 610 | 207,11 × 44 px | 125 × 44 px | 544 × 43,59 px |
| `en` | 1100 | 207,11 × 40,19 px | 125 × 37,19 px | 694 × 43,59 px |

El botón **Confirmar importación** mide 192,58 × 44 px en español y 140,09 × 44 px en
inglés a 390 y 610 px; a 1100 px mide 192,58 × 37,19 px y 140,09 × 37,19 px.

### Vista previa y resultado

En las seis vistas de cada estado:

- El resumen de la vista previa muestra `Total: 5 · se crearán: 2 · duplicados: 1 ·
  rechazados: 2` en español y `Total: 5 · will be created: 2 · duplicates: 1 · rejected: 2`
  en inglés, con 5 filas y el botón de confirmación habilitado.
- El resultado muestra `Creados: 2 · duplicados: 1 · rechazados: 2` en español y
  `Created: 2 · duplicates: 1 · rejected: 2` en inglés, con estados
  `creado`, `creado`, `duplicado`, `error`, `error`; el botón de confirmación queda oculto.
- Tras la vista previa y tras importar, `document.activeElement` es
  `#paquetes-csv-vista`, el destino enfocado por `irAlResultado`.
- La tabla final usa 4 columnas (línea, estado, paquete y motivo); en las capturas de
  390 y 610 px se convierte en tarjetas y a 1100 px se leen todas las columnas. La primera
  versión con 9 columnas obligaba a desplazamiento horizontal a 1100 px; se corrigió
  antes de las capturas finales.

### Tarjeta de acceso en `/admin`

| Ancho | Tarjeta `#paquetes-csv-atajo` | Botón Abrir | Botón Descargar plantilla |
|---:|---|---|---|
| 390 | 358 × 277,97 px | 227,5 × 44 px | 200,56 × 44 px |
| 610 | 578 × 166,38 px | 227,5 × 44 px | 200,56 × 44 px |
| 1100 | 728 × 164,56 px | 227,5 × 40,19 px | 200,56 × 42,19 px |

## Alcance y límite

La revisión cubre Chrome headless en los tres anchos de escritorio/tableta/móvil
indicados, con los idiomas español e inglés. No sustituye una prueba en dispositivo
móvil físico. Las pruebas automatizadas de permisos, validación, idempotencia, ausencia de
notificaciones, control de ediciones y migración están en
`tests/test_paquetes_csv_244.py`.
