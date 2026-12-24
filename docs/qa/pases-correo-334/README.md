# QA visual: pase de visita por correo y alineación de tarjetas (issue #334)

Revisión local de interfaz en escritorio y móvil sobre la rama `efsierraa/impl-334-ui`
(commits `dae082fd`, `24c50a6b` y `f20de3d7`). Se probaron residente, guarda,
administración y piscina con una base SQLite aislada y SMTP falso local.

## Entorno

- Aplicación: `python -m uvicorn app.main:app --host 127.0.0.1 --port 8010`.
- Base: `ignored/qa-334/qa.db` (`sqlite:///.../ignored/qa-334/qa.db`), creada y
  borrada al terminar. El script de datos también era temporal y no versionado.
- Variables propias de QA: `VIE_DATABASE_URL` a la base temporal, `VIE_SECRET`,
  `VIE_PII_KEY` y `VIE_CREDENTIALS_KEY` con valores de prueba, `VIE_RATE_LIMIT=0`
  para las capturas y `VIE_RATE_LIMIT=1` para comprobar el 429,
  `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`, `VIE_DEV=1`.
  Las variables `VIE_SMTP_*` y `VIE_WHATSAPP_*` quedaron vacías.
- No se leyó `.env`, ningún secreto real ni base de producción. No se envió
  ningún correo real: SMTP apuntó a `127.0.0.1:65534`, un puerto local cerrado,
  y los intentos fallaron de forma controlada en segundo plano.
- Navegador: Chromium headless de omp (`browser.open`), DPR 1. Escritorio a
  1280×900; móvil a 390×844 y 360×800.
- Datos de prueba: una organización, el conjunto `qa334`, cuentas `admin_qa`,
  `guarda_qa`, `residente_qa` y `piscina_qa`, dos visitas de residente (con y sin
  correo), dos ingresos manuales, dos paquetes (tercero con correo y residente),
  un acceso de piscina y una configuración SMTP falsa.
- Comprobaciones adicionales: `python -m pytest tests/test_idiomas.py -q`
  (69 pruebas en verde) y `node --check` sobre los cinco JavaScript modificados
  (`app.js`, `residente.js`, `guarda_ingresos.js`, `guarda_paquetes.js` y
  `admin_historial.js`), todos sin errores de sintaxis.

## Rutas revisadas

- `/login`, `/residente`, `/guarda`, `/guarda/paquetes`, `/admin`, `/admin/historial`
  y `/piscina`.
- Respuestas de `/api/visits`, `/api/visits/{uuid}/pass`,
  `/api/visits/{uuid}/contacto`, `/api/visits/{uuid}/enviar-correo`,
  `/api/packages/{uuid}/pass` y `/api/packages/{uuid}/enviar-correo`.

## Capturas

