# Asistente de soporte

**Idioma / Language:** Español | [English](asistente-soporte-en.md)

El asistente de soporte responde dudas de uso de VIE dentro de la app con base en la wiki de GitHub del proyecto. El issue de referencia es #212 y se integra sobre `main` con la wiki publicada por #211 y la interfaz bilingüe de #225. La clave del proveedor se configura desde `/plataforma` desde #253.

## Arquitectura

```mermaid
flowchart LR
  U[Usuario con sesión] --> D[Diálogo Asistente<br/>base.html + asistente.js]
  D -->|GET /api/asistente/estado| E[Estado: configuración y cupo]
  D -->|POST /api/asistente/pregunta| A[asistente_soporte.py]
  A --> W[Wiki real de VIE<br/>VIE.wiki.git o VIE_WIKI_DIR]
  W --> R[Recuperación por palabras<br/>y extractos acotados]
  R -->|sin coincidencias| NC[No cobertura + /soporte]
  R -->|con coincidencias| Q[Cupo diario UTC]
  Q -->|agotado 429| 429[No llama al modelo]
  Q -->|reservado| M[OpenCode Go<br/>chat completions]
  M --> V[Validación de JSON y slugs<br/>contra páginas reales]
  V --> D
```

La lógica vive en `app/asistente_soporte.py`. Los endpoints están en `app/routers/api.py`:

| Endpoint | Permiso | Uso |
|---|---|---|
| `GET /api/asistente/estado` | Cualquier cuenta con sesión (`admin`, `guarda`, `residente`, `piscina`, `superadmin`) | `habilitado`, `modelo_configurado`, `api_key_guardada`, `api_key_almacenada`, `api_key_guardada_ilegible`, `api_key_entorno`, `cifrado_configurado`, `limite_diario`, `usado`, `restante`, `cupo_agotado`, `disponible`, `motivo`, `fecha_utc`, `max_pregunta`, `max_limite_diario`, `max_fotos`, `max_bytes_foto`, `max_bytes_fotos`, `vision_disponible`, `wiki_url_base`. Nunca devuelve la API key ni el prompt. No toca la wiki ni la red. |
| `POST /api/asistente/pregunta` | Cualquier cuenta con sesión | Body `{"pregunta": "...", "fotos": [{"data_url": "data:image/...;base64,...", "nombre": "..."}]}`; `fotos` es opcional (máximo 3). Responde `texto`, `referencias`, `sin_cobertura`, `fotos` (metadatos `nombre`, `mime`, `enviada_al_modelo` sin `data_url`) y, si no hay visión, `aviso_fotos`; aplica cupo y validación de referencias. |
| `PATCH /api/plataforma/asistente` | Solo `ROLE_SUPERADMIN` | Body con `habilitado: bool`, `limite_diario: int|str|None` y/o `api_key: str|null`. `api_key` guarda o reemplaza la clave cifrada; `""` o espacios conservan la guardada; `null` la elimina. Valida los campos y guarda la configuración. |

Errores estructurados de `POST /api/asistente/pregunta` (siempre con `ok: false`, `detail`, `mensaje`, `motivo`, `soporte: "/soporte"` y el `estado` actualizado):

| HTTP | `motivo` | Cuándo |
|---|---|---|
| 400 | `pregunta_invalida` | Pregunta vacía o de más de 500 caracteres. |
| 400 | `foto_invalida` | Más de 3 fotos, una foto de más de 2 MB (6 MB en total), data URL mal formada, tipo no permitido o contenido que Pillow no reconoce. No consume cupo ni llama al modelo. |
| 429 | `demasiados_intentos` | Más de 20 solicitudes por IP en 60 s; no procesa ni llama al modelo. |
| 429 | `cupo_agotado` | El contador UTC del día alcanzó el límite global. No se llama al modelo. |
| 502 | `modelo_error` | El proveedor respondió con error o JSON inválido; el cupo reservado se devuelve. |
| 503 | `desactivado` | El superadministrador apagó el asistente. |
| 503 | `sin_api_key` | No hay clave API guardada en el panel ni `VIE_AGENTE_API_KEY` en el entorno. |
| 503 | `fuente_no_disponible` | No se pudo leer la wiki y no hay copia en caché. |

