# Soporte: reportes con capturas y videos

[Español](soporte.md) | [English](soporte-en.md) | [Português](soporte-pt.md) | [Français](soporte-fr.md)

Cualquier cuenta autenticada puede reportar un error, una sugerencia u otro
problema desde `/soporte`, con hasta 4 imágenes o videos. La app guarda el
reporte y sus adjuntos antes de intentar publicarlo; si GitHub no está
configurado o falla, el reporte no se pierde y administración lo reintenta desde
`/admin/soporte`.

El issue se crea en el repositorio configurado con el contexto que permite
reproducir el problema: tipo, conjunto, rol y usuario, pantalla, versión
desplegada, navegador y fecha.

## Flujo

1. La persona completa tipo, título, descripción y adjuntos, y autoriza la
   publicación. Sin esa casilla la API rechaza el envío.
2. La API valida el contenido y los archivos, guarda el `Feedback` y sus
   `FeedbackAttachment` en la base, y escribe los archivos en
   `VIE_FEEDBACK_DIR`.
3. Si hay token, el módulo `app/github_issues.py` reutiliza o crea el release
   `feedback-media`, sube los adjuntos como assets y crea el issue.
4. Si el reporte se guardó, la respuesta llega con `200`: `estado` vale
   `enviado`, `pendiente` o `error`, y `issue_url` queda vacío hasta que exista
   el issue. Un envío inválido responde `4xx` y no guarda nada.

En el campo de adjuntos, **Tomar foto** abre la cámara con vista previa en
escritorio (**Capturar foto** entrega un JPEG del cuadro) o usa la cámara nativa
en móvil; **Elegir archivo** también está disponible. En escritorio el diálogo pide la
cámara guardada en **Configuración de cámara** (ese diálogo está en `/guarda`,
`/guarda/paquetes` y `/developer`, pero la preferencia se comparte en este navegador); si no está
disponible, usa la automática, lo avisa y conserva la preferencia. En móvil el selector
nativo no admite `deviceId`. La compresión actual no cambia: una imagen de más de 5 MB se
reduce antes de enviarse.

Un fallo al crear el issue deja el reporte en `error`. Un fallo del release o de
un asset **no** lo deja en `error`: el issue se crea igual y el cuerpo incluye
una nota con los adjuntos que no se pudieron publicar.

## Activar la publicación

### Token de GitHub

El token necesita permisos sobre el repositorio donde se publican los issues:

| Tipo de token | Permisos |
|---|---|
| Fine-grained | Acceso al repositorio `mapacho314/VIE`; **Issues: Read and write** y **Contents: Read and write** (los assets del release usan Contents) |
| Clásico | `repo`; si el repositorio es público basta `public_repo` |

Configura `VIE_GITHUB_TOKEN` en el entorno. En Railway va como variable del
servicio; en local, en `.env`. El token se lee en cada
llamada y nunca se escribe en los logs ni en el campo `error` del reporte.

`VIE_GITHUB_REPO` define el repositorio y por defecto es `mapacho314/VIE`.
`VIE_GITHUB_API_URL` y `VIE_GITHUB_UPLOADS_URL` existen para apuntar a un
servidor de prueba; en producción se dejan en sus valores por defecto
(`https://api.github.com` y `https://uploads.github.com`).

### Release de adjuntos

El módulo busca el release por la etiqueta `feedback-media`. Si no existe, lo
crea como *prerelease* con el nombre «Adjuntos de soporte» y el cuerpo «Capturas
y videos de reportes.». Cada asset se sube con el MIME del adjunto y el nombre
`<uuid corto>-<nombre original saneado>`, para que dos archivos con el mismo
nombre no choquen.

La URL pública del asset se guarda en `public_url`. Un reintento sube solo los
adjuntos que todavía no la tienen, así no duplica assets ya publicados.

## Privacidad

- El issue y los assets son **públicos**. El formulario lo advierte y exige
  consentimiento explícito en cada envío.
- La descripción se publica tal cual, salvo las menciones: cada `@` se reemplaza
  por `@` más un espacio de ancho cero para que GitHub no notifique a nadie.
  El título del issue recibe el mismo tratamiento.
- No se deben adjuntar claves, documentos de identidad ni datos de terceros. La
  app no puede detectarlos; la advertencia y la revisión antes de enviar son la
  barrera.
- Los archivos viven en `VIE_FEEDBACK_DIR`, fuera de `app/static`, con un nombre
  aleatorio de 32 caracteres hexadecimales y la extensión derivada del MIME. La
  descarga exige sesión de administración del mismo conjunto; el
  superadministrador puede descargar los de cualquier conjunto.
- `page_url` y el user-agent se truncan antes de guardarse. La ruta se guarda
  relativa, sin dominio.

