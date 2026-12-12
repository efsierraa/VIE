# Capturas: UX de escaneo (issue #57)

Comprobación a 390 × 844 en Chrome headless, sobre una copia de `vie_qa.db`
(conjunto Norte, usuario `guarda_norte`).

La cámara se simuló con un video Y4M de un QR firmado, mediante
`--use-file-for-fake-video-capture` de Chrome. No se probó con una cámara física:
el cierre del visor y el foco de estas capturas salen de ese stream. La lectura de
código de barras se comprobó llamando a `usarCodigoGuia` con un valor válido, no
con el detector del navegador.

| Captura | Qué muestra |
|---|---|
| `guarda-exito-390.png` | QR de visita válido: visor cerrado, ✕ oculta, «Iniciar cámara» habilitado y resultado visible. |
| `guarda-fallo-390.png` | QR de visita ya usado: el error se muestra y la cámara sigue abierta para reintentar. |
| `paquetes-exito-390.png` | QR de paquete válido: visor cerrado y foco en «Marcar entregado», dentro de la vista. |
| `paquetes-tercero-390.png` | Código de un paquete de no registrado: foco en el campo de cédula. |
| `paquetes-guia-390.png` | Guía escaneada: llena el campo y lleva el foco a «Buscar guía». |