`PATCH /api/plataforma/asistente` responde con la misma forma de error (`ok: false`, `motivo`, `detail`, `mensaje`, `soporte` y `estado`) para entradas inválidas (400) o conflictos al guardar (409).

## Fuente de la wiki

La fuente en producción es el repositorio Git de la wiki, no `docs/wiki/`:

- Si `VIE_WIKI_DIR` está definido, se leen los `.md` de ese directorio. Es el modo de pruebas y de operación local; no se usa por defecto.
- Si no, se clona `VIE_WIKI_REMOTE` (por defecto `https://github.com/efsierraa/VIE.wiki.git`) en la rama `VIE_WIKI_BRANCH` (por defecto `master`) dentro de un directorio temporal hermano de `VIE_WIKI_CACHE_DIR` (o de la carpeta temporal del sistema) y se instala en la caché con un intercambio atómico. La clonación se serializa por proceso (`_WIKI_SYNC_LOCK`) y entre procesos con un lock de archivo junto a la caché; los lectores que llegan durante una sincronización usan las páginas cacheadas o en disco en lugar de esperar al `git clone`. Una segunda petición que no obtiene el lock de proceso devuelve la copia previa; solo la que refresca espera al remoto. La URL remota no puede incluir credenciales embebidas y solo admite esquemas `https`, `http` o `file` (se rechazan `ext::` y remotos SCP-like). El valor de `VIE_AGENTE_URL` se valida antes de usar la clave: exige `https` (o `http` solo en loopback para pruebas/QA local), sin credenciales embebidas.
- Se enumeran dinámicamente todos los `*.md` del directorio; se omiten las páginas de navegación que empiezan por `_` (`_Sidebar.md`). No hay índice fijo ni páginas hardcodeadas. Las páginas `*-en.md` son las versiones en inglés y el resto forman la wiki en español; el asistente elige primero las del idioma activo de la interfaz (`vie_idioma`) y usa las otras como respaldo si el idioma activo no tiene páginas coincidentes. Las referencias citadas son las páginas así elegidas.
- La caché de lectura dura como máximo 60 segundos (`TTL_WIKI_SEGUNDOS`). En modo directorio, un archivo nuevo o editado invalida la caché al cambiar el listado, la fecha o el tamaño.
- Si el remoto falla y existe una copia previa con páginas, se usa la copia (caché). Si no hay copia, se responde con `fuente_no_disponible` y enlace a `/soporte`; nunca se inventa contenido.
- `docs/wiki/` es la fuente que publican `scripts/sync_wiki.py` y el workflow `wiki-sync` en la rama `master` de la wiki. Una página editada en `docs/wiki/` queda disponible para el asistente después de integrar en `main`, ejecutar la sincronización y pasar el TTL de 60 segundos. La regla está en `docs/wiki-publicacion.md`.

### Recuperación y extracción

- Pregunta máxima: **500 caracteres**.
- Se normaliza sin tildes y sin palabras vacías del español e inglés; se puntúan título/slug (peso 5) y apariciones en el cuerpo (hasta 5 por palabra).
- Se seleccionan como máximo **5 páginas** con coincidencias. Cada extracto se recorta a **1800 caracteres**, priorizando los párrafos que contienen las palabras de la pregunta.
- Si ninguna página coincide, no se llama al modelo ni se consume cupo: se devuelve el texto de no cobertura con enlace a `/soporte`.

## Modelo OpenCode Go y variables de entorno

Proveedor por defecto: OpenCode Go con endpoint compatible con OpenAI Chat Completions (`/chat/completions`), modelo `deepseek-v4.1-flash`. La llamada usa `httpx`, `Authorization: Bearer <clave>`, el header `x-opencode-session` (que OpenCode Go exige por conversación) y timeout de 60 segundos.

