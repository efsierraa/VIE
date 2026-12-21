# Idiomas de la interfaz

VIE se sirve en español (`es`) e inglés (`en`). El español es **español neutral de Latinoamérica (LATAM)**, no español de España, y es el idioma por defecto cuando no hay preferencia guardada o la cookie tiene un valor no soportado. La preferencia se aplica a plantillas, mensajes de JavaScript, errores visibles de la API y etiquetas de exportación.

## Arquitectura

```mermaid
flowchart LR
  N[Navegador] -->|cookie vie_idioma| M[Middleware idioma_activo]
  M --> C[ContextVar del request]
  C --> J[Plantillas Jinja: t]
  C --> P[Python: i18n.t y traducir_detalle]
  N -->|GET /i18n/idioma.js| S[window.t del navegador]
  J --> B[(app/i18n/es.json y en.json)]
  P --> B
  S --> B
```

- `app/i18n.py` carga los catálogos JSON, valida su paridad y mantiene el idioma activo en un `ContextVar` durante cada request.
- `app/main.py` registra el middleware `idioma_activo`, que lee la cookie `vie_idioma` y expone `t` a las plantillas.
- El selector de idioma vive en la cabecera de `app/templates/base.html` como un grupo de dos botones (`ES` y `EN`) con banderas locales de `app/static/` (`bandera-co.svg`, bandera de Colombia como referencia visual del español neutral LATAM, no la de España; y `bandera-gb.svg` para inglés) y el nombre accesible localizado con el nombre completo del idioma (por ejemplo «Español (Latinoamérica)» y «Spanish (Latin America)»). El grupo lleva `aria-label` y `title` con `idioma.etiqueta` («Idioma»/«Language») como pista visual. Cada botón envía `POST /idioma` con el idioma elegido y el campo oculto `siguiente`. El idioma activo lleva `aria-current="true"`; no se usa `aria-pressed` porque estos botones envían el formulario y recargan la página. Se distingue por relleno oscuro y anillo interior blanco, no solo por color; el estado se recalcula en cada render del servidor y no es un toggle en cliente. Son dos botones `submit` y no un `radiogroup`: sin JavaScript un radio no envía el formulario y un grupo de radios exige navegación con flechas. El botón del idioma activo permanece habilitado para conservar el foco y el anuncio del estado; pulsarlo reenvía el mismo idioma sin efecto. Las banderas son decorativas (`alt=""` y `aria-hidden="true"`) y cada botón mide al menos 44×44 px. La sigla visible está oculta a lectores de pantalla, por lo que el nombre accesible depende de que `idioma.opcion` conserve el marcador `{nombre}` y del texto completo de `idioma.nombre.<codigo>`; si se cambia la plantilla o el marcador, actualiza ambos catálogos y `tests/test_idiomas.py`. El selector funciona sin JavaScript; `app.js` solo actualiza `siguiente` con la ruta actual al enviar.
- `/idioma` guarda la cookie `vie_idioma` durante un año (`path=/`, `SameSite=Lax`, `Secure` cuando `VIE_COOKIE_SECURE=1`) y redirige a la ruta de retorno.
- `<html lang="...">` usa el idioma activo del request. En el JavaScript, `window.t` se alimenta del script same-origin `/i18n/<idioma>.js`, generado por `catalogo_js`.

## Textos y claves

Los textos viven en `app/i18n/es.json` y `app/i18n/en.json`. Las claves son planas, estables y compartidas por plantillas, Python y JavaScript. Un texto nuevo no se escribe directamente en una plantilla o en un archivo JavaScript: se agrega a los dos catálogos y se referencia con una clave.

| Destino | Forma de uso |
|---|---|
| Plantilla Jinja | `{{ t('clave') }}` o `{{ t('clave', nombre=valor) }}` |
| Python de request | `i18n.t('clave', nombre=valor)` o `i18n.tr(request, 'clave')` |
| JavaScript | `window.t("clave", {nombre: valor})` |

Los textos pueden incluir marcadores con llaves, por ejemplo `{nombre}`. El conjunto de marcadores debe ser igual en todos los idiomas; `validar_catalogos` falla si una clave existe en un idioma y falta en otro, si un valor está vacío o si los marcadores no coinciden.

