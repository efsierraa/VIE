**Idioma / Language:** Español | [English](asistente-de-soporte-en) | [Português](asistente-de-soporte-pt) | [Français](asistente-de-soporte-fr)

# Asistente de soporte

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

El botón flotante de la app incluye **Asistente de soporte**, disponible para cualquier cuenta con sesión en las pantallas que muestran el menú flotante (no aparece en login, invitación, `/soporte` ni `/admin/soporte`). Abre un diálogo para resolver dudas de uso sin salir de la app. El menú flotante aparece en toda pantalla con sesión y acceso vigente (o superadministración), salvo `/soporte`, los códigos de respaldo del segundo factor y las pantallas bloqueadas por suscripción vencida; en `/admin/soporte` el menú sigue disponible sin el asistente.

![Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.](asistente-dialogo-es.webp)

*Ejemplo de la app: Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.*

## Cómo usarlo

1. Toca el botón flotante y elige **Asistente de soporte**.
2. Escribe la pregunta en el campo del pie. Los iconos de micrófono, foto y enviar están dentro del mismo compositor. Con teclado, `Enter` envía y `Shift+Enter` hace un salto de línea.
3. Mientras el asistente responde se muestra **Pensando…** con puntos animados. La respuesta se formatea con párrafos, negritas, listas, código y enlaces a la wiki; el HTML que venga en la respuesta se muestra como texto.
4. La respuesta incluye enlaces a las páginas de la wiki de VIE que la respaldan. Si la wiki no cubre la pregunta, el asistente lo dice y ofrece el enlace a `/soporte`.
5. En escritorio, el asa de la esquina inferior derecha cambia el tamaño del diálogo con el puntero o con el teclado (flechas de 16 px, `Shift` + flecha de 48 px y `Home` para restablecer); el tamaño se recuerda en el navegador. En móvil el diálogo ocupa toda la pantalla y el compositor queda fijo al pie.
6. Cierra el diálogo con **✕**, con **Cerrar** o con `Escape`.

El enlace a **Soporte** permanece visible dentro del diálogo. El asistente solo orienta sobre el uso de la app; para reportar un error o pedir un cambio se usa el formulario de `/soporte`. Si el sistema tiene activada la reducción de movimiento, las animaciones no se reproducen.

![Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.](asistente-dialogo-es.webp)

*Ejemplo de la app: Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.*

## Voz y fotos

- **Dictar la pregunta:** el icono de micrófono del compositor usa el reconocimiento de voz del navegador (Web Speech API) cuando está disponible y se ilumina mientras escucha. El texto dictado se inserta en el campo, se puede editar antes de enviar y no se graba ni se envía audio; el micrófono requiere HTTPS o `localhost`. Si el navegador no lo soporta, el botón queda deshabilitado con un aviso visible; si se deniega el permiso, el diálogo lo indica y permite escribir normalmente.
- **Fotos:** el icono de foto adjunta hasta **3 fotos JPEG, PNG o WebP**, de **2 MB cada una** y **6 MB en total**, con vista previa y botón **Quitar**. El texto con los límites y tipos aparece al seleccionar fotos o ante un error, no de forma permanente. El servidor verifica el MIME y el contenido real con Pillow, re-codifica las imágenes para quitar metadatos y no las guarda. El modelo recibe las fotos solo si la plataforma configuró un modelo con visión (`VIE_AGENTE_VISION=1`); si no, muestra un aviso, no analiza las imágenes y las conserva para el borrador de Soporte.
- **Handoff a Soporte:** el enlace **Continuar en Soporte** del diálogo abre `/soporte` con un borrador en `sessionStorage` que incluye la pregunta, la última respuesta o aviso, las referencias citadas, las fotos adjuntas si caben y el idioma. Nada se publica automáticamente: la persona revisa el formulario y marca el consentimiento; el borrador se limpia al precargarse en Soporte o tras un envío exitoso y caduca a los 30 minutos. Si la cuota de `sessionStorage` omite las fotos, el formulario lo avisa para volver a adjuntarlas.

![Asistente de soporte con una foto adjunta, vista previa, botón Quitar y aviso de que el modelo no analiza fotos.](asistente-fotos-es.webp)

*Ejemplo de la app: Asistente de soporte con una foto adjunta, vista previa, botón Quitar y aviso de que el modelo no analiza fotos.*

## Disponibilidad y límite diario

