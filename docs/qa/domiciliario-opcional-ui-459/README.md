# QA visual: campos opcionales para Domiciliario o mensajero (issue #459)

Verificación de la UI de `/residente` al elegir el rol **Domiciliario o mensajero**:
marca visible **Opcional** en Celular y Correo, ayuda contextual por rol, aviso de
contacto opcional, región viva y sincronización de **Corregir contacto** según el rol
guardado de la visita.

## Entorno

- Rama `feat/domiciliario-opcional-ui-459`, servidor local aislado con
  `.venv/Scripts/python.exe tests/e2e/fixture_server.py --port 8123`.
- Base SQLite temporal bajo `ignored/` creada y borrada por el fixture; variables de
  notificaciones vacías, sin `.env`, sin secretos de producción y sin correo/WhatsApp
  reales. Cuenta sintética `e2e_residente` del conjunto `e2e`.
- Chromium headless de omp (`browser.open`), DPR 1. Escritorio a 1280×900 y móvil a
  390×844. Sin lector de pantalla real disponible: la semántica se verificó con
  `ariaSnapshot` de Chromium y con el texto de la región viva.
- Datos de prueba creados por la interfaz: visita de `Mateo Domicilios` con rol
  Domiciliario o mensajero sin contacto; visita de `Ana Invitada` con rol Visitante y
  correo `ana@example.com`.

## Capturas

| Archivo | Vista |
|---|---|
| [`residente-nueva-visita-escritorio-es.png`](residente-nueva-visita-escritorio-es.png) | `/residente` a 1280 px, rol Domiciliario o mensajero seleccionado, aviso visible y marcas Opcional en Celular y Correo. |
| [`residente-nueva-visita-escritorio-en.png`](residente-nueva-visita-escritorio-en.png) | La misma pantalla en inglés (`en-US`). |
| [`residente-nueva-visita-escritorio-pt.png`](residente-nueva-visita-escritorio-pt.png) | La misma pantalla en portugués (`pt-BR`). |
| [`residente-nueva-visita-escritorio-fr.png`](residente-nueva-visita-escritorio-fr.png) | La misma pantalla en francés (`fr-CA`). |
| [`residente-nueva-visita-movil-es.png`](residente-nueva-visita-movil-es.png) | `/residente` a 390 px con el formulario, el aviso y las marcas Opcional. |
| [`residente-corregir-contacto-movil-es.png`](residente-corregir-contacto-movil-es.png) | Tarjeta del pase de domiciliario a 390 px con **Corregir contacto** abierto: ayuda visible, marcas Opcional y campos vacíos permitidos. |
| [`residente-corregir-contacto-escritorio-es.png`](residente-corregir-contacto-escritorio-es.png) | La misma sección **Corregir contacto** en escritorio. |

Las capturas de wiki se actualizaron en `docs/wiki/residente-{es,en,pt,fr}.webp`
(1280×900), enlazadas desde `docs/wiki/residente*.md` y `docs/wiki/visitas*.md`.

## Resultado funcional

1. **Nueva visita, rol Domiciliario o mensajero.** Al elegir el rol, el aviso
   `#residente-domiciliario-ayuda` aparece como bloque visible; Celular y Correo
   muestran la marca «Opcional»; las ayudas cambian a «Puedes dejarlo vacío…»; la
   vigencia se sugiere en `2` horas si no se había modificado manualmente; la región
   viva `#residente-rol-estado` anuncia «Domiciliario o mensajero: el celular y el
   correo son opcionales.».
2. **Cambio a Visitante.** Las marcas Opcional se ocultan, el aviso desaparece, las
   ayudas vuelven a «Indica al menos un contacto…» y la región viva anuncia «Se
   necesita al menos un contacto: celular o correo.».
3. **Crear pase de domiciliario sin contacto.** El alta se guarda sin celular ni
   correo; la tarjeta muestra el pase con su código y el aviso de correo
   `sin contacto`. El formulario se reinicia a Visitante con marcas ocultas, región
   viva limpia y vigencia por defecto `12` horas.
4. **Corregir contacto según el rol guardado.** Al reabrir el pase de `Mateo`
  (domiciliario), el formulario muestra la ayuda «Para domiciliarios el celular y el
  correo son opcionales.», marcas Opcional y `2` campos; al guardar un correo
   (`mateo@example.com`) responde «Visita actualizada» y conserva el estado de
   domiciliario. Al reabrir el pase de `Ana` (visitante) muestra «Indica al menos un
   celular móvil con WhatsApp o un correo.» y `0` marcas; al alternar entre ambos pases
   el estado cambia correctamente en cada apertura, sin cruzar el rol de un pase con
   otro.
5. **Otros roles y portería.** La validación de `exigirContactoVisita` y del backend
   se conserva: un rol distinto de domiciliario sigue requiriendo al menos un
   contacto; la excepción no se extendió a `POST /api/visits/manual` ni a la edición
   manual. Las pruebas de `tests/js/descarga_pase.test.js` y
   `tests/test_descarga_pase_visita.py` cubren esas reglas.

## Accesibilidad y layout

