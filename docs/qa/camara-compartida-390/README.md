# QA visual — Configuración de cámara compartida (#390)

Comprobación en Chrome 159.0.8154.113 headless (CDP, device scale factor 1) sobre la
base QA `ignored/qa_modo_developer/vie-qa.db` con el conjunto `qadev` y las cuentas
`guarda_qa` y `admin_qa`. El servidor local corrió en el puerto 8798 y la cámara fue la
falsa de Chrome (`--use-fake-device-for-media-stream` y `--use-fake-ui-for-media-stream`).
Las capturas se tomaron a 1280 × 900 (escritorio) y 390 × 844 (móvil).

El guion de la corrida no se versiona (`ignored/qa_390/cdp_qa_390.py`); los valores
medidos quedaron en `medidas.json`.

| Captura | Qué muestra |
|---|---|
| `guarda-escritorio-1280-menu.png` | `/guarda`: el menú flotante con «Configuración de cámara» después del separador. |
| `guarda-escritorio-1280-dialogo.png` | El diálogo abierto desde el menú, con cámara, estabilización y restauración. |
| `guarda-paquetes-escritorio-1280-menu.png` | `/guarda/paquetes`: el mismo acceso en el menú flotante. |
| `guarda-paquetes-escritorio-1280-dialogo.png` | El diálogo abierto desde `/guarda/paquetes`, con cámara, estabilización y restauración. |
| `developer-escritorio-1280-menu.png` | `/developer`: el menú flotante con el acceso a la configuración de cámara. |
| `developer-escritorio-1280-dialogo.png` | El diálogo de `/developer` con cámara y estabilización, sin restauración. |
| `historial-escritorio-1280-menu.png` | `/admin/historial`: el menú flotante con el acceso nuevo. |
| `historial-escritorio-1280-dialogo.png` | El diálogo de `/admin/historial` con cámara y estabilización, sin restauración. |
| `soporte-escritorio-1280-base.png` | `/soporte`: el botón «Configuración de cámara» junto a las acciones de foto, sin menú flotante ni asistente. |
| `soporte-escritorio-1280-dialogo.png` | El diálogo de `/soporte` con la ayuda propia de solo cámara: sin estabilización ni restauración. |
| `soporte-movil-390-base.png` | `/soporte` a 390 px: el botón ocupa su fila dentro de las acciones de foto; sin menú flotante ni asistente. |
| `soporte-movil-390-dialogo.png` | El diálogo de `/soporte` a 390 px, sin desborde horizontal. |
| `historial-movil-390-menu.png` | `/admin/historial` a 390 px con el menú flotante abierto. |
| `historial-movil-390-dialogo.png` | El diálogo de `/admin/historial` a 390 px, sin desborde horizontal. |

## Comprobaciones

- En `/guarda`, `/guarda/paquetes`, `/developer` y `/admin/historial`, el disparador está
  dentro de `#menu-panel`, después de `hr.menu-separador`. Al pulsarlo se cierra el menú y
  se abre `#dialogo-config-camara`; Escape cierra el diálogo y devuelve el foco a
  `#menu-toggle`, con `aria-expanded="false"` en las cuatro páginas.
- En `/admin/historial` el diálogo muestra cámara y estabilización y no incluye
  `#config-camara-restauracion-ia`.
- En `/developer` el diálogo muestra cámara y estabilización y no incluye
  `#config-camara-restauracion-ia`. Tras abrir el diálogo, iniciar la cámara con
  `vie_restauracion_ia` guardado como `0` en `localStorage`, la preferencia siguió siendo
  `0` y `RestauracionBarras.restauracionIaActiva()` devolvió `true`: la restauración
  forzada se aplica en memoria sin escribir la preferencia compartida.
- En `/soporte`, el botón `button.secundario[data-abrir-config-camara]` está dentro de
  `.soporte-botones`, junto a `#soporte-tomar-foto`; el campo `#soporte-foto` conserva
  `capture="environment"`. La página no tiene `.fab`, `#dialogo-asistente` ni
  `.menu-flotante`, y el diálogo no muestra estabilización ni restauración ni sus ayudas.
  Cancelar cierra el diálogo y devuelve el foco al botón que lo abrió.
- El diálogo mide 356 px de ancho en la ventana móvil de 390 px, sin desborde horizontal
  (`scrollWidth` igual a `clientWidth` en documento y diálogo).
- La corrida no registró errores de consola ni excepciones JavaScript.

## Mediciones

`medidas.json` incluye `metadata` con `esquema` (`camara-compartida-390-v1`), fecha UTC,
rama, commit, servidor, navegador, protocolo, páginas y anchos. En `pasos`, `antes`
describe la página y el menú antes de abrir el diálogo; `estado` describe el diálogo
abierto; `foco` describe el estado tras cerrarlo. Las claves booleanas `select`,
`guardar`, `permitir`, `estabilizacion` y `restauracion` indican si ese elemento está
presente en el DOM, no si está habilitado; `estado.abierto` indica si el `<dialog>` está
abierto y `foco.dialogo_abierto` si quedó abierto después de cerrar. Las claves de
presencia de página (`menu`, `fab`, `asistente`, `en_menu`, `en_botones`, etc.) viven
solo en `antes`. `trigger_menu` significa que el disparador está dentro de `#menu-panel`;
`trigger_inline` significa que está fuera del menú, en el contenido de la página (en
`/soporte`, dentro de `.soporte-botones`). Los pasos `*_pagina` incluyen `overflow`, que
es `scrollWidth > clientWidth`. `errores_consola_esperados` vacío significa que esta
corrida no esperaba ningún error de consola; no es una medición omitida. Los anchos de
documento y diálogo se repiten en cada paso como evidencia cruda por página, aunque
`metadata.anchos` fija los viewports probados.

## Límites

- La cámara fue el dispositivo falso de Chrome; no se probó hardware físico.
- La QA abrió y cerró los diálogos y arrancó la cámara en `/developer`, pero no guardó
  preferencias ni tomó fotos en las demás páginas. El guardado de cámara y estabilización
  y el retorno de foco al disparador están cubiertos por las pruebas automatizadas.
- `/admin/soporte` no tiene captura de cámara y quedó fuera de la QA visual; las pruebas
  verifican que no incluye disparador ni diálogo de configuración de cámara.
