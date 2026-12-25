# QA visual y funcional — Aviso de datos personales (#361)

Verificación de la Opción A aprobada por la asamblea de #361 sobre una base SQLite
aislada (`ignored/qa-361/qa.db`) y una instancia local de VIE. No se usaron secretos,
datos personales reales ni producción. Las capturas se generaron con Chrome headless
(CDP) en 1280 × 1000, 390 × 1200 y 320 × 1100; los scripts y la base se eliminaron al
terminar la corrida.

## Qué se verifica

- `/suscribirse` muestra el aviso de datos personales dentro de la tarjeta del
  formulario, después de la ayuda y antes del primer campo, sin casilla.
- El texto es directo: datos personales cifrados de forma reversible en la base de
  datos y controles alineados con SOC 2, sin afirmar certificación.
- El enlace apunta a `/condiciones#datos` y en `/condiciones` existe el ancla
  `#datos` con la política actualizada (cifrado, HMAC, exportaciones, respaldos y
  retención) en los cuatro idiomas.
- El aviso se repite en la confirmación de la prueba gratuita
  (`suscribirse_verificar.html`, estado `confirmada`), en
  `/suscripcion/estado/<token>` con pago aprobado y en `/suscripcion` con sesión y
  suscripción activa.
- El aviso de la página pública no añade PII ni cambia la condición de detalle tras
  iniciar sesión; en `pendiente` no aparece.
- No hay desbordamiento horizontal, errores de consola ni regresión de teclado o
  lector de pantalla; el bloque usa `role="note"`, texto explícito, enlace subrayado
  y foco visible.

## Capturas

| Archivo | Vista | Resultado |
|---|---|---|
| `suscribirse-escritorio-1280.png` | `/suscribirse` con prueba habilitada, formulario visible | Aviso visible y antes del primer campo; enlace inline. |
| `suscribirse-movil-390.png` | `/suscribirse` a 390 px | Aviso y primer campo visibles; enlace en línea propia con 44 px de alto; sin overflow. |
| `suscribirse-movil-320.png` | `/suscribirse` a 320 px | Igual que 390; sin overflow ni recorte. |
| `condiciones-datos-escritorio-1280.png` | `/condiciones#datos` a 1280 | Encabezado «Datos personales y privacidad» y párrafo actualizado visibles. |
| `condiciones-datos-movil-390.png` | `/condiciones#datos` a 390 | Ancla desplaza al encabezado; texto completo legible sin overflow. |
| `estado-aprobado-escritorio-1280.png` | `/suscripcion/estado/<token>` aprobado, sin sesión | «Pago aprobado» y aviso estático; sin nombre de organización ni usuario. |
| `estado-aprobado-movil-390.png` | `/suscripcion/estado/<token>` aprobado, 390 px | Aviso legible, enlace de 44 px, sin PII y sin overflow. |
| `verificacion-confirmada-movil-390.png` | `/suscribirse/verificar/<token>` confirmada | Aviso compacto antes del botón de login de la prueba. |
| `suscripcion-activa-escritorio-1280.png` | `/suscripcion` con sesión y suscripción activa | Aviso dentro del panel de estado. |
| `suscripcion-activa-movil-390.png` | `/suscripcion` activa, 390 px | Aviso legible y enlace de 44 px. |

## Mediciones (`medidas.json`)

- `/suscribirse`: aviso `completamenteVisible=true` y `antesDelPrimerCampo=true` en
  1280, 390 y 320 px; `overflowX=false`; 0 errores de consola.
- `/condiciones#datos`: encabezado visible en 1280 y 390; `overflowX=false`; 0
  errores de consola.
- Estado aprobado sin sesión: `pagoAprobado=true`, `piiVisible=false`,
  `overflowX=false`, 0 errores de consola.
- Verificación confirmada: aviso presente (`existe=true`, `confirmada=true`), 0
  errores de consola.
- `/suscripcion` activa: aviso presente en escritorio y móvil, 0 errores de consola.
- En móvil el enlace mide 44 px de alto (objetivo táctil); en escritorio es inline
  con subrayado.
- Contraste calculado con los colores renderizados: texto `#263238` sobre `#f0f8f1`
  = **12.16:1**; enlace `#1b5e20` sobre `#f0f8f1` = **7.27:1** (WCAG AA/AAA).

## Límites

- No se probó con lector de pantalla real ni dispositivos físicos; la verificación
  de accesibilidad se limitó a DOM, atributos, foco/estado y capturas.
- Las pruebas automatizadas (`tests/test_suscripciones.py`,
  `tests/test_prueba_gratuita.py`, `tests/test_idiomas.py`, `tests/test_wiki.py`)
  cubren el ancla, el aviso en es/en/pt/fr, la confirmación de prueba, el estado
  aprobado, la ausencia de aviso en `pendiente` y la ausencia de PII en la página
  pública.
- El aviso no guarda aceptación ni añade casilla: la decisión sobre consentimiento
  explícito registrado sigue pendiente del responsable.
