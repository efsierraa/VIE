# Escáner de cédula por cámara con zoom

El campo de identificación usaba `html5-qrcode` directamente sobre la cámara, sin control de zoom y con una región de escaneo que no leía el PDF417 de prueba. Ahora usa el mismo proceso de cámara que los lectores de QR/códigos de barras: cámara seleccionada, video 1920×1080 ideal, enfoque/exposición/balance de blancos continuos, píldora de zoom compartida y el mismo recorte central al decodificar.

## Antes y después

| Antes | Después |
|---|---|
| El visor de identificación abría la cámara sin píldora de zoom. | Muestra la píldora **− 1× +** en `/guarda`, `/guarda/paquetes`, `/residente` y `/admin/historial`; usa zoom nativo si la pista lo permite o digital `1×`–`10×`. |
| El PDF417 de prueba en video Y4M no se leía en 4,5 s; el estado seguía en «Apunta al código…». | El PDF417 se lee por cámara con `Html5Qrcode.scanFileV2` sobre el cuadro completo (ZXing), rellena número `1150940755`, método `pdf417`, firma HMAC de 64 hex y nombres. |
| El decodificador dependía de la región interna de `html5-qrcode` y no aplicaba el zoom digital al cuadro. | Con `BarcodeDetector` (`qr_code` y `pdf417`) detecta sobre el video; si no está disponible, captura el cuadro o el recorte digital a un canvas y lo decodifica con ZXing. |
| La cámara de identificación no aplicaba enfoque/exposición/balance continuos. | Aplica los mismos controles continuos que los visores de portería. |
| El QR de la cédula funcionaba con `html5-qrcode`. | El QR sigue funcionando: se guarda como evidencia, método `qr` y firma de 64 hex. El fallback añade `jsQR` porque el ZXing antiguo de `html5-qrcode` no lee QR de alta densidad (cédula digital); un QR sintético de 109 módulos/800 bytes a 520 px se lee en ~0,8 s. |
| El visor no tenía guía visual. | Un marco tenue ayuda a centrar el código sin impedir el gesto de zoom. |

## QA antes/después

Guion reproducible: `ignored/qa-escaner-cedula/qa.py`. Usa Chrome headless con un PDF417 sintético generado con `pdf417gen` (payload binario de 531 bytes con NUL) y el video QR sintético de la QA #204; servidores temporales en los puertos 8157 (antes, commit `dc97344`) y 8158 (después).

- **Antes (`resultados.json` → `antes`):** cámara abierta, sin zoom (`zoom_visible: false`) y sin lectura del PDF417 tras 4,5 s (`numero`, `metodo` vacíos).
- **Después (`resultados.json` → `despues`):**
  - PDF417: `Código de la cédula leído: 1150940755 · DAYFENIX GABRIELA VALENCIA BENITEZ.`, `metodo: pdf417`, `firma_len: 64`.
  - Zoom: visible en modo digital (`1×`), `+` lleva a `1,5×` y `data-zoom-nivel: 1.5`; `−` vuelve a `1×`; al cerrar se oculta la cámara y el zoom.
  - QR: `QR guardado como evidencia`, `metodo: qr`, `firma_len: 64`.
  - Residente: la cámara de `/residente` también muestra zoom sin necesitar `porteria.js`.
  - Sin desbordamiento a 390 px y 0 errores de consola.
- **Regresión de guías:** en `/guarda/paquetes`, la cámara de guía sigue mostrando la píldora y `+` cambia a `1,5×` usando el módulo compartido `zoom_camara.js`.

Capturas: `antes-pdf417-sin-zoom-390.png`, `despues-camara-zoom-1x-390.png`, `despues-camara-zoom-15x-390.png`, `despues-pdf417-leido-390.png`, `despues-pdf417-leido-1100.png`, `despues-qr-leido-390.png`, `despues-residente-camara-390.png`.

## QR binario de la cédula digital y semáforo de calidad

La cédula digital real tiene un QR de versión alta con contenido binario (el ejemplo recibido devolvió 790 bytes por `jsQR.binaryData`; `jsQR.data` vacío porque no es UTF-8 válido). `identificacion.js` ahora reconstruye el texto desde `binaryData` con mapeo Latin-1 determinista; con el QR llenando ~620 px en el video, la app lo acepta como `qr` con firma de 64 hex (`despues-cedula-digital-qr-390.png`). La prueba se hizo con una imagen temporal de la cédula aportada por el usuario, sin versionarla.

También se añadió un **semáforo de foco/calidad** sobre el marco de la cámara de documentos:

- `medirCalidadDocumento()` muestrea el marco en gris, calcula contraste p5–p95, nitidez como Laplaciano medio normalizado por contraste y proporción de bordes fuertes.
- Rojo (`Apunta al código`): sin contraste o sin bordes suficientes. Amarillo (`Sostén, acerca o aleja`): hay estructura pero nitidez baja. Verde (`Mantén quieto`): contraste y nitidez suficientes. Se exige consistencia en dos cuadros y hay histéresis para evitar parpadeo.
- Capturas: `despues-indicador-rojo-390.png`, `despues-indicador-amarillo-390.png` (QR sintético desenfocado con radio 2) y `despues-indicador-verde-390.png` (QR nítido); el marco cambia de blanco a verde/amarillo con el estado.

### Procesamiento de imagen probado

Se probó `jsQR` sobre la imagen del QR real reescalada a varios anchos y con estiramiento de contraste global (percentiles 2–98):

| Ancho de imagen probado | `jsQR` crudo | `jsQR` tras contraste |
|---|---|---|
| 300, 400 px | no lee | no lee |
| 500 px | lee | lee |
| 600 px | no lee | lee |

El upscale 2× con vecino más cercano no mejoró la lectura. Por eso el motor prueba `jsQR` crudo en cada cuadro y, cada ~280 ms, un respaldo con contraste estirado; el límite práctico es que el QR tenga resolución suficiente (acercarlo hasta que ocupe el marco).

## Caso de cédula digital

La cédula digital nueva (policarbonato) no tiene PDF417: en el reverso trae un QR cifrado de alta densidad y una MRZ TD1 impresa. La foto de referencia recibida (953×1271 px) dejaba el QR en ~200 px para ~130 módulos, ≈1,5 px por módulo: ni `zxing-cpp` ni OpenCV ni `jsQR` pueden recuperar ese QR desde la foto, porque la información ya está submuestreada. En la cámara en vivo hay que **acercar el QR hasta que ocupe el marco**; con el QR a 520 px y 109 módulos, `jsQR` lo lee. Si aun así no lee, el flujo admite **Tomar foto del documento** y digitar el número; el servidor guarda la foto cifrada como evidencia. La MRZ todavía no se lee por OCR de cámara; solo se acepta como texto pegado o enviado por lector.

## Límites

- La prueba usa PDF417 y QR sintéticos, video Y4M simulado y una imagen temporal de QR real aportada por el usuario; no se probó con la cámara de un teléfono real. La imagen temporal de la cédula no se versionó.
- En Android/Chrome con `BarcodeDetector` se usa el detector nativo para `qr_code` y `pdf417`; en navegadores sin ese API (por ejemplo Chrome de escritorio) se usa ZXing sobre el cuadro completo con el recorte del zoom digital. La MRZ no se lee por OCR de cámara; solo como texto pegado o enviado por lector.
- El zoom digital recorta el centro del cuadro; si el código queda fuera de ese recorte hay que centrarlo o bajar el nivel de zoom.