- **Desactivado:** si la superadministración de plataforma apagó el asistente, el diálogo muestra un aviso persistente y oculta el campo de pregunta.
- **Sin cupo:** el límite diario es **global para toda la plataforma** y se reinicia a medianoche UTC. Al agotarse, el diálogo avisa que se agotó el cupo del día, conserva el texto escrito para copiarlo y ofrece `/soporte`. La pregunta no se envía al modelo.
- **Sin configurar:** si no hay clave API guardada en el panel ni `VIE_AGENTE_API_KEY` en el entorno, el asistente responde no disponible y remite a `/soporte`.
- **Wiki no disponible:** si no se puede leer la wiki ni hay copia en caché, la app muestra un error controlado con enlace a `/soporte` en lugar de inventar una respuesta.

El estado se consulta al abrir el diálogo, de modo que un cambio de configuración o el reinicio del cupo se reflejan al reabrirlo. El contador de solicitudes se guarda en la base de datos y sobrevive reinicios y cierres de sesión.

![Configuración global del asistente: activo, clave API cifrada y límite diario.](plataforma-asistente-config-es.webp)

*Ejemplo de la app: Configuración global del asistente: activo, clave API cifrada y límite diario.*

## Privacidad

El asistente no consulta ni devuelve datos privados de residentes, visitas, paquetes, documentos ni cuentas. Al proveedor del modelo solo se envían la pregunta escrita por la persona, las fotos que ella adjunte cuando el modelo tenga visión y extractos de páginas públicas de la wiki de VIE. El dictado no envía ni almacena audio; las fotos no se guardan en el servidor y el borrador de Soporte vive solo en la sesión del navegador hasta enviar el formulario con consentimiento. El asistente no ejecuta acciones en la app.

![Asistente de soporte con una foto adjunta, vista previa, botón Quitar y aviso de que el modelo no analiza fotos.](asistente-fotos-es.webp)

*Ejemplo de la app: Asistente de soporte con una foto adjunta, vista previa, botón Quitar y aviso de que el modelo no analiza fotos.*

## Fuente de las respuestas