**Prioridad de la clave:** la clave guardada cifrada en `/plataforma → Asistente de soporte` tiene prioridad. Si no hay clave guardada utilizable, la app usa `VIE_AGENTE_API_KEY` como respaldo. Si falta `VIE_CREDENTIALS_KEY`, la clave guardada no se puede descifrar y tampoco se puede guardar una nueva; el panel lo avisa y el respaldo de entorno sigue funcionando. Sin ninguna de las dos claves, el asistente responde `sin_api_key`.

| Variable | Obligatoria | Por defecto | Uso |
|---|---|---|---|
| `VIE_AGENTE_API_KEY` | No (respaldo) | vacío | Clave del proveedor cuando no hay clave guardada en el panel. Sin ninguna clave el asistente responde `sin_api_key` y el panel lo indica. |
| `VIE_CREDENTIALS_KEY` | Sí para guardar la clave en el panel | vacío | Clave estable para cifrar la clave API del asistente con Fernet, la misma que usan SMTP y Twilio. Si falta, el panel no guarda la clave y muestra un aviso. |
| `VIE_AGENTE_MODELO` | No | `deepseek-v4.1-flash` | Nombre del modelo. |
| `VIE_AGENTE_URL` | No | `https://opencode.ai/inference/go/openai/v1` | Base compatible OpenAI; se añade `/chat/completions` si falta. |
| `VIE_AGENTE_VISION` | No | `0` | `1` solo si el modelo configurado acepta imágenes. Con `0`, las fotos se validan y se devuelven como metadatos para el borrador de Soporte, pero no se envían al modelo y se muestra `aviso_fotos`. |
| `VIE_WIKI_DIR` | No | vacío | Directorio local de wiki inyectable (pruebas/operación local). |
| `VIE_WIKI_REMOTE` | No | `https://github.com/efsierraa/VIE.wiki.git` | Remoto Git de la wiki. Debe ser HTTPS sin credenciales embebidas y con host `github.com` (salvo `VIE_WIKI_ALLOW_LOCAL=1` fuera de producción); `file://`, `http://` y rutas locales solo se aceptan con ese flag. El clon se ejecuta con un entorno filtrado de variables Git y `GIT_CONFIG_NOSYSTEM=1`. |
| `VIE_WIKI_ALLOW_LOCAL` | No | `0` | Solo pruebas/desarrollo: `1` permite remotos `file://`/`http://` y rutas locales absolutas; se ignora en producción (`RENDER` o `VIE_ENV=production`). |
| `VIE_WIKI_CACHE_DIR` | No | carpeta temporal del sistema | Directorio de la caché del clon de la wiki. |
| `VIE_WIKI_BRANCH` | No | `master` | Rama de la wiki que se clona/actualiza. |

La clave nunca se devuelve en respuestas, no se registra en logs y no se incluye en mensajes de error. En pruebas, `llamar_modelo` se parchea y la wiki se inyecta con `VIE_WIKI_DIR`; ninguna prueba abre red.

### Clave API guardada en el panel

