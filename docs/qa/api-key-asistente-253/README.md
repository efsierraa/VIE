# QA del panel de clave API del asistente (#253)

El panel `/plataforma → Asistente de soporte` se probó con la suite automática (`tests/test_asistente_soporte.py`) y con capturas reales en Chrome 159 headless a 390, 610 y 1100 px. Las capturas y `medidas.json` se generaron contra un servidor uvicorn local con SQLite aislada (`ignored/qa-api-key-asistente-253/qa.db`), superadministrador `qa_jefe`, `VIE_CREDENTIALS_KEY` definida y `VIE_AGENTE_API_KEY` vacía.

## Escenario

1. Iniciar sesión como superadministrador en `/login` con el código `plataforma`.
2. Abrir `/plataforma` y desplegar **Asistente de soporte**.
3. Escribir una clave de prueba en **Clave API de OpenCode Go** y pulsar **Guardar asistente**; la página recarga y muestra el chip **Configurado**, el placeholder **Dejar vacío para conservar** y el botón **Eliminar clave guardada**.
4. Verificar que la clave no aparece en el HTML y medir/capturar la tarjeta en 390, 610 y 1100 px.

## Resultados medidos

| Ancho | Tarjeta (ancho × alto) | Desborde horizontal | Campo de clave (ancho × alto) | Fuente del campo | Botones Guardar / Eliminar (alto) | Chips |
|---|---|---|---|---|---|---|
| 390 px | 358 × 653,7 px | 0 px | 324 × 44 px | 16 px | 44 / 44 px | Activo · Sin límite · Configurado |
| 610 px | 578 × 596,3 px | 0 px | 544 × 44 px | 16 px | 44 / 44 px | Activo · Sin límite · Configurado |
| 1100 px | 728 × 518,3 px | 0 px | 694 × 37,6 px | 16 px | 37,2 / 18,2 px | Activo · Sin límite · Configurado |

No hay desbordamiento horizontal en ninguno de los tres anchos: el `scrollWidth` de la página coincide con el ancho de la ventana y la tarjeta no tiene desbordamiento interno (`scrollWidth == clientWidth`). El campo de contraseña es `type="password"`, `autocomplete="new-password"`, `maxlength="500"`, con placeholder **Dejar vacío para conservar**, ayuda visible y `aria-describedby="asistente-api-key-ayuda"`. El secreto de prueba no aparece en el HTML de la tarjeta en ninguno de los anchos. El aviso de `VIE_CREDENTIALS_KEY` no se muestra en este escenario porque la variable estaba definida; su render con la variable ausente se cubre en `tests/test_asistente_soporte.py`.

`medidas.json` registra `metadata` (fecha con zona horaria, commit, rama, página y navegador), un bloque `comun` con chips, atributos del campo, textos de botones y banderas que no cambian por ancho, y en `resultados` solo las medidas por ancho. Usa nombres en español snake_case sin sufijo de unidad y agrupa los atributos DOM como texto en `comun.campo_clave.atributos` (`maxlength` como `"500"`). El campo vuelve vacío tras la recarga; el chip **Configurado** confirma la clave persistida y `secreto_en_html: false` comprueba que no se filtra. A 1100 px los controles bajan de 44 px porque los estilos de punteros finos aplican los objetivos táctiles de 44 px solo a viewport táctil, el mismo patrón documentado en `docs/qa/campos-configuracion-245/medidas.json`. El botón **Eliminar clave guardada** usa `button.small` (enlace subrayado) y mide 18,2 px de alto en escritorio; en móvil la regla táctil lo lleva a 44 px.

## Capturas

- [`panel-390.png`](panel-390.png)
- [`panel-610.png`](panel-610.png)
- [`panel-1100.png`](panel-1100.png)

## Límites

- Las capturas cubren el estado con clave guardada, en español y con `VIE_CREDENTIALS_KEY` definida. Los estados sin clave, en inglés, con `VIE_CREDENTIALS_KEY` ausente, eliminar clave y los errores de validación se cubren con pruebas automáticas, no con capturas.
- La clave usada en el escenario es ficticia; no se llamó a OpenCode Go ni a la wiki remota.
