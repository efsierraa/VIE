# Lector USB de códigos de barras en portería

Diseño UX/UI previo a la implementación del issue
[#202](https://github.com/mapacho314/VIE/issues/202). El lector de referencia es el
**SAT LD101R PLUS 1D láser USB** en su interfaz de fábrica USB-KB: el sistema lo ve como
un teclado que escribe el código y termina con Enter (CR). El manual del fabricante confirma
que USB-KB, el carácter final Enter y Code128 vienen activos por defecto.

## Problema y decisión

Hoy la portería presenta la cámara como método principal: los botones de cámara compiten
con los campos de código y, en `/guarda/paquetes`, hay dos superficies de escaneo (guía y
entrega) sin una señal única de a dónde irá el próximo código.

El lector USB pasa a ser el método predeterminado. La cámara queda como respaldo explícito.
El navegador no puede saber si un lector HID de teclado está conectado: no se expone por
WebHID ni por una API de dispositivos de entrada. Por eso la interfaz nunca dice
«conectado» ni «detectado»; describe el método y reacciona cuando llega una lectura.

## Flujo

```mermaid
flowchart TD
  L[Lector USB escribe código + Enter/Tab o pausa en campo de escaneo] --> D{¿Hay un diálogo modal abierto?}
  D -->|sí| I[Ignorar la ráfaga]
  D -->|no| R{¿Ráfaga rápida de 6+ caracteres?}
  R -->|no| T[Teclado normal]
  R -->|sí| P[Evitar Enter/Tab nativo y despachar]
  P --> G{¿Página?}
  G -->|/guarda| V[Procesar pase o paquete con /api/scan/qr]
  G -->|/guarda/paquetes| X{¿Destino del lector?}
  X -->|Guía del paquete| Y[Capturar guía y mostrar Registrar/Entregar]
  X -->|Código de entrega| Z[Buscar paquete y mostrar resultado]
  V --> C[Detener cámara si estaba abierta]
  Y --> C
  Z --> C
```

## Diseño de pantalla

### `/guarda` (Ingresos)

Orden dentro de la tarjeta principal:

1. Modo **Entrada** / **Salida** con `aria-pressed` y aviso de destino.
2. Bloque **Lector USB · método predeterminado** con una línea de estado
   (`role="status"`, `aria-live="polite"`), campo visible **Código del pase o del
   paquete** y botón **Validar**.
3. Botón secundario **Iniciar cámara** y su visor como respaldo, con la ayuda de que la
   cámara reconoce QR y códigos de barras.
4. El aviso técnico de restauración experimental queda debajo del bloque de cámara.

El campo se marca con `data-lector-usb`. Un disparo del lector funciona aunque el foco esté
en otro elemento; si el foco estaba en una búsqueda o un formulario ajeno, el valor de ese
campo se restaura para que la lectura no lo ensucie.

### `/guarda/paquetes` (Paquetes)

La tarjeta superior **Escanear código** reúne el selector de destino:

- **Guía del paquete** (predeterminado): campo **Guía del paquete**, botón **Continuar**,
  cámara de guía con semáforo y panel de acciones **Registrar paquete** / **Entregar
  paquete**.
- **Código de entrega**: campo **Código del paquete**, botón **Buscar**, cámara de
  respaldo y caja de resultado de la entrega.

Solo el bloque del destino activo queda visible y enfocable; al cambiar de destino se
detiene la cámara del destino anterior. El texto de destino se anuncia en la línea de
estado del lector. La tarjeta inferior de no registrados conserva la búsqueda por nombre y
la entrega con cédula. La tarjeta **Registrar paquete** conserva el resumen de la guía y el
enlace **Capturar guía**, que vuelve al destino Guía.

## Copy

| Contexto | Texto |
|---|---|
| Estado inicial de `/guarda` | `Lector USB predeterminado. Dispara sobre el código. Si no responde, usa la cámara o escríbelo.` |
| Estado inicial de guía | `Destino: Guía del paquete. Dispara el lector sobre la etiqueta o escríbela y pulsa Continuar.` |
| Estado inicial de entrega | `Destino: Código de entrega. Dispara el lector sobre el código del residente o escríbelo y pulsa Buscar.` |
| Al recibir una lectura | `Código recibido. Procesando…` |
| Ayuda de cámara | `La cámara es el respaldo. Reconoce códigos QR y de barras.` |
| Selector de destino | `Guía del paquete` / `Código de entrega` |
| Campo de visita | `Código del pase o del paquete` |

No se usa «conectado», «detectado», «disponible» ni «listo» para describir el hardware.

## Accesibilidad

- El estado del lector es una región viva que anuncia el destino y el inicio de una lectura;
  no anuncia cada tecla.
- El selector Entrada/Salida y el selector de destino usan `aria-pressed` además de color.
- El foco no se mueve al resultado en errores. En éxito, el resultado se anuncia y se lleva
  la vista como en el flujo actual.
- Los botones de cámara conservan `aria-controls` y `aria-expanded`; al cerrar la cámara el
  foco vuelve al campo de escaneo activo.
- Se ignoran las ráfagas del lector con un `<dialog>` abierto y después de la lectura se
  descartan Enter/Tab repetidos del sufijo.

## Verificación prevista

- Simular el lector con eventos de teclado rápidos (`keydown` + Enter/Tab) en Chromium
  sobre `/guarda` y `/guarda/paquetes`.
- Probar entrada y salida de visita con un pase en código de barras, guía de paquete y
  reclamo de paquete.
- Probar foco en búsqueda, en botón de acción y con diálogo de configuración abierto.
- Capturas y medidas a 390×844 y 1100×900: sin desbordamiento horizontal, botones de al
  menos 44 px en móvil, campo y acciones visibles en la primera pantalla, sin superposición
  con el FAB.
- `node --check`, pruebas de sintaxis, pruebas de portería y prueba de humo del lector.

## Verificación realizada

QA en Chromium contra la app local con una base de prueba y eventos de teclado reales
(ráfaga de 5 ms por carácter + Enter), equivalentes al lector USB-KB.

| Escenario | Resultado |
|---|---|
| `/guarda` · pase de visita en código de barras (`VIS123-…`) con foco en la búsqueda de visitas activas y modo Entrada | Se registró la entrada; la búsqueda quedó vacía; el campo de pase quedó limpio; se mostró «Entrada registrada». |
| `/guarda` · mismo pase con modo Salida | Se registró la salida y la duración; el estado indicó «Salida registrada». |
| `/guarda` · código de reclamo de paquete (`PKG123-…`) | Se mostró el paquete con su foto y el botón **Marcar entregado**; no se marcó nada automáticamente. |
| `/guarda/paquetes` · guía `JTC000282490061` con el foco en el cuerpo | Se capturó la guía y aparecieron **Registrar paquete** y **Entregar paquete**; el estado anunció «Guía leída». |
| `/guarda/paquetes` · guía `ABC123456789` con el foco en el campo de guía | Se capturó una sola vez y aparecieron las acciones; no se disparó un envío nativo. |
| `/guarda/paquetes` · destino **Código de entrega** y código de paquete con foco en la búsqueda de guía | Se restauró la búsqueda, se mostró el paquete y se limpió el campo de código. |
| `/guarda/paquetes` · configuración de cámara abierta y ráfaga del lector | La ráfaga se ignoró: el diálogo siguió abierto, la guía quedó vacía y no se mostraron acciones. |
| Cámara al cargar | No se inició automáticamente; permanece el botón secundario **Iniciar cámara**. |

Medidas de layout con `getBoundingClientRect` y `scrollWidth === clientWidth`:

| Vista | Ancho | Desborde horizontal | Selector de destino | Campos / botones |
|---|---:|---|---|---|
| `/guarda` | 390 px | No (`390 = 390`) | Entrada / Salida en una fila | Campo y botón de cámara de 44 px |
| `/guarda` | 1100 px | No (`1100 = 1100`) | Entrada / Salida en una fila | Tarjeta centrada de 728 px |
| `/guarda/paquetes` | 390 px | No (`390 = 390`) | Guía / Entrega en una fila de 44 px | Campo de guía, botón Continuar y cámara de 44 px |
| `/guarda/paquetes` | 1100 px | No (`1100 = 1100`) | Guía / Entrega en una fila de 37 px | Campo y botón de cámara de 39 px |

Las líneas de texto de `#pkg-guia-ayuda` y `#estado-restauracion` a 390 px no cruzan el
FAB (`0` intersecciones medidas con `Range.getClientRects`); ambas tienen
`padding-right: 73.6px` en móvil.

Capturas:

- [`guarda-1100.png`](guarda-1100.png) y [`guarda-390.png`](guarda-390.png)
- [`guarda-1100-resultado.png`](guarda-1100-resultado.png)
- [`paquetes-1100-guia.png`](paquetes-1100-guia.png) y
  [`paquetes-1100-entrega.png`](paquetes-1100-entrega.png)
- [`paquetes-390-guia.png`](paquetes-390-guia.png) y
  [`paquetes-390-entrega.png`](paquetes-390-entrega.png)

Pruebas ejecutadas después de la última edición de código:

```text
node --check app/static/js/lector_usb.js app/static/js/porteria.js app/static/js/guarda_ingresos.js app/static/js/guarda_paquetes.js
python -m pytest -q tests/test_lector_usb.py tests/test_configuracion_camara.py tests/test_formulario_paquetes.py tests/test_historial.py tests/test_estaticos.py tests/test_sintaxis_js.py tests/test_escaneo_barras.py tests/test_codigos_generados.py tests/test_paquetes.py tests/test_seguridad_qr.py tests/test_pase_manual.py tests/test_acerca.py tests/test_cierre_y_backfill.py tests/test_celular.py tests/test_pases_whatsapp.py
```