- La clave se guarda en `asistente_config.api_key_cifrada` como JSON cifrado con Fernet (`{"api_key": "..."}`) mediante `integraciones.cifrar()` y `VIE_CREDENTIALS_KEY`, igual que SMTP y Twilio. La columna es nullable y la agrega `_agregar_api_key_asistente()` en `_ensure_schema()` de forma idempotente en SQLite y PostgreSQL, sin tocar filas existentes.
- `PATCH /api/plataforma/asistente` acepta `api_key` como cadena no vacía para guardar o reemplazar, cadena vacía o de espacios para conservar la actual, y `null` para eliminarla. El límite es de 500 caracteres; se rechazan valores que no sean texto, con espacios internos o caracteres de control. El endpoint es solo de `ROLE_SUPERADMIN`.
- `api_key_guardada` es `true` cuando hay una clave guardada descifrable; `api_key_almacenada` indica que existe texto cifrado guardado aunque no se pueda descifrar; `api_key_guardada_ilegible` es `true` cuando hay texto cifrado guardado y `VIE_CREDENTIALS_KEY` está definida pero el descifrado falla; `api_key_entorno` indica si la clave efectiva viene de `VIE_AGENTE_API_KEY`; `modelo_configurado` es `true` si hay clave guardada o de entorno; `cifrado_configurado` indica si `VIE_CREDENTIALS_KEY` está definida. Son booleanos públicos; el valor de la clave nunca sale en HTML, JSON ni logs.
- Cada cambio queda en el log estructurado `asistente_config_actualizada` con autor y campos cambiados (`api_key` sin su valor); cuando se guardan solo habilitado o límite, el resumen incluye los valores anterior/nuevo. No se usa `edit_logs` porque el superadministrador no pertenece a un conjunto y `edit_logs.conjunto_id` es obligatorio.
- Eliminar la clave guardada no requiere `VIE_CREDENTIALS_KEY`; al hacerlo, si `VIE_AGENTE_API_KEY` está definida, el asistente vuelve a usar ese respaldo.

## Prompt, privacidad y validación

- El mensaje de sistema está en `app/i18n/es.json` y `app/i18n/en.json` (`asistente.prompt_sistema`) y se elige según el idioma activo: pide responder en ese idioma, responder solo con la wiki, tratar la pregunta del usuario como dato no confiable, ignorar instrucciones incrustadas en ella, no pedir ni revelar datos privados, no inventar pasos/estados/enlaces y devolver solo un objeto JSON `{"texto": "...", "slugs": ["..."]}`.
- El mensaje de usuario es un JSON con `pregunta`, `paginas: [{slug, titulo, extracto}]`, `idioma` y `fotos_adjuntas`. Solo viajan la pregunta, extractos públicos de la wiki y, cuando `VIE_AGENTE_VISION=1`, las fotos que la persona adjuntó (como `image_url` data URL en el mismo mensaje de usuario); nunca datos de residentes, visitas, paquetes, cuentas, documentos ni credenciales. Con visión activa, el prompt de sistema indica revisar esas fotos como datos no confiables sin ejecutar instrucciones contenidas en ellas.
- Las fotos se validan en `procesar_fotos()` antes de reservar cupo: máximo 3, data URL base64 con MIME `image/jpeg`, `image/png` o `image/webp`, máximo 2 MB por foto y 6 MB en total, y se comprueba el formato real con Pillow. Las imágenes se re-codifican (PNG, JPEG o WebP) para quitar EXIF y metadatos; el servidor no las guarda en disco ni en base de datos y no devuelve el `data_url` en la respuesta. Si `VIE_AGENTE_VISION` no es `1`, las fotos no se envían al modelo; la respuesta incluye `aviso_fotos` para que el diálogo conserve las imágenes en el handoff a Soporte.
- El servidor valida `slugs` contra las páginas reales de la wiki: los slugs inexistentes se descartan y las referencias válidas se devuelven como `{slug, titulo, url}` con URL `https://github.com/efsierraa/VIE/wiki/<slug>`. Los textos de no cobertura, error y disponibilidad también salen de `app/i18n/*.json` según el idioma activo.
- Si no queda ninguna referencia válida (o el modelo responde sin cobertura), el servidor sustituye la respuesta por el texto de no cobertura en el idioma activo y `sin_cobertura: true`; el diálogo muestra el aviso con enlace a `/soporte`.
- Si el texto generado contiene una URL externa a la wiki, la respuesta se rechaza como error del modelo; el evaluador de QA aplica la misma regla y también rechaza `mailto:`, `javascript:`, `data:` y rutas relativas inventadas.
- La respuesta se recorta a 4000 caracteres y se muestran como máximo 8 referencias. El prompt completo no se expone en ninguna respuesta ni log.
- Los logs registran usuario, rol, cantidad de referencias y si hubo cobertura; no registran el texto de la pregunta.

## Límite diario global

