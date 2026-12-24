# QA visual — landing: dispositivos, requisitos y demo animada (#349)

Capturas tomadas en Chromium headless sobre una base SQLite local temporal
(`ignored/landing-349/demo.db`), servidor local en `http://127.0.0.1:8791` y datos
sintéticos. No son datos de producción. Las imágenes nuevas de la landing se generaron
desde la app real sobre esa misma base sintética; las cuatro capturas antiguas de
`app/static/img/landing/` (`landing-porteria.png`, `landing-paquetes.png`,
`landing-visita.png` y `landing-admin.png`) se eliminaron al quedar sin referencias.

## Datos sintéticos

- Organización «Administración Mirador del Parque», Conjunto «Mirador del Parque»
  (código `mirador`), país `CO`, suscripción activa.
- Cuentas de ejemplo: administración (`admin_mirador`), guarda (`guarda_mirador`),
  residente Laura Mendoza en Torre 2, apartamento 402 (`laura_402`) y piscina.
- Visita de Sofía Herrera (familiar, «Cena familiar», código `AJDQQD`) y visita de
  Mateo Salazar (domiciliario, código `UDM3W6`).
- Paquete `W2YZWS` con guía `MIR-884210`, descripción «Caja mediana · libros y
  papeles» y foto de caja generada localmente con Pillow (sin metadatos EXIF).
- Todos los nombres, correos, celulares, documentos, fotos y códigos son ficticios.
  Se usó un `VIE_SECRET` local (`qa-landing-349-local`), una clave de credenciales
  sintética y ninguna credencial, base ni token de producción. Los códigos de las
  capturas no son válidos fuera de esta base local.

## Capturas

| Captura | Tamaño | Qué muestra |
|---|---|---|
| [landing-escritorio-top.png](landing-escritorio-top.png) | 1280×900 | Hero en escritorio con la demo en la escena 1, el acceso a `#dispositivos`, pasos y botón **Pausar demo** visible. |
| [landing-demo-escena-2.png](landing-demo-escena-2.png) | 1280×900 | Demo en la escena 2: resultado real «Entrada registrada» de Sofía Herrera en Torre 2, apartamento 402. |
| [landing-demo-escena-3.png](landing-demo-escena-3.png) | 1280×900 | Demo en la escena 3: paquete `W2YZWS` con foto, residente y botón **Marcar entregado**. |
| [landing-dispositivos-escritorio.png](landing-dispositivos-escritorio.png) | 1280×900 | Sección `#dispositivos` en escritorio: tarjetas Celular, Computador y Mejor desempeño en portería, aviso de compatibilidad del lector y correo de soporte. |
| [landing-movil-390-top.png](landing-movil-390-top.png) | 780×1688 (390×844 DPR 2) | Hero y comienzo de la demo a 390 px. |
| [landing-dispositivos-movil-390.png](landing-dispositivos-movil-390.png) | 780×1688 | Sección `#dispositivos` en móvil a 390 px, con tarjetas apiladas. |
| [landing-dispositivos-movil-320.png](landing-dispositivos-movil-320.png) | 640×1280 (320×640 DPR 2) | Sección `#dispositivos` a 320 px sin desbordamiento horizontal. |
| [landing-movil-320-escena-3.png](landing-movil-320-escena-3.png) | 640×1280 | Demo en la escena 3 a 320 px en español, sin recorte vertical ni horizontal del texto. |
| [landing-fr-390-dispositivos.png](landing-fr-390-dispositivos.png) | 780×1688 | Misma sección en francés (el texto más largo) a 390 px. |
| [landing-fr-320-dispositivos.png](landing-fr-320-dispositivos.png) | 640×1280 | Sección `#dispositivos` en francés a 320 px. |
| [landing-fr-320-escena-3.png](landing-fr-320-escena-3.png) | 640×1280 | Demo en la escena 3 en francés a 320 px: la barra superior envuelve y el texto cabe completo. |
| [landing-reduce-demo.png](landing-reduce-demo.png) | 1280×900 | Con `prefers-reduced-motion: reduce`: primera escena estática, sin barrido, sin botón de pausa y sin ciclo automático. |
| [landing-sin-js-top.png](landing-sin-js-top.png) | 1280×900 | Sin JavaScript: primera escena comprensible y los tres pasos visibles; no hay barrido animado ni botón de pausa. |

## Medidas y comportamiento comprobados

- Desbordamiento horizontal: `scrollWidth - clientWidth = 0` a 1280, 390 y 320 px, en
  español y en francés a 390 y 320 px.
