# QA: interruptor de la restauración experimental con IA (#178)

Comprobación en Chromium headless contra la app con una base temporal y la cuenta
`guarda_qa` del conjunto `qa`.

Nota: desde el issue #180 la casilla inicia desmarcada y la restauración está
desactivada por defecto; esta página conserva la evidencia de la comprobación de #178.

| Comprobación | Resultado |
|---|---|
| `/guarda/paquetes` al iniciar la sesión | La casilla **Restauración experimental con IA** aparece marcada; la línea `#estado-restauracion` está oculta |
| Desmarcar la casilla y pulsar **Guardar** | `localStorage["vie_restauracion_ia"] = "0"`; el diálogo se cierra y aparece «Restauración experimental con IA desactivada: el lector usa solo procesamiento de imágenes.» |
| Recargar `/guarda/paquetes` | La preferencia se conserva y la línea de estado sigue visible |
| Abrir `/guarda` en la misma sesión y abrir el diálogo | La línea de estado sigue visible y la casilla aparece desmarcada |
| Vista móvil de 390 px | El aviso y el diálogo caben sin desbordarse |

Capturas:

- [`guarda-desactivada-1100.png`](guarda-desactivada-1100.png): `/guarda` con la restauración desactivada.
- [`guarda-dialogo-desactivada-1100.png`](guarda-dialogo-desactivada-1100.png): diálogo **Configuración de cámara** con la casilla desmarcada y su ayuda.
- [`guarda-desactivada-390.png`](guarda-desactivada-390.png): el mismo aviso en móvil.

Los casos sin descarga de `modelo_restauracion*.json/.bin`, sin ejecución de la red ni
votos de restauración, y la lectura de Code128 nítido con la preferencia en `"0"` los
cubre `tests/test_escaneo_barras.py::test_con_restauracion_ia_desactivada_no_carga_modelos_y_lee_code128`.