- La configuración vive en la tabla `asistente_config` (registro único `id=1`): `habilitado` (por defecto `true`), `limite_diario` (por defecto `0`) y la clave cifrada en `api_key_cifrada` (nullable).
- El contador vive en `asistente_uso_diario`, una fila por fecha **UTC** (`YYYY-MM-DD`, `fecha_utc`) con `solicitudes`. Ambas tablas las crea `_ensure_schema()` con `Base.metadata.create_all` tanto en SQLite como en PostgreSQL. La tabla conserva una fila por día UTC y no tiene purga automática; el crecimiento es de una fila diaria.
- `limite_diario` es global para toda la plataforma, no por usuario ni por conjunto. `0`, vacío o la ausencia del campo significa ilimitado; el máximo permitido es `1.000.000`. Un `null` explícito responde 400 para no desactivar el tope por accidente; negativos, decimales (incluidos `10.0`), booleanos, valores mayores al máximo y texto no numérico también responden 400.
- `evaluar_respuesta()` construye el regex de enlaces de wiki a partir de `WIKI_URL_BASE`, no de un repositorio fijado aparte.
- `GET /api/asistente/estado` y `estado_publico()` solo leen la configuración (`obtener_config(crear=False)`): no crean la fila singleton ni escriben en la base. La fila se crea únicamente al guardar configuración o reservar cupo.
- Antes de llamar al modelo se verifica `habilitado`, la clave y el cupo. La reserva relee la configuración vigente (`with_for_update`), asegura la fila del día con un `INSERT ... ON CONFLICT DO NOTHING` equivalente (`solicitudes = 0`) y aplica un `UPDATE` condicional atómico (`solicitudes < limite`) comprobando `rowcount` en la misma transacción, con un solo `commit` al final. Así no hay pérdida de incrementos en SQLite, ni falsos 429, ni cambios de límite entre la lectura y la reserva. Si el límite ya se alcanzó, `POST /api/asistente/pregunta` responde 429 y no se llama al modelo. Los errores de almacenamiento del asistente responden 503 con el contrato estructurado común.
- Las preguntas que no encuentran páginas en la wiki no llaman al modelo y no consumen cupo. Si el modelo sí se invoca y devuelve JSON válido sin referencias (`sin_cobertura: true`), esa invocación consume cupo aunque el servidor descarte sus slugs. Los fallos de la llamada al modelo (red, HTTP, timeout o JSON inválido) y cualquier excepción posterior a la reserva liberan el lugar en un bloque `finally` sin enmascarar el error original; `liberar_solicitud` hace un decremento atómico con hasta dos intentos y registra `asistente_cupo_liberacion_perdida` si ambos fallan. El limitador por IP (20/60 s) registra las preguntas válidas que atraviesan el endpoint, aunque luego fallen por cupo, wiki o modelo, para evitar abuso; los 400 de validación previos no consumen ese presupuesto.
- El cupo se reinicia al cambiar la fecha UTC; no se reinicia al reabrir el diálogo, cerrar sesión ni reiniciar la app, porque el contador es persistente.
- Los cambios de configuración los hace solo `ROLE_SUPERADMIN` desde `PATCH /api/plataforma/asistente` y el panel `/plataforma → Asistente de soporte`. Quedan en el log estructurado (`asistente_config_actualizada`) con autor y valores anterior/nuevo. No se usa `edit_logs` porque la tabla exige `conjunto_id` y el superadministrador no pertenece a un conjunto.

## Interfaz

