# Asistente de soporte

**Idioma / Language:** Español | [English](asistente-soporte-en.md)

El asistente de soporte responde dudas de uso de VIE dentro de la app con base en la wiki de GitHub del proyecto. El issue de referencia es #212 y se integra sobre `main` con la wiki publicada por #211 y la interfaz bilingüe de #225. La clave del proveedor se configura desde `/plataforma` desde #253.

## Arquitectura

```mermaid
flowchart LR
  U[Usuario con sesión] --> D[Diálogo Asistente de soporte<br/>base.html + asistente.js]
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
| `POST /api/asistente/pregunta` | Cualquier cuenta con sesión | Body `{"pregunta": "...", "fotos": [{"data_url": "data:image/...;base64,...", "nombre": "..."}]}`; `fotos` es opcional (máximo 3). Responde `texto`, `referencias`, `imagenes`, `sin_cobertura`, `fotos` (metadatos `nombre`, `mime`, `enviada_al_modelo` sin `data_url`) y, si no hay visión, `aviso_fotos`; aplica cupo y validación de referencias. |
| `GET /api/asistente/imagen/{archivo}` | Cualquier cuenta con sesión | Sirve una imagen plana de la wiki activa referenciada por una página; valida nombre, ruta, formato y tamaño. |
| `PATCH /api/plataforma/asistente` | Solo `ROLE_SUPERADMIN` | Body con `habilitado: bool`, `limite_diario: int|str|None` y/o `api_key: str|null`. `api_key` guarda o reemplaza la clave cifrada; `""` o espacios conservan la guardada; `null` la elimina. Valida los campos y guarda la configuración. |

Los endpoints de presupuesto, usuarios, resumen y exportación de #265 se describen en [Presupuesto, costos y límites por usuario](#presupuesto-costos-y-límites-por-usuario-265).

Errores estructurados de `POST /api/asistente/pregunta` (siempre con `ok: false`, `detail`, `mensaje`, `motivo`, `soporte: "/soporte"` y el `estado` actualizado):

| HTTP | `motivo` | Cuándo |
|---|---|---|
| 400 | `pregunta_invalida` | Pregunta vacía o de más de 500 caracteres. |
| 400 | `foto_invalida` | Más de 3 fotos, una foto de más de 2 MB (6 MB en total), data URL mal formada, tipo no permitido o contenido que Pillow no reconoce. No consume cupo ni llama al modelo. |
| 429 | `demasiados_intentos` | Más de 20 solicitudes por IP en 60 s; no procesa ni llama al modelo. |
| 429 | `cupo_agotado` | El contador UTC del día alcanzó el límite global. No se llama al modelo. Incluye `Retry-After` hasta la medianoche UTC. |
| 429 | `demora`, `penalizacion`, `umbral` | Límite suave por usuario o umbral diario (#265): responde `Retry-After`, `retry_after`, `demorada: true` y registra un evento `demorada` sin llamar al modelo ni gastar cupo. |
| 429 | `allowance_agotada`, `presupuesto_agotado` | Allowance diaria del usuario o presupuesto mensual duro agotado (#265): responde `Retry-After`, `retry_after`, `demorada: false` y registra un evento `rechazada` sin llamar al modelo ni gastar cupo. |
| 502 | `modelo_error` | El proveedor respondió con error o JSON inválido; el cupo reservado se devuelve y se registra un evento `error`. |
| 503 | `desactivado` | El superadministrador apagó el asistente. |
| 503 | `sin_api_key` | No hay clave API guardada en el panel ni `VIE_AGENTE_API_KEY` en el entorno. |
| 503 | `fuente_no_disponible` | No se pudo leer la wiki y no hay copia en caché. |

`PATCH /api/plataforma/asistente` responde con la misma forma de error (`ok: false`, `motivo`, `detail`, `mensaje`, `soporte` y `estado`) para entradas inválidas (400) o conflictos al guardar (409).

## Fuente de la wiki

La fuente en producción es el repositorio Git de la wiki, no `docs/wiki/`:

- Si `VIE_WIKI_DIR` está definido, se leen los `.md` de ese directorio. Es el modo de pruebas y de operación local; no se usa por defecto.
- Si no, se clona `VIE_WIKI_REMOTE` (por defecto `https://github.com/mapacho314/VIE.wiki.git`) en la rama `VIE_WIKI_BRANCH` (por defecto `master`) dentro de un directorio temporal hermano de `VIE_WIKI_CACHE_DIR` (o de la carpeta temporal del sistema) y se instala en la caché con un intercambio atómico. La clonación se serializa por proceso (`_WIKI_SYNC_LOCK`) y entre procesos con un lock de archivo junto a la caché; los lectores que llegan durante una sincronización usan las páginas cacheadas o en disco en lugar de esperar al `git clone`. Una segunda petición que no obtiene el lock de proceso devuelve la copia previa; solo la que refresca espera al remoto. La URL remota no puede incluir credenciales embebidas y solo admite esquemas `https`, `http` o `file` (se rechazan `ext::` y remotos SCP-like). El valor de `VIE_AGENTE_URL` se valida antes de usar la clave: exige `https` (o `http` solo en loopback para pruebas/QA local), sin credenciales embebidas.
- El `git clone` se ejecuta en el contenedor: en Railway, `railpack.json` instala `git` en el runtime (`deploy.aptPackages`) para que el asistente pueda leer la wiki; sin `git` el clon falla y, si no hay caché previa, responde `fuente_no_disponible`.
- Se enumeran dinámicamente todos los `*.md` del directorio; se omiten las páginas de navegación que empiezan por `_` (`_Sidebar.md`). No hay índice fijo ni páginas hardcodeadas. Las páginas `*-en.md` son las versiones en inglés, `*-pt.md` portugués y `*-fr.md` francés; el resto forman la wiki en español. El asistente elige primero las del idioma activo de la interfaz (`vie_idioma`) y, si ese idioma no tiene páginas coincidentes, cae a las páginas en español y luego a las disponibles como respaldo. Las referencias citadas son las páginas así elegidas.
- La caché de lectura dura como máximo 60 segundos (`TTL_WIKI_SEGUNDOS`). En modo directorio, un archivo nuevo o editado invalida la caché al cambiar el listado, la fecha o el tamaño.
- Si el remoto falla y existe una copia previa con páginas, se usa la copia (caché). Si no hay copia, se responde con `fuente_no_disponible` y enlace a `/soporte`; nunca se inventa contenido.
- `docs/wiki/` es la fuente que publican `scripts/sync_wiki.py` y el workflow `wiki-sync` en la rama `master` de la wiki. Una página editada en `docs/wiki/` queda disponible para el asistente después de integrar en `main`, ejecutar la sincronización y pasar el TTL de 60 segundos. La regla está en `docs/wiki-publicacion.md`.

