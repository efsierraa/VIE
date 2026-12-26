# QA visual y funcional — Modo developer de captura IA

- Fecha: 2026-12-26.
- Rama: `efsierraa/modo-developer-ia` (base `origin/main` `2df36017`).
- Entorno: Chrome headless por CDP sobre SQLite aislado en
  `ignored/qa_modo_developer/vie-qa.db`, servidor local `http://127.0.0.1:8798`.
- Datos sintéticos: organización `Organización QA`, conjunto `qadev`, cuentas
  `guarda_qa` (rol guarda con `developer_mode=true`), `admin_qa` y `jefe_qa`
  (superadmin). Sin producción, secretos ni PII real.
- Variables del servidor: `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_RATE_LIMIT=0`,
  `VIE_DEVELOPER_MATERIAL_DIR=ignored/qa_modo_developer/material`,
  `VIE_DEVELOPER_EMAIL=soporte@vie-app.co` y claves de prueba.
- Cámara: dispositivo falso de Chrome (`--use-fake-device-for-media-stream`,
  `--use-fake-ui-for-media-stream`), grabación WebM con `MediaRecorder` real de
  2,2 s; no se probó una cámara física ni Safari/iOS en este equipo.
- Medidas completas: [`medidas.json`](medidas.json).

## Capturas

| Archivo | Vista | Qué demuestra |
|---|---|---|
| `escritorio-1280-inicial.png` | `/developer`, 1280×900 | Tres pasos visibles (`1. Grabar`, `2. Revisar y editar`, `3. Etiquetar y confirmar`), aviso de privacidad y consentimiento |
| `escritorio-1280-revision.png` | `/developer`, 1280×900 | Preview reproducible, tramo no destructivo con sliders y tiempos, logs plegables, etiqueta y confirmación |
| `escritorio-1280-etiquetada.png` | `/developer`, 1280×900 | Etiqueta válida, notas, confianza y botones habilitados tras marcar la confirmación |
| `escritorio-1280-guardada.png` | `/developer`, 1280×900 | Captura guardada en la lista con estado de etiqueta y envío, y acción de reenvío |
| `movil-390-revision.png` | `/developer`, 390×844 | Revisión, tramo, etiqueta, confirmación y tabla sin desborde horizontal |
| `movil-320-revision.png` | `/developer`, 320×720 | Los tres pasos y el tramo a 320 px sin desborde |
| `escritorio-1280-plataforma-developer.png` | `/plataforma#modo-developer`, 1280×900 | Tarjeta de superadmin con carpeta editable, alta por usuario+código y cuenta habilitada |
| `movil-390-plataforma-developer.png` | `/plataforma#modo-developer`, 390×844 | Tarjeta de plataforma en móvil sin desborde |

## Resultados

- **Flujo de captura:** consentimiento + abrir cámara + grabar 2,2 s + detener;
  el preview muestra un `blob:` local y el tramo queda en `0,0 s – 2,2 s` antes de
  mover los sliders a `0,4 s – 1,7 s` (el video original se conserva como rango no
  destructivo). El texto de estado informa «Se conserva el video original completo».
- **Etiqueta y calidad:** la etiqueta `JTC000282490061`, notas y confianza alta se
  guardaron; la confirmación explícita es obligatoria para habilitar los botones de
  guardado. La tabla muestra «Pendiente de confirmación» y «No enviada», como exige
  el TBD de confirmación agéntica.
- **Logs:** el resumen plegable de logs registró 3–6 eventos del lector; la consola
  del navegador no tuvo errores.
- **Layout:** `scrollWidth == clientWidth` en 1280, 390 y 320 para `/developer`, y en
  1280 y 390 para `/plataforma`; los tres pasos quedan visibles en móvil.
- **Consola:** 0 errores de consola, 0 excepciones y 0 entradas de error de red en
  toda la sesión (`errores_consola: []` en `medidas.json`).
- **Plataforma:** la tarjeta `#modo-developer` lista `guarda_qa`, muestra la carpeta
  editable y la cuenta habilitada; la apertura por hash/JS y la vista móvil no
  desbordan.

## Límites de esta QA

- La cámara es falsa y el video no contiene una guía Code128 real; la lectura del
  restaurador y el consenso se cubren con las pruebas automatizadas y la QA del
  lector. La sesión sí ejecuta `EscaneoBarras.crearLector`, carga
  `RestauracionBarras` y emite eventos de modelos/restauración.
- No se probó Safari/iOS ni una cámara física; el flujo no recodifica el video y
  guarda el original con rango, por lo que no depende de `canvas.captureStream`.
- El envío real por SMTP se cubre con adaptador falso en
  `tests/test_modo_developer.py`; en esta QA local no se configuró SMTP.