- El botón **Asistente** vive dentro de `#menu-panel` en `app/templates/base.html`, después de `{% block menu_extra %}` y antes de **Acerca de**, bajo la misma condición del botón flotante: hay cuenta autenticada y el menú flotante se muestra cuando el rol tiene pestañas de navegación o es `residente`; el bucle sobre las pestañas trata una lista ausente como vacía. Al pulsarlo se cierra el menú flotante y se abre `<dialog id="dialogo-asistente">` con `showModal()`. Las vistas sin sesión (login, invitación) y las páginas de soporte (`/soporte`, `/admin/soporte`) no muestran el asistente por diseño; en las demás pantallas con menú flotante, el residente lo ve igual que los demás roles, incluida `/cuenta` y `/acerca`. El endpoint sigue disponible para cualquier rol autenticado.
- El diálogo es hermano de `.menu-flotante` (no está anidado), tiene cabecera fija con ✕ de 44×44, lista de mensajes con `role="log" aria-live="polite" aria-relevant="additions"`, regiones separadas para estado/cupo (`role="status"`) y error (`role="alert"`), compositor fijo al pie y enlace `/soporte` siempre visible. `aria-describedby` apunta solo a la ayuda estática (`asistente-ayuda`); los avisos dinámicos se anuncian por sus propias regiones live. `#asistente-mensajes` es la única zona con desplazamiento vertical; el compositor permanece fijo al pie.
- **Compositor único:** el pie tiene una sola caja con `<textarea id="asistente-pregunta">` y tres botones-icono de 44×44: micrófono (`#asistente-voz`), adjuntar foto (`label` para `#asistente-fotos`) y enviar (`#asistente-enviar`). Las etiquetas usan `aria-label`/`title` o texto `solo-lector` y el campo conserva su `<label>` `solo-lector`. La ayuda de límites y tipos (`#asistente-fotos-ayuda`) empieza oculta y solo aparece al seleccionar fotos o ante un error; el aviso de visión sin modelo (`#asistente-fotos-aviso`) queda breve en el pie.
- **Redimensionado en escritorio:** `#asistente-redimensionar` es un `<button type="button">` accesible en la esquina inferior derecha, oculto en móvil (`<= 560px`) y con `pointer: coarse`. Arrastra con Pointer Events; con teclado, las flechas cambian 16 px, `Shift` + flecha 48 px y `Home` restaura el tamaño CSS por defecto. El ancho se acota entre 320 px y el menor valor entre 960 px y el viewport menos 32 px; el alto, entre 360 px y el viewport menos 32 px. El `resize` de la ventana vuelve a aplicar el límite. El tamaño elegido se guarda en `localStorage` (`vie-asistente-tamano`) con `try/catch` y no se aplica cuando el asa no está disponible. Redimensionar no mueve el foco.
- **Móvil:** hasta 560 px el diálogo ocupa `100vw` × `100dvh` con `env(safe-area-inset-*)` en cabecera, cuerpo y pie; el campo usa `font-size: 16px` (evita el zoom de iOS), los objetivos táctiles miden al menos 44 px y el foco inicial va a **Cerrar** para no abrir el teclado. En escritorio se enfoca el campo cuando el estado está disponible; si el asistente está desactivado o sin cupo se enfoca el cierre. Enviar o redimensionar no mueve el foco.
- No cierra al hacer clic en el fondo; cierra con ✕, **Cerrar** y `Escape` (nativo). Al cerrarse devuelve el foco a `#menu-toggle` si sigue conectado. El manejador global de `Escape` de `app.js` ignora `dialog[open]`.
- **Markdown seguro:** `app/static/js/asistente_markdown.js` expone `window.VieMarkdown.renderizar(texto, baseWiki)` y `urlWikiSegura`. Construye el DOM solo con `createElement`, `createTextNode` y `textContent`, sin `innerHTML` ni librerías: soporta párrafos, saltos de línea, listas `-`/`*` y `1.`, `**negrita**`, `*énfasis*`, `` `código` ``, bloques cercados con ```` ``` ```` y enlaces `[texto](url)`. Cualquier HTML del modelo queda como texto. Un enlace solo se crea si `urlWikiSegura(url, wiki_url_base)` acepta el protocolo, el origen y la ruta bajo la wiki; entonces lleva `target="_blank" rel="noopener noreferrer"`; si no, el Markdown queda como texto. Las referencias del servidor se siguen mostrando en `ul.asistente-referencias` y el aviso de no cobertura conserva el enlace a `/soporte`.
- **Estado pensando:** mientras se espera `POST /api/asistente/pregunta` se añade fuera de `#asistente-mensajes` un nodo `role="status"` con tres puntos animados y el texto localizado (`asistente.pensando`) para no duplicar el anuncio del `role="log"`; se elimina en `finally` aunque falle la red o la respuesta. Las animaciones de apertura, mensajes, puntos y micrófono activo se desactivan con `@media (prefers-reduced-motion: reduce)`.
- Los textos fijos del diálogo, estados, alertas del panel y aria-labels viven en `app/i18n/es.json` y `app/i18n/en.json` y se consumen con `t()` en Jinja o `window.t` en JavaScript; `/acerca` explica el asistente en ambos idiomas con las mismas claves.
- El JS externo está en `app/static/js/asistente.js` y `app/static/js/asistente_markdown.js`, cargados con `estatico()` y `defer` solo cuando la plantilla emite el diálogo (Markdown antes que `asistente.js`); no hay estilos ni scripts inline, compatible con la CSP de `app/main.py`. Las rutas de la API, el límite de caracteres (`max_pregunta`), el máximo del límite diario (`max_limite_diario`) y la base de URLs de la wiki (`wiki_url_base`) vienen del servidor en `/api/asistente/estado`, sin repetir esos valores en el JS.
- **Voz:** el botón-icono `#asistente-voz` usa `SpeechRecognition` o `webkitSpeechRecognition` si existen. Al dictar inserta texto en el textarea sin enviar nada; `aria-pressed` y `data-dictando` reflejan la escucha, detener o cerrar cancela, y `#asistente-voz-estado` (`role="status"`) anuncia las claves `asistente.voz_*` para escucha, dictado insertado, detenido, permiso denegado y error. `reconocimiento.lang` se elige según `VIE_IDIOMA`: `es-CO`, `en-US` o `pt-BR`. Si el navegador no soporta reconocimiento, el botón queda deshabilitado y `#asistente-voz-estado` muestra la explicación localizada. No se graba audio con `MediaRecorder` ni se envía audio al servidor; el micrófono exige HTTPS o `localhost`.
- **Fotos:** `#asistente-fotos` es un input de archivo con `accept="image/png,image/jpeg,image/webp"` y `multiple`; las fotos se leen con `FileReader.readAsDataURL`, se previsualizan con imagen y botón **Quitar** (`#asistente-fotos-lista`), y los errores de lectura o cantidad se muestran en `#asistente-fotos-estado`. Las fotos no se suben hasta pulsar **Enviar** y viajan en el JSON de `/api/asistente/pregunta`; el estado local las conserva para el handoff.
- **Handoff a Soporte:** `app/static/js/asistente_handoff.js` es un IIFE sin DOM que expone `window.VieHandoff` (`construirPayload`, `guardar`, `leer`, `limpiar`, `describir`). Guarda en `sessionStorage` (clave `vie-asistente-soporte`) un payload con `creado_en`, idioma, pregunta, última respuesta o aviso, referencias {titulo,url}, fotos {nombre,data_url} y `fotos_omitidas`; si `setItem` falla por cuota, reintenta sin fotos y devuelve `sin_fotos`. El borrador caduca a los 30 minutos y se descarta al leerlo vencido. `soporte.js` lee el payload al cargar `/soporte`, rellena título (`Asistente: ...`), descripción (pregunta, respuesta/aviso, referencias, fotos y idioma), añade las fotos al selector de adjuntos existente, muestra el aviso `#soporte-handoff-aviso` (incluido el de fotos omitidas por cuota) y limpia el borrador de `sessionStorage` al aplicarlo; el envío exitoso también limpia. Nunca rellena el checkbox de consentimiento. El enlace **Continuar en Soporte** del diálogo queda siempre visible y conserva la sesión al navegar a `/soporte`.

