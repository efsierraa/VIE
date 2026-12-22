# QA visual: miniatura de la foto del paquete en disputas (#287)

Comprobación en Chrome 159.0.8154.113 headless controlado por Chrome DevTools
Protocol, sobre un servidor uvicorn local (`http://127.0.0.1:8791`) con una base
SQLite aislada en `ignored/qa-287/vie.db` y el conjunto de prueba **qa287**.
No se usaron datos reales ni secretos de `.env`.

## Entorno y recorrido

- Variables de QA: `VIE_DATABASE_URL=sqlite:///./ignored/qa-287/vie.db`,
  `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`, `VIE_DEV=1`
  y `VIE_SECRET`/`VIE_PII_KEY` propios de QA.
- Se sembraron dos disputas abiertas con foto JPEG real de 640 × 420:
  `DBKTH7` (caso con foto servida por el endpoint) y `QA287F` (mismo estado, para
  forzar el fallo de red al bloquear solo su URL de foto en Chrome).
- Se inició sesión con la cuenta `admin_qa` del conjunto `qa287`.
- Anchuras medidas: 1280 × 1000 CSS (escritorio, DPR 1) y 390 × 1200 CSS (móvil
  emulado, DPR 1).
- En cada ancho se abrió `/admin/disputas`, se pulsó **Abrir caso** y se midió el
  drawer con la imagen cargada. Después se enfocó la miniatura, se abrió el visor
  con teclado/ratón, se comprobó la imagen ampliada y se cerró el visor para
  verificar el retorno de foco.
- El fallback se midió abriendo `QA287F` con la URL de su foto bloqueada por
  `Network.setBlockedURLs`, de modo que `foto_disponible` seguía siendo `true`
  pero la imagen no podía cargar.

## Capturas

| Captura | Qué muestra |
|---|---|
| `detalle-1280.png` | Drawer de 472 px en escritorio con la miniatura real de 72 × 72 px, «Ver foto» y el aviso de retención. |
| `detalle-390.png` | Hoja inferior en móvil con la misma miniatura dentro del ancho de 390 px. |

## Resultados medidos

| Comprobación | Resultado |
|---|---|
| Imagen en el drawer | `<img class="foto-paquete-img">` con `naturalWidth = 640`, `naturalHeight = 420` y `alt="Foto del paquete DBKTH7"` en 1280 y 390 px. |
| Tamaño y posición | Botón e imagen de 72 × 72 px dentro del drawer, con borde en la imagen y `object-fit: cover`. |
| Scroll horizontal | `scrollWidth == clientWidth` en 1280 (1265/1265 con barra vertical) y 390 (390/390). |
| Acciones | Botón de miniatura enfocable con `aria-label="Ampliar foto del paquete DBKTH7"` y enlace «Ver foto» con el mismo `href` del endpoint. |
| Visor desde la miniatura | Abre con la misma URL de la foto, carga a `naturalWidth = 640`, enfoca ✕, cierra y devuelve el foco al botón de la miniatura. |
| Fallback por fallo de carga | Sin `<img>`, sin botón ni enlace visibles; aparece el icono de paquete, el texto «Sin foto del paquete.» y se conserva `scrollWidth == clientWidth` en 1280 y 390 px. |
| Errores de página | `Runtime.exceptionThrown` y errores de consola vacíos durante todo el recorrido. |

`medidas.json` (esquema `qa-disputas-287-v1`) incluye `metadata` con el entorno y los
casos lógicos (`DBKTH7`, `QA287F`), `medidas` por ancho con `foco` como
`{caso, elemento}`, `fallback` con las mismas claves (`visor: null`) y
`errores_runtime`.

## Límites

- La sesión de QA usó `VIE_ENFORCE_ADMIN_2FA=0` sobre la base aislada; el flujo 2FA
  no se ejercita en estas capturas y sí está cubierto por las pruebas del repositorio.
- El guion local y la base quedaron en `ignored/qa-287/` (ignorados por git).
- Las capturas se tomaron con la rama `efsierraa/disputas-preview-287` y el servidor
  local descrito; no se hizo merge.