### Recuperación y extracción

- Pregunta máxima: **500 caracteres**.
- Se normaliza sin tildes y sin palabras vacías del español, inglés, portugués y francés; se puntúan título/slug (peso 5) y apariciones en el cuerpo (hasta 5 por palabra).
- Se seleccionan como máximo **5 páginas** con coincidencias. Cada extracto se recorta a **1800 caracteres**, priorizando los párrafos que contienen las palabras de la pregunta.
- Si ninguna página coincide, no se llama al modelo ni se consume cupo: se devuelve el texto de no cobertura con enlace a `/soporte`.

## Modelo OpenCode Go y variables de entorno

Proveedor por defecto: OpenCode Go con endpoint compatible con OpenAI Chat Completions (`/chat/completions`), modelo `deepseek-v4.1-flash`. La llamada usa `httpx`, `Authorization: Bearer <clave>`, el header `x-opencode-session` (que OpenCode Go exige por conversación) y timeout de 60 segundos.

**Prioridad de la clave:** la clave guardada cifrada en `/plataforma → Configuración del asistente` tiene prioridad. Si no hay clave guardada utilizable, la app usa `VIE_AGENTE_API_KEY` como respaldo. Si falta `VIE_CREDENTIALS_KEY`, la clave guardada no se puede descifrar y tampoco se puede guardar una nueva; el panel lo avisa y el respaldo de entorno sigue funcionando. Sin ninguna de las dos claves, el asistente responde `sin_api_key`.

| Variable | Obligatoria | Por defecto | Uso |
|---|---|---|---|
| `VIE_AGENTE_API_KEY` | No (respaldo) | vacío | Clave del proveedor cuando no hay clave guardada en el panel. Sin ninguna clave el asistente responde `sin_api_key` y el panel lo indica. |
| `VIE_CREDENTIALS_KEY` | Sí para guardar la clave en el panel | vacío | Clave estable para cifrar la clave API del asistente con Fernet, la misma que usan SMTP y Twilio. Si falta, el panel no guarda la clave y muestra un aviso. |
| `VIE_AGENTE_MODELO` | No | `deepseek-v4.1-flash` | Nombre del modelo. |
| `VIE_AGENTE_URL` | No | `https://opencode.ai/inference/go/openai/v1` | Base compatible OpenAI; se añade `/chat/completions` si falta. |
| `VIE_AGENTE_VISION` | No | `0` | `1` solo si el modelo configurado acepta imágenes. Con `0`, las fotos se validan y se devuelven como metadatos para el borrador de Soporte, pero no se envían al modelo y se muestra `aviso_fotos`. |
| `VIE_WIKI_DIR` | No | vacío | Directorio local de wiki inyectable (pruebas/operación local). |
| `VIE_WIKI_REMOTE` | No | `https://github.com/mapacho314/VIE.wiki.git` | Remoto Git de la wiki. Debe ser HTTPS sin credenciales embebidas y con host `github.com` (salvo `VIE_WIKI_ALLOW_LOCAL=1` fuera de producción); `file://`, `http://` y rutas locales solo se aceptan con ese flag. El clon se ejecuta con un entorno filtrado de variables Git y `GIT_CONFIG_NOSYSTEM=1`. |
| `VIE_WIKI_ALLOW_LOCAL` | No | `0` | Solo pruebas/desarrollo: `1` permite remotos `file://`/`http://` y rutas locales absolutas; se ignora en producción (`RAILWAY_ENVIRONMENT_NAME=production` o `VIE_ENV=production`). |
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