| Captura | Qué muestra |
|---|---|
| [`residente-formulario-escritorio.png`](residente-formulario-escritorio.png) | Formulario de nueva visita a 1280 px con celular y correo opcionales, ayuda de contacto y rol. |
| [`residente-pase-movil.png`](residente-pase-movil.png) | Tarjeta del pase a 390 px al reabrir una visita desde «Mis visitas»: estado de correo, «Compartir por WhatsApp», «Reenviar por correo», «Descargar código» y «Corregir contacto». |
| [`residente-pase-creado-movil.png`](residente-pase-creado-movil.png) | Resultado inmediato al crear una visita solo con correo: estado `programado` visible y reenvío oculto hasta reabrir el pase. |
| [`residente-corregir-contacto-movil.png`](residente-corregir-contacto-movil.png) | Formulario «Corregir contacto» con el correo precargado; tras guardar muestra «Visita actualizada» y mueve el foco a `#result-aviso`. |
| [`residente-mis-visitas-360.png`](residente-mis-visitas-360.png) | Tabla «Mis visitas» a 360 px: siete columnas dentro de `.table-wrap` con scroll; el documento no desborda. |
| [`guarda-formulario-manual-movil.png`](guarda-formulario-manual-movil.png) | Formulario de ingreso manual a 390 px con evidencia documental, celular y correo opcionales. |
| [`guarda-ingreso-manual-movil.png`](guarda-ingreso-manual-movil.png) | Resultado del ingreso manual propio: estado de correo y dirección del visitante visibles solo en este resultado. |
| [`guarda-pase-activo-escritorio.png`](guarda-pase-activo-escritorio.png) | Tarjeta de pase de visita activa a 1280 px con estado y reenvío. |
| [`guarda-pase-correo-desactivado-escritorio.png`](guarda-pase-correo-desactivado-escritorio.png) | Pase con el canal de correo desactivado en el conjunto: texto de estado y botón de reenvío oculto. |
| [`guarda-pase-correo-sin-configurar-escritorio.png`](guarda-pase-correo-sin-configurar-escritorio.png) | Pase con SMTP sin configurar: texto de estado y botón de reenvío oculto. |
| [`admin-historial-movil.png`](admin-historial-movil.png) | Tabla de ingresos del historial a 390 px: el correo aparece bajo el celular y la tabla queda contenida en `.table-wrap`. |
| [`admin-pase-escritorio.png`](admin-pase-escritorio.png) | Tarjeta compartida de pase de visita a 1280 px con estado y «Reenviar por correo». |
| [`admin-pase-paquete-escritorio.png`](admin-pase-paquete-escritorio.png) | La misma tarjeta compartida para un paquete de tercero con estado y reenvío. |
| [`admin-editar-manual-escritorio.png`](admin-editar-manual-escritorio.png) | Edición manual con correo precargado y su ayuda. |
| [`paquetes-pase-escritorio.png`](paquetes-pase-escritorio.png) | Pase de paquete en `/guarda/paquetes` a 1280 px con estado y reenvío; el guarda no ve la dirección. |
| [`paquetes-pase-movil.png`](paquetes-pase-movil.png) | El mismo pase de paquete a 390 px, con botones apilados de 44 px de alto. |
| [`paquetes-registro-tercero-escritorio.png`](paquetes-registro-tercero-escritorio.png) | Registro de un paquete de tercero con correo: el aviso muestra correo `programado` y WhatsApp `desactivado`, sin romper el texto. |
| [`piscina-regresion-movil.png`](piscina-regresion-movil.png) | `/piscina` a 390 px con un acceso abierto: sin cambios en su plantilla, JS ni flujo. |

## Pasos comprobados

1. **Residente.** Se intentó enviar el formulario sin celular ni correo: el
   navegador mostró «Es obligatorio indicar un celular móvil con WhatsApp o un
   correo para el visitante», no se creó la visita y la vista no se movió al
   resultado. Después se creó una visita solo con correo; el resultado mostró
   `Aviso por correo: programado; se enviará.` y el botón de reenvío quedó
   oculto. Al reabrir el pase desde «Mis visitas», el botón «Reenviar por correo»
   apareció. Se corrigió el correo desde la tarjeta; la respuesta fue
   «Visita actualizada» y el foco quedó en `#result-aviso`.
2. **Guarda.** Se registró un ingreso manual con evidencia documental de prueba,
   celular y correo. El resultado mostró el estado de correo y la dirección del
   visitante; la tarjeta posterior de pase activo mostró solo estado y reenvío.
   La tabla y el HTML de `/guarda` no contuvieron el correo de las visitas de
   residente. El JSON de `/api/visits/{uuid}/pass` para una visita de residente
   devolvió `tiene_email: true` y `aviso: {email: "programado"}`, sin la clave
   `visitor_email` ni la dirección. El JSON de un paquete de tercero tampoco
   expuso `tercero_email`.
3. **Paquetes.** Se registró un paquete de tercero por la interfaz con correo;
   el texto de avisos conservó correo y WhatsApp (`programado` y `desactivado`).
   La tarjeta de pase del paquete mostró estado y reenvío en escritorio y móvil,
   sin dirección en el DOM del guarda.
