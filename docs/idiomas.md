# Idiomas de la interfaz

VIE se sirve en español (`es`), inglés de Estados Unidos (`en`, locale `en-US`), portugués
de Brasil (`pt`) y francés de Canadá (`fr`, locale `fr-CA`). El español es **español neutral de Latinoamérica (LATAM)**, no español de España, y es el idioma por defecto cuando no hay preferencia guardada o la cookie tiene un valor no soportado. La preferencia se aplica a plantillas, mensajes de JavaScript, errores visibles de la API, etiquetas de exportación y la documentación de usuario.

## Arquitectura

```mermaid
flowchart LR
  N[Navegador] -->|cookie vie_idioma| M[Middleware idioma_activo]
  M --> C[ContextVar del request]
  C --> J[Plantillas Jinja: t]
  C --> P[Python: i18n.t y traducir_detalle]
  N -->|GET /i18n/idioma.js| S[window.t del navegador]
  J --> B[(app/i18n/es.json, en.json, pt.json y fr.json)]
  P --> B
  S --> B
```

- `app/i18n.py` carga los catálogos JSON, valida su paridad y mantiene el idioma activo en
  un `ContextVar` durante cada request.
- `app/main.py` registra el middleware `idioma_activo`, que lee la cookie `vie_idioma` y
  expone `t` a las plantillas.
- El selector de idioma vive en la cabecera de `app/templates/base.html` como un grupo
  segmentado de cuatro botones (`ES`, `EN`, `PT` y `FR`) con banderas locales de
  `app/static/` (`bandera-es.svg`, bandera híbrida en diagonal de Colombia y México para el
  español neutral LATAM, no la de España; `bandera-us.svg` para inglés de Estados Unidos;
  `bandera-br.svg` para portugués de Brasil; y `bandera-ca.svg` para francés de Canadá) y el
  nombre accesible localizado con el nombre completo del idioma en el idioma activo (con
  la interfaz en español: «Español (Latinoamérica)», «Inglés (Estados Unidos)»,
  «Portugués (Brasil)» y «Francés (Canadá)»; en inglés: «Spanish (Latin America)»,
  «English (United States)», «Portuguese (Brazil)» y «French (Canada)»). El grupo lleva
  `aria-label` y `title` con
  `idioma.etiqueta` («Idioma»/«Language»/«Langue») como pista visual. Cada botón envía
  `POST /idioma` con el idioma elegido y el campo oculto `siguiente`. El idioma activo lleva
  `aria-current="true"` y es el único con ese estado; los botones no usan `aria-pressed`
  porque envían el formulario y recargan la página, ni un `radiogroup` porque exige
  flechas. El botón activo sigue habilitado para conservar el foco y el anuncio del estado.
  El español usa `bandera-es.svg`; `bandera-co.svg` se conserva para Colombia como país en
  el pie de página y en `/acerca`, y las banderas de los demás idiomas no cambian.
- `/idioma` guarda la cookie `vie_idioma` durante un año (`path=/`, `SameSite=Lax`,
  `Secure` cuando `VIE_COOKIE_SECURE=1`) y redirige a la ruta de retorno. Solo acepta
  valores de `IDIOMAS`; cualquier otro valor cae al idioma por defecto.
- `<html lang="...">` usa el idioma activo del request: `es`, `en-US`, `pt-BR` o `fr-CA`
  (los códigos de catálogo y cookie son `es`, `en`, `pt` y `fr`; `LANG_HTML` los declara
  como `es`, `en-US`, `pt-BR` y `fr-CA`). En el JavaScript, `window.t` se alimenta del
  script same-origin `/i18n/<idioma>.js`, generado por `catalogo_js`.
- `app/static/js/i18n_base.js` mapea el código de catálogo al locale BCP-47 para
  `Intl.NumberFormat` y `Intl.DateTimeFormat`: `es` → `es-CO`, `en` → `en-US`, `pt` →
  `pt-BR` y `fr` → `fr-CA`. Los formatos de número, fecha y moneda y el idioma de la
  entrada por voz usan `window.localeDeIdioma`.
- `SEPARADORES_MILES` en `app/i18n.py` coincide con `Intl.NumberFormat`: el español y el
  portugués usan `.`, el inglés usa `,` y el francés de Canadá usa el espacio duro
  (`U+00A0`), que es el separador de miles que produce `Intl.NumberFormat("fr-CA")`.
