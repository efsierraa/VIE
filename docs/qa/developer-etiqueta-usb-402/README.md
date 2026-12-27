# QA visual y funcional — Lector USB en la etiqueta de `/developer`

- Fecha: 2026-12-27.
- Rama: `efsierraa/developer-etiqueta-lector-usb-402` (base `origin/main` `e35086d9`).
- Entorno: Chromium headless sobre SQLite aislado en
  `ignored/qa_developer_etiqueta_usb/vie-qa.db`, servidor local `http://127.0.0.1:8799`.
- Datos sintéticos: organización `Organización QA`, conjunto `qadev`, cuenta
  `guarda_qa` (rol guarda con `developer_mode=true`). Sin producción, secretos ni PII real.
- Variables del servidor: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
  `VIE_DEVELOPER_EMAIL=soporte@vie-app.co` y secreto de prueba.
- Medidas completas: [`medidas.json`](medidas.json).

## Capturas

| Archivo | Vista | Qué demuestra |
|---|---|---|
| `escritorio-1280-etiqueta-usb.png` | `/developer`, 1280×900 | La etiqueta `JTC000282490061` llenada por la ráfaga del lector, el aviso «Etiqueta llenada con el lector USB; puedes corregirla.», el campo enfocado al final, la confirmación sin marcar y los botones de guardado deshabilitados según las reglas existentes |
| `movil-390-etiqueta-usb.png` | `/developer`, 390×844 | El paso **3. Etiquetar y confirmar** con el aviso visible a 390 px sin desborde horizontal |

## Resultados

- **Ráfaga del lector:** con el foco en `BODY` y la etiqueta vacía, una ráfaga de
  `JTC000282490061` seguida de Enter llenó `#developer-etiqueta` con
  `JTC000282490061`, dejó el campo enfocado con selección `[15, 15]`, mostró el aviso
  «Etiqueta llenada con el lector USB o Bluetooth; puedes corregirla.» y mantuvo
  `disabled=false`, `readOnly=false` y la confirmación sin marcar.
- **Edición manual:** tras la lectura, Retroceso y `9` cambiaron el valor a
  `JTC000282490069` sin deshabilitar el campo y ocultaron el aviso del lector.
- **Confirmación:** con la casilla marcada, una nueva lectura que cambió la etiqueta a
  `ABC12345` desmarcó la confirmación y dejó `Guardar captura` deshabilitado.
- **Lectura inválida:** con una etiqueta válida ya cargada, una ráfaga de 41 `A`
  se rechazó sin sobrescribir `JTC000282490061` y mostró «La lectura del lector USB o
  Bluetooth no es una etiqueta válida: usa de 6 a 40 letras, números o guiones. Se
  conserva la etiqueta anterior.».
- **Layout:** `scrollWidth == clientWidth` en escritorio (`1280/1280`) y móvil
  (`390/390`); en móvil el campo mide 324 px y el aviso queda visible.

## Límites de esta QA

- No se probó un lector láser físico: la ráfaga se simuló con eventos de teclado rápidos
  por CDP sobre la página real, que es la señal que produce un lector USB o Bluetooth en
  modo teclado.
- El estado deshabilitado (captura guardada o en envío) y el ciclo `pagehide`/`pageshow`
  se cubren en `tests/test_modo_developer.py` con Node; la QA visual no guardó una captura.
- No se probó Safari, iOS ni Firefox.
