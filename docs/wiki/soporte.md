**Idioma / Language:** Español | [English](soporte-en) | [Português](soporte-pt) | [Français](soporte-fr)

# Soporte

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

Cualquier cuenta autenticada puede enviar un reporte desde `/soporte` para reportar un error, una sugerencia u otro problema. El reporte se publica como issue en el repositorio de GitHub del proyecto, con el contexto necesario para reproducirlo.

![Formulario /soporte para enviar un error, sugerencia u otro reporte con adjuntos y consentimiento.](soporte-es.webp)

*Ejemplo de la app: Formulario /soporte para enviar un error, sugerencia u otro reporte con adjuntos y consentimiento.*

## Enviar un reporte

1. Abre `/soporte` y elige el tipo: **error**, **sugerencia** u **otro**.
2. Escribe un título y una descripción; adjunta hasta 4 imágenes o videos si hace falta. **Tomar foto** abre la cámara con vista previa en escritorio y usa la cámara nativa en móvil; también puedes elegir un archivo. En escritorio el diálogo pide la cámara elegida en **Configuración de cámara** (el diálogo está en `/guarda`, `/guarda/paquetes`, `/admin/historial` por el menú flotante y `/developer`; en `/soporte` es un botón en línea junto a los controles de foto, y esta pantalla no tiene menú flotante ni asistente; `/admin/soporte` no tiene configuración de cámara; la preferencia se comparte en este navegador) y, si no está disponible, usa la automática con aviso y conserva la preferencia; en móvil el selector nativo no admite `deviceId`.
3. Marca la casilla de consentimiento. Sin ella la app rechaza el envío.
4. Envía el formulario.

La app completa el contexto: conjunto, rol y usuario, pantalla, versión desplegada, navegador y fecha. El reporte se guarda antes de intentar publicarlo, así que no se pierde si GitHub no está configurado o falla.

![Formulario /soporte para enviar un error, sugerencia u otro reporte con adjuntos y consentimiento.](soporte-es.webp)

*Ejemplo de la app: Formulario /soporte para enviar un error, sugerencia u otro reporte con adjuntos y consentimiento.*

![Formulario /soporte precargado desde el asistente con la pregunta, la respuesta, referencias y una foto adjunta.](soporte-handoff-es.webp)

*Ejemplo de la app: Formulario /soporte precargado desde el asistente con la pregunta, la respuesta, referencias y una foto adjunta.*

![Diálogo Configuración de cámara para elegir cámara, estabilización por ráfaga y restauración con IA.](configuracion-camara-es.webp)

*Ejemplo de la app: Diálogo Configuración de cámara para elegir cámara, estabilización por ráfaga y restauración con IA.*

## Límites

| Dato | Límite |
|---|---|
| Tipo | `error`, `sugerencia` u `otro`. |
| Título | 5 a 160 caracteres. |
| Descripción | 20 a 6000 caracteres. |
| Adjuntos por reporte | 4. |
| Imagen PNG, JPEG o WebP | 5 MB cada una; se verifica con Pillow. |
| Video WebM, MP4 o MOV | 15 MB cada uno. |
| Total de adjuntos | 25 MB. |
| Reportes por cuenta | 5 cada hora. |

El envío completo del formulario no puede superar 32 MiB; si se supera, la app responde `413` sin guardar el reporte.

![Formulario /soporte para enviar un error, sugerencia u otro reporte con adjuntos y consentimiento.](soporte-es.webp)

*Ejemplo de la app: Formulario /soporte para enviar un error, sugerencia u otro reporte con adjuntos y consentimiento.*

## Privacidad

- **El issue y sus adjuntos son públicos.** No adjuntes claves, documentos de identidad ni datos de terceros; la app no puede detectarlos y la advertencia y tu revisión antes de enviar son la barrera.
- Las menciones `@` del título y la descripción se neutralizan para que GitHub no notifique a nadie.
- Los archivos se guardan fuera de `app/static`, con nombre aleatorio, y su descarga exige sesión de administración del mismo conjunto (o superadministración).
- Si los reportes pertenecen a una cuenta en prueba gratuita, el barrido de baja al día 30 borra los reportes y adjuntos locales junto con los datos del Conjunto; los issues y assets ya publicados en GitHub siguen públicos y no se borran automáticamente.
- `page_url` y el user-agent se truncan; la ruta se guarda relativa, sin dominio.