- `app/static/js/asistente_handoff.js` reconoce `pt`, `en` y `fr` al normalizar el idioma
  del payload y devuelve el nombre localizado del idioma (`idioma.nombre.<codigo>`).

## Idioma de los avisos y las invitaciones

Los correos y mensajes de WhatsApp de `app/recordatorios.py` y `app/invitaciones.py` usan
las mismas claves de `app/i18n/*.json` que la interfaz, con estas reglas:

```mermaid
flowchart LR
  A[Aviso de paquete o invitación] --> B{¿El destinatario tiene cuenta con idioma guardado?}
  B -->|sí| C[users.idioma]
  B -->|no| D{¿Hay petición o contexto activo?}
  D -->|sí| E[Idioma del request]
  D -->|no| F[Español]
```

- Un residente con cuenta usa `users.idioma`. La columna es nullable: las cuentas
  existentes o que nunca eligieron idioma quedan en NULL y no tienen preferencia guardada.
- `POST /idioma` guarda la cookie `vie_idioma` y, si hay sesión válida, también actualiza
  `users.idioma` con el valor normalizado. Sin sesión, solo cambia la cookie.
- Un aviso de un destinatario sin cuenta (por ejemplo, un paquete de tercero) no tiene
  preferencia propia: usa el idioma del request o contexto que lo origina y, si no hay,
  español.
- Los barridos en segundo plano (`enviar_recordatorios`) no tienen request activo: usan
  `users.idioma` y, si está en NULL, español. El idioma se resuelve una vez por
  destinatario y se pasa explícito a las funciones de construcción.
- Una invitación usa `users.idioma` de la cuenta invitada y, si está en NULL, el idioma
  del request de quien la envía; si tampoco hay, español.
- `HORAS_INVITACION` se interpola en la clave `invitacion.aviso_horas`, y las variables
  posicionales de WhatsApp (`{{2}}` de paquetes y `{{5}}` de invitación) llevan el texto
  ya traducido; el orden de variables no cambia.
- La migración de arranque `_agregar_idioma_usuario` en `app/main.py` agrega
  `users.idioma VARCHAR(5)` nullable si falta, es idempotente en SQLite y PostgreSQL y no
  toca filas existentes.

## Textos y claves

Los textos viven en `app/i18n/es.json`, `app/i18n/en.json`, `app/i18n/pt.json` y
`app/i18n/fr.json`. Las claves son planas, estables y compartidas por plantillas, Python y
JavaScript. Un texto nuevo no se escribe directamente en una plantilla o en un archivo
JavaScript: se agrega a todos los catálogos de idiomas disponibles y se referencia con una
clave.

| Destino | Forma de uso |
|---|---|
| Plantilla Jinja | `{{ t('clave') }}` o `{{ t('clave', nombre=valor) }}` |
| Python de request | `i18n.t('clave', nombre=valor)` o `i18n.tr(request, 'clave')` |
| JavaScript | `window.t("clave", {nombre: valor})` |

Los textos pueden incluir marcadores con llaves, por ejemplo `{nombre}`. El conjunto de
marcadores debe ser igual en todos los idiomas; `validar_catalogos` falla si una clave
existe en un idioma y falta en otro, si un valor está vacío o si los marcadores no
coinciden.

Los errores de dominio usan claves del catálogo (`DocumentoInvalido`, `ContactoInvalido`,
`UsuarioInvalido` y los `HTTPException` nuevos). Algunos mensajes históricos de la API
siguen escritos en español dentro de `app/routers/api.py`; `traducir_detalle` los traduce
cuando su texto coincide exactamente con un valor del catálogo español. Para código nuevo
se usa la clave directamente.

Los macros importados que llaman `t()` necesitan `with context` en el
`{% from ... import ... with context %}`; si falta, Jinja marca `t` como indefinido.

## Cómo agregar o cambiar un texto

1. Agrega o edita la clave en `app/i18n/es.json`, `app/i18n/en.json`, `app/i18n/pt.json`
   y `app/i18n/fr.json` en el mismo cambio. Conserva los marcadores `{...}` idénticos en
   todos los valores.
2. Usa la clave en la plantilla (`{{ t('...') }}`), en Python (`i18n.t('...')`) o en
   JavaScript (`window.t("...")`).
3. Si el texto aparece en una exportación de Excel, usa una clave `export.*` y `i18n.t`
   en `app/routers/web.py`.
4. Ejecuta las pruebas: `tests/test_idiomas.py` valida la paridad y el uso de la cookie, y
   las pruebas de la pantalla confirman que el texto sigue apareciendo.