## Límites

| Dato | Límite |
|---|---|
| Tipo | `error`, `sugerencia` u `otro` |
| Título | 5 a 160 caracteres |
| Descripción | 20 a 6000 caracteres |
| Adjuntos por reporte | 4 |
| Imagen PNG, JPEG o WebP | 5 MB cada una; se verifica con Pillow |
| Video WebM, MP4 o MOV | 15 MB cada uno |
| Total de adjuntos | 25 MB |
| Reportes por cuenta | 5 cada hora |

La extensión del archivo guardado sale del MIME declarado y permitido, nunca del
nombre original. Los archivos se leen por bloques de 64 KiB y el envío se corta
con `413` en cuanto un archivo o el total supera su límite.

## Estados y reintento

| Estado | Qué significa |
|---|---|
| `pendiente` | El reporte está guardado; falta el token o la configuración. |
| `error` | No se pudo crear el issue. El detalle queda en `error`, truncado a 2000 caracteres. |
| `enviado` | El issue existe; `issue_number` e `issue_url` apuntan a él. |

Administración reintenta desde `/admin/soporte` o con
`POST /api/admin/feedback/{uuid}/reintentar`. Si el reporte ya está `enviado`,
la llamada devuelve su estado actual sin crear otro issue. Los assets que ya
tienen `public_url` no se vuelven a subir.

## Endpoints

| Método y ruta | Rol | Qué hace |
|---|---|---|
| `POST /api/feedback` | Cualquier cuenta autenticada | Recibe el multipart, guarda el reporte y sus adjuntos, e intenta publicarlo |
| `GET /api/admin/feedback` | Admin o superadministrador | Lista hasta 200 reportes, el último primero; admin ve solo su conjunto |
| `POST /api/admin/feedback/{uuid}/reintentar` | Admin o superadministrador | Reintenta la publicación de un reporte del alcance |
| `GET /api/feedback/{uuid}/adjunto/{adjunto_uuid}` | Admin o superadministrador | Descarga el adjunto si el reporte está en su alcance |

## Diagnóstico

1. Revisa `status` y `error` en el reporte. El mensaje guardado es el último
   fallo de GitHub, sin token y truncado.
2. **401**: el token no es válido o venció. Genera otro y actualiza la variable.
3. **403**: al token le faltan permisos o no tiene acceso al repositorio.
4. **404**: revisa `VIE_GITHUB_REPO` y que el token pueda ver el repositorio. Un
   404 al buscar el release es normal: el módulo lo crea después.
5. **Timeout o error de conexión**: el límite es de 20 segundos por petición.
   Comprueba la salida a `api.github.com` y `uploads.github.com`.
6. **No se guardan los adjuntos**: verifica que `VIE_FEEDBACK_DIR` exista o se
   pueda crear y que el proceso tenga permiso de escritura.
7. **Despliegue en Railway**: el disco del servicio es efímero. Un adjunto
   guardado y todavía no publicado se pierde al redesplegar; el issue se crea
   igual, con la nota de que no se pudo subir. No uses esta carpeta como
   archivo permanente.

Para probar sin tocar GitHub, apunta `VIE_GITHUB_API_URL` y
`VIE_GITHUB_UPLOADS_URL` a un servidor local que responda los mismos endpoints.
La suite `tests/test_soporte.py` lo hace con `ThreadingHTTPServer`.

## Variables

| Variable | Descripción | Por defecto |
|---|---|---|
| `VIE_GITHUB_TOKEN` | Token que publica issues y assets | vacío: los reportes quedan pendientes |
| `VIE_GITHUB_REPO` | Repositorio destino | `mapacho314/VIE` |
| `VIE_GITHUB_API_URL` | API de GitHub; solo para pruebas | `https://api.github.com` |
| `VIE_GITHUB_UPLOADS_URL` | Servidor de uploads; solo para pruebas | `https://uploads.github.com` |
| `VIE_FEEDBACK_DIR` | Carpeta local de adjuntos | `data/feedback` |
| `VIE_APP_VERSION` | Versión que se muestra en el issue; si falta se usa `RAILWAY_GIT_COMMIT_SHA` | vacío |

## Retención

Los reportes y sus adjuntos se conservan para dar seguimiento. Para cuentas
pagadas no hay purga automática: si el reporte se publicó, el issue y los assets
siguen en GitHub aunque se borre la copia local. La excepción es la baja de una
prueba gratuita vencida: `purgar_pruebas_vencidas` borra los reportes y adjuntos
locales del Conjunto (incluidos los archivos en `VIE_FEEDBACK_DIR`) junto con sus
datos; los issues y assets ya publicados en GitHub no se borran automáticamente.
El responsable debe definir un plazo y borrar ambos lados.
