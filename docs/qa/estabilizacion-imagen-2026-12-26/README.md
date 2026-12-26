# QA: estabilización de imagen por ráfaga

Comprobación en Chromium headless con la app local, base de pruebas copiada de
`ignored/qa-config-camara/` y dispositivos de cámara simulados con el mismo arnés
de QA del selector de cámara. El guion es local
(`ignored/qa-estabilizacion/run_qa.py`); los resultados están en
[`resultados.json`](resultados.json).

| Comprobación | Resultado |
|---|---|
| Diálogo **Configuración de cámara** en `/guarda` (escritorio 1100×900) | Casilla **Estabilización por ráfaga** visible, habilitada y desmarcada por defecto; ayuda accesible y sin desborde horizontal |
| Marcar la casilla y pulsar **Guardar** | `localStorage.vie_estabilizacion_imagen = "1"`; `vie_restauracion_ia` sigue en `"0"` (independiente de la IA) |
| Reabrir el diálogo en la misma página | La casilla sigue marcada |
| Recargar `/guarda` | La preferencia persiste y la casilla sigue marcada |
| Guardar con `enumerateDevices` sin cámaras | **Guardar** sigue habilitado por la casilla de estabilización; desactivarla guarda `"0"` conservando la preferencia de restauración y sin tocar `vie_camara_id` |
| Vista móvil 390×844 | Casilla visible y marcada, diálogo dentro del ancho, sin desborde horizontal |
| Consola | 0 errores durante todo el recorrido |

Capturas:

- [`escritorio-dialogo-desactivada-1100.png`](escritorio-dialogo-desactivada-1100.png):
  diálogo con la casilla desmarcada y la restauración desactivada.
- [`escritorio-dialogo-estabilizacion-marcada-1100.png`](escritorio-dialogo-estabilizacion-marcada-1100.png):
  casilla marcada antes de guardar.
- [`movil-dialogo-estabilizacion-390.png`](movil-dialogo-estabilizacion-390.png):
  diálogo en móvil con la preferencia activa.

Las pruebas automáticas de la preferencia, la nitidez, el registro, la ráfaga del
lector y la decodificación QR estabilizada están en
`tests/test_estabilizacion_imagen.py`; la cobertura de configuración de cámara está
en `tests/test_configuracion_camara.py`.