## Cómo agregar un idioma

1. Agrega el código a `IDIOMAS` en `app/i18n.py`, sus claves `idioma.nombre.<codigo>` en
   todos los catálogos con el nombre del idioma y su variante, su bandera local en
   `app/static/` registrada en `BANDERAS_IDIOMA`, su valor en `LANG_HTML` y su separador de
   miles en `SEPARADORES_MILES`; la sigla visible del botón se forma con el código en
   mayúsculas, así que el código debe ser de dos letras. Si la variante es neutral o
   compartida por varios países, documenta la referencia visual elegida (para `es` es la
   bandera híbrida de Colombia y México, `bandera-es.svg`, nunca la de España;
   `bandera-co.svg` queda para Colombia como país en el pie y en `/acerca`). Si la variante
   corresponde a un país, usa su bandera (para `en` es la de Estados Unidos y para `fr` la
   de Canadá) y declara su locale en `LANG_HTML` (`en-US`, `fr-CA`).
2. Crea `app/i18n/<codigo>.json` con todas las claves de `es.json` y sus marcadores
   correspondientes.
3. Agrega el locale BCP-47 en `LOCALES` de `app/static/js/i18n_base.js` y revisa
   `app/static/js/asistente_handoff.js` y cualquier JS que reconozca códigos de idioma.
   Agrega o revisa las páginas de wiki del idioma en `app/asistente_soporte.py`
   (`idioma_de_pagina`), las palabras vacías del nuevo idioma en `_PALABRAS_VACIAS` y el
   slug de Paquetes en `WIKI_PAGINA_PAQUETES` (`app/routers/web.py`).
4. Agrega la documentación de usuario y sus enlaces de idioma en `README.*.md`, `docs/wiki/`
   y las guías de `docs/` (ver secciones siguientes).
5. Ejecuta `tests/test_idiomas.py`, `tests/test_wiki.py`,
   `tests/test_asistente_soporte.py` y revisa las pantallas principales en ese idioma; el
   selector, la cookie, `<html lang>` y `/i18n/<codigo>.js` usan la lista de idiomas sin
   cambios adicionales.
6. Revisa que los textos largos no rompan la cabecera, los botones ni las tablas en móvil
   y escritorio. El selector de cuatro botones debe caber sin desbordar ni tapar el resto
   de la cabecera en 320 px de ancho.

La interfaz conserva la preferencia en la cookie `vie_idioma`; no hay variables de
entorno nuevas. Los avisos de paquetes y las invitaciones usan además la columna nullable
`users.idioma` con la migración de arranque descrita arriba.

## Alcance

La traducción cubre la interfaz web, los mensajes visibles de JavaScript, los errores que
la API devuelve a la interfaz, las etiquetas de las exportaciones y los cuerpos de correo y
WhatsApp que se envían desde `app/recordatorios.py` y `app/invitaciones.py`. Esos cuerpos no
usan la cookie de idioma: se resuelven con el idioma de la cuenta o del contexto descrito
arriba. Los textos de auditoría guardados en la base se conservan como datos históricos.

## Documentación de usuario en todos los idiomas