Los errores de dominio usan claves del catálogo (`DocumentoInvalido`, `ContactoInvalido`, `UsuarioInvalido` y los `HTTPException` nuevos). Algunos mensajes históricos de la API siguen escritos en español dentro de `app/routers/api.py`; `traducir_detalle` los traduce cuando su texto coincide exactamente con un valor del catálogo español. Para código nuevo se usa la clave directamente.

Los macros importados que llaman `t()` necesitan `with context` en el `{% from ... import ... with context %}`; si falta, Jinja marca `t` como indefinido.

## Cómo agregar o cambiar un texto

1. Agrega o edita la clave en `app/i18n/es.json` y en `app/i18n/en.json` en el mismo cambio. Conserva los marcadores `{...}` idénticos en ambos valores.
2. Usa la clave en la plantilla (`{{ t('...') }}`), en Python (`i18n.t('...')`) o en JavaScript (`window.t("...")`).
3. Si el texto aparece en una exportación de Excel, usa una clave `export.*` y `i18n.t` en `app/routers/web.py`.
4. Ejecuta las pruebas: `tests/test_idiomas.py` valida la paridad y el uso de la cookie, y las pruebas de la pantalla confirman que el texto sigue apareciendo.

## Cómo agregar un idioma

1. Agrega el código a `IDIOMAS` en `app/i18n.py`, sus claves `idioma.nombre.<codigo>` en ambos catálogos con el nombre del idioma y su variante, y su bandera local en `app/static/` registrada en `BANDERAS_IDIOMA`; la sigla visible del botón se forma con el código en mayúsculas, así que el código debe ser de dos letras. Si la variante es neutral o compartida por varios países, documenta la referencia visual elegida (para `es` es la bandera de Colombia, nunca la de España).
2. Crea `app/i18n/<codigo>.json` con todas las claves de `es.json` y sus marcadores correspondientes.
3. Ejecuta `tests/test_idiomas.py` y revisa las pantallas principales en ese idioma; el selector, la cookie, `<html lang>` y `/i18n/<codigo>.js` usan la lista de idiomas sin cambios adicionales.
4. Revisa que los textos largos no rompan la cabecera, los botones ni las tablas en móvil y escritorio.

No hay migración de base de datos ni variable de entorno nueva: el idioma es una preferencia del navegador.

## Alcance

La traducción cubre la interfaz web, los mensajes visibles de JavaScript, los errores que la API devuelve a la interfaz y las etiquetas de las exportaciones. Los cuerpos de correo y WhatsApp que se envían desde `app/recordatorios.py` y `app/invitaciones.py` se generan fuera de la sesión del navegador y no usan la cookie de idioma; los textos de auditoría guardados en la base se conservan como datos históricos.

## Documentación de usuario en ambos idiomas