4. **Administración.** La tabla de ingresos de `/admin/historial` mostró el
   correo bajo el celular. La tarjeta compartida mostró estado y reenvío para
  visitas y paquetes. Al cambiar de un pase con correo a una visita sin correo,
  el botón de reenvío se ocultó; la revisión posterior de OpenCodeReview ajustó
  la tarjeta de administración para mostrar siempre el estado (`sin contacto` en
  ese caso). La edición manual
   abrió con el correo precargado. Las visitas creadas por residente no
   ofrecieron edición para administración.
5. **Estados de canal.** Con `email_habilitado=0` la tarjeta mostró
   «desactivado en el conjunto» y ocultó el botón de reenvío; el
   `POST /api/visits/{uuid}/enviar-correo` respondió 400 con
   «El envío de correo está desactivado en el conjunto». Sin SMTP guardado
   mostró «sin configurar», ocultó el botón y el mismo endpoint respondió 400
   con «El envío de correo no está configurado».
6. **Límite de envío.** Con `VIE_RATE_LIMIT=1`, el primer reenvío respondió 200
   y el segundo inmediato respondió 429 con `Retry-After: 60`; la interfaz
   mostró el alerta traducido «Demasiados intentos; espera unos minutos».
7. **Idiomas.** Se verificó `/guarda` y la tarjeta de pase en `es`, `en`, `pt` y
   `fr` con la cookie `vie_idioma`: `<html lang>` correcto, textos nuevos
   traducidos y ninguna clave cruda visible. `tests/test_idiomas.py` quedó en
   69 pruebas aprobadas.
8. **Piscina.** `git diff origin/main...HEAD -- app/templates/piscina.html
   app/static/js/piscina.js app/routers/web.py` no mostró cambios. La página
   abrió con el acceso abierto, sus formularios y tablas sin desbordamiento
   horizontal del documento a 390 px.

## Medidas de layout y accesibilidad

| Pantalla | Ancho | Resultado |
|---|---|---|
| Formulario de residente | 360 px | Documento 360/360 px; campos de contacto 294×44 px; botones de 44 px de alto. |
| Pase de residente | 360 px | Documento 360/360 px; botones de 44 px de alto; un solo `aria-live` visible (`#result-aviso`). |
| Tabla «Mis visitas» | 360 px | Documento 360/360 px; `.table-wrap` 294 px de ancho visible y 590 px de contenido, con scroll interno; siete columnas. |
| Formulario y pase de guarda | 360 px | Documento 360/360 px; entradas y botones de 44 px; etiquetas asociadas a sus controles. |
| Historial de administración | 390 y 360 px | Documento 390/390 y 360/360 px; `.table-wrap` 324/294 px visibles y 912 px de contenido, con scroll interno; correo bajo celular. |
| Pase de paquete | 390 px | Documento 390/390 px; tarjeta de 358 px; tres botones de 44 px de alto. |
| Piscina | 390 px | Documento 390/390 px. |

Las etiquetas de los campos nuevos y editados contienen su control o lo enlazan
por `for`; los `aria-describedby` apuntan a los textos de ayuda existentes. No
se añadió un segundo `aria-live` dentro de las tarjetas de pase: cada tarjeta
conserva su región `role="status"` y los párrafos de estado no son regiones
vivas. El contraste de campos, botones y textos de ayuda se revisó en las
capturas y no mostró problemas.

## Hallazgos