La única fuente permitida es la wiki de GitHub de VIE (`https://github.com/mapacho314/VIE/wiki`). La app lee directamente las páginas publicadas de la wiki, sin un índice fijo: una página nueva o editada está disponible en cuanto la sincronización la publica en la rama de la wiki (el caché de lectura dura como máximo 60 segundos). Las páginas fuente viven en `docs/wiki/` y se publican con el workflow del repositorio; la regla está en [`docs/wiki-publicacion.md`](https://github.com/mapacho314/VIE/blob/main/docs/wiki-publicacion.md).

El asistente prefiere las páginas de la wiki en el idioma activo de la interfaz (`*-en.md`, `*-pt.md`, `*-fr.md` o las páginas base en español); si el idioma activo no tiene páginas coincidentes, recurre a las páginas en español y, si tampoco existen, a las disponibles como respaldo. El modelo recibe la instrucción de responder en el idioma activo. Las referencias que devuelve se validan en el servidor contra las páginas reales de la wiki; cualquier página inexistente se descarta y, si la respuesta no queda respaldada por ninguna página real, se muestra el aviso de no cobertura con enlace a `/soporte`.

![Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.](asistente-dialogo-es.webp)

*Ejemplo de la app: Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.*

## Imágenes de la app

Cuando la página de la wiki que respalda la respuesta incluye capturas reales, el asistente puede mostrar hasta tres imágenes de la app en el diálogo, además de los enlaces a las páginas. Las imágenes se sirven desde la misma instancia (`/api/asistente/imagen/<archivo>`) después de validar que el archivo exista en una página citada; no se inventan imágenes ni se usan rutas externas. Al hacer clic en una imagen se abre a tamaño real en el visor ampliado de la app; el botón «＋»/«−» o un clic en la imagen alterna el zoom, se desplaza o se usan las flechas para recorrerla y se cierra con el botón de cerrar, el fondo o la tecla Escape. Por ejemplo, para contratar más de 10 conjuntos la wiki muestra el aviso de ventas, la vista previa del CSV, el resultado con enlaces y el diálogo de enlaces de cobro.

![Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.](asistente-dialogo-es.webp)

*Ejemplo de la app: Diálogo Asistente de soporte con respuesta, referencias a la wiki y una imagen de ejemplo de la app.*

![Asistente de soporte con una foto adjunta, vista previa, botón Quitar y aviso de que el modelo no analiza fotos.](asistente-fotos-es.webp)

*Ejemplo de la app: Asistente de soporte con una foto adjunta, vista previa, botón Quitar y aviso de que el modelo no analiza fotos.*

## Clave propia del conjunto (administración)

La administración de cada conjunto puede abrir `/admin/asistente` desde el menú de administración o desde la tarjeta **Uso y costos del asistente** de `/admin`. Mientras no guarde una clave propia, su conjunto hereda la clave, el presupuesto y los límites de la plataforma y la página muestra el estado de herencia.

Al guardar o reemplazar una **clave API de OpenCode Go**, queda cifrada con `VIE_CREDENTIALS_KEY`, nunca se muestra ni se rellena automáticamente y las preguntas del conjunto pasan a usar esa clave y su propio presupuesto mensual (tokens y USD), precios por modelo con herencia de los globales, allowance dinámica, demoras/umbral y presupuesto duro. El campo de la clave API tiene un botón con ojo dentro del campo, a la derecha, que muestra u oculta lo que se escribe en móvil y escritorio; nunca precarga la clave guardada. El panel Uso y costos del asistente muestra solo el uso de ese conjunto: gasto, restante, proyección, serie diaria, uso por usuario, eventos recientes y exportación JSON/CSV con token revocable acotado al conjunto. En la serie diaria, el eje X elige los rótulos de fecha para evitar solapes y mantiene visibles el inicio y el fin del periodo.

El interruptor global de plataforma sigue siendo maestro: si la superadministración desactiva el asistente, la clave propia no lo reactiva. Si la clave propia no se puede descifrar, el asistente del conjunto queda no disponible y no se usa la clave de plataforma en su lugar; hay que reemplazarla o eliminarla. Eliminar la clave devuelve el conjunto a la herencia de plataforma y revoca su token de exportación. El límite diario por persona y los ajustes individuales siguen siendo política global del superadministrador y no se editan desde esta página. La guía técnica está en [`docs/asistente-soporte.md`](https://github.com/mapacho314/VIE/blob/main/docs/asistente-soporte.md).

![Panel Uso y costos del asistente del conjunto con resumen, serie diaria, usuarios y clave propia.](admin-asistente-es.webp)

*Ejemplo de la app: Panel Uso y costos del asistente del conjunto con resumen, serie diaria, usuarios y clave propia.*

![Configuración de costos del asistente del conjunto: presupuesto, precios, allowance dinámica y presupuesto duro.](admin-asistente-config-es.webp)

*Ejemplo de la app: Configuración de costos del asistente del conjunto: presupuesto, precios, allowance dinámica y presupuesto duro.*

## Configuración de plataforma

La superadministración de plataforma controla el asistente desde `/plataforma → Configuración del asistente`:

- **Asistente activo:** interruptor para habilitarlo o deshabilitarlo en toda la plataforma.
- **Clave API de OpenCode Go:** campo de contraseña para guardar o reemplazar la clave del proveedor. Se guarda cifrada con `VIE_CREDENTIALS_KEY`, nunca se muestra y tiene prioridad sobre `VIE_AGENTE_API_KEY`. Si ya hay una clave guardada, dejar el campo vacío conserva la actual; **Eliminar clave guardada** la borra tras confirmar. Si falta `VIE_CREDENTIALS_KEY` o la clave guardada no se puede descifrar, el panel avisa y pide reingresarla o eliminarla; el respaldo de entorno sigue funcionando.
- **Límite diario de solicitudes:** entero entre 0 y 1.000.000. `0` o vacío significa sin límite. El panel muestra cuántas solicitudes van en el día UTC actual y los chips **Configurado**, **Configurado (entorno)** o **Sin API key** según corresponda.

El cambio queda registrado en el log de la aplicación con autor y valores anterior/nuevo. La guía técnica, las variables de entorno y el procedimiento de evaluación están en [`docs/asistente-soporte.md`](https://github.com/mapacho314/VIE/blob/main/docs/asistente-soporte.md).

![Configuración global del asistente: activo, clave API cifrada y límite diario.](plataforma-asistente-config-es.webp)

*Ejemplo de la app: Configuración global del asistente: activo, clave API cifrada y límite diario.*

![Uso y costos globales del asistente con gasto, restante, proyección, serie y presupuesto.](plataforma-asistente-uso-es.webp)

*Ejemplo de la app: Uso y costos globales del asistente con gasto, restante, proyección, serie y presupuesto.*