![Formulario /soporte precargado desde el asistente con la pregunta, la respuesta, referencias y una foto adjunta.](soporte-handoff-es.webp)

*Ejemplo de la app: Formulario /soporte precargado desde el asistente con la pregunta, la respuesta, referencias y una foto adjunta.*

## Estados y reintento

```mermaid
stateDiagram-v2
  [*] --> enviado: Se crea el issue en GitHub
  [*] --> pendiente: No hay token o configuración
  [*] --> error: Falla la creación del issue
  pendiente --> enviado: Administración reintenta
  error --> enviado: Administración reintenta
```

| Estado | Qué significa |
|---|---|
| `pendiente` | El reporte está guardado; falta el token o la configuración de GitHub. |
| `error` | No se pudo crear el issue; el detalle queda guardado, truncado y sin token. |
| `enviado` | El issue existe; `issue_number` e `issue_url` apuntan a él. |

Un fallo del release de adjuntos no impide crear el issue: el issue se crea igual con una nota en el cuerpo sobre los adjuntos que no se pudieron publicar. Un envío inválido responde 4xx y no guarda nada.

Administración revisa los reportes del conjunto en `/admin/soporte` y reintenta los que están `pendiente` o `error`. Si un reporte ya está `enviado`, el reintento devuelve su estado actual sin crear otro issue; los adjuntos ya publicados no se vuelven a subir. La lista de reportes muestra el total, «Página X de Y» y un salto directo a la página.

![Pantalla /admin/soporte con los reportes del conjunto y la acción para reintentar publicarlos.](admin-soporte-es.webp)

*Ejemplo de la app: Pantalla /admin/soporte con los reportes del conjunto y la acción para reintentar publicarlos.*

## Asistente de soporte

El botón flotante de la app incluye **Asistente de soporte**, un diálogo para preguntas de uso que responde con la wiki de VIE como única fuente y cita las páginas usadas. Si la wiki no cubre la pregunta, si el asistente está desactivado o sin cupo, o si falla el modelo o la wiki, el enlace **Continuar en Soporte** abre este formulario con un borrador de la pregunta, la última respuesta o aviso, las referencias, las fotos adjuntas si caben y el idioma. Nada se publica automáticamente: revisa el texto, adjunta lo que falte y marca el consentimiento antes de enviar; el borrador se limpia tras un envío exitoso. El asistente solo orienta: no reporta errores ni consulta datos de residentes, visitas o paquetes. Detalle en [Asistente de soporte](asistente-de-soporte).

![Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.](asistente-dialogo-es.webp)

*Ejemplo de la app: Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.*

![Formulario /soporte precargado desde el asistente con la pregunta, la respuesta, referencias y una foto adjunta.](soporte-handoff-es.webp)

*Ejemplo de la app: Formulario /soporte precargado desde el asistente con la pregunta, la respuesta, referencias y una foto adjunta.*

## Configuración de publicación

La publicación requiere `VIE_GITHUB_TOKEN` en el entorno de la app, con permisos de **Issues: Read and write** y **Contents: Read and write** sobre `mapacho314/VIE` (o `repo` en un token clásico). El repositorio se configura con `VIE_GITHUB_REPO` (por defecto `mapacho314/VIE`). El token se lee en cada llamada y nunca se escribe en logs ni en el campo de error.

Sin token, los reportes quedan `pendiente` y administración los reintenta cuando la publicación esté configurada. La guía completa de permisos, release `feedback-media` y diagnóstico está solo en el repositorio: [`docs/soporte.md`](https://github.com/mapacho314/VIE/blob/main/docs/soporte.md).

![Pantalla /admin/soporte con los reportes del conjunto y la acción para reintentar publicarlos.](admin-soporte-es.webp)

*Ejemplo de la app: Pantalla /admin/soporte con los reportes del conjunto y la acción para reintentar publicarlos.*