| Severidad | Hallazgo | Evidencia |
|---|---|---|
| Baja — **Corregido (9ae408b3c3)** | **Ayuda del celular duplicada (corregida).** El texto anterior repetía «debe ser un móvil con WhatsApp» porque la clave ya lo incluía y además interpola `perfil.ayuda_whatsapp`, que en Colombia también dice «debe ser un móvil con WhatsApp». La recaptura posterior al cherry-pick `9ae408b3c3` muestra la ayuda sin repetición en residente, guarda y administración («Opcional si indicas un correo; si lo usas, debe ser un móvil con WhatsApp.» en español); las tres claves ya no repiten el texto en `es`, `en`, `pt` ni `fr` y `tests/test_idiomas.py` quedó en 69 pruebas aprobadas. | `app/i18n/es.json:1095,1107,1255`; `app/i18n/en.json:1095,1107,1255`; `app/i18n/pt.json:643,1139,1953`; `app/i18n/fr.json:1097,1109,1257`; interpolación en `app/templates/residente.html:53`, `app/templates/guarda.html:96` y `app/templates/admin_historial.html:290`; capturas actualizadas [`residente-formulario-escritorio.png`](residente-formulario-escritorio.png), [`guarda-formulario-manual-movil.png`](guarda-formulario-manual-movil.png) y [`admin-editar-manual-escritorio.png`](admin-editar-manual-escritorio.png). |
| Baja | **El reenvío exitoso no confirmaba nada.** Al recibir 200 de `enviar-correo`, la tarjeta volvía a pintar el estado `programado` sin anuncio; el siguiente clic inmediato podía recibir 429. **Corregido en las rondas de OpenCodeReview:** el helper compartido añade «Reenvío solicitado.» y oculta el botón tras aceptar. | `app/static/app.js` (`configurarReenvioPaseCorreo`); `app/static/js/residente.js`; `app/static/js/guarda_ingresos.js`; `app/static/js/guarda_paquetes.js`; `app/static/js/admin_historial.js`. |
| Baja | **«programado; se enviará» puede leerse como promesa de entrega.** El estado real es encolado y el envío SMTP ocurre después; si falla, no hay reintento automático. La frase no dice «enviado», pero tampoco «encolado» ni «no enviado». Se recomienda valorar «encolado; aún no enviado» si se quiere evitar cualquier promesa. | `app/i18n/es.json:1201`, `app/i18n/en.json:1201`, `app/i18n/pt.json:1859` y `app/i18n/fr.json:1203`; capturas [`residente-pase-movil.png`](residente-pase-movil.png) y [`guarda-pase-activo-escritorio.png`](guarda-pase-activo-escritorio.png). |
| Baja | **Sin reenvío inmediato tras crear la visita.** Al crear una visita con correo, la tarjeta muestra el estado `programado` pero oculta «Reenviar por correo» (`puedeReenviar: false`). Solo aparece al reabrir el pase desde «Mis visitas». Si el envío automático falla, la persona no puede reintentarlo en esa misma tarjeta sin recargar o reabrir. Puede ser intencional para evitar el enfriamiento de 60 s, pero conviene confirmarlo. | `app/static/js/residente.js:31-37,169`; captura [`residente-pase-creado-movil.png`](residente-pase-creado-movil.png). |
| Observación preexistente | En `/guarda`, una visita manual activa aparece a la vez en «Visitas activas» y en «Ingresos de hoy», con dos botones «Ver código» para el mismo pase. No proviene de este cambio; se registra por la revisión de controles duplicados. | `app/templates/guarda.html:66,131` (ambos botones ya existían en `origin/main`). |

**Defectos bloqueantes:** ninguno. El primer hallazgo quedó corregido en
`9ae408b3c3`; los tres hallazgos bajos restantes son mejoras de texto o de
retroalimentación y no impiden crear visitas, registrar ingresos, mostrar pases
ni reenviar por correo.

## Confirmación de alcance

Además del cherry-pick solicitado `9ae408b3c3` (solo catálogos
`app/i18n/{es,en,pt,fr}.json`), no se tocó código de producto ni pruebas. No se
leyeron `.env` ni secretos de producción; no se usaron credenciales reales ni se
contactó ningún servicio externo. El servidor local se detuvo al terminar y la
base temporal `ignored/qa-334/qa.db` y los archivos temporales de apoyo se
borraron. Las únicas evidencias versionadas son las capturas y este README
dentro de `docs/qa/pases-correo-334/`.
