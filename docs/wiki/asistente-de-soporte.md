**Idioma / Language:** Español | [English](asistente-de-soporte-en)

# Asistente de soporte

El botón flotante de la app incluye **Asistente**, disponible en las pantallas que muestran el menú flotante (no aparece en `/soporte` ni en `/admin/soporte`). Abre un diálogo para resolver dudas de uso sin salir de la app.

## Cómo usarlo

1. Toca el botón flotante y elige **Asistente**.
2. Escribe la pregunta y pulsa **Enviar**. Con teclado, `Enter` envía y `Shift+Enter` hace un salto de línea.
3. La respuesta incluye enlaces a las páginas de la wiki de VIE que la respaldan. Si la wiki no cubre la pregunta, el asistente lo dice y ofrece el enlace a `/soporte`.
4. Cierra el diálogo con **✕**, con **Cerrar** o con `Escape`.

El enlace a **Soporte** permanece visible dentro del diálogo. El asistente solo orienta sobre el uso de la app; para reportar un error o pedir un cambio se usa el formulario de `/soporte`.

## Disponibilidad y límite diario

- **Desactivado:** si la superadministración de plataforma apagó el asistente, el diálogo muestra un aviso persistente y oculta el campo de pregunta.
- **Sin cupo:** el límite diario es **global para toda la plataforma** y se reinicia a medianoche UTC. Al agotarse, el diálogo avisa que se agotó el cupo del día, conserva el texto escrito para copiarlo y ofrece `/soporte`. La pregunta no se envía al modelo.
- **Sin configurar:** si falta la clave del proveedor del modelo, el asistente responde no disponible y remite a `/soporte`.
- **Wiki no disponible:** si no se puede leer la wiki ni hay copia en caché, la app muestra un error controlado con enlace a `/soporte` en lugar de inventar una respuesta.

El estado se consulta al abrir el diálogo, de modo que un cambio de configuración o el reinicio del cupo se reflejan al reabrirlo. El contador de solicitudes se guarda en la base de datos y sobrevive reinicios y cierres de sesión.

## Privacidad

El asistente no consulta ni devuelve datos privados de residentes, visitas, paquetes, documentos ni cuentas. Al proveedor del modelo solo se envían la pregunta escrita por la persona y extractos de páginas públicas de la wiki de VIE. El asistente no ejecuta acciones en la app.

## Fuente de las respuestas

La única fuente permitida es la wiki de GitHub de VIE (`https://github.com/efsierraa/VIE/wiki`). La app lee directamente las páginas publicadas de la wiki, sin un índice fijo: una página nueva o editada está disponible en cuanto la sincronización la publica en la rama de la wiki (el caché de lectura dura como máximo 60 segundos). Las páginas fuente viven en `docs/wiki/` y se publican con el workflow del repositorio; la regla está en [`docs/wiki-publicacion.md`](https://github.com/efsierraa/VIE/blob/main/docs/wiki-publicacion.md).

El asistente usa las páginas en inglés (`*-en.md`) cuando el idioma activo de la interfaz es inglés y las páginas en español cuando es español; si el idioma activo no tiene páginas coincidentes, recurre a las disponibles como respaldo. El modelo recibe la instrucción de responder en el idioma activo. Las referencias que devuelve se validan en el servidor contra las páginas reales de la wiki; cualquier página inexistente se descarta y, si la respuesta no queda respaldada por ninguna página real, se muestra el aviso de no cobertura con enlace a `/soporte`.

## Configuración de plataforma

La superadministración de plataforma controla el asistente desde `/plataforma → Asistente de soporte`:

- **Asistente activo:** interruptor para habilitarlo o deshabilitarlo en toda la plataforma.
- **Límite diario de solicitudes:** entero entre 0 y 1.000.000. `0` o vacío significa sin límite. El panel muestra cuántas solicitudes van en el día UTC actual y avisa si falta la clave del proveedor.

El cambio queda registrado en el log de la aplicación con autor y valores anterior/nuevo. La guía técnica, las variables de entorno y el procedimiento de evaluación están en [`docs/asistente-soporte.md`](https://github.com/efsierraa/VIE/blob/main/docs/asistente-soporte.md).