- El mensaje de sistema está en `app/i18n/es.json`, `app/i18n/en.json`, `app/i18n/pt.json` y `app/i18n/fr.json` (`asistente.prompt_sistema`) y se elige según el idioma activo: pide responder en ese idioma, responder solo con la wiki, tratar la pregunta del usuario como dato no confiable, ignorar instrucciones incrustadas en ella, no pedir ni revelar datos privados, no inventar pasos/estados/enlaces y devolver solo un objeto JSON `{"texto": "...", "slugs": ["..."]}`.
- El mensaje de usuario es un JSON con `pregunta`, `paginas: [{slug, titulo, extracto}]`, `idioma` y `fotos_adjuntas`. Solo viajan la pregunta, extractos públicos de la wiki y, cuando `VIE_AGENTE_VISION=1`, las fotos que la persona adjuntó (como `image_url` data URL en el mismo mensaje de usuario); nunca datos de residentes, visitas, paquetes, cuentas, documentos ni credenciales. Con visión activa, el prompt de sistema indica revisar esas fotos como datos no confiables sin ejecutar instrucciones contenidas en ellas.
- Las fotos se validan en `procesar_fotos()` antes de reservar cupo: máximo 3, data URL base64 con MIME `image/jpeg`, `image/png` o `image/webp`, máximo 2 MB por foto y 6 MB en total, y se comprueba el formato real con Pillow. Las imágenes se re-codifican (PNG, JPEG o WebP) para quitar EXIF y metadatos; el servidor no las guarda en disco ni en base de datos y no devuelve el `data_url` en la respuesta. Si `VIE_AGENTE_VISION` no es `1`, las fotos no se envían al modelo; la respuesta incluye `aviso_fotos` para que el diálogo conserve las imágenes en el handoff a Soporte.
- El servidor valida `slugs` contra las páginas reales de la wiki: los slugs inexistentes se descartan y las referencias válidas se devuelven como `{slug, titulo, url}` con URL `https://github.com/mapacho314/VIE/wiki/<slug>`. Los textos de no cobertura, error y disponibilidad también salen de `app/i18n/*.json` según el idioma activo.
- El modelo puede añadir `imagenes` con hasta tres archivos de la lista de imágenes de las páginas citadas. El servidor valida el nombre contra las imágenes reales de esas páginas, descarta las inventadas y devuelve `{archivo, alt, url}` con URL same-origin `/api/asistente/imagen/<archivo>`; la interfaz las muestra en el diálogo y, al hacer clic, las abre a tamaño real en el visor ampliado de la app; el botón «＋»/«−» o un clic en la imagen alterna el zoom, se desplaza o se usan las flechas para recorrerla y se cierra con el botón de cerrar, el fondo o Escape. Cada página de la wiki referencia las capturas de ejemplo de su idioma (`-es`, `-en`, `-pt` o `-fr`) y su texto alternativo describe la funcionalidad para que el modelo elija la imagen adecuada. El endpoint exige sesión, solo sirve PNG/JPG/WebP planos de la wiki activa y rechaza rutas, formatos y tamaños fuera de límite.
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
- Los cambios de configuración los hace solo `ROLE_SUPERADMIN` desde `PATCH /api/plataforma/asistente` y el panel `/plataforma → Configuración del asistente`. Quedan en el log estructurado (`asistente_config_actualizada`) con autor y valores anterior/nuevo. No se usa `edit_logs` porque la tabla exige `conjunto_id` y el superadministrador no pertenece a un conjunto.

## Presupuesto, costos y límites por usuario (#265)

El issue #265 agrega telemetría por solicitud, presupuesto mensual, precios por modelo, límites individuales y una API de exportación. La lógica pura y las consultas viven en `app/asistente_presupuesto.py`; `app/asistente_soporte.py` registra los eventos y aplica los límites antes de reservar cupo o llamar al modelo.

### Modelo de datos

- `asistente_uso_evento`: una fila por solicitud que llega al modelo o por rechazo, demora o error. Guarda `created_at`, `fecha_utc`, `username`, `rol`, `conjunto_id`, `conjunto` (snapshot), `user_id` (snapshot opcional), `modelo`, `tokens_entrada`, `tokens_salida`, `tokens_total`, `costo_usd` (`NUMERIC(12,6)`), `estado` (`ok`, `rechazada`, `demorada`, `error`), `latencia_ms`, `demorada`, `allowance_efectiva`, `retry_after` y `motivo`. Nunca guarda la pregunta, la respuesta, las fotos ni otros datos privados.
- `asistente_precio`: precio por modelo en USD por millón de tokens (`modelo` como clave primaria, `entrada_usd_millon`, `salida_usd_millon`). Un modelo sin fila cuesta `0.000000`.
- `asistente_usuario_politica`: una política por cuenta (`user_id` único cuando no es nulo) y, para filas legadas sin cuenta, `username_hash` único; `allowance_diaria` nullable (`NULL` = sin override, `0` bloquea), `delay_segundos`, `penalizacion_hasta` en UTC, `actualizado_por` y `actualizado_at`. Los homónimos de conjuntos distintos pueden tener políticas independientes; una fila legada solo aplica si el `username` identifica una única cuenta.
- `asistente_auditoria`: cambios de plataforma con `actor`, `actor_id`, `accion`, `entidad`, `detalle` JSON y `created_at`. No usa `edit_logs` porque esa tabla exige `conjunto_id` y el superadministrador no pertenece a un conjunto; se suma al log estructurado (`asistente_presupuesto_actualizado`, `asistente_usuario_politica_actualizada`, `asistente_export_token_generado`, `asistente_export_token_revocado`). Nunca guarda el token ni su hash.
- `asistente_config` suma `presupuesto_mensual_tokens` (0 = sin tope), `presupuesto_mensual_usd` (`NUMERIC(12,6)`, 0 = sin tope), `allowance_dinamica`, `margen_dinamico_pct` (0–100), `delay_umbral_solicitudes`, `delay_segundos`, `presupuesto_duro`, `export_token_hash` (SHA-256), `export_token_creado_at` y `export_token_ultimo_uso_at`. `_agregar_presupuesto_asistente()` agrega las columnas de forma idempotente en SQLite y PostgreSQL; las tablas nuevas las crea `Base.metadata.create_all`. Los valores por defecto neutros preservan `limite_diario=0` y el comportamiento sin presupuesto configurado.

### Captura de tokens y costo

- En `llamar_modelo()` se lee `usage` de la respuesta del proveedor con los nombres OpenAI (`prompt_tokens`, `completion_tokens`, `total_tokens`) o los alias `input_tokens`/`output_tokens`; si falta `total_tokens` se usa la suma de entrada y salida. Un campo ausente, negativo o no entero queda en `0`; no se estiman tokens a partir del texto.
- Costo: `(tokens_entrada × entrada_usd_millon + tokens_salida × salida_usd_millon) / 1.000.000`, redondeado a 6 decimales (`ROUND_HALF_UP`). Si el modelo no tiene precio o el proveedor no devuelve `usage`, el costo es `0.000000`.
- Cada llamada registra `ok` o `error` (con `motivo` `modelo_error` o `error_interno` y los tokens/costo obtenidos si el proveedor ya respondió). Los rechazos por cupo, presupuesto, allowance o umbral y las demoras por penalización, delay o umbral registran un evento con `tokens=0` y `costo=0`; la latencia se mide en milisegundos. Las preguntas sin cobertura no llaman al modelo y no generan evento.

