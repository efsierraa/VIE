# QA del asistente de soporte (#212)

El asistente se probó con la suite automática (`tests/test_asistente_soporte.py`, `tests/test_soporte.py`) y con capturas reales del diálogo a 390, 610 y 1100 px, de la foto adjunta a 390 px y del handoff precargado en `/soporte` a 390 px.

## Conjunto de preguntas

[`preguntas.json`](preguntas.json) reúne 10 preguntas cubiertas por la wiki (con sus páginas esperadas) y 2 preguntas fuera de la wiki que deben responder «no tengo esa información» y remitir a `/soporte`. La prueba valida que las páginas esperadas existan en `docs/wiki/`, que la recuperación encuentre al menos una página esperada en cada pregunta cubierta y que el evaluador rechace respuestas sin la página esperada o con enlaces inventados.

## Escenario visual

- **Rama:** `efsierraa/asistente-212`, rebasada sobre `main` e integrada con la interfaz y la wiki bilingües (#225).
- **App:** servidor local con SQLite temporal, usuario `qa_guarda` del conjunto `qa`, wiki inyectada desde `docs/wiki/` con `VIE_WIKI_DIR`.
- **Modelo:** servidor HTTP local compatible con OpenAI Chat Completions que responde una cita simulada de la página `piscina`. No se llamó a OpenCode Go real ni se abrió red externa. `VIE_AGENTE_VISION` queda en `0`, por lo que la respuesta y el pie muestran que las fotos no se analizan y quedan para Soporte.
- **Recorrido:** iniciar sesión como guarda, abrir `/guarda`, abrir el menú flotante, pulsar **Asistente**, esperar el estado, adjuntar una foto PNG desde `#asistente-fotos`, preguntar «¿Puede un niño entrar solo a la piscina?», capturar el diálogo a 390, 610 y 1100 px, pulsar **Continuar en Soporte** y verificar en `/soporte` el título, la descripción, el adjunto precargado, el aviso visible y el consentimiento sin marcar.
- **Guion reproducible:** `ignored/qa-asistente-soporte/qa_asistente.py` (ignorado por git, igual que otros guiones de QA del repositorio). Las métricas y capturas de abajo son la salida real de ese script; están en [`resultados.json`](resultados.json).

`resultados.json` guarda `resultados` como una lista en el mismo orden que `anchos_px`; cada entrada declara su `ancho_px` y su `captura`. Las métricas usan nombres en español snake_case (`ventana`, `desborde_horizontal`, `tamano_fuente_campo`, `mensajes.desborde_vertical`, `alto_desplazable`, `alto_visible`, `objetivos_tactiles`, `texto_asistente`). El campo `autorizacion` de `peticiones_modelo_redactadas` se publica siempre como `Bearer <redacted>`: el guion no conserva ni versiona el valor de la clave.

## Resultados medidos

| Ancho | Diálogo (ancho × alto) | Desborde horizontal | Fuente del campo | Objetivos táctiles (cerrar ✕ / Enviar / Dictar / Adjuntar / Cerrar / Continuar en Soporte) | Referencias |
|---|---|---|---|---|---|
| 390 px | 358 × 640 px | 0 px | 16 px | 44×44 / 74,1×44 / 146,6×44 / 125,4×44 / 82,5×44 / 162,8×44 px | 1 |
| 610 px | 544 × 640 px | 0 px | 16 px | 44×44 / 80,5×44 / 146,6×44 / 125,4×44 / 82,5×44 / 162,8×44 px | 1 |
| 1100 px | 544 × 640 px | 0 px | 16 px | 44×44 / 80,5×44 / 146,6×44 / 125,4×44 / 82,5×44 / 162,8×44 px | 1 |

La lista de mensajes tiene `overflow-y: auto`, el diálogo se mantiene abierto en los tres anchos y la respuesta simulada muestra la referencia **Piscina** como enlace a la wiki. A 390 px hay 154 px visibles de 224 px desplazables; a 610 y 1100 px se ven los 189 px completos. Los controles de voz y fotos están visibles, el aviso de que el modelo no analiza las fotos aparece en el pie y en la respuesta, y el menú flotante a 390 px muestra **Asistente** antes de **Acerca de**.

El handoff medido en `/soporte` a 390 px precarga el título `Asistente: ¿Puede un niño entrar solo a la piscina?`, la descripción con pregunta, respuesta, referencia, una foto e idioma, un adjunto en `#soporte-adjuntos`, el aviso `#soporte-handoff-aviso` visible y el consentimiento sin marcar. `consentimiento_marcado: false` es el resultado esperado: el handoff nunca rellena el consentimiento. El envío final con consentimiento y adjunto se prueba en `tests/test_soporte.py`.

## Capturas

- [`menu-asistente-390.png`](menu-asistente-390.png)
- [`asistente-fotos-390.png`](asistente-fotos-390.png)
- [`asistente-dialogo-390.png`](asistente-dialogo-390.png)
- [`asistente-dialogo-610.png`](asistente-dialogo-610.png)
- [`asistente-dialogo-1100.png`](asistente-dialogo-1100.png)
- [`soporte-handoff-390.png`](soporte-handoff-390.png)

## Imágenes de la app del asistente (#346)

La respuesta del asistente puede incluir hasta tres capturas reales de la wiki. Se probó en Chromium headless con la app local (`127.0.0.1:8797`), una copia de la base QA, la wiki real en `VIE_WIKI_DIR` y un servidor OpenAI falso local; no se llamó a un modelo externo. La cuenta fue `qa346admin` del conjunto `qa346cli01`.

La pregunta fue «¿Cómo puedo contratar más de 10 conjuntos para una organización?». La respuesta mostró dos imágenes de la wiki (`suscripciones-mas-10-aviso.png` y `suscripciones-csv-vista-previa.png`), cada una como botón `Ampliar imagen: {alt}` con la pista visible «Ampliar imagen»; en escritorio la pista queda bajo el pliegue de la lista y aparece al desplazarse, mientras que en móvil se ve en ambas miniaturas. El visor reutilizado muestra la imagen natural 1100 × 900 con controles fijos fuera del área desplazable, botón «−» para reducir, pista «Usa las flechas o desplázate para recorrer la imagen», cierre con ✕, fondo o Escape, y devuelve el foco al botón que abrió la imagen.

| Captura | Estado y medición |
|---|---|
| [`asistente-imagenes-1100.png`](asistente-imagenes-1100.png) | Escritorio 1100 × 900: miniatura; la pista «Ampliar imagen» aparece al desplazar la lista. El visor se abre en zoom natural. |
| [`asistente-imagen-grande-1100.png`](asistente-imagen-grande-1100.png) | Escritorio: imagen 1100 × 900 dentro de un marco de 1040 × 702 con scroll (60 px horizontal, 198 px vertical); zoom «−» visible y etiqueta «Reducir imagen». |
| [`asistente-imagenes-390.png`](asistente-imagenes-390.png) | Móvil 390 × 844: dos miniaturas con la pista «Ampliar imagen». |
| [`asistente-imagen-grande-390.png`](asistente-imagen-grande-390.png) | Móvil: imagen natural 1100 × 900 dentro de un marco de 358 × 658 con scroll; controles de 44 × 44 px visibles. |
| [`asistente-imagen-grande-pan-390.png`](asistente-imagen-grande-pan-390.png) | Móvil tras desplazar a `scrollLeft=380`, `scrollTop=220`: zoom «−» y ✕ siguen dentro del viewport y son clicables. |

Mediciones y verificaciones ejecutadas:

- En modo zoom, tras llevar el scroll al máximo (`scrollLeft=60`, `scrollTop=198` en escritorio; `380`, `220` en móvil), los botones de zoom y cierre siguen en el viewport; al reducir con el botón, el glifo cambia a «＋» y la ayuda se oculta.
- En modo ajuste, la imagen medida queda en 858 × 702 dentro de un lienzo de 858 × 702 (`scrollWidth == clientWidth`, `scrollHeight == clientHeight`), sin recorte; las fotos existentes que no llevan `data-imagen-zoom` abren en ese modo y no cambian el zoom al hacer clic en la imagen.
- Con teclado: Escape cierra y devuelve el foco al botón «Ampliar imagen: Aviso de ventas para más de 10 conjuntos»; Tab llega al lienzo desplazable; flechas, PageUp/PageDown, Home y End mueven el scroll cuando hay zoom activo.
- `node --check app/static/js/asistente.js`, `node --check app/static/app.js`, `node --check app/static/js/suscripciones_csv.js`; pruebas focalizadas de asistente, wiki, idiomas, estáticos y sintaxis JS en verde.

Límites de esta QA: no se probó VoiceOver/TalkBack ni pinza táctil nativa; el zoom se controla con el botón «＋»/«−», clic en la imagen (solo en disparadores con `data-imagen-zoom="1"`) y teclado. El modelo real no se llamó: la respuesta con imágenes provino del servidor local falso.

## Límites

- Las capturas y métricas de la sección de #212 corresponden a ese cambio. La interfaz de #259 (compositor único, asa de redimensionado, Markdown seguro, estado pensando y hoja móvil) se valida con `tests/test_asistente_soporte.py`, `tests/test_sintaxis_js.py` y `node --check`; no se tomaron capturas nuevas en ese cambio. La sección de #346 documenta las capturas de imágenes de la app y zoom.
- La captura visual cubre el estado activo en español con una respuesta simulada, una foto PNG y el handoff a `/soporte`; los estados desactivado, sin cupo, sin API key y sin wiki, y la interfaz/panel en inglés con recuperación de páginas `*-en.md`, se cubren en `tests/test_asistente_soporte.py` (render, respuestas 429/503, idioma activo y ausencia de llamada al modelo), no con capturas.
- El micrófono y la voz real no se probaron en Chrome headless; la suite automatizada valida la presencia del botón y sus claves de estado, no una sesión real de reconocimiento. El envío real a OpenCode Go con visión activa tampoco se ejecutó: las pruebas cubren la validación de fotos, el payload al modelo simulado con `VIE_AGENTE_VISION=1`, el aviso con `0` y el resultado del handoff.
- El modelo real OpenCode Go no se llamó: las pruebas y la captura usan un cliente falso local.
- La prueba de lector de teclado móvil real no se ejecutó; se midieron tamaños táctiles y el campo usa `font-size: 16px` para evitar el zoom de iOS.