La regla también cubre la documentación dirigida a usuarios y operación. Todo cambio de
flujo, estado, requisito, pantalla, mensaje visible o procedimiento de soporte actualiza
en la misma PR todas las versiones disponibles: español, inglés de Estados Unidos,
portugués de Brasil y francés de Canadá. El agente de soporte (#212) lee la wiki publicada,
prefiere las páginas `*-fr.md`, `*-en.md` o `*-pt.md` según el idioma activo del usuario y
debe conservar la paridad cuando cambie un procedimiento de soporte.

### Lo que está en español, inglés, portugués y francés

| Documento | Español | English | Português | Français |
|---|---|---|---|---|
| README del proyecto | `README.md` | `README.en.md` | `README.pt.md` | `README.fr.md` |
| Portada de la wiki | `docs/wiki/Home.md` | `docs/wiki/Home-en.md` | `docs/wiki/Home-pt.md` | `docs/wiki/Home-fr.md` |
| Páginas de la wiki por rol y módulo | `docs/wiki/<pagina>.md` | `docs/wiki/<pagina>-en.md` | `docs/wiki/<pagina>-pt.md` | `docs/wiki/<pagina>-fr.md` |
| Capturas de ejemplo de la wiki | `docs/wiki/<captura>-es.webp` | `docs/wiki/<captura>-en.webp` | `docs/wiki/<captura>-pt.webp` | `docs/wiki/<captura>-fr.webp` |
| 2FA de administración y plataforma | `docs/2fa-admin.md` | `docs/2fa-admin-en.md` | `docs/2fa-admin-pt.md` | `docs/2fa-admin-fr.md` |
| Sesión única por cuenta | `docs/sesion-unica.md` | `docs/sesion-unica-en.md` | `docs/sesion-unica-pt.md` | `docs/sesion-unica-fr.md` |
| Confirmación de paquetes | `docs/paquetes-confirmacion.md` | `docs/paquetes-confirmacion-en.md` | `docs/paquetes-confirmacion-pt.md` | `docs/paquetes-confirmacion-fr.md` |
| Centro de disputas (administración) | `docs/centro-disputas-admin.md` | `docs/centro-disputas-admin-en.md` | `docs/centro-disputas-admin-pt.md` | `docs/centro-disputas-admin-fr.md` |
| Piscina | `docs/piscina.md` | `docs/piscina-en.md` | `docs/piscina-pt.md` | `docs/piscina-fr.md` |
| Roles del visitante | `docs/roles-visitante.md` | `docs/roles-visitante-en.md` | `docs/roles-visitante-pt.md` | `docs/roles-visitante-fr.md` |
| Códigos generados | `docs/codigos-generados.md` | `docs/codigos-generados-en.md` | `docs/codigos-generados-pt.md` | `docs/codigos-generados-fr.md` |
| Configuración de cámara | `docs/configuracion-camara.md` | `docs/configuracion-camara-en.md` | `docs/configuracion-camara-pt.md` | `docs/configuracion-camara-fr.md` |
| Configuración de torre y etiquetas por conjunto | `docs/configuracion-conjunto.md` | `docs/configuracion-conjunto-en.md` | `docs/configuracion-conjunto-pt.md` | `docs/configuracion-conjunto-fr.md` |
| Documentos de identidad | `docs/documentos-identidad.md` | `docs/documentos-identidad-en.md` | `docs/documentos-identidad-pt.md` | `docs/documentos-identidad-fr.md` |
| Países y reglas locales | `docs/paises.md` | `docs/paises-en.md` | `docs/paises-pt.md` | `docs/paises-fr.md` |
| Entrega verificada por QR | `docs/entrega-qr.md` | `docs/entrega-qr-en.md` | `docs/entrega-qr-pt.md` | `docs/entrega-qr-fr.md` |
| Soporte | `docs/soporte.md` | `docs/soporte-en.md` | `docs/soporte-pt.md` | `docs/soporte-fr.md` |
| Contingencia de paquetes por CSV | `docs/contingencia-paquetes-csv.md` | `docs/contingencia-paquetes-csv-en.md` | `docs/contingencia-paquetes-csv-pt.md` | `docs/contingencia-paquetes-csv-fr.md` |
| Asistente de soporte (wiki) | `docs/wiki/asistente-de-soporte.md` | `docs/wiki/asistente-de-soporte-en.md` | `docs/wiki/asistente-de-soporte-pt.md` | `docs/wiki/asistente-de-soporte-fr.md` |
| Política de PII | `docs/pii.md` | `docs/pii-en.md` | `docs/pii-pt.md` | `docs/pii-fr.md` |

Las páginas de usuario de la wiki llevan un enlace de idioma en la primera línea y enlazan
las cuatro versiones: la página base en español, `<pagina>-en`, `<pagina>-pt` y
`<pagina>-fr`. `_Sidebar.md` es global y enlaza cada página de usuario en español, inglés,
portugués y francés. En las guías de `docs/`, los archivos español, inglés, portugués y
francés se enlazan entre sí en la línea de idioma. Las páginas de la wiki en inglés,
portugués y francés enlazan la guía en su idioma cuando existe; si la guía queda fuera del
alcance traducido, enlazan el documento en español como detalle técnico.

`docs/configuracion-conjunto.md` es una guía de administración con versiones en español,
inglés, portugués y francés; las páginas de la wiki en cada idioma enlazan la versión que
corresponde.

### Lo que queda fuera inicialmente

La documentación interna de desarrollo, seguridad, SOC 2, runbooks, QA, experimentos y
configuración técnica detallada de proveedores sigue solo en español, salvo las
excepciones bilingües indicadas. Son documentos de trabajo técnico, no guías de usuario:

- `docs/idiomas.md`, `docs/wiki-publicacion.md` y `docs/asistente-soporte.md` (guía técnica
  interna del asistente; la página de usuario sí mantiene los cuatro idiomas y
  `docs/asistente-soporte-en.md` se mantiene como guía técnica en inglés);
- `docs/modo-asamblea.md` y `docs/modo-asamblea-en.md`: protocolo interno bilingüe
  español-inglés por decisión del propio protocolo; no se traduce al portugués ni al
  francés;
- `docs/experimentos-*.md`, `docs/restauracion-barras.md`, `docs/escaneo-barras.md`,
  `docs/zoom-camara.md`;
- `docs/integraciones.md`, `docs/suscripciones.md` y `docs/whatsapp-twilio.md`
  (detalle técnico y de proveedores);
- `docs/estadisticas-web.md` (guía técnica de operador para `VIE_GEOIP_DB`, retención
  y API; la wiki y los README sí se traducen en los cuatro idiomas);
- `docs/modo-developer.md` (guía técnica interna del modo developer de captura IA; la
  sección de plataforma de la wiki y los README sí se traducen en los cuatro idiomas);
- `docs/dependabot-auto-merge.md`, `docs/runbook-respaldos.md`, `docs/respaldos-evidencia.md`,
  `docs/modern-web-guidance.md`, `docs/e2e.md`, `docs/security-audit.md`, `docs/soc2/`,
  `docs/qa/` y `docs/evidencia/`.

Si alguno de esos documentos pasa a ser guía de usuario o cambia el alcance de soporte, se
agrega a la tabla anterior con sus versiones `-en.md`, `-pt.md` y `-fr.md` y sus enlaces de
idioma. El cuerpo de la PR debe decir qué documento quedó fuera y por qué.

### Cómo mantener la paridad

1. Edita los cuatro idiomas en la misma PR:
   `README.md`/`README.en.md`/`README.pt.md`/`README.fr.md`, la página
   `docs/wiki/<pagina>.md`/`<pagina>-en.md`/`<pagina>-pt.md`/`<pagina>-fr.md` o la guía
   `docs/<archivo>.md`/`<archivo>-en.md`/`<archivo>-pt.md`/`<archivo>-fr.md`.
2. Conserva enlaces, cifras, ejemplos, nombres de archivos y comandos idénticos en todos los
   idiomas; traduce solo lo que explica al lector.
3. Deja el enlace de idioma en la línea correspondiente y actualiza
   `docs/wiki/Home-en.md`, `docs/wiki/Home-pt.md`, `docs/wiki/Home-fr.md` y `_Sidebar.md`
   cuando agregues una página de wiki.
4. Ejecuta `tests/test_wiki.py`, que comprueba que cada página requerida tenga sus copias
   `-en.md`, `-pt.md` y `-fr.md`, que los enlaces de idioma apunten a la página correcta,
   que las portadas en inglés, portugués y francés indexen sus páginas y que el README
   enlace sus versiones en los cuatro idiomas.

## Pruebas

`tests/test_idiomas.py` comprueba que:

- cada clave de `es.json` existe en `en.json`, `pt.json` y `fr.json` y viceversa, sin
  valores vacíos y con los mismos marcadores;
- el selector de cabecera muestra una opción por idioma con bandera local, sigla, nombre
  accesible, estado activo `aria-current` y el formulario `POST /idioma` con `siguiente`;
- la cookie `vie_idioma` cambia el idioma de la respuesta, el atributo `<html lang>`
  (`es`, `en-US`, `pt-BR` o `fr-CA`) y el catálogo `/i18n/<idioma>.js`;
- el español es el idioma por defecto cuando no hay cookie o el valor no es válido;
- la bandera `/static/bandera-ca.svg` se sirve y `fr` está en `IDIOMAS`, `LANG_HTML` y
  `SEPARADORES_MILES`, y la bandera `/static/bandera-us.svg` se sirve para inglés con
  `en-US`;
- la bandera híbrida `/static/bandera-es.svg` se sirve para español sin texto ni recursos
  externos, y `bandera-co.svg` sigue en el pie de página y en `/acerca` como bandera de
  Colombia.

`tests/test_wiki.py` comprueba además la paridad de las páginas de usuario de la wiki en
español, inglés, portugués y francés y sus enlaces de idioma, la presencia de
`README.en.md`, `README.pt.md` y `README.fr.md` enlazados desde `README.md` y la de las
guías `-fr.md`.