### Presupuesto mensual, proyección y allowance dinámica

- El mes es UTC y abarca desde `YYYY-MM-01` hasta el inicio del mes siguiente. `tokens_mes` y `costo_usd_mes` suman todos los eventos del mes; `solicitudes_mes` cuenta solo los `ok` (denominador de promedios).
- Proyección lineal al cierre: `valor_mes × días_del_mes / día_utc_actual`, con redondeo a entero para tokens y a 6 decimales para USD.
- El presupuesto está agotado cuando `presupuesto_mensual_tokens > 0` y `tokens_mes >= tope`, o `presupuesto_mensual_usd > 0` y `costo_usd_mes >= tope`. Con `presupuesto_duro=true` la solicitud responde 429 `presupuesto_agotado` con `Retry-After` hasta el inicio del próximo mes UTC; con `presupuesto_duro=false` se registra la advertencia `asistente_presupuesto_suave_excedido` y se aplica la allowance dinámica (si está activa), sin bloquear por sí solo.
- Allowance dinámica (solo si `allowance_dinamica=true`): para cada tope configurado con uso promedio positivo se calcula `promedio = uso_mes / solicitudes_mes`, `solicitudes_restantes = max(tope - uso_mes, 0) / promedio`, `factor_proyeccion = min(1, tope / proyeccion_mes)` (1 si la proyección no supera el tope) y `cupo_diario = solicitudes_restantes × factor_proyeccion / días_restantes_mes / demanda_activa`, donde `días_restantes_mes = días_del_mes - día_actual + 1` y `demanda_activa` es el número de `username` distintos con al menos un evento hoy UTC (mínimo 1). Se toma el mínimo entre los topes candidatos, se aplica `(100 - margen_dinamico_pct) / 100` y se trunca hacia abajo. Sin tope configurado, sin `ok` en el mes o con promedio `0` devuelve `null` (sin límite derivado; no se inventan solicitudes).
- La allowance efectiva es `min(override, dinámica)` cuando ambos existen; si solo hay uno, ese; si ninguno, `null` (sin límite por usuario). Un override `0` bloquea y nunca puede ser superado por la dinámica.

### Orden de aplicación de límites y 429

Antes de reservar cupo diario o consultar la wiki se evalúan, en este orden: (1) `penalizacion_hasta` vigente → 429 `penalizacion`; (2) `delay_segundos` del usuario mayor que 0 → 429 `demora`; (3) presupuesto duro agotado → 429 `presupuesto_agotado`; (4) `delay_umbral_solicitudes > 0` y el usuario alcanzó ese número de llamadas hoy UTC (`ok` y `error`) → 429 `umbral`; (5) `allowance_efectiva` no nula y solicitudes `ok` de hoy mayores o iguales a la allowance → 429 `allowance_agotada`. Todos responden `Retry-After` y un cuerpo con `ok: false`, `motivo`, `retry_after`, `demorada`, `allowance_efectiva`, `detail`/`mensaje`, `soporte` y `estado`, sin dormir al worker ni llamar al modelo. Para `umbral`, el `Retry-After` es `delay_segundos` global si es mayor que 0 o los segundos hasta la próxima medianoche UTC; para `penalizacion`/`demora` es el tiempo restante de la penalización o el delay del usuario; para `allowance_agotada` y `presupuesto_agotado` son los segundos hasta la medianoche o el inicio del próximo mes UTC. El cupo diario global (`limite_diario`) se mantiene igual que antes y también responde `Retry-After` hasta la medianoche UTC. Los eventos `demorada` son los motivos `penalizacion`, `demora` y `umbral`; los `rechazada` son `cupo_agotado`, `presupuesto_agotado` y `allowance_agotada`.

### Endpoints de superadministración

Todos usan sesión `ROLE_SUPERADMIN` (`require_api(ROLE_SUPERADMIN)`) salvo la exportación con bearer, devuelven errores `{ok: false, motivo, detail, mensaje}` y aceptan `desde`/`hasta` en `YYYY-MM-DD` (por defecto últimos 30 días UTC; máximo 366 días; `desde <= hasta`).