- Recorte interno de la demo a 320 px: `pantalla` 259×256 CSS, `pantallaDer = -1`,
  `overflowY = 0`, `fuera = fueraDer = fueraIzq = 0` y barra superior
  `scrollWidth - clientWidth = 0`, tanto en español como en francés.
- Consola y red: 0 errores, 0 excepciones, 0 solicitudes fuera de `http://127.0.0.1:8791`
  y 0 violaciones de CSP en la carga de la landing.
- Demo: avanza de la escena 1 a la 2 a los 6,5 s y a la 3 a los 13 s cuando está en
  pantalla (`IntersectionObserver`, umbral 0,15); al pulsar **Pausar demo** no cambia de
  escena durante 7,2 s, el botón pasa a **Reanudar demo** con nombre accesible cambiante
  y el lector de pantalla anuncia «Demo pausada.» por `role="status"`; al reanudar vuelve
  a avanzar. Se detiene cuando sale del viewport y cuando se oculta la pestaña
  (`visibilitychange`).
- Movimiento: el barrido y la entrada de escenas sólo se activan cuando `landing.js` añade
  la clase `landing-demo-dinamico`; sin JavaScript no hay animación continua. Con
  `prefers-reduced-motion: reduce` no hay barrido, no hay temporizador, el control queda
  oculto y sólo se muestra la primera escena junto con los pasos.
- Peso de las imágenes nuevas de la landing: **167,4 KiB** (171,4 kB) en seis WebP, por
  debajo de los ~180 KiB que sumaban las cuatro PNG anteriores. Todas se sirven con
  `estatico()` y tienen `width`/`height`; la primera escena lleva `fetchpriority="high"`,
  las escenas 2 y 3 usan `loading="lazy"` y el script precarga solo la escena siguiente
  tras `load` y al avanzar, para evitar huecos en la rotación; las capturas bajo el
  pliegue conservan `loading="lazy"`.
- El lector de referencia se mantiene como ejemplo secundario y se aclara que el lector
  USB/Bluetooth debe enviar el código como teclado (modo teclado); la cámara y el código
  corto manual quedan como respaldo.

## Receta de captura

Los scripts de trabajo vivieron en `ignored/landing-349/` (fuera de git) y operaron
contra la app real:

1. Sembrar una SQLite local con los datos ficticios de arriba y `VIE_ENFORCE_ADMIN_2FA=0`,
   `VIE_RATE_LIMIT=0`, `VIE_COOKIE_SECURE=0`, `VIE_CREDENTIALS_KEY` sintética.
2. Crear la visita y el paquete por la API real (no por inserción directa) y generar la
   foto de la caja con Pillow.
3. Capturar con Chrome headless vía CDP a DPR 2: `#result` de `/residente` (pase),
   `#result` de `/guarda` tras validar el código (resultado), `#pkg-entrega` de
   `/guarda/paquetes` tras consultar la guía (paquete), y `.stats` de `/admin`
   (métricas). Capturas de contexto: `/residente` a 640×640 y `/guarda/paquetes` a
   960×600.
4. Recortar con Pillow y exportar WebP (calidad 80–84) con los nombres
   `landing-demo-{pase,porteria,paquete,paquetes,visita,admin}.webp`.
5. Ejecutar la QA de la landing en Chromium headless a 1280×900, 390×844 DPR 2 y
   320×640 DPR 2, con `vie_idioma=fr` a 1280, 390 y 320 px, con
   `prefers-reduced-motion: reduce` y con JavaScript deshabilitado, fijando la cookie de
   idioma por servidor en cada viewport para no arrastrar el idioma de la captura previa.

## Límite de la QA

La verificación se hizo en **Chromium headless** a 1280, 390 y 320 px. No se ejecutó en
teléfonos Android/iOS reales ni en Safari, Firefox o Edge reales. La sección de
dispositivos declara el soporte de producto por navegador actualizado sin versiones
mínimas ni promesa de funcionamiento offline; esa matriz debe validarse en dispositivo
real cuando exista disponibilidad, y el resultado se registrará aquí.

## Plan de reversión

Revertir el commit retira la demo, la sección `#dispositivos`, el script
`app/static/js/landing.js`, las claves nuevas de i18n y los seis WebP; las cuatro PNG
antiguas vuelven con el mismo revert. No hay migración, variable de entorno, API ni
cambio de datos. El service worker cachea estáticos versionados por URL con hash y el
HTML se sirve `no-store`, así que no queda HTML viejo apuntando a assets retirados.