- `ariaSnapshot` de Chromium en el formulario: los campos se anuncian como
  `Celular (WhatsApp)` y `Correo del visitante`; la marca visual Opcional queda con
  `aria-hidden="true"` y la ayuda vive fuera del `<label>` referenciada por
  `aria-describedby`. La ayuda dinámica no contamina el nombre accesible. Tanto en
  **Nueva visita** como en **Corregir contacto**, el `aria-describedby` de cada campo
  apunta a la variante visible de la ayuda y no al contenedor con las dos versiones
  (`residente-celular-ayuda-*`, `residente-email-ayuda-*`,
  `visit-contacto-ayuda-domiciliario` o `visit-contacto-ayuda-otro`).
- La región `#residente-rol-estado` tiene `role="status"`, `aria-live="polite"` y
  `aria-atomic="true"`; se anuncia solo en el evento `change` del usuario y se limpia
  en la carga inicial y al reiniciar el formulario tras crear el pase.
- **Móvil 390 px:** documento 390/390 px (`overflow: false`); selector y campos de
  324×44 px; botón **Generar código** de 44 px de alto; marcas Opcional de unos
  63×20 px. **Escritorio 1280 px:** documento 1280/1280 px (`overflow: false`).
- **Idiomas:** se verificó `es` (`<html lang="es">`), `en` (`en-US`), `pt` (`pt-BR`) y
  `fr` (`fr-CA`); las ayudas y marcas salen traducidas y sin desbordamiento.
- Límite: no hubo lector de pantalla real (NVDA/VoiceOver) en este entorno; la
  comprobación fue con el árbol de accesibilidad de Chromium y las regiones vivas
  declaradas.

## Revisión de UI/UX y seguridad

- Worker UI/UX (`UiUxReview459`): **APROBADO**, sin defectos P1/P2. Señaló como P3 que
  **Corregir contacto** reutilizaba el texto de alta («al guardar puedes descargar la
  imagen…»), poco preciso en esa tarjeta; se corrigió con la clave propia
  `residente.domiciliario_contacto_correccion_ayuda` («Para domiciliarios el celular y el
  correo son opcionales.») en los cuatro idiomas. El otro P3 (la regla «Indica al menos un
  contacto…» repetida en las ayudas de Celular y Correo para roles no domiciliario) se
  conserva a propósito para que cada campo tenga su regla de grupo como descripción.
- Revisión de seguridad en modo diff (`SecurityReview459`): **0 hallazgos confirmados**;
  sin `innerHTML`, sin PII nueva en atributos/región viva, y el servidor sigue usando
  `visit.visitor_role` en el `PATCH`.

## Pruebas ejecutadas

```powershell
bun run precommit
.venv\Scripts\python.exe -m pytest tests/test_descarga_pase_visita.py tests/test_roles_visitante.py tests/test_sintaxis_js.py tests/test_wiki.py tests/test_idiomas.py -q -k "not claves_usadas_existen_en_todos_los_catalogos"
.venv\Scripts\python.exe -m pytest tests/test_celular.py tests/test_paises.py -q
.venv\Scripts\python.exe -m pytest tests/test_idiomas.py::test_claves_usadas_existen_en_todos_los_catalogos -q
E2E_TELEMETRY_DISABLED=1 PYTHON=.venv/Scripts/python.exe bun run test:e2e
.venv\Scripts\python.exe -m pytest -q --durations=20 --durations-min=0.5
```

- **Bun:** en el worktree limpio de la PR, `bun run precommit` pasó (`fmt:check` 55
  archivos, `lint`, `check` y `bun test` 13/13). `tests/e2e/vie.e2e.ts` añade la
  cobertura de los campos opcionales, la alternancia de rol, la limpieza del anuncio
  tras crear el pase, la reapertura de pases de distinto rol en **Corregir contacto** y
  el `aria-describedby` activo de cada campo.
- **Pytest focalizado:** en el worktree limpio,
  `test_descarga_pase_visita.py`, `test_roles_visitante.py`, `test_sintaxis_js.py`,
  `test_wiki.py`, `test_idiomas.py`, `test_celular.py` y `test_paises.py` → **183 passed**
  (incluye la actualización de las dos aserciones que exigían el texto anterior de la
  ayuda del celular).
- **E2E:** `E2E_TELEMETRY_DISABLED=1 bun run test:e2e` → **6/6 pruebas en verde**,
  incluidas las 5 de `tests/e2e/vie.e2e.ts` (alta, alternancia, corrección y reapertura
  de pases de distinto rol) y el test de developer.
- **Idiomas:** la paridad, los marcadores y las claves usadas de los cuatro catálogos
  pasan en el worktree limpio; en el árbol compartido con cambios ajenos sin confirmar
  (`error.busqueda_larga` en `app/routers/api.py`) esa prueba falla por esos cambios,
  que no forman parte de esta PR.
- **Suite completa (línea base y final):** 1560 passed y 9 failed en 186.44 s (`9`
  incluía 2 aserciones propias ya corregidas) → **1562 passed y 7 failed en 190.71 s**.
  Los 7 fallos restantes son ajenos a esta PR: 2 de `test_estadisticas_click_373.py` y 4
  de `test_plataforma_escala.py` por los cambios de plataforma en curso
  (`app.paises.paises_opciones`, combobox y búsqueda remota), y 1 de `test_estaticos.py`
  por el CRLF local de `jsQR.js` ya documentado en la PR anterior. No se aplicó ningún
  cambio de optimización: el top 20 son el modelo de restauración (`10.88 s`), los
  subprocesos git de `test_wiki.py` (`4.28 s–1.47 s`) y el lector CTC (`2.38 s`); la
  presente PR no añade pruebas `pytest` propias y no hay una mejora segura dentro de su
  alcance.