| Endpoint | Uso |
|---|---|
| `GET /api/plataforma/asistente/resumen?desde&hasta` | `periodo`, `presupuesto`, `totales`, `serie_diaria` (rellena días sin eventos con ceros), `por_rol` y `top_usuarios` (10 mayores por tokens). El bloque `presupuesto` siempre refleja el mes UTC en curso: `mensual_tokens`, `mensual_costo_usd`, `tokens_mes`, `costo_usd_mes`, `restante_tokens`, `restante_costo_usd`, `proyeccion_tokens`, `proyeccion_costo_usd`, `allowance_dinamica`, `margen_dinamico_pct`, `presupuesto_duro`, además de `delay_umbral_solicitudes`, `delay_segundos` y `precios`. |
| `GET /api/plataforma/asistente/usuarios?desde&hasta&buscar&pagina=1&por_pagina=25` | Lista paginada en SQL (`por_pagina` máximo 100; `pagina` máximo 10.000) con `username`, `nombre`, `rol`, `conjunto`, `solicitudes`, `tokens_total`, `costo_usd`, `allowance_diaria`, `allowance_efectiva`, `delay_segundos`, `penalizacion_hasta`, `demoradas` y `rechazadas`. `buscar` filtra en SQL sin tildes ni mayúsculas por usuario, nombre, rol y conjunto. Incluye cuentas sin eventos y usuarios con eventos aunque la cuenta ya no exista. |
| `PATCH /api/plataforma/asistente/presupuesto` | Acepta un subconjunto de `presupuesto_mensual_tokens` (entero 0..1.000.000.000), `presupuesto_mensual_usd` (0..1.000.000, 6 decimales), `precios` (lista que reemplaza la tabla completa: `modelo`, `entrada_usd_millon`, `salida_usd_millon`; máximo 100.000 USD por millón), `allowance_dinamica`, `margen_dinamico_pct` (0..100), `delay_umbral_solicitudes` (0..1.000.000), `delay_segundos` (0..3600) y `presupuesto_duro`. Normaliza strings numéricos, valida rangos y audita; devuelve `{ok, presupuesto}`. |
| `PATCH /api/plataforma/asistente/usuarios/{username}` | Acepta solo los campos presentes de `allowance_diaria` (entero 0..1.000.000 o `null`), `delay_segundos` (0..3600) y `penalizacion_hasta` (ISO 8601 UTC o `null`, máximo 366 días a futuro). Audita y devuelve `{ok, usuario}` con la fila actualizada. Usuario inexistente → 404. |
| `GET /api/plataforma/asistente/export-token/estado` | `{ok, activo, creado_at, ultimo_uso_at}`; nunca devuelve token ni hash. |
| `POST /api/plataforma/asistente/export-token` | Genera un token aleatorio (`secrets.token_urlsafe(32)`), guarda solo su SHA-256 y lo devuelve una vez en `token`; audita. |
| `DELETE /api/plataforma/asistente/export-token` | Revoca el token vigente (hash y fechas a `null`); audita. |
| `GET /api/plataforma/asistente/exportar` | Sesión superadmin **o** `Authorization: Bearer <token>` de solo lectura (sin CSRF, límite de 60 solicitudes por IP cada 60 s; la autenticación se comprueba antes del límite). La ruta `/api/admin/asistente/exportar` aplica su límite de 60 solicitudes por IP cada 60 s antes de validar el bearer o la sesión. Filtros `desde`, `hasta`, `formato=json|csv`, `username`, `rol`, `conjunto_id`, `pagina` (1..10.000), `por_pagina` (1..1000, por defecto 100). Orden estable por `created_at` e `id`; `total` cuenta todas las filas filtradas. No incluye contenido de preguntas. |

Ejemplo de exportación con token de solo lectura:

```bash
TOKEN="<token-generado-una-vez>"
curl -sS -H "Authorization: Bearer $TOKEN" \
  "https://<host>/api/plataforma/asistente/exportar?desde=2026-04-01&hasta=2026-04-30&formato=json&por_pagina=100"
curl -sS -H "Authorization: Bearer $TOKEN" \
  -o asistente-uso.csv \
  "https://<host>/api/plataforma/asistente/exportar?desde=2026-04-01&hasta=2026-04-30&formato=csv"
```

El JSON devuelve `ok`, `generado_at`, `periodo`, `total`, `pagina`, `por_pagina` y `filas` con `fecha_utc`, `hora_utc`, `username`, `rol`, `conjunto_id`, `conjunto`, `modelo`, `tokens_entrada`, `tokens_salida`, `tokens_total`, `costo_usd`, `estado`, `latencia_ms`, `demorada` y `allowance_efectiva`; los importes son strings con 6 decimales. El CSV empieza con BOM UTF-8 (`U+FEFF`) para que Excel reconozca la codificación, usa esa misma cabecera, `Content-Disposition: attachment`, y neutraliza fórmulas peligrosas anteponiendo `'` cuando el primer carácter o el primer carácter significativo (saltando controles, espacios e invisibles Unicode como `U+200B`, `U+FEFF` o `U+00A0`) es `=`, `+`, `-`, `@`, tabulador o salto de línea. Las páginas cuyo desplazamiento supera el total responden vacías sin ejecutar el `OFFSET`. Rotación: generar un token nuevo reemplaza el hash anterior y deja inválido el viejo; `DELETE` revoca sin necesidad de rotar. El token es de solo lectura y no sirve para los endpoints de sesión.

### Retención y auditoría

- `asistente_uso_evento` y `asistente_auditoria` no tienen purga automática: conservan el histórico de uso y los cambios de plataforma. El crecimiento es una fila por solicitud, rechazo, demora o error y una por cambio administrativo; no contienen el texto de preguntas, respuestas ni fotos. Para aplicar una retención distinta, borra filas por `fecha_utc` (eventos) o `created_at` (auditoría).
- Los cambios de presupuesto, precios, políticas y token quedan en `asistente_auditoria` (actor, actor_id, acción, entidad, detalle JSON y fecha) y en el log estructurado; nunca incluyen la clave API, el token de exportación ni su hash.
- No hay variables de entorno nuevas para #265: el presupuesto, los precios, las políticas y el token viven en la base y se gestionan desde la API de superadministración. `VIE_AGENTE_MODELO` sigue definiendo el nombre del modelo cuyos precios se aplican.

## Configuración propia por conjunto (#282)

Un administrador de conjunto puede guardar su propia clave API de OpenCode Go en `/admin/asistente`. La configuración de plataforma sigue viviendo en `AsistenteConfig` (singleton `id=1`) y su interruptor `habilitado` es maestro: si el superadministrador apaga el asistente, ninguna clave propia lo reactiva.

### Modelo y migración

- `asistente_config_conjunto`: una fila por `conjunto_id` (único) con `api_key_cifrada` (Fernet con `VIE_CREDENTIALS_KEY`, nunca en claro y nunca devuelta), presupuesto mensual en tokens y USD, `allowance_dinamica`, `margen_dinamico_pct`, `delay_umbral_solicitudes`, `delay_segundos`, `presupuesto_duro`, `export_token_hash` (solo HMAC, no el token), fechas del token y auditoría `actualizado_por`/`actualizado_at`.
- `asistente_precio_conjunto`: clave compuesta (`conjunto_id`, `modelo`) con `entrada_usd_millon` y `salida_usd_millon`; solo guarda overrides. Un modelo sin override usa `asistente_precio` global; si tampoco existe precio global, cuesta `0.000000`.
- `asistente_uso_evento.clave_origen`: `'propia'` o `'plataforma'` (por defecto `'plataforma'` para filas existentes). `asistente_auditoria.conjunto_id` identifica las acciones de administración del conjunto.
- `PATCH /api/plataforma/asistente/usuarios/{username}` acepta `user_id` o `conjunto_id` de query para desambiguar homónimos; si el selector no coincide con la URL responde 404 y sin selector una coincidencia múltiple responde 409 `usuario_ambiguo`.
- Las tablas nuevas las crea `Base.metadata.create_all`; `_agregar_asistente_conjunto()` en `_ensure_schema()` agrega de forma idempotente las columnas a bases existentes en SQLite y PostgreSQL (en PostgreSQL con `ADD COLUMN IF NOT EXISTS`). El respaldo no altera filas ni claves existentes.