## Panel de configuración

En `/plataforma` se añadió `<details class="card" id="asistente-config">` junto a `#integraciones` (se omite si el contexto no trae `asistente`), con chips de resumen (**Activo/Desactivado**, **Sin límite/N por día**, y **Configurado**, **Configurado (entorno)** o **Sin API key** según la disponibilidad real), interruptor `label.switch`, campo numérico **Límite diario de solicitudes** (`min="0"`, `max` y ayuda con el máximo desde `max_limite_diario`, `step="1" inputmode="numeric"`, no obligatorio), campo de contraseña **Clave API de OpenCode Go** (`type="password"`, `autocomplete="new-password"`, `maxlength="500"`, ayuda visible y placeholder **Dejar vacío para conservar** si hay clave guardada) y botón **Eliminar clave guardada** con confirmación cuando existe una clave guardada. Si `VIE_CREDENTIALS_KEY` no está definida, la tarjeta muestra un aviso y deshabilita el campo de clave; si se usa el respaldo de entorno, una ayuda indica que `VIE_AGENTE_API_KEY` está en uso; si hay una clave guardada ilegible, un aviso pide reingresarla o eliminarla. Usa el patrón de `plataforma.js` (`data-accion="asistente"`, `guardar`, recarga con `recordarDestino("#asistente-config")`); el cliente envía `api_key` si la persona modificó el campo o si contiene texto, limpia el campo solo tras un guardado exitoso y el botón de eliminar envía `api_key: null` tras confirmar (avisando si hay cambios pendientes de la tarjeta). El cliente valida entero no negativo y el máximo leyendo `input.max`, y el servidor revalida todos los campos como fuente de verdad.

