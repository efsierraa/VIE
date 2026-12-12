# Capturas: un solo escáner de guías (issue #64)

Comprobación a 390 × 844 en Chromium headless, sobre una copia de `vie_qa.db`
(conjunto Norte, usuario `guarda_norte`, código `norte`). La app corrió en
`http://127.0.0.1:8003` con `VIE_ENFORCE_ADMIN_2FA=0` y `VIE_COOKIE_SECURE=0`.

| Captura | Qué muestra |
|---|---|
| `antes-paquetes-arriba-390.png` | Antes: la página abría en «Pendientes por entregar»; el escáner de guía vivía dentro de «Registrar paquete». |
| `antes-registro-guia-390.png` | Antes: el formulario de registro tenía cámara, campo de guía y aviso propios. |
| `antes-entrega-guia-390.png` | Antes: «Entregar paquete» repetía un buscador por número de guía. |
| `despues-paquetes-arriba-390.png` | Después: «Escanea la guía» es la primera tarjeta, antes de «Pendientes por entregar», y entra sin desplazamiento horizontal. |
| `despues-paquetes-eleccion-390.png` | Guía `AMZ-QA-001` leída: la tarjeta muestra la guía y las acciones «Registrar paquete» y «Entregar paquete», sin navegar sola. |
| `despues-registro-precargado-390.png` | «Registrar paquete» llevó al formulario, conservó la guía y enfocó el buscador de residente. El formulario ya no tiene cámara ni campo de guía. |
| `despues-entrega-encontrada-390.png` | «Entregar paquete» encontró `QA-64-FOTO`, mostró el resultado en `#pkg-entrega` y dejó el foco en «Marcar entregado». |
| `despues-entrega-inexistente-390.png` | Guía `NO-EXISTE-64`: el error queda en la tarjeta del escáner, la guía no se borra y aparece «Registrar este paquete». |
| `despues-entrega-ya-entregada-390.png` | Guía `ENV-QA-002`, ya entregada: mismo aviso y misma oferta para registrarla. |

## Recorrido

- Digitación: escribir una guía y pulsar **Continuar** (o Enter) muestra las dos
  acciones. Escribir de nuevo las oculta hasta confirmar; no hay envío automático.
- Guía vacía: aviso «Digita o escanea el número de guía.», sin acciones.
- Guía de más de 40 caracteres: aviso, no se escribe la guía recortada y no se muestran
  acciones.
- Escaneo simulado: `mostrarOpcionesGuia("AMZ-QA-001")` desde la consola, el mismo
  camino que usa el detector de la cámara. Chromium headless no expone
  `BarcodeDetector`, así que no se abrió una cámara real; el cierre del visor no se
  pudo observar en vivo.
- «Registrar este paquete» desde el error: conserva `NO-EXISTE-64` y enfoca el
  buscador de residente.
- Alta completa: se registró un paquete con foto y guía `QA-64-FOTO` por el flujo
  nuevo; la guía llegó al registro y, al terminar, el campo y las acciones quedaron
  limpios.
- Código corto: `S7FMXF` siguió mostrando el paquete y enfocando «Marcar entregado»
  después del refactor de `buscarPaquete()`.
- La guía `AMZ-QA-001` de la copia de QA no tiene foto; por eso la captura de entrega
  encontrada usa `QA-64-FOTO`, registrada en la misma sesión con una foto.

## Verificación

- `node --check` de `app/static/js/*.js`, `app/static/app.js` y `app/static/sw.js`.
- `pytest -q`: 283 pruebas, 2 avisos.
- A 390 px, la tarjeta mide 358 px y el bloque de acciones 324 px;
  `document.documentElement.scrollWidth` queda en 390.