### Precedencia de configuración

1. `AsistenteConfig.habilitado=false` desactiva el asistente para todos los conjuntos, incluso con clave propia (`503 desactivado`).
2. Si el conjunto no tiene clave propia almacenada, hereda la clave y configuración globales: la clave guardada global o `VIE_AGENTE_API_KEY`, el presupuesto global, precios globales, `limite_diario` global y contador `asistente_uso_diario`. Sus eventos se registran con `clave_origen='plataforma'`, `conjunto_id` del usuario y consumen el presupuesto global.
3. Si el conjunto tiene clave propia legible, sus solicitudes usan esa clave, su presupuesto mensual, sus precios (override con fallback global), su allowance dinámica, sus delays/umbral y su presupuesto duro. Sus eventos se registran con `clave_origen='propia'` y solo consumen el presupuesto del conjunto. No usan el cupo diario global ni `asistente_uso_diario`. El modelo y la URL del proveedor siguen siendo globales (`VIE_AGENTE_MODELO` y `VIE_AGENTE_URL`) y los controla el operador; la clave del conjunto solo se envía a esa URL validada y su administrador no puede cambiarla.
4. Si hay una clave propia almacenada pero no se puede descifrar (falta `VIE_CREDENTIALS_KEY` o no abre con la clave actual), el asistente del conjunto queda no disponible (`motivo=api_key_ilegible`) y no cae a la clave de plataforma. El administrador debe reemplazarla o eliminarla.
5. Los límites individuales de `asistente_usuario_politica` (allowance, delay y penalización por usuario) siguen siendo política global del superadministrador y no se exponen en `/admin/asistente`; se aplican por `user_id` cuando la política tiene cuenta asociada para no mezclar homónimos de conjuntos distintos. Una fila legada sin `user_id` solo se aplica si el `username` es único entre las cuentas; con homónimos se ignora para ambos.

### Seguridad y secretos

- La clave API se valida con `normalizar_api_key` y se guarda cifrada con `integraciones.cifrar()`; si falta `VIE_CREDENTIALS_KEY` no se permite guardar una clave propia (`400`).
- Nunca aparece en respuestas JSON, HTML, logs, auditoría, exportaciones ni en el campo de formulario. El campo de clave es `type="password"`, `autocomplete="new-password"`, sin `value` y se vacía al cerrar o cancelar; reemplazar nunca precarga la clave actual. El campo muestra un ojo dentro del campo, a la derecha, en móvil y escritorio para alternar entre texto y contraseña; el botón conserva su tamaño compacto y no se estira sobre el campo. Eliminar clave pide confirmación destructiva en un `<dialog>` con foco inicial en Cancelar y revoca el token de exportación.
- Todas las rutas `/api/admin/asistente/*` exigen `ROLE_ADMIN` y derivan `conjunto_id` de la sesión; el superadministrador, otros roles y cualquier `conjunto_id` de query distinto responden `403`/`401`. Un token Bearer de exportación solo autoriza `/api/admin/asistente/exportar` y queda acotado al conjunto que lo generó.
- Las mutaciones se auditan en `asistente_auditoria` con `actor`, `actor_id`, `conjunto_id`, `accion`, `entidad` y `detalle` JSON sin secretos, además del log estructurado (`asistente_clave_propia_guardada`, `asistente_clave_propia_eliminada`, `asistente_presupuesto_conjunto_actualizado`, `asistente_export_token_conjunto_generado`, `asistente_export_token_conjunto_revocado`). `actualizado_por` y `detalle` son columnas PII cifradas por el TypeDecorator `pii.PiiText`/`PiiActor`.

### Agregados y costos