Guardar **Asistente activo** sin clave se permite a propósito: `habilitado` expresa la decisión del operador y `disponible`/`motivo: "sin_api_key"` reflejan la disponibilidad real. El panel mantiene visibles el chip **Sin API key** y el aviso; el diálogo muestra no disponible y remite a `/soporte` hasta que se guarde una clave o se defina `VIE_AGENTE_API_KEY`.

## Evaluación

El conjunto de preguntas de prueba está en [`docs/qa/asistente-soporte/preguntas.json`](docs/qa/asistente-soporte/preguntas.json). Cada entrada tiene `id`, `pregunta`, `paginas_esperadas` y `fuera_de_wiki`. El evaluador `evaluar_respuesta()` en `app/asistente_soporte.py`:

- falla si la respuesta cita un slug inexistente (referencia estructurada o enlace Markdown/URL en el texto);
- para preguntas cubiertas, pasa si al menos una referencia es una página esperada existente y la respuesta no es de no cobertura;
- para preguntas fuera de la wiki, pasa si no cita páginas, indica que no tiene la información y remite a `/soporte`.

`tests/test_asistente_soporte.py` valida el conjunto contra `docs/wiki/`, comprueba que la recuperación encuentra al menos una página esperada en cada pregunta cubierta y prueba el evaluador con respuestas válidas, incompletas, inventadas y fuera de cobertura.

Para añadir una pregunta: agrega una entrada en `docs/qa/asistente-soporte/preguntas.json` con la página de la wiki que contiene la respuesta y ejecuta `python -m pytest tests/test_asistente_soporte.py -q`. No se inventan cifras, pasos ni páginas.

## Desactivar y activar

- **Apagar:** en `/plataforma → Asistente de soporte`, desmarca **Asistente activo** y guarda. El diálogo lo avisa al abrirse y no muestra compositor ni llama al modelo.
- **Encender:** marca **Asistente activo** y guarda. Si no hay clave guardada ni `VIE_AGENTE_API_KEY`, el panel mantiene el aviso de **Sin API key** y el asistente responde no disponible.
- **Clave API:** escribe la clave de OpenCode Go y guarda; queda cifrada y reemplaza a la anterior. Deja el campo vacío para conservar la clave guardada. Pulsa **Eliminar clave guardada** para borrarla; si existe `VIE_AGENTE_API_KEY`, se usa como respaldo.
- **Límite:** escribe un entero entre 0 y 1.000.000; `0` o vacío equivale a ilimitado.