La regla también cubre la documentación dirigida a usuarios y operación. Todo cambio de
flujo, estado, requisito, pantalla, mensaje visible o procedimiento de soporte actualiza
en la misma PR la versión en español y la versión en inglés. El agente de soporte (#212)
lee la wiki publicada, prefiere las páginas `*-en.md` cuando la interfaz está en inglés y
debe conservar la paridad cuando cambie un procedimiento de soporte.

### Lo que está en español e inglés

| Documento | Versión en español | Versión en inglés |
|---|---|---|
| README del proyecto | `README.md` | `README.en.md` |
| Portada de la wiki | `docs/wiki/Home.md` | `docs/wiki/Home-en.md` |
| Páginas de la wiki por rol y módulo | `docs/wiki/<pagina>.md` | `docs/wiki/<pagina>-en.md` |
| 2FA de administración y plataforma | `docs/2fa-admin.md` | `docs/2fa-admin-en.md` |
| Confirmación de paquetes | `docs/paquetes-confirmacion.md` | `docs/paquetes-confirmacion-en.md` |
| Piscina | `docs/piscina.md` | `docs/piscina-en.md` |
| Roles del visitante | `docs/roles-visitante.md` | `docs/roles-visitante-en.md` |
| Códigos generados | `docs/codigos-generados.md` | `docs/codigos-generados-en.md` |
| Configuración de cámara | `docs/configuracion-camara.md` | `docs/configuracion-camara-en.md` |
| Documentos de identidad | `docs/documentos-identidad.md` | `docs/documentos-identidad-en.md` |
| Países y reglas locales | `docs/paises.md` | `docs/paises-en.md` |
| Entrega verificada por QR | `docs/entrega-qr.md` | `docs/entrega-qr-en.md` |
| Soporte | `docs/soporte.md` | `docs/soporte-en.md` |
| Asistente de soporte (wiki) | `docs/wiki/asistente-de-soporte.md` | `docs/wiki/asistente-de-soporte-en.md` |

Las páginas de usuario de la wiki llevan un enlace de idioma en la primera línea:
español apunta a la página base y a `<pagina>-en`; inglés apunta a la página base y a
`<pagina>-en`. `_Sidebar.md` es global y enlaza `Home` y `Home-en`. En las guías de
`docs/`, el archivo español y el inglés se enlazan entre sí en la primera línea. Las
páginas de la wiki en inglés enlazan la guía en inglés cuando existe; si la guía queda
fuera del alcance bilingüe, enlazan el documento en español como detalle técnico.

### Lo que queda fuera inicialmente

La documentación interna de desarrollo, seguridad, SOC 2, runbooks, QA, experimentos y
configuración técnica detallada de proveedores sigue solo en español. Son documentos de
trabajo técnico, no guías de usuario:

- `docs/idiomas.md`, `docs/wiki-publicacion.md` y `docs/asistente-soporte.md` (guía
  técnica interna del asistente; la página de usuario sí mantiene ambos idiomas);
- `docs/experimentos-*.md`, `docs/restauracion-barras.md`, `docs/escaneo-barras.md`,
  `docs/zoom-camara.md`;
- `docs/integraciones.md` y `docs/whatsapp-twilio.md` (detalle técnico y de proveedores);
- `docs/dependabot-auto-merge.md`, `docs/runbook-respaldos.md`,
  `docs/respaldos-evidencia.md`, `docs/soc2/`, `docs/qa/` y `docs/evidencia/`.

Si alguno de esos documentos pasa a ser guía de usuario o cambia el alcance de soporte,
se agrega a la tabla anterior con su versión `-en.md` y su enlace de idioma. El cuerpo de
la PR debe decir qué documento quedó fuera y por qué.

### Cómo mantener la paridad

1. Edita los dos idiomas en la misma PR: `README.md`/`README.en.md`, la página
   `docs/wiki/<pagina>.md`/`<pagina>-en.md` o la guía `docs/<archivo>.md`/`<archivo>-en.md`.
2. Conserva enlaces, cifras, ejemplos, nombres de archivos y comandos idénticos en ambos
   idiomas; traduce solo lo que explica al lector.
3. Deja el enlace de idioma en la primera línea y actualiza `docs/wiki/Home-en.md` y
   `_Sidebar.md` cuando agregues una página de wiki.
4. Ejecuta `tests/test_wiki.py`, que comprueba que cada página requerida tenga su copia
   `-en.md`, que los enlaces de idioma apunten a la página correcta, que la portada en
   inglés indexe las páginas en inglés y que el README enlace su versión en inglés.

## Pruebas

`tests/test_idiomas.py` comprueba que:

- cada clave de `es.json` existe en `en.json` y viceversa, sin valores vacíos y con los mismos marcadores;
- el selector de cabecera muestra una opción por idioma con bandera local, sigla, nombre accesible, estado activo `aria-current` y el formulario `POST /idioma` con `siguiente`;
- la cookie `vie_idioma` cambia el idioma de la respuesta, el atributo `<html lang>` y el catálogo `/i18n/en.js`;
- el español es el idioma por defecto cuando no hay cookie o el valor no es válido.

`tests/test_wiki.py` comprueba además la paridad de las páginas de usuario de la wiki y
sus enlaces de idioma, y la presencia de `README.en.md` enlazado desde `README.md`.