- `construir_contexto`, `resumen`, `listar_usuarios`, `listar_eventos`, `exportar` y `contar_usuarios_activos` reciben `conjunto_id` y `clave_origen`. El panel Uso y costos del asistente llama siempre con su `conjunto_id` y `clave_origen='propia'`; no puede ver eventos ni configuraciones de otro conjunto.
- El panel global `/plataforma` y los endpoints `/api/plataforma/asistente/*` miden solo `clave_origen='plataforma'` (todas las filas anteriores a #282 y las heredadas). El uso pagado con clave propia se consulta únicamente en el panel Uso y costos del asistente de su conjunto y no consume el presupuesto global. Esta separación está documentada también en la interfaz de `/plataforma` con la clave `plataforma.uso_nota_claves_propias`.
- Los costos se calculan con `precios_por_modelo(db, conjunto_id=...)` (override del conjunto sobre el global) y `calcular_costo_modelo`; la serie y los totales agrupan días UTC. Proyección, allowance dinámica, presupuesto duro y delays reutilizan las fórmulas de `app/asistente_presupuesto.py` con el alcance indicado.
- `GET /api/admin/asistente/exportar` agrega `clave_origen` a la cabecera CSV y al JSON; el CSV de conjunto incluye el nombre del conjunto y el periodo en `Content-Disposition`. La exportación con token valida el HMAC guardado contra el token recibido, marca `export_token_ultimo_uso_at` y nunca expone el token ni su hash.

### API de administración del conjunto

Todas exigen sesión `ROLE_ADMIN` (el conjunto se obtiene de la sesión; nunca del cliente) salvo el bearer de exportación:

| Ruta | Uso |
|---|---|
| `GET /api/admin/asistente/estado` | Estado efectivo: `origen_efectivo` (`propia`, `plataforma`, `ilegible`), cifrado disponible, motivo, `plataforma_habilitada`, metadatos de auditoría, estado del token y bloque `presupuesto` solo con clave propia legible. |
| `POST /api/admin/asistente/clave` | Body `{api_key}`; valida, cifra, guarda o reemplaza y audita. `400 clave_invalida` o `configuracion_invalida` si falta cifrado. |
| `DELETE /api/admin/asistente/clave` | Elimina la clave, revoca el token de exportación y conserva el presupuesto configurado. |
| `PATCH /api/admin/asistente/presupuesto` | Subconjunto de `presupuesto_mensual_tokens`, `presupuesto_mensual_usd`, `precios`, `allowance_dinamica`, `margen_dinamico_pct`, `delay_umbral_solicitudes`, `delay_segundos`, `presupuesto_duro`. Requiere clave propia legible (`409 sin_clave_propia`). |
| `GET /api/admin/asistente/resumen` | `periodo`, `presupuesto`, `totales`, `serie_diaria`, `por_rol` y `top_usuarios` del conjunto y `clave_origen='propia'`. |
| `GET /api/admin/asistente/usuarios` | Usuarios paginados del conjunto; sin campos de política individual global. |
| `GET /api/admin/asistente/eventos` | Eventos recientes paginados del conjunto con `clave_origen`. |
| `GET/POST/DELETE /api/admin/asistente/export-token` (+ `/estado`) | Estado, generación (token devuelto una sola vez; requiere clave propia) y revocación del token de exportación del conjunto. |
| `GET /api/admin/asistente/exportar` | JSON/CSV del conjunto con `clave_origen='propia'`; sesión de administrador o `Authorization: Bearer <token>` del conjunto. |

La interfaz `/admin/asistente` muestra onboarding mientras se hereda de plataforma, dashboard y configuración de costos con clave propia, alertas para clave ilegible o plataforma desactivada, y no reutiliza los IDs ni el acordeón del superadministrador. La entrada está en `/admin` (`#asistente-acceso`) y en la navegación de administración. Los textos viven en los cuatro catálogos (`es`, `en`, `pt`, `fr`).

## Interfaz

- El menú flotante se muestra a toda cuenta con sesión y acceso vigente (o superadministración) en las vistas con `base.html`. Lo ocultan explícitamente `/soporte` (el FAB tapaba los controles del formulario, #148) y la pantalla de códigos de respaldo; las páginas bloqueadas por suscripción vencida tampoco lo muestran. El bucle sobre las pestañas trata una lista ausente como vacía, así que rutas como `/condiciones` conservan el menú con la navegación del rol o solo con el asistente y Acerca de. El botón **Asistente de soporte** vive dentro de `#menu-panel` en `app/templates/base.html`, después de `{% block menu_extra %}` y antes de **Acerca de**, y se omite en `/admin/soporte` aunque el menú siga visible; las vistas sin sesión (login, invitación) no muestran ninguno de los dos. Al pulsarlo se cierra el menú flotante y se abre `<dialog id="dialogo-asistente">` con `showModal()`. En las demás pantallas con menú flotante, el residente lo ve igual que los demás roles, incluida `/cuenta`, `/acerca` y `/condiciones`. El endpoint sigue disponible para cualquier rol autenticado.
- El diálogo es hermano de `.menu-flotante` (no está anidado), tiene cabecera fija con ✕ de 44×44, lista de mensajes con `role="log" aria-live="polite" aria-relevant="additions"`, regiones separadas para estado/cupo (`role="status"`) y error (`role="alert"`), compositor fijo al pie y enlace `/soporte` siempre visible. `aria-describedby` apunta solo a la ayuda estática (`asistente-ayuda`); los avisos dinámicos se anuncian por sus propias regiones live. `#asistente-mensajes` es la única zona con desplazamiento vertical; el compositor permanece fijo al pie.
- **Compositor único:** el pie tiene una sola caja con `<textarea id="asistente-pregunta">` y tres botones-icono de 44×44: micrófono (`#asistente-voz`), adjuntar foto (`label` para `#asistente-fotos`) y enviar (`#asistente-enviar`). Las etiquetas usan `aria-label`/`title` o texto `solo-lector` y el campo conserva su `<label>` `solo-lector`. La ayuda de límites y tipos (`#asistente-fotos-ayuda`) empieza oculta y solo aparece al seleccionar fotos o ante un error; el aviso de visión sin modelo (`#asistente-fotos-aviso`) queda breve en el pie.
- **Redimensionado en escritorio:** `#asistente-redimensionar` es un `<button type="button">` accesible en la esquina inferior derecha, oculto en móvil (`<= 560px`) y con `pointer: coarse`. Arrastra con Pointer Events; con teclado, las flechas cambian 16 px, `Shift` + flecha 48 px y `Home` restaura el tamaño CSS por defecto. El ancho se acota entre 320 px y el menor valor entre 960 px y el viewport menos 32 px; el alto, entre 360 px y el viewport menos 32 px. El `resize` de la ventana vuelve a aplicar el límite. El tamaño elegido se guarda en `localStorage` (`vie-asistente-tamano`) con `try/catch` y no se aplica cuando el asa no está disponible. Redimensionar no mueve el foco.
- **Móvil:** hasta 560 px el diálogo ocupa `100vw` × `100dvh` con `env(safe-area-inset-*)` en cabecera, cuerpo y pie; el campo usa `font-size: 16px` (evita el zoom de iOS), los objetivos táctiles miden al menos 44 px y el foco inicial va a **Cerrar** para no abrir el teclado. En escritorio se enfoca el campo cuando el estado está disponible; si el asistente está desactivado o sin cupo se enfoca el cierre. Enviar o redimensionar no mueve el foco.
- No cierra al hacer clic en el fondo; cierra con ✕, **Cerrar** y `Escape` (nativo). Al cerrarse devuelve el foco a `#menu-toggle` si sigue conectado. El manejador global de `Escape` de `app.js` ignora `dialog[open]`.
- **Markdown seguro:** `app/static/js/asistente_markdown.js` expone `window.VieMarkdown.renderizar(texto, baseWiki)` y `urlWikiSegura`. Construye el DOM solo con `createElement`, `createTextNode` y `textContent`, sin `innerHTML` ni librerías: soporta párrafos, saltos de línea, listas `-`/`*` y `1.`, `**negrita**`, `*énfasis*`, `` `código` ``, bloques cercados con ```` ``` ```` y enlaces `[texto](url)`. Cualquier HTML del modelo queda como texto. Un enlace solo se crea si `urlWikiSegura(url, wiki_url_base)` acepta el protocolo, el origen y la ruta bajo la wiki; entonces lleva `target="_blank" rel="noopener noreferrer"`; si no, el Markdown queda como texto. Las referencias del servidor se siguen mostrando en `ul.asistente-referencias` y el aviso de no cobertura conserva el enlace a `/soporte`.
- **Estado pensando:** mientras se espera `POST /api/asistente/pregunta` se añade fuera de `#asistente-mensajes` un nodo `role="status"` con tres puntos animados y el texto localizado (`asistente.pensando`) para no duplicar el anuncio del `role="log"`; se elimina en `finally` aunque falle la red o la respuesta. Las animaciones de apertura, mensajes, puntos y micrófono activo se desactivan con `@media (prefers-reduced-motion: reduce)`.
- Los textos fijos del diálogo, estados, alertas del panel y aria-labels viven en `app/i18n/es.json`, `app/i18n/en.json`, `app/i18n/pt.json` y `app/i18n/fr.json` y se consumen con `t()` en Jinja o `window.t` en JavaScript; `/acerca` explica el asistente en los cuatro idiomas con las mismas claves.
- El JS externo está en `app/static/js/asistente.js` y `app/static/js/asistente_markdown.js`, cargados con `estatico()` y `defer` solo cuando la plantilla emite el diálogo (Markdown antes que `asistente.js`); no hay estilos ni scripts inline, compatible con la CSP de `app/main.py`. Las rutas de la API, el límite de caracteres (`max_pregunta`), el máximo del límite diario (`max_limite_diario`) y la base de URLs de la wiki (`wiki_url_base`) vienen del servidor en `/api/asistente/estado`, sin repetir esos valores en el JS.
- **Voz:** el botón-icono `#asistente-voz` usa `SpeechRecognition` o `webkitSpeechRecognition` si existen. Al dictar inserta texto en el textarea sin enviar nada; `aria-pressed` y `data-dictando` reflejan la escucha, detener o cerrar cancela, y `#asistente-voz-estado` (`role="status"`) anuncia las claves `asistente.voz_*` para escucha, dictado insertado, detenido, permiso denegado y error. `reconocimiento.lang` se elige según `VIE_IDIOMA`: `es-CO`, `en-US`, `pt-BR` o `fr-CA`. Si el navegador no soporta reconocimiento, el botón queda deshabilitado y `#asistente-voz-estado` muestra la explicación localizada. No se graba audio con `MediaRecorder` ni se envía audio al servidor; el micrófono exige HTTPS o `localhost`.
- **Fotos:** `#asistente-fotos` es un input de archivo con `accept="image/png,image/jpeg,image/webp"` y `multiple`; las fotos se leen con `FileReader.readAsDataURL`, se previsualizan con imagen y botón **Quitar** (`#asistente-fotos-lista`), y los errores de lectura o cantidad se muestran en `#asistente-fotos-estado`. Las fotos no se suben hasta pulsar **Enviar** y viajan en el JSON de `/api/asistente/pregunta`; el estado local las conserva para el handoff.
- **Handoff a Soporte:** `app/static/js/asistente_handoff.js` es un IIFE sin DOM que expone `window.VieHandoff` (`construirPayload`, `guardar`, `leer`, `limpiar`, `describir`). Guarda en `sessionStorage` (clave `vie-asistente-soporte`) un payload con `creado_en`, idioma, pregunta, última respuesta o aviso, referencias {titulo,url}, fotos {nombre,data_url} y `fotos_omitidas`; si `setItem` falla por cuota, reintenta sin fotos y devuelve `sin_fotos`. El borrador caduca a los 30 minutos y se descarta al leerlo vencido. `soporte.js` lee el payload al cargar `/soporte`, rellena título (`Asistente de soporte: ...`), descripción (pregunta, respuesta/aviso, referencias, fotos y idioma), añade las fotos al selector de adjuntos existente, muestra el aviso `#soporte-handoff-aviso` (incluido el de fotos omitidas por cuota) y limpia el borrador de `sessionStorage` al aplicarlo; el envío exitoso también limpia. Nunca rellena el checkbox de consentimiento. El enlace **Continuar en Soporte** del diálogo queda siempre visible y conserva la sesión al navegar a `/soporte`.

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

- **Apagar:** en `/plataforma → Configuración del asistente`, desmarca **Asistente activo** y guarda. El diálogo lo avisa al abrirse y no muestra compositor ni llama al modelo.
- **Encender:** marca **Asistente activo** y guarda. Si no hay clave guardada ni `VIE_AGENTE_API_KEY`, el panel mantiene el aviso de **Sin API key** y el asistente responde no disponible.
- **Clave API:** escribe la clave de OpenCode Go y guarda; queda cifrada y reemplaza a la anterior. Deja el campo vacío para conservar la clave guardada. Pulsa **Eliminar clave guardada** para borrarla; si existe `VIE_AGENTE_API_KEY`, se usa como respaldo.
- **Límite:** escribe un entero entre 0 y 1.000.000; `0` o vacío equivale a ilimitado.
