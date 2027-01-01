# VIE — Vigilancia de Ingresos y Egresos

[Español](README.md) | [English](README.en.md) | [Português](README.pt.md) | [Français](README.fr.md)

[![CI](https://github.com/mapacho314/VIE/actions/workflows/ci.yml/badge.svg)](https://github.com/mapacho314/VIE/actions/workflows/ci.yml)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-2ea44f.svg)](LICENSE)
[![Python 3.15](https://img.shields.io/badge/python-3.15-3776AB.svg)](https://www.python.org/)

**El control de acceso de tu conjunto, en un escaneo.**

VIE es una app gratuita y open source para la portería de conjuntos residenciales. El
residente genera un pase QR de un solo uso, el guarda lo valida en segundos y la
administración conserva el historial. También registra paquetes con foto, aviso y QR de
reclamo, controla la piscina y recibe reportes de soporte.

Está pensada para **empresas de seguridad** que operan la portería de varios conjuntos:
la empresa administra la operación y las cuentas de su personal, y la administración y
el consejo de cada conjunto supervisan sus datos.

La idea completa, los objetivos y el impacto están en [pitch.md](pitch.md).

## Índice

- [Qué es VIE](#qué-es-vie)
- [Suscripciones y landing](#suscripciones-y-landing)
- [Documentación para usuarios](#documentación-para-usuarios)
- [Idiomas](#idiomas)
- [Cómo funciona](#cómo-funciona)
- [Organizaciones y conjuntos](#organizaciones-y-conjuntos)
- [Invitaciones y recordatorios automáticos](#invitaciones-y-recordatorios-automáticos)
- [Stack](#stack)
- [Empezar en local](#empezar-en-local)
- [Demo desde el celular](#demo-desde-el-celular)
- [Despliegue gratuito](#despliegue-gratuito)
- [Importar usuarios por CSV](#importar-usuarios-por-csv)
- [Importar paquetes por CSV durante una caída](#importar-paquetes-por-csv-durante-una-caída)
- [Seguridad](#seguridad)
- [Tests y CI](#tests-y-ci)
- [Contribuir](#contribuir)
- [Licencia](#licencia)

## Qué es VIE

La app cubre dos flujos principales —**personas** (visitas QR y piscina) y **paquetes**— y
suma soporte y administración multi-conjunto. Cada pantalla resuelve una tarea de portería:

| Módulo | Qué resuelve |
|---|---|
| **Guarda · Ingresos** | Escanear entrada y salida, registrar ingresos manuales, consultar ingresos del día y visitas activas, y editar sus propios ingresos mientras sigan pendientes o dentro, durante 1 hora |
| **Guarda · Paquetes** | Registrar paquetes con foto, escanear guías y entregar con QR, código o documento de identidad (los tipos dependen del país del conjunto); pendientes y entregados del día |
| **Admin · Inicio** | Métricas del día, la configuración de torre y etiquetas del conjunto, los interruptores de correo y WhatsApp y el acceso a la importación CSV de paquetes recibidos durante una caída |
| **Admin · Cuentas** | Crear cuentas con invitación por correo/WhatsApp o por CSV, reenviar invitaciones, asignar claves y activar o desactivar |
| **Admin · Historial** | Filtrar ingresos, paquetes y piscina por tipo, fecha, estado, texto o destino; exportar a Excel; asignar paquetes incluso después de entregados; controlar ediciones (qué cambió, quién y cuándo); y reemitir el QR de visitas `pendiente` o `dentro` y de paquetes `en_porteria`, con envío por WhatsApp y descarga desde una sola tarjeta |
| **Piscina** | Registrar entradas y salidas de adultos, niños e invitados |
| **Soporte** | Enviar reportes con adjuntos que se convierten en issues de GitHub |
| **Asistente de soporte** | Responder dudas de uso solo con la wiki, con voz, fotos opcionales, referencias, límite diario y borrador para Soporte |

Las listas largas de la app (administración, asistente, portería, residente, piscina y plataforma) muestran el total de resultados, «Página X de Y» y un salto directo a la página; al cambiar de página se conservan los filtros y, cuando la vista se recarga, vuelve a la sección de la lista. En `/admin/historial` y `/guarda/paquetes`, un índice superior con las secciones visibles permite saltar directamente a cada una.

En el celular, las páginas se organizan con una barra de navegación inferior.

## Suscripciones y landing

El código de VIE es libre (MIT) y se puede copiar, forkear, adaptar y autoalojar gratis.
La instancia oficial en `vie-app.co` se sostiene con una suscripción mensual **pagada** por
conjunto: precio inicial de **50.000 COP/mes**, hasta 10.000 cuentas por conjunto, 5 días de
gracia tras vencer el periodo pagado y pago con Mercado Pago Suscripciones en COP. El **plan Organización** permite a una organización con más de un conjunto comprar varios
conjuntos desde `/suscribirse` (creando una sola cuenta multi-conjunto `org_admin` con un
único 2FA, código de organización `org-...` elegido en el alta y selector rápido para operar
todos los conjuntos activos sin cerrar sesión) o agregar conjuntos adicionales desde
`/suscripcion`, hasta 10 por defecto (configurable en `/plataforma`). Las organizaciones que
necesitan más conjuntos que ese tope se atienden por ventas en `mariana.vazquez@vie-app.co`;
superadministración las suscribe desde `/plataforma` con un CSV (detalle en
[docs/suscripciones.md](docs/suscripciones.md) y [docs/org-admin.md](docs/org-admin.md)). Si Mercado Pago falla o no está configurado,
la compra se gestiona por correo a `soporte@vie-app.co` y superadministración la activa
desde `/plataforma → Pagos manuales`. La superadministración también puede deshabilitar los pagos en línea
desde `/plataforma → Suscripciones`; el pago manual sigue disponible. Los conjuntos pagados
vencidos conservan sus datos por 6 meses; los existentes sin suscripción registrada quedan
exentos.

La **prueba gratuita de 30 días** está apagada por defecto (`VIE_PRUEBA_HABILITADA=0`) y se
activa en `/plataforma → Suscripciones`. Con la prueba activa y SMTP configurado, el alta
pública nueva con correo canónico elegible guarda una solicitud cifrada durante 24 horas
(`VIE_PRUEBA_VERIFICACION_HORAS`) y envía un enlace de confirmación; al confirmarlo se
activan el primer conjunto y su administración y los conjuntos adicionales del plan
Organización quedan pendientes de pago e inactivos. Sin SMTP o si falla el envío, el alta
responde con error y no crea cuenta, Organización ni Conjunto. Durante la prueba el
conjunto admite hasta 25 cuentas totales y no permite exportar sus datos. Al llegar el día
30 el acceso se corta exactamente en `fin_en`, sin gracia, y el barrido diario borra los
datos operativos, cuentas, solicitudes y reportes de soporte con adjuntos locales del alta
si no hay pago aprobado ni activación manual antes de la purga; solo queda un registro de
elegibilidad con hashes HMAC. Los conjuntos pagados, en gracia, exentos o legados no se
tocan, y la retención de 6 meses de suscripciones pagadas vencidas o canceladas sigue siendo
un camino separado. Durante la prueba se puede pagar con Mercado Pago o pedir pago manual;
si se aprueba o activa antes de la purga, el mes pagado empieza al terminar la prueba cuando
aún quedan días (`max(hoy, fin_en)`). Un pago rechazado no abre gracia durante la prueba y
una solicitud manual pendiente no detiene la baja. Los avisos salen en la app
(`/suscripcion`, `/admin` y estado público) y por correo SMTP: confirmación del alta,
recordatorio a los días de aviso (5 por defecto) y el último día; cada hito se envía una
sola vez. Un mismo correo canónico no puede iniciar dos pruebas, pero puede hacer un alta
pagada. Los respaldos externos y los adjuntos ya publicados en issues de GitHub no se
borran automáticamente; el alcance de esa excepción sigue pendiente de decisión del
mantenedor.

- `/` es la landing pública; `/login` sigue siendo el acceso actual y `/suscribirse` es la
  venta. `/suscribirse` muestra el aviso directo de datos personales antes de llenar el
  formulario y enlaza a `/condiciones#datos`; el mismo aviso aparece al confirmar una
  prueba y al aprobar o gestionar una suscripción con acceso. `/suscripcion` es la gestión
  del administrador y `/condiciones` publica las condiciones del servicio. El flujo técnico,
  las variables de Mercado Pago y de la prueba y la prueba con túnel están en
  [docs/suscripciones.md](docs/suscripciones.md).

Las páginas públicas anónimas `/`, `/suscribirse`, `/acerca` y `/condiciones` cargan
Google Tag Manager (`GTM-M8SMKDRH`) con Consent Mode v2 denegado por defecto para medir
visitas y campañas de Google Ads; el aviso del pie permite aceptar o rechazar cookies de
medición. La confirmación de compra `/suscripcion/confirmada`, sin token ni datos de
cuenta, mide la conversión de compra con el valor pagado, la moneda y el número interno de
la suscripción solo si se acepta la medición. No se envían datos de residentes, visitantes,
cuentas, formularios ni tokens, y la app autenticada y las páginas con token no cargan la
etiqueta. El aviso está en `/condiciones#medicion` y el detalle técnico en
[docs/medicion-publica.md](docs/medicion-publica.md).

### Dispositivos y requisitos

La landing pública (`/`) explica en `#dispositivos` con qué se usa VIE y muestra una demo animada del flujo con capturas nuevas en `app/static/img/landing/landing-demo-*.webp`, generadas desde la app local con datos sintéticos. La demo se pausa, respeta `prefers-reduced-motion` y deja la primera escena y los pasos visibles sin JavaScript.

- **Celular:** navegador actualizado; en Android con Chrome, Edge o Firefox, y en iPhone o iPad con Safari. La cámara exige HTTPS y permiso del navegador. En Android se puede instalar como PWA; el visitante no instala nada.
- **Computador:** portería y administración funcionan en el navegador (Chrome, Edge, Firefox o Safari actualizado).
- **Mejor desempeño en portería:** cámara web 1080p y lector USB o Bluetooth de códigos de barras en modo teclado (envía el código como teclado y termina con Enter o Tab). La cámara lee QR y códigos de barras, y el código corto se puede digitar como respaldo.
- Los lectores solo USB-COM/serie o HID POS no se pueden leer: necesitan modo teclado o la cámara.

La QA visual de esta landing se ejecutó en Chromium headless a 1280, 390 y 320 px; no se probó en dispositivos iOS/Android reales ni en Safari/Firefox/Edge reales. La receta de captura y los límites están en [docs/qa/landing-349/README.md](docs/qa/landing-349/README.md).

## Documentación para usuarios

La guía de uso y operación para guarda, administración, residente y empresa de seguridad
está en la [wiki de VIE](https://github.com/mapacho314/VIE/wiki). Sus páginas fuente viven
en [`docs/wiki/`](docs/wiki/) y se publican al integrar cambios en `main`; cada página de
usuario tiene sus versiones en inglés (`*-en.md`), portugués (`*-pt.md`) y francés (`*-fr.md`)
con enlaces de idioma en la parte superior y capturas reales de la app como ejemplo de cada
funcionalidad en los cuatro idiomas.
La regla de qué se publica en la wiki y cómo se actualiza está en
[docs/wiki-publicacion.md](docs/wiki-publicacion.md). Las versiones de este README están en
[README.en.md](README.en.md), [README.pt.md](README.pt.md) y [README.fr.md](README.fr.md).
El desarrollo, despliegue, respaldos, seguridad y bitácoras técnicas siguen en este README
y en [`docs/`](docs/). El recorrido de la primera versión estable está en
[docs/mvp.html](docs/mvp.html): un informe visual autocontenido, en español, con el detalle
de commits, pull requests e issues del MVP.

## Idiomas

La interfaz está disponible en español neutral de Latinoamérica (LATAM), inglés de Estados
Unidos, portugués de Brasil y francés de Canadá. La cabecera muestra un selector con
banderas (una bandera híbrida de Colombia y México para español, no la de España, la de
Estados Unidos para inglés, la de Brasil para portugués y la de Canadá para francés) y las
siglas ES, EN, PT y FR que cambian el idioma sin salir de la pantalla actual y funcionan sin
JavaScript; la preferencia se guarda en la cookie `vie_idioma` durante un año y, si la
sesión está iniciada, el idioma elegido también se guarda en la cuenta para los avisos de
paquetes y las invitaciones; el español queda como idioma por defecto. La app declara el
idioma activo en `<html lang="...">` (`es`, `en-US`, `pt-BR` o
`fr-CA`), traduce plantillas, mensajes de JavaScript, errores visibles de la API y
etiquetas de exportación, y lee los textos de `app/i18n/es.json`, `app/i18n/en.json`,
`app/i18n/pt.json` y `app/i18n/fr.json`.

Todo cambio de interfaz actualiza los cuatro catálogos en la misma PR; `tests/test_idiomas.py`
falla si una clave falta en un idioma. La documentación de usuario también se mantiene en
los cuatro idiomas: `README.en.md`, `README.pt.md`, `README.fr.md`, las páginas `*-en.md`,
`*-pt.md` y `*-fr.md` de `docs/wiki/` y las guías de usuario de `docs/` con sus contrapartes
y enlaces de idioma. La arquitectura, el alcance y los pasos para agregar textos o idiomas
están en [docs/idiomas.md](docs/idiomas.md).

## Cómo funciona

### Visitas

1. **Residente**: crea una visita con nombres y apellidos separados, asunto, identificación
   opcional (documento de identidad del país del conjunto), **rol** y, salvo con rol
   **Domiciliario o mensajero**, **al menos un contacto válido: celular móvil con
   WhatsApp o correo electrónico**. El correo es opcional si hay celular y el celular es
   opcional si hay correo; con **Domiciliario o mensajero** ambos son opcionales y la
   pantalla los marca como **Opcional** y cambia sus ayudas. El rol se
   elige entre Visitante, Amigo o familiar, Domiciliario o mensajero, Trabajador o
   técnico, Servicio doméstico, Proveedor, Salud o cuidador, Paseador de mascotas u
   **Otro** (con un campo de texto editable); detalle en
   [docs/roles-visitante.md](docs/roles-visitante.md). Recibe un **QR de un solo uso**
   con un **código corto de 6 caracteres**, el rol y la vigencia. Se comparte por
   WhatsApp manualmente desde el navegador (imagen y texto) y, si indicó correo y el
   canal de correo está activo, la app envía el pase por SMTP en segundo plano. **Reenviar
   por correo** solo usa el correo guardado. La vigencia va de 1 a 24 horas; para familia
   de visita o remodelaciones hay **visitas extendidas** de 2 a 30 días.
2. **Guarda**: escanea el pase con el **lector USB** (predeterminado) o con la cámara, o
   digita el código corto, y registra la **entrada**. El lector lee tanto el código de
   barras del pase cuando la administración eligió ese formato como el QR con la cámara.
   Un segundo escaneo opcional marca la **salida** y calcula la duración. Si nadie marca
   la salida, la app la **marca automáticamente al vencer el QR** y agrega la nota "salida
   automática".
3. **Visitas activas**: el guarda consulta en cualquier momento qué visitas están
   **dentro del conjunto y vigentes**, con buscador por nombre y paginación.
4. **Administración**: supervisa todo desde el historial con trazabilidad completa.

**Correo del visitante y estado.** El correo del visitante es opcional, se guarda cifrado como PII con su hash y solo lo ve y corrige el residente dueño en sus visitas activas (y el guarda o la administración en ingresos manuales según las reglas de edición). El guarda no ve la dirección de visitas creadas por residentes: ve si hay correo y el estado del aviso, y puede reenviar solo al valor guardado. El estado visible es `programado` (encolado en segundo plano, no entrega confirmada), `desactivado`, `sin_configurar`, `sin_contacto` o `limitado` al crear porque se alcanzó el cupo. El envío y el reenvío comparten límites en memoria por ruta, cuenta, conjunto y visita (3 envíos por hora por visita contando el automático y 60 s de espera); se reinician al reiniciar el proceso, no se comparten entre instancias y no hay reintento automático si el proceso se reinicia. El botón **Compartir por WhatsApp** abre la hoja del sistema: WhatsApp sigue siendo manual en visitas, sin plantilla Twilio; el correo sí lo envía el servidor. Una visita cancelada, vencida o terminada no se reenvía.

Al leer un QR válido, la cámara se cierra y el resultado queda a la vista. Si el servidor
rechaza el código con un 4xx (QR inválido, visita ya registrada), la cámara también se
cierra y el error queda a la vista; solo un fallo de red o del servidor (5xx) la mantiene
abierta para reintentar.

**Zoom de cámara**: en `/guarda`, `/guarda/paquetes` y en la cámara de los campos de
identificación (portería, paquetes de no registrados, nueva visita del residente y
edición de administración), una píldora discreta **− 1× +** aparece sobre la banda
inferior del video mientras la cámara está activa. Si la pista expone zoom nativo, los
botones aplican ese zoom hasta `10×` respecto del nivel base; si no —como en webcams de
escritorio—, se activa el **zoom digital** con niveles `1×`, `1,5×`, `2×`, `3×`, `4×`,
`5×`, `6×`, `7×`, `8×`, `9×` y `10×`. Al acercar se aplica un realce visible de contraste
y brillo en la vista y, en el lector de cámara y en la lectura de documentos, el mismo
recorte central llega al decodificador. El zoom digital recorta y amplía el mismo
encuadre que recibe el decodificador; en el respaldo QR con `html5-qrcode` solo amplía la
vista. El doble toque en el video —o doble clic con ratón— alterna entre el nivel base y
el siguiente. Si un código de barras o un QR no queda bien enfocado o no se lee al primer
intento, prueba distintos niveles de zoom y acerca o aleja el celular o la etiqueta; el
zoom digital no añade resolución, así que un nivel alto puede pedir bajar el zoom o
acercar el código. El límite de lectura depende de los píxeles que la cámara entregue al
recorte; detalle y bitácora en [docs/zoom-camara.md](docs/zoom-camara.md) y
[docs/experimentos-zoom.md](docs/experimentos-zoom.md).

**Configuración de cámara**: en `/guarda`, `/guarda/paquetes`, `/developer` y `/admin/historial`, el menú flotante incluye
**Configuración de cámara** para elegir qué cámara de video usan en este dispositivo los
tres visores de portería y paquetes, la cámara de documentos y el diálogo de foto de
escritorio (paquete, documento y soporte), y para activar o desactivar la **estabilización por ráfaga** y la **restauración
experimental con IA** (en `/developer` la restauración se fuerza activa y no muestra casilla; queda aislada en memoria y no modifica la preferencia compartida de `/guarda`). El diálogo es compartido (misma interfaz) y está en `/guarda`, `/guarda/paquetes`, `/developer`, `/admin/historial` y `/soporte`; en `/soporte` se abre con un botón en línea junto a los controles de foto y no hay menú flotante ni asistente, y `/admin/soporte` no tiene configuración de cámara. La
preferencia de cámara se comparte en este navegador con la cámara de documentos y el
diálogo de foto. Las tres preferencias se guardan en el navegador. La estabilización está
activada por defecto: el lector de cada visor y la cámara de documentos capturan una
ráfaga corta, alinean los cuadros y usan el más nítido o la fusión si mejora; funciona
con o sin restauración. La restauración está desactivada por
defecto; al activarla, el lector descarga y ejecuta los modelos cuando la
captura sigue borrosa. Mientras está desactivada, lee solo con el lector Code128 y el
procesamiento de imágenes, y la página muestra el aviso. Si la cámara guardada desaparece,
la app usa la automática, lo avisa y conserva la preferencia. En móvil la cámara guardada
también se aplica a los visores y a la cámara de documentos; el diálogo de foto de móvil
usa la cámara nativa (`input capture`), que no admite `deviceId`. La lista de capturas
indica con **Base de datos** si la ingesta se marcó manualmente; la marca no guarda el
video en la base.
Detalle en [docs/configuracion-camara.md](docs/configuracion-camara.md).

**Documentos de identidad**: los campos de identificación aceptan los tipos del país del
conjunto. La lista inicial habilita Colombia (`CO`: cédula de ciudadanía, cédula de
extranjería y pasaporte), México (`MX`: credencial INE, CURP y pasaporte), Estados Unidos
(`US`: licencia de conducir, identificación estatal y pasaporte), Canadá (`CA`: licencia
de conducir, identificación provincial `PID` y pasaporte) y Brasil (`BR`: CPF, RG, CNH y
pasaporte). El país se guarda en cada conjunto y define reglas, etiquetas, zona horaria y
textos; ver [docs/paises.md](docs/paises.md). Los tipos sin lector (INE, CURP,
licencia/ID estatal, `PID`, CPF, RG, CNH y pasaporte) piden número manual y foto de
soporte y ocultan el escaneo. Para las cédulas
colombianas, la opción recomendada y predeterminada es **recibir el documento por su
código**:

- **Cédula amarilla con hologramas**: VIE lee el **PDF417** del reverso con la cámara o un
  lector 2D, extrae número, nombres y apellidos y los coteja con la etiqueta del paquete o
  con los nombres del formulario. Si los campos de nombres están vacíos, los completa.
  La cámara de identificación usa el mismo visor de alta resolución, enfoque continuo y
  zoom nativo o digital (`1×` a `10×`) que los lectores de QR y códigos de barras; si el
  navegador ofrece `BarcodeDetector` decodifica QR y PDF417 con él y, si no, analiza el
  cuadro completo con el decodificador incluido (ZXing), aplicando el recorte del zoom.
  El parser tolera NUL presentes, colapsados o ausentes (en este último caso recupera solo
  el número). El layout de campos proviene de documentación técnica abierta (ingeniería
  inversa, no especificación oficial) y la lectura por cámara de un PDF417 real queda por
  validar con documentos físicos.
- **Cédula digital (policarbonato) y cédula de extranjería**: el QR es un código cifrado
  que VIE no descifra ni valida contra la Registraduría o Migración Colombia. Se captura y
  se guarda un **HMAC-SHA-256** como firma (evidencia) sin guardar el contenido crudo;
  luego se escribe el número que aparece en el documento. La **zona MRZ** TD1/TD3 se valida
  si llega como texto (dígitos de control), no por OCR de cámara.
- **Pasaporte**: el número se digita y se toma una **foto de soporte** de la página de
  datos. El chip **NFC** del pasaporte electrónico (ICAO 9303) no se puede leer desde
  un navegador web: Web NFC solo maneja NDEF y el acceso ISO-DEP no está disponible; la
  interfaz lo dice al elegir Pasaporte.
- **Foto de soporte**: si el documento no tiene código legible, la foto es obligatoria;
  con código escaneado es opcional. En escritorio se toma en un diálogo con vista previa
  de cámara (`Capturar foto` entrega un JPEG del cuadro); en móvil se usa la cámara
  nativa o se elige un archivo. El servidor valida y re-codifica el JPEG sin EXIF/GPS, la
  guarda cifrada en la tabla aparte `document_evidence_photos` durante 12 meses y la
  muestra solo a guarda y administración; el residente no la ve. La entrada manual de un
  invitado no registrado y el reclamo de un paquete de no registrado exigen código o
  foto, no solo el número digitado.

La opción **Digitar número** sigue disponible como alternativa, pero sin código exige
la foto de soporte y no se puede cerrar un registro manual solo con el número en
portería o en el reclamo de un paquete de no registrado. En la **nueva visita del
residente** el número es opcional y se guarda como referencia manual (`id_metodo=manual`)
sin pedir código ni foto, porque el residente normalmente no tiene el documento físico
del visitante; el cotejo posterior con firma aplica a las evidencias capturadas en
portería, administración o el reclamo de paquetes. El tipo de documento, el
método (`manual`, `pdf417`, `qr`, `mrz`) y la firma del código se guardan como evidencia
en visitas y en la entrega de paquetes de no registrados; las tablas y el Excel muestran
tipo y método. En una disputa, portería o administración pueden **cotejar de nuevo** el
documento con la evidencia guardada: el servidor analiza el contenido recibido (cámara,
lector USB 2D o texto pegado), compara la firma y registra cada intento en un historial
append-only (`package_document_checks`) con quién, cuándo, formato y si coincidió. El
residente ve el resultado sin el número ni la firma del documento. Las disputas abiertas
de cualquier fecha aparecen separadas en `/guarda/paquetes` y en el centro de
administración `/admin/disputas`; los documentos digitados a mano no tienen firma y no se
pueden cotejar. Detalle en
[docs/documentos-identidad.md](docs/documentos-identidad.md) y verificación en
[docs/qa/identificacion-documentos-204/README.md](docs/qa/identificacion-documentos-204/README.md)
y [docs/qa/verificacion-documento-208/README.md](docs/qa/verificacion-documento-208/README.md).

**Formato de códigos generados**: en **Mi perfil** (`/cuenta`), solo la administración del
conjunto elige si los pases de visita y reclamos de paquete generados del conjunto salen
como **código de barras** Code128 (por defecto) o como **QR**. La elección se guarda en el
conjunto y aplica a todos los roles, incluidos residentes y guardas, y a los códigos que
se crean, reemiten, comparten o descargan desde `/residente`, `/guarda`, `/guarda/paquetes`
y `/admin/historial`; la superadministración de plataforma no opera visitas ni paquetes.
El código de barras lleva el código corto con una marca de tiempo única; los visores
aceptan ambos formatos sin importar la configuración actual. El lector USB lee todos los
códigos de barras y la cámara sigue disponible para QR y como respaldo. En paquetes, el
código de barras es una alternativa válida para reclamar, aunque no es tan seguro como el
QR firmado y no exonera al celador en una disputa. Detalle en
[docs/codigos-generados.md](docs/codigos-generados.md).

**Lector USB de códigos de barras**: en `/guarda` y `/guarda/paquetes`, un lector USB en
modo teclado (USB-KB) es el método predeterminado para leer códigos de barras. El lector
de referencia es el **SAT LD101R PLUS 1D láser USB**, que de fábrica envía el código como
teclado y termina con Enter; el lector de la app reconoce esa ráfaga (con sufijo Enter,
Tab o sin sufijo tras `120 ms` de silencio) y procesa la lectura aunque el foco no esté en
el campo de código. Funciona con lectores USB o Bluetooth que emulan teclado; los que solo
usan USB-COM/serie o HID POS necesitan configurarse en modo teclado. En `/guarda` lee
pases de visita (entrada y salida, incluidos los pases generados como código de barras en
vez de QR) y códigos de reclamo de paquetes. En `/guarda/paquetes`, el selector **Guía del
paquete / Código de entrega** indica a dónde va la próxima lectura. Si la cámara está
abierta, se detiene al recibir la lectura del lector. El navegador no puede enumerar un
lector HID de teclado: la app lo trata como método predeterminado y no muestra un estado
de «conectado»; la cámara queda disponible como botón de respaldo. Detalle y verificación
en [docs/escaneo-barras.md](docs/escaneo-barras.md) y
[docs/qa/lector-usb-202/README.md](docs/qa/lector-usb-202/README.md).

**Celular y correo**: en una visita activa se exige al menos un contacto válido, celular
móvil con WhatsApp o correo electrónico, salvo en el alta de residente con rol
**Domiciliario o mensajero**, donde ambos son opcionales y la pantalla los marca como
**Opcional**; **Corregir contacto** respeta el rol guardado de la visita. El celular es
opcional si hay correo y el correo es
opcional si hay móvil con WhatsApp; un celular legado que no cambie se conserva al editar.
Las visitas históricas sin celular siguen consultables y una visita legada activa se puede
completar al editarla. Una visita
manual con salida registrada o cancelada queda congelada: ni portería ni administración
pueden editar sus datos, para no alterar el historial después de que la persona salió.
En paquetes
de no registrados el celular también es obligatorio para enviar el QR al destinatario; el
correo es opcional y, si se indica, el aviso sale por SMTP. En perfiles es opcional. Los
paquetes históricos sin número siguen reclamables y se completan al editarlos. El celular
se muestra en tablas, historiales y Excel, y queda como contacto para recordatorios.
**Compartir por WhatsApp** está siempre disponible y usa la hoja del sistema: el número
guardado no decide si aparece; en visitas no es un envío del servidor.

### Paquetes

Es probablemente la función de mayor utilidad en el día a día: recepción con foto, aviso
al residente con QR de reclamo, entrega verificada y confirmación. Sin cuadernos ni
llamadas.

La guía se lee con el lector USB (predeterminado); si se usa la cámara, el escáner usa
`BarcodeDetector` cuando el navegador lo ofrece y, si no hay lectura, un lector Code128
propio. El lector de cámara promedia cuadros estables, busca primero en
el marco de guía y luego en el cuadro completo, aplica enfoque suave, ampliación `2×` o
`4×` y umbral adaptativo con bordes subpíxel, contempla etiquetas giradas y exige
consenso de filas antes de entregar la guía. Cuando la captura sigue borrosa y la
restauración experimental con IA está activada, un restaurador 1D en el navegador
recupera perfiles de barras alineados, los pasa por una red entrenada con perfiles
Code128 sintéticos y reales y solo entrega un texto cuando se repite en dos cuadros
distintos. La red usa WebGPU cuando el navegador lo ofrece y, si no, reparte las bandas
entre workers del CPU; los modelos se descargan una sola vez y la inferencia no sale del
dispositivo. Si esa restauración se desactiva en **Configuración de cámara**, no se
descargan los modelos ni se ejecuta la red; el lector sigue usando Code128 y las pasadas
de imagen. Con la **estabilización por ráfaga** activa, cada intento de los visores y de
la cámara de documentos toma 3 cuadros, los alinea y usa el más nítido o la fusión si
mejora; se aplica también a QR, PDF417 de cédula y al respaldo QR con `html5-qrcode`. En los tres visores de cámara (`/guarda` y `/guarda/paquetes`), un semáforo
encima del marco indica el foco de la imagen antes de que el lector entregue el código:
rojo con «Apunta al código» cuando no reconoce un código en el marco, amarillo con
«Sostén, acerca o aleja» cuando el código está a la vista pero aún se ve borroso o movido,
y verde con «Mantén quieto» cuando las barras están enfocadas; el recuadro también cambia
a amarillo discontinuo o verde. El semáforo mide la imagen del marco (transiciones
horizontales de las barras y coherencia vertical), no depende de una lectura previa y exige
dos vueltas consecutivas para cambiar de estado, salvo quedar sin código o sin contraste,
que vuelve a rojo en la misma vuelta. Los tres visores comparten el mismo lector,
procesamiento de imagen, zoom y cámara directa cuando el navegador soporta QR con
`BarcodeDetector`; los visores de pases y entregas (`#reader` y `#reader-pkg`) usan
`html5-qrcode` como respaldo de QR. Todos leen QR y códigos de barras.
Detalle en
[docs/escaneo-barras.md](docs/escaneo-barras.md) y
[docs/restauracion-barras.md](docs/restauracion-barras.md). El dataset versionado de
perfiles reales, sintéticos y muestra pública de contraste, con manifiesto y validador,
está en [`datasets/escaneo-guias/`](datasets/escaneo-guias/README.md).

La superadministración puede habilitar el **modo developer** en cuentas concretas desde
`/plataforma → Modo developer`. La cuenta habilitada ve un enlace **Modo developer** que
abre `/developer`: un laboratorio que reutiliza el lector y el restaurador experimentales,
graba la cámara sin audio con `MediaRecorder`, permite reproducir e inspeccionar el video,
recortarlo, corregir la etiqueta de la guía y guardar o enviar la captura a
`soporte@vie-app.co` (video + JSON con logs y metadatos). La etiqueta de la guía se puede
llenar con el lector USB o Bluetooth de códigos de barras en modo teclado y corregir antes
de confirmar; el campo sigue editable y la confirmación no se marca sola. El video y su JSON se guardan
en la carpeta local que la persona elige en el navegador (por ejemplo,
`ignored/test_material` de su copia del repositorio); el servidor no los conserva y solo
recibe el video al enviarlo por correo. En Chrome y Edge no se pueden elegir directamente
Descargas, Documentos o Escritorio completos: la interfaz pide crear y elegir una
subcarpeta como Descargas/VIE. La captura queda pendiente de confirmación y no
modifica `datasets/escaneo-guias/`. En `/developer` la cámara se elige con
**Configuración de cámara** del menú flotante (misma preferencia del navegador que `/guarda`), con
respaldo automático si la guardada no está disponible; la restauración experimental
sigue activa, aislada en memoria y sin modificar la preferencia compartida de `/guarda`, y la referencia y las especificaciones de la cámara grabada se guardan
en los metadatos de la captura. Detalle en [docs/modo-developer.md](docs/modo-developer.md).

1. Llega un paquete. El **guarda** empieza en **Escanear código**, la primera tarjeta de
   `/guarda/paquetes`, con el destino **Guía del paquete**. Dispara el **lector USB** sobre
   el **código de barras** de la etiqueta (Code128, EAN-13 o QR) o digita el **número de
   guía** y pulsa **Continuar**; es opcional. La tarjeta muestra **Registrar paquete** y
   **Entregar paquete**, sin avanzar sola. Mientras esas acciones están a la vista,
   **Continuar** se oculta; vuelve al editar la guía, al limpiarla o si el envío avisa un
   error. Al bajar a **Registrar paquete**, la tarjeta repite la guía capturada con un
   enlace **Cambiar**; sin guía, recuerda que puedes registrarlo sin número o capturarla
   arriba con **Capturar guía**.
   Si el código supera los 40 caracteres, la tarjeta avisa y no escribe la guía recortada.
   Para registrar, añade la **foto** (en escritorio, **Tomar foto** abre la cámara en un
   diálogo con vista previa; en móvil usa la cámara nativa; también puedes elegir un
   archivo; se comprime en el navegador), asigna al residente y
   envía el formulario; la guía queda en el registro. Sin guía, el guarda va directo a
   **Registrar paquete**.
   Para encontrar al residente escribe al menos dos caracteres de su nombre, apellido, usuario,
   **torre**, **apartamento** o las palabras del destino (por ejemplo `Bloque 4`,
   `Bloque 4 1005`, `4-1005` o `4.1005` con la etiqueta configurada); los formatos heredados
   `T4 1005` y `T4.1005` se siguen aceptando. La etiqueta configurada de torre se acepta
   junto al destino. La etiqueta sola no lista a todos los residentes, y un fragmento de la
   etiqueta tampoco.
2. El residente ve el aviso en su app: foto, descripción, código corto y **QR o código de
   barras para reclamarlo**, según el formato configurado. Si su cuenta tiene correo,
   también recibe el aviso por SMTP, y si WhatsApp está activo y tiene celular, por
   WhatsApp; el mensaje incluye siempre el QR firmado y, si el conjunto usa `barras`,
   además el Code128 del código corto. Cuando hay URL pública HTTPS configurada, el aviso
   incluye el enlace firmado `/reclamo/<token>`.
3. En portería el residente muestra el QR o su código de barras. El guarda elige el
   destino **Código de entrega** y **ve la foto**, busca el paquete y pulsa **Marcar
   entregado**. El lector USB lee el código de barras directo; la cámara lee QR y códigos
   de barras. Al leer, la cámara se cierra y el foco pasa a **Marcar entregado** —o al
   campo del documento si el destinatario no está registrado—. Si el paquete no aparece, ya fue
   entregado o el código no es válido, el visor se cierra y el error queda a la vista;
   solo un fallo de red o del servidor (5xx) mantiene la cámara abierta para reintentar.
   Si elige **Entregar paquete** en la tarjeta de la guía, la app busca el paquete y deja
   el foco en **Marcar entregado** —o en el documento del no registrado—. Si la guía no
   existe o el paquete ya se entregó, muestra el error en la misma tarjeta y ofrece
   **Registrar este paquete** con la guía cargada. Si la entrega se hizo **escaneando el
   reclamo firmado**, queda registrada como **verificada por QR** (`metodo_entrega`): ante
   una disputa exonera al celador, y el guarda no puede generar ese QR; solo el residente y
   administración lo emiten. Ver [docs/entrega-qr.md](docs/entrega-qr.md).
4. El residente **confirma la recepción** o marca "No lo recibí"; en ese caso el paquete
   queda en disputa para administración. El panel **Disputas abiertas** de `/admin` resume
   los casos y abre el centro **Disputas** (`/admin/disputas`), donde administración
   filtra por estado, búsqueda, torre, apartamento, fecha de entrega y orden, revisa la
   evidencia y confirma el lado de portería. Las disputas abiertas, sean del día o de días
   anteriores, también se listan en **Disputas abiertas** en `/guarda/paquetes`. La
   resolución es de dos partes: portería (guarda o administración) y residente confirman
   por separado y solo se cierra cuando ambas aceptan; cada confirmación queda en el
   control de ediciones. Guía en [docs/centro-disputas-admin.md](docs/centro-disputas-admin.md).
5. Si no confirma en **30 días**, el paquete se **autoconfirma**. Su app muestra un
   **recordatorio en tiempo real** con los días que le quedan, cerrable. La regla completa
   está en [docs/paquetes-confirmacion.md](docs/paquetes-confirmacion.md). Administración
   inspecciona los pendientes desde el dashboard y el historial.
6. Las fotos de paquetes entregados se **borran solas 30 días después** de la entrega; las
   de paquetes pendientes se conservan hasta entregarse. Los **registros de paquetes
   entregados, confirmados o cancelados se purgan a los 12 meses**, igual que las visitas
   terminales y las visitas `pendiente` vencidas que nunca entraron. Una visita `pendiente`
   con el pase vencido se muestra como `vencida` y no ofrece acciones de pase ni cancelar.

**Fotos dentro de la app.** La miniatura de Mi residencia, «Ver imagen» en portería y en el
historial, la foto del reclamo y la vista previa antes de registrar se amplían en el mismo
visor. Se cierra con la ✕, Escape o un clic en el fondo; el foco vuelve al enlace o botón
que la abrió y no se abre una pestaña nueva.

**Método de entrega.** El QR firmado de un paquete **de un residente registrado** es la
**entrega segura**: queda como `qr` y, ante una disputa, exonera al celador. Los demás
métodos permiten entregar, pero son alternativas y no exoneran igual:

| Método | Cómo se registra | Qué implica |
|---|---|---|
| QR firmado de residente registrado | `qr` | Entrega segura; exonera al celador |
| Código corto | Alternativa · código | No prueba que el residente presentó su QR |
| Búsqueda de no registrado por código, nombre, destino, guía, celular o descripción, y documento | `busqueda` | El documento (CC, CE o pasaporte) es obligatorio; el QR solo identifica el paquete |
| QR de un paquete registrado manualmente | Alternativa | No exonera igual |

Portería, historial y la vista del residente muestran el método junto al estado con los
chips **Entrega segura · QR**, **Alternativa · código**, **Alternativa · búsqueda** y **Sin
método registrado** (entregas anteriores al registro del método). La exportación a Excel usa
los mismos términos en la columna **Método**.

Cuando la entrega no es el QR de un residente registrado, la app pide confirmación
explícita en el diálogo **Entrega sin QR**: «No acepto» recibe el foco inicial, cancelar con
Escape o un clic fuera no envía nada, y solo **Acepto la entrega** registra el método
alternativo. El QR de un no registrado abre el mismo diálogo con el aviso de que es una
alternativa y no exonera. El QR de un residente registrado conserva la confirmación simple.

#### Paquetes para alguien no registrado

Cuando un paquete llega por transportadora para una persona sin cuenta —lo más probable, un
residente nuevo—, el guarda marca **"El destinatario NO está registrado"**:

1. Digita el **nombre del destinatario** (nombres y apellidos separados), su **celular**
   (obligatorio, móvil con WhatsApp), un **correo opcional** —se guarda cifrado como PII y
   se puede corregir durante la edición de una hora—, la **torre y el apartamento**
   —obligatorios, vienen en la etiqueta— y toma la **foto**. No se pide cédula al registrar:
   quien trajo el paquete es la transportadora.
2. El paquete **nace con QR de reclamo y código corto**. Si indicaste correo, VIE envía por
   SMTP el aviso con el QR firmado y, si el conjunto usa `barras`, además el Code128 del
   código corto; incluye código corto, guía, descripción, destino e instrucciones; si el
   paquete se reclama, se exige documento de identidad. Con WhatsApp activo y celular, también se
   envía por WhatsApp. En cualquier caso puedes reenviarlo con **Ver QR** desde la lista de
   pendientes; la imagen lleva el código impreso. En la tarjeta del pase puedes ver el
   estado del correo y **Reenviar por correo** al contacto guardado, sin indicar otra
   dirección.
3. Al reclamar, la persona presenta **su QR y su documento de identidad**. El guarda
   escanea el QR o el código del paquete, o lo busca en **Entregar paquete** por **código
   corto** (búsqueda principal), nombre del destinatario, torre y apartamento, número de
   guía, celular o descripción; cada resultado muestra el código, el nombre, el destino y
   los demás datos del paquete. Luego coteja el nombre con el documento, **recibe el
   documento por su código** (PDF417 de la cédula amarilla, o QR de la cédula digital o
   de extranjería como firma) o **digita el número** como alternativa, y confirma en
   **Entrega sin QR**. Ese QR es una alternativa: no exonera al celador.
4. Administración recibe la **alerta** de "paquetes sin residente" en el dashboard, registra
   al residente en "Nueva cuenta" y pulsa **Asignar a residente**. El paquete gana dueño y
   el residente lo ve en su app.
5. Si nunca se asigna, el paquete se entrega con el documento y queda en el historial.
6. La foto se borra 30 días después de la entrega; el número de documento y la firma del
   código escaneado quedan en el registro como evidencia.

El QR de un no registrado es una alternativa y no exonera. El formulario de guarda y la
tarjeta del pase muestran el estado o motivo del aviso (`programado`, `desactivado`,
`sin_configurar`, `sin_contacto`) y no afirman «enviado» en segundo plano: `programado` es
encolado, no entrega confirmada. La tarjeta del pase de un paquete permite **Reenviar por
correo** solo al contacto guardado, mientras el paquete siga `en_porteria` y el estado sea
`programado`; no acepta una dirección libre. El guarda ve si una cuenta de
residente tiene correo, sin la dirección, y el estado del aviso; no existe un campo para
redirigir el QR firmado del residente a otro correo. En el pase de un no registrado, el
guarda ve la dirección del destinatario solo mientras el paquete es editable en su hora de
gracia. El reenvío manual no crea un `notification_logs` nuevo y comparte límites en
memoria por ruta, cuenta, conjunto y paquete (3 reenvíos por hora y 60 s de espera): al
superarlos responde `429` con `Retry-After`, se reinician al reiniciar y no se comparten
entre instancias. **Compartir por WhatsApp** en la tarjeta abre la hoja del sistema y no
es un envío del servidor.

El **celular del destinatario** es obligatorio para registrar y editar el paquete mientras
siga en portería; debe ser un móvil con WhatsApp (la API rechaza fijos, números sin
indicativo y formatos inválidos). Los paquetes históricos sin celular **siguen reclamables**
y al editarlos se puede completar el número.

Si la app falla, el guarda registra cada paquete recibido en la plantilla CSV de contingencia y administración la importa al volver el servicio. Ver [Importar paquetes por CSV durante una caída](#importar-paquetes-por-csv-durante-una-caída) y la guía completa en [docs/contingencia-paquetes-csv.md](docs/contingencia-paquetes-csv.md).

### Piscina

El rol de piscina registra entradas y salidas de **adultos residentes**, **niños** —siempre
con su acompañante; ni entran ni salen solos— y varios menores por adulto, con nombres y
apellidos. Los **invitados** quedan ligados a un residente padrino y también pueden llevar
niños. La página muestra "En la piscina ahora" con una tarjeta por grupo (adulto o invitado
con sus niños abiertos) y su salida en conjunto con confirmación, un registro guiado por
tipo de entrada (solo, con niños o invitado) y "Ingresos de hoy" en lista compacta; el
buscador y la paginación trabajan por grupo, y administración supervisa todo en el
Historial. Regla completa en [docs/piscina.md](docs/piscina.md).

### Soporte

Cualquier cuenta autenticada abre `/soporte` y envía un reporte de tipo **error**,
**sugerencia** u **otro**, con título, descripción y hasta 4 imágenes o videos. La app
completa el contexto —conjunto, rol, usuario, pantalla, navegador, versión desplegada y
fecha— y crea un issue `[Soporte] <título>` en `mapacho314/VIE`. Los adjuntos se suben como
assets del release `feedback-media`.

El issue y sus adjuntos son **públicos**: el formulario exige una casilla de consentimiento
y la descripción se publica con las menciones `@` neutralizadas. Los adjuntos se guardan
fuera de `app/static`, con nombre aleatorio, y su descarga exige sesión de administración
del mismo conjunto.

Sin `VIE_GITHUB_TOKEN` el reporte queda **pendiente**; si falla la creación del issue queda
**error**. En ambos casos se conserva, administración lo ve en `/admin/soporte` y puede
reintentarlo. Un fallo del release o de un asset no impide el issue: se crea igual con una
nota en el cuerpo. Guía completa, permisos del token y diagnóstico en
[docs/soporte.md](docs/soporte.md).

### Asistente de soporte

El botón flotante incluye **Asistente de soporte**, un diálogo que responde dudas de uso con la
wiki de VIE como única fuente y enlaza las páginas que respaldan cada respuesta. Si la
wiki no cubre la pregunta, remite a `/soporte`. Responde en el idioma activo de la
interfaz y prefiere las páginas de la wiki en ese idioma (`*-en.md`, `*-pt.md` o
`*-fr.md`, y las páginas base en español); si no hay páginas coincidentes, recurre a las
disponibles como respaldo. No consulta
datos privados de residentes, visitas, paquetes ni cuentas, y no ejecuta acciones en la app.

Incluye un compositor único con micrófono (**Dictar pregunta**, Web Speech API cuando el navegador lo permite; el texto queda editable, no se envía ni guarda audio), adjuntar hasta **3 fotos JPEG/PNG/WebP de 2 MB cada una** (6 MB en total) con vista previa y quitar, y enviar. Las respuestas se muestran con Markdown seguro (párrafos, negritas, listas, código y enlaces solo a la wiki), con estado **Pensando…** mientras se espera; en escritorio el diálogo se redimensiona con asa y recuerda el tamaño, y en móvil ocupa la pantalla. Incluye el enlace **Continuar en Soporte** que abre `/soporte` con un borrador en `sessionStorage` de la pregunta, última respuesta o aviso, referencias, fotos si caben e idioma. Nada se publica automáticamente: el formulario exige consentimiento y el borrador se limpia al enviar. Las fotos solo se envían al modelo con `VIE_AGENTE_VISION=1`; si el modelo no tiene visión, se avisa y se conservan para el handoff.

Usa OpenCode Go (`deepseek-v4.1-flash` por defecto). La superadministración configura la
clave API desde `/plataforma → Configuración del asistente`; se guarda cifrada con
`VIE_CREDENTIALS_KEY` y nunca se muestra. Si no hay clave guardada, la app usa
`VIE_AGENTE_API_KEY` como respaldo; sin ninguna de las dos responde no disponible y el
panel lo indica. La misma tarjeta enciende o apaga el asistente y fija un límite diario
**global** de solicitudes (fecha UTC; `0` o vacío = sin límite). El contador es persistente
y, al agotarse, la app responde 429 sin llamar al modelo. La arquitectura, las variables,
la fuente de la wiki y cómo evaluar respuestas están en
[docs/asistente-soporte.md](docs/asistente-soporte.md). La página de usuario está en la
wiki: [Asistente de soporte](https://github.com/mapacho314/VIE/wiki/asistente-de-soporte).

Desde #265 el asistente registra telemetría por solicitud (usuario, rol, conjunto, modelo,
tokens, costo estimado, latencia y estado; nunca el texto de la pregunta), aplica presupuesto
mensual en tokens o USD con precios por modelo y límites por usuario (allowance, delay,
penalización y allowance dinámica), y expone al superadministrador el resumen, la tabla de
usuarios y la exportación JSON/CSV con un token de solo lectura revocable. Las fórmulas,
endpoints y el ejemplo de `curl` están en
[docs/asistente-soporte.md](docs/asistente-soporte.md#presupuesto-costos-y-límites-por-usuario-265).

Desde #282 la administración de cada conjunto puede guardar su propia clave API en
`/admin/asistente`, la página **Uso y costos del asistente**, con entrada desde la tarjeta
**Uso y costos del asistente** de `/admin` y la pestaña **Costos del asistente** del menú
de administración. El campo de la clave tiene un ojo dentro del campo, a la derecha,
para mostrar u ocultar lo que se escribe en móvil y escritorio. Con clave propia legible,
las preguntas del conjunto usan esa
clave, su presupuesto mensual en tokens y USD, precios por modelo con herencia de los
globales, allowance dinámica, delays/umbral y presupuesto duro; su panel Uso y costos del
asistente muestra solo el uso de ese conjunto (resumen, serie, usuarios, eventos,
exportación JSON/CSV y token
revocable). Sin clave propia hereda la plataforma. El interruptor global del superadmin
sigue siendo maestro y una clave ilegible bloquea al conjunto sin caer a la clave de
plataforma. Los agregados globales de `/plataforma` miden solo `clave_origen='plataforma'`;
los límites por persona siguen siendo política global del superadministrador. La guía
técnica y los endpoints están en
[docs/asistente-soporte.md](docs/asistente-soporte.md#configuración-propia-por-conjunto-282).

### Invitaciones y recordatorios automáticos

Los avisos de paquetes y las invitaciones se redactan en el idioma guardado en la cuenta
del destinatario; sin preferencia guardada usan el idioma activo de la petición y, por
defecto, español. Un tercero sin cuenta usa el idioma de la petición o español. El pase de
visita por correo se redacta en el idioma de la cuenta que lo origina (residente o guarda),
con el idioma de la petición y español como respaldo.

**Pase de visita por correo.** Si la visita tiene correo y el canal de correo está activo,
al crear la visita del residente o el ingreso manual la app encola el pase por SMTP en
segundo plano, después de guardar la visita y sin bloquearla ni revertirla si SMTP falla.
El correo es `multipart/alternative` con texto y HTML e imagen PNG inline del QR o código
de barras; incluye visitante, destino, rol, código corto, vigencia en la zona horaria del
conjunto e instrucciones, nunca documento ni foto. Se reenvía solo al correo guardado y no
acepta otra dirección. Los estados son `programado`, `desactivado`, `sin_configurar`,
`sin_contacto` o `limitado` al crear por cupo; no hay reintento automático si el proceso se
reinicia. Los límites en memoria son 10 envíos cada 10 minutos por ruta, 20 por cuenta, 120
por conjunto, 3 por hora por visita (contando el automático) y 60 s de espera entre envíos
de la misma visita. **Compartir por WhatsApp** para visitas abre la hoja del sistema y no
usa Twilio.

Las altas individuales —cualquier rol desde `/admin/cuentas` y administradores desde
`/plataforma`— crean una cuenta **inactiva** con al menos un contacto (correo o celular
móvil con WhatsApp) y envían una invitación para definir la clave. La invitación dura
**72 horas**, sirve una sola vez y se regenera desde la misma cuenta; mientras esté
pendiente no se puede asignar clave ni activar manualmente. El CSV de administración conserva
su columna `clave` y crea cuentas activas.

La invitación intenta primero **correo**; si falta, está apagado o falla, intenta
**WhatsApp**. Nunca envía ambos si el primero tuvo éxito. Siempre se muestra el enlace
manual una vez con **Copiar enlace**, **Abrir WhatsApp** y **Abrir correo**; si la API no
está configurada o falla, la cuenta no se revierte y el enlace queda disponible.

Un paquete `en_porteria` avisa de inmediato y recuerda mientras siga pendiente, con
ventana de tres días entre avisos reales. Un **residente con cuenta** recibe correo si su
cuenta tiene `email` y, cuando WhatsApp está activo y la cuenta tiene celular, también
WhatsApp; el aviso incluye **siempre el QR firmado** y, si el conjunto usa `barras`,
además el Code128 del código corto. Un **tercero sin cuenta** recibe aviso si el guarda
indicó un correo opcional o si tiene celular; el mensaje lleva siempre el QR firmado y, si
el conjunto usa `barras`, además el Code128 del código corto, junto con el código corto,
guía, descripción, destino e instrucciones; su QR es una alternativa que no exonera. Si ambos canales están encendidos y hay contactos, se envían
WhatsApp y correo; WhatsApp es el canal principal y un fallo no bloquea al otro. No se
avisa por entrega, confirmación o disputa. El mensaje nunca incluye la foto. El QR firmado
del residente solo va a los contactos de su cuenta: el guarda no puede redirigirlo.

**Configuración.** El superadministrador configura en `/plataforma → Integraciones de
mensajes` la URL pública HTTPS, SMTP y Twilio, guarda las credenciales cifradas con
`VIE_CREDENTIALS_KEY`, y puede probar cada conexión. En `/admin`, cada administrador de
conjunto enciende o apaga **correo** y **WhatsApp** para su conjunto: el correo nace
encendido y WhatsApp nace apagado. El maestro de correo queda encendido cuando SMTP está
configurado; el maestro de WhatsApp nace apagado. Para los enlaces de invitación, la URL
efectiva sigue esta prioridad: la URL guardada en el panel, `RAILWAY_PUBLIC_DOMAIN` de
Railway, convertido a `https://`, si está definido y es válido, y el origen HTTPS de la
petición actual. Si no hay ninguna URL pública HTTPS, no se envían enlaces automáticos y el
enlace manual queda disponible; en HTTP local ese enlace manual usa el origen del navegador.
Los avisos de paquete usan esa misma URL para el enlace firmado `/reclamo/<token>`, la
imagen del QR `/reclamo/<token>/codigo.png` y, si el conjunto usa `barras`, la del Code128
`/reclamo/<token>/barras.png`: el token es el mismo del QR, solo vale mientras el
paquete esté `en_porteria`, no muestra nombre, documento, correo, celular ni foto, no se
cachea ni se indexa, y poseer el enlace equivale a poseer el QR.

Cada mensaje de WhatsApp se cobra en la cuenta de Twilio y Meta puede cobrar por
conversación o plantilla. En producción la app envía siempre plantillas aprobadas por Meta
para invitaciones y avisos de paquete; si falta la plantilla, no abre la conexión con
Twilio y usa el respaldo. El sandbox permite texto libre solo a números unidos al sandbox.
Twilio exige además consentimiento del destinatario. El pase de visita no tiene plantilla
Twilio: su WhatsApp es manual desde el navegador; su correo usa SMTP y el reenvío manual
comparte los límites en memoria descritos arriba. Las invitaciones conservan su propio
contrato de estados e intentos; piscina, soporte, disputas y la verificación de la prueba
gratuita (solo SMTP) no cambian en este alcance.

Un interruptor apagado por conjunto o maestro no envía ni registra; encendido sin
credenciales o plantilla deja el intento en `seco` sin abrir red; un error SMTP o de
Twilio queda como `error` sanitizado y no revierte el paquete. Los intentos de paquete
quedan en `notification_logs` con estado `enviado`, `error` o `seco`, y una clave única por
paquete, canal y fecha local del conjunto evita avisos repetidos el mismo día. El correo se
guarda en minúsculas; para WhatsApp se aplica el
perfil del país del conjunto: en Colombia (`CO`) los 10 dígitos que empiezan por 3
reciben 57; en México (`MX`) los 10 nacionales reciben 52; en Estados Unidos (`US`) y
Canadá (`CA`) los 10 nacionales reciben 1 y comparten el indicativo `+1` sin distinguirse
por los dígitos; en Brasil (`BR`) los 11 nacionales reciben 55. Los fijos o números sin
indicativo se omiten cuando el perfil no los acepta como WhatsApp.

La guía paso a paso —URL pública, SMTP, Twilio, variables de plantilla, activación por
conjunto, credenciales heredadas y diagnóstico— está en
[docs/integraciones.md](docs/integraciones.md). Los costos, sandbox, producción y
verificación de Twilio están en [docs/whatsapp-twilio.md](docs/whatsapp-twilio.md).

En Railway los planes Free, Trial y Hobby bloquean la salida SMTP: con ellos el correo no
puede conectar con Gmail ni otro servidor, y las invitaciones usan el enlace manual. El
plan Pro o superior habilita SMTP tras redesplegar el servicio. Gmail sirve como SMTP con
verificación en dos pasos, contraseña de aplicación y un límite de alrededor de 500
destinatarios por día. Requisitos y alternativas en
[docs/integraciones.md](docs/integraciones.md#requisitos-del-proveedor-y-de-red).

## Organizaciones y conjuntos

Una instalación —un despliegue de VIE que corre en un servidor— puede servir a varias
organizaciones, y cada organización tiene uno o varios **conjuntos**. La frontera de datos
es el conjunto.

```mermaid
flowchart TD
  P[Superadministración] --> O[Organización]
  O --> C1[Conjunto]
  O --> C2[Conjunto]
  C1 --> U[Cuentas: admin, guarda, residente, piscina]
  C1 --> D[Visitas, paquetes, piscina e historial]
```

### Glosario

| Término | Definición |
|---|---|
| **Organización** | Quien opera VIE. Puede ser una empresa de seguridad, una inmobiliaria o la administración de un conjunto; agrupa uno o varios conjuntos. |
| **Conjunto** | El sitio administrado en VIE y su frontera de datos: agrupa sus torres o edificios y su portería. Cada conjunto tiene su propio código de acceso. |
| **Torre / Bloque / Edificio** | El nombre visible del campo `tower` dentro del conjunto. Cada conjunto decide si usa torre y cómo se llama; se guarda en `conjuntos.usa_torre`, `etiqueta_torre` y `etiqueta_apartamento`. No es el sitio ni una frontera de datos. |
| **Portería** | La operación de acceso de un conjunto: el guarda valida ingresos, entrega paquetes y atiende residentes. Cada conjunto tiene la suya y sus propias cuentas. |
| **Empresa de seguridad** | Un tipo de organización: la que aporta el personal de vigilancia. No es una entidad ni un rol del modelo; las cuentas de guarda pertenecen al conjunto, no a la empresa. |
| **Administrador de organización (`org_admin`)** | Cuenta de alcance de organización creada desde `/plataforma/organizaciones/{id}` por invitación. Entra con el código de su organización (`org-<slug>-<id>`), usa un solo 2FA obligatorio y cambia entre los conjuntos activos de su organización desde el selector de la cabecera, sin acceso a `/plataforma` ni a otras organizaciones. Ver [`docs/org-admin.md`](docs/org-admin.md). |
| **Instalación** | El despliegue de VIE que corre en un servidor y sirve a una o varias organizaciones. Los interruptores maestros «para toda la plataforma» aplican a la instalación completa. |
| **Plataforma** | La superadministración de la instalación: crea organizaciones, conjuntos y administradores, y no ve los datos operativos. Se entra con el código reservado `plataforma`. |

Una organización no tiene que ser una empresa de seguridad: también puede ser una
inmobiliaria o la administración del conjunto. En el modelo, "empresa de seguridad" no es
una entidad ni un rol; es solo un ejemplo de quién puede operar una organización.

- **Login**: código del conjunto + usuario. El mismo nombre de usuario puede existir en dos
  conjuntos, porque es único **por conjunto**. El código se escribe una vez y el navegador lo
  recuerda.
- **Aislamiento**: visitas, paquetes, piscina, cuentas e historial se filtran por conjunto.
  Un guarda, admin o sistema de otro conjunto recibe 404 o 400, nunca datos ajenos.
- **Conjunto inactivo**: bloquea el login y las sesiones abiertas de sus usuarios; los datos
  quedan intactos.
- **Superadministración**: código reservado `plataforma`. Crea organizaciones, conjuntos y
  administradores, y no ve visitas, paquetes, residentes ni piscina.
- **Varias organizaciones**: una instalación sirve a varias organizaciones —una empresa de
  seguridad, una inmobiliaria o una administración— y el superadministrador las crea y
  renombra desde `/plataforma`; cada una conserva sus conjuntos y sus datos.
- **País del conjunto**: cada conjunto guarda un código ISO 3166-1 alfa-2 en `pais`
  (por defecto `CO`). El país define el formato de celular y WhatsApp, los tipos y reglas
  de documentos, la zona horaria y los textos de ayuda. La lista inicial habilita
  Colombia (`CO`), México (`MX`), Estados Unidos (`US`), Canadá (`CA`) y Brasil (`BR`);
  solo la superadministración
  cambia el país desde `/plataforma`, la administración del conjunto lo ve en modo lectura
  en `/admin/cuentas` y `/cuenta`, y las páginas operativas no llevan selector. Los datos
  existentes se conservan y las ediciones posteriores solo validan los campos modificados.
  Detalle, decisión UI/UX y pasos para agregar un país en [docs/paises.md](docs/paises.md).

### Configuración de torre y etiquetas

La administración del conjunto configura en **Administración → Configuración del conjunto**
(`/admin`) si el conjunto usa torre y cómo se llaman los campos de torre y apartamento
(por ejemplo **Bloque** y **Departamento**). La etiqueta se usa en formularios, tablas,
filtros, pases, alertas, mensajes y exportación; no modifica los valores ya guardados.

Cuando el conjunto no usa torre, el campo desaparece de formularios, filtros y
validaciones, y un residente se guarda solo con apartamento. Los registros existentes
conservan su torre y las vistas la siguen mostrando cuando existe. La importación CSV
mantiene su estructura: la columna `torre` debe existir pero puede ir vacía (su valor se
ignora). Torre y apartamento son cadenas y aceptan valores alfanuméricos como `B`, `A1`,
`PH` o `101-A`.

Detalle, migración y valores por defecto en
[docs/configuracion-conjunto.md](docs/configuracion-conjunto.md).

### Marca visual de la organización y del conjunto

La superadministración define en `/plataforma` la tarjeta **Marca de la organización** (tema base y logo) y la administración del conjunto edita solo su override en `/admin` → **Marca del conjunto**; ambos tienen **Vista previa** antes de guardar. La marca base de Organización se aplica a todos sus Conjuntos, pasados, presentes y futuros, mientras no tengan personalización propia. Los temas son presets curados (VIE, azul corporativo, petróleo y granate) sin estilos inline; los logos aceptan PNG/JPG/WebP estáticos hasta 2 MB y 4 MP, se convierten a PNG de máximo 512 px y 256 KB y se sirven versionados. `/login` conserva la marca VIE y `/reclamo/<token>` usa la marca del Conjunto.

### Zona horaria del conjunto

Cada conjunto puede elegir una zona horaria IANA en **Administración → Configuración del
conjunto** (`/admin`). Sin override hereda la zona del perfil del país (`America/Bogota`,
`America/Mexico_City`, `America/New_York`, `America/Toronto` o `America/Sao_Paulo`); las
opciones curadas incluyen varias zonas de México, Estados Unidos, Canadá y Brasil. La zona
efectiva se usa en fechas y horas visibles, «hoy»,
filtros por día, métricas diarias, exportaciones, recordatorios y fechas del CSV de
contingencia. Las marcas guardadas siguen en UTC y los vencimientos, códigos QR y tokens no
cambian. El límite diario del asistente sigue siendo global en UTC y no se reinicia por la
zona del conjunto. Detalle en [docs/paises.md](docs/paises.md).

El primer superadministrador se crea por consola; todo lo demás se hace desde `/plataforma`:

```powershell
.venv\Scripts\python seed_platform.py --usuario jefe --clave una-clave-segura --nombres "María" --apellidos "Pérez"
```

Ingresa con código `plataforma` y ese usuario. Si el superadministrador pierde el teléfono y
los códigos de respaldo, la recuperación también es por consola:
`seed_platform.py --reset-2fa --usuario jefe`.

### Estadísticas web y de usuarios

En `/plataforma → Estadísticas web` la superadministración consulta visitas de página públicas
agrupadas por ciudad, con ventana móvil en UTC: últimas 24 horas (por hora), últimos 7 días,
últimos 30 días o últimos 12 meses. Solo se cuentan páginas públicas anónimas (portada,
login, acerca, suscripción y condiciones); se excluyen páginas internas, rutas con token,
bots, prefetch y sesiones. No se guarda IP, usuario, ruta, query string ni identificador:
solo agregados por hora UTC, país y ciudad. La ciudad se estima con una base local
configurable en `VIE_GEOIP_DB` (MaxMind GeoLite2 City o DB-IP City Lite) o con cabeceras
confiables de un borde como Cloudflare; sin fuente, las visitas se agrupan como «Sin ciudad».
La tarjeta muestra visitas de página totales, ciudades distintas, promedio por hora/día/mes,
pico del periodo, variación frente al periodo anterior y porcentaje con ubicación conocida,
además del top 10 de ciudades + «Otras ciudades» + «Sin ciudad», con porcentajes sobre el
total; retención de 13 meses con purga diaria y al arrancar. Encima del tráfico web muestra
un bloque «Estado actual (UTC)» con suscripciones activas, en gracia, vencidas, canceladas,
pendientes y exentas; pruebas activas, por vencer y vencidas; y usuarios registrados,
habilitados e inactivos. Son conteos agregados sin nombres ni identificadores y no se
publican en la landing.

En el bloque **Estado actual (UTC)**, los ocho bloques de suscripciones y pruebas con
suscripción registrada abren la tabla de suscripciones filtrada por ese estado efectivo
(`?suscripcion_estado=...#suscripciones-config`), aplicada en el servidor antes del recorte
de 100; la tabla muestra el total de coincidencias, el filtro activo y el enlace para
quitarlo, y en las pruebas añade la fecha de fin. «Activas» incluye las canceladas que
conservan el periodo pagado, y «Pruebas por vencer» usa el mismo corte UTC y los mismos días
de aviso que el resumen. «Exentas» y los conteos de usuarios quedan como texto informativo
porque no tienen una pantalla propia sin exponer identificadores. En el tráfico web,
«Visitas de página» lleva a la evolución y «Ciudades distintas» y «Con ubicación» a la tabla de
ciudades; promedio, pico y variación quedan informativos, y los enlaces de tráfico se
desactivan cuando no hay datos. Los enlaces conservan la ventana, la búsqueda y los
parámetros de organización y conjunto.

La misma tarjeta activa o desactiva, apagado por defecto, un bloque público opcional en la
landing (`/`). Encendido, la landing muestra solo el total de visitas de página de los últimos
30 días (UTC) y la cantidad de ciudades distintas, sin nombres de ciudades, sin JavaScript y
sin endpoint público. Si no hay datos, la fuente de ciudad falta o la consulta falla, la
sección se oculta o muestra solo el total. Detalle técnico en
[docs/estadisticas-web.md](docs/estadisticas-web.md).

### Invitaciones de cuentas

Desde `/plataforma`, el superadministrador crea la organización, el conjunto y su primer
administrador con al menos un contacto (correo o celular móvil con WhatsApp). La cuenta
nace pendiente y la app intenta enviar la invitación automáticamente; también muestra el
enlace una sola vez para copiarlo o abrirlo en WhatsApp o correo.

Administración del conjunto crea al resto de las cuentas desde **Cuentas** con el mismo
flujo de invitación: residente, guarda, piscina o admin. El invitado abre el enlace, define
su clave (8 a 72 caracteres; los acentos y emojis cuentan como varios), queda activo y entra por el login normal con el código del
conjunto. El enlace vale **72 horas** y un solo uso; **Reenviar invitación** o **Nueva
invitación** genera uno nuevo e invalida el anterior. Desactivar la cuenta revoca el enlace
pendiente. Mientras la cuenta esté pendiente no se puede usar «Clave» ni activarla.

El CSV de administración sigue creando cuentas activas con su columna `clave`.

Los datos que ya existían se migran solos al arrancar a “Organización principal / Conjunto
principal”, con código `principal`. Los nombres y el código se ajustan con las variables
`VIE_DEFAULT_*`. Los conjuntos anteriores a #226 quedan en Colombia (`CO`); la migración
agrega `pais` sin revalidar sus visitas, paquetes, cuentas ni documentos. El arranque
también exige que los códigos de conjunto sean únicos sin distinguir mayúsculas: si una
base vieja guarda `Norte` y `norte`, la aplicación no arranca y el error nombra los códigos
que hay que corregir.

## Stack

| Capa | Tecnología |
|---|---|
| **Backend** | Python + FastAPI, SQLAlchemy, SQLite (desarrollo) / Postgres (producción) |
| **Frontend** | Jinja2 + CSS propio, sin frameworks. PWA instalable en Android. Estáticos con hash de contenido, gzip y service worker con caché primero para URLs versionadas. El estilo sigue el Zen de Python: reglas en [AGENTS.md](AGENTS.md) |
| **QR** | Firmado con HMAC (itsdangerous), uso único validado en el servidor |
| **Tests** | pytest (backend) y Bun (`bun test`, `bun lint`, `bun check`, `bun fmt`) |

## Empezar en local

> Versiones de herramientas: el repo fija Python 3.15.3 (`.python-version`), Bun 1.5.0 (`.mise.toml` y `package.json`) y uv 0.14.0 (`.mise.toml`). Si usas [mise](https://mise.jdx.dev), `mise install` deja las tres listas; si no, instala Python, [Bun](https://bun.sh) y [uv](https://docs.astral.sh/uv/) manualmente (pyenv es equivalente para Python).

```powershell
uv sync

# secreto local (no reutilizar este valor en producción)
$env:VIE_SECRET = "dev-secret-local-cambia-esto"

# crear el superadministrador de plataforma (la clave se lee del entorno)
$env:VIE_SEED_CLAVE = "una-clave-segura"
uv run python seed_platform.py --usuario jefe --nombres "María" --apellidos "Pérez"

# levantar el servidor (sin proxy headers de uvicorn: la IP sale del socket)
uv run python -m uvicorn app.main:app --reload --no-proxy-headers
```

Abre `http://127.0.0.1:8000`.

> La cámara del escáner solo funciona en `https://` o en `localhost`. Para probar desde el
> celular, sigue [Demo desde el celular](#demo-desde-el-celular).

### Variables de entorno

| Variable | Descripción | Por defecto |
|---|---|---|
| `VIE_DATABASE_URL` | URL SQLAlchemy; obligatoria en producción (Railway o `VIE_ENV=production`) | `sqlite:///./vie.db` solo en local |
| `VIE_ENV` | `production` marca producción en otro proveedor o si el entorno de Railway no se llama `production` | vacío |
| `VIE_SECRET` | Secreto para firmar QR y sesiones | `dev-secret-change-me` (¡cámbialo!) |
| `VIE_CREDENTIALS_KEY` | Clave para cifrar las credenciales SMTP/Twilio y la clave API del asistente guardadas desde el panel | vacío |
| `VIE_PII_KEY` | Clave dedicada para cifrar en reposo la PII ([política](docs/pii.md)); si falta se deriva de `VIE_SECRET` con aviso | vacío |
| `VIE_PII_KEY_PREVIA` | Clave anterior solo durante una rotación de `VIE_PII_KEY`; se retira al terminar | vacío |
| `VIE_COOKIE_SECURE` | `1` para cookies solo por HTTPS (producción) | `0` |
| `VIE_RETENTION_MONTHS` | Meses antes de purgar visitas terminales o `pendiente` vencidas y paquetes terminales | `12` |
| `VIE_RETENCION_VENCIDA_MESES` | Meses antes de purgar datos operativos de un conjunto con suscripción pagada vencida o cancelada (no aplica a la baja de prueba) | `6` |
| `VIE_SUSCRIPCION_PRECIO_COP` | Precio inicial del plan mensual por conjunto (COP) | `50000` |
| `VIE_SUSCRIPCION_LIMITE_USUARIOS` | Límite inicial de cuentas por conjunto | `10000` |
| `VIE_SUSCRIPCION_MAX_CONJUNTOS_ORGANIZACION` | Tope inicial de conjuntos por organización del plan Organización (2 a 1000) | `10` |
| `VIE_SUSCRIPCION_DIAS_GRACIA` | Días de gracia tras vencer el periodo pagado | `5` |
| `VIE_PRUEBA_HABILITADA` | `1` activa la prueba gratuita de 30 días para el primer conjunto de un alta pública nueva; también se edita en `/plataforma → Suscripciones` | `0` |
| `VIE_PRUEBA_DIAS` | Duración inicial de la prueba gratuita en días | `30` |
| `VIE_PRUEBA_LIMITE_USUARIOS` | Cupo inicial de cuentas totales de un conjunto en prueba | `25` |
| `VIE_PRUEBA_DIAS_AVISO` | Días antes de `fin_en` para mostrar el aviso de vencimiento en la app y enviar el primer recordatorio por correo | `5` |
| `VIE_PRUEBA_VERIFICACION_HORAS` | Horas de vigencia del enlace de confirmación del alta en prueba | `24` |
| `VIE_PRUEBA_HMAC_KEY` | Clave HMAC opcional dedicada a los hashes de elegibilidad de la prueba; si falta, se usa la clave HMAC de PII (`VIE_PII_KEY` o `VIE_SECRET`); rotarla impide detectar reuso de pruebas ya usadas | vacío |
| `VIE_SOPORTE_EMAIL` | Correo visible de soporte en el fallback manual y condiciones | `soporte@vie-app.co` |
| `VIE_VENTAS_EMAIL` | Correo visible de ventas para organizaciones que superan el tope de conjuntos; el aviso es un enlace `mailto:` | `mariana.vazquez@vie-app.co` |
| `VIE_MERCADOPAGO_ACCESS_TOKEN_TEST` | Access Token de Mercado Pago Suscripciones para pruebas; se usa fuera de producción | vacío |
| `VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST` | Firma secreta de Webhooks para pruebas; valida `x-signature` | vacío |
| `VIE_MERCADOPAGO_ACCESS_TOKEN_PROD` | Access Token de Mercado Pago Suscripciones para producción | vacío |
| `VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD` | Firma secreta de Webhooks para producción; valida `x-signature` | vacío |
| `VIE_ENFORCE_ADMIN_2FA` | `1` exige TOTP a admin y superadmin; `0` solo tests | `1` |
| `VIE_RATE_LIMIT` | `1` activa límites de tasa (global y por ruta); `0` para pruebas | `1` |
| `VIE_RATE_LIMIT_GLOBAL` | Ráfaga máxima por IP; `0` desactiva solo el límite global | `600` |
| `VIE_RATE_LIMIT_GLOBAL_VENTANA` | Segundos de recarga de la ráfaga | `60` |
| `VIE_RATE_LIMIT_MAX_CLAVES` | Máximo de IPs en cada mapa de contadores | `10000` |
| `VIE_MAX_REQUEST_BYTES` | Tamaño máximo de solicitud en bytes; `0` lo desactiva | `33554432` (32 MiB) |
| `VIE_CLIENT_IP_HEADER` | Cabecera de IP del proxy: vacío (socket), `x-real-ip`, `cf-connecting-ip`, `x-forwarded-for` | vacío |
| `VIE_PROXY_CONFIABLE` | `1` acepta la cabecera aunque no haya `VIE_TRUSTED_PROXIES` (solo detrás de un borde) | vacío |
| `VIE_PROXY_HOPS` | Saltos confiables desde la derecha con `x-forwarded-for` | `1` |
| `VIE_TRUSTED_PROXIES` | IPs/CIDR de proxies de los que se acepta la cabecera | vacío |
| `VIE_GEOIP_DB` | Ruta a la base MMDB local (GeoLite2-City o DB-IP City Lite) para estimar ciudad y país de las visitas de página; vacío = solo cabeceras confiables o «Sin ciudad» | vacío |
| `VIE_DEFAULT_ORG_NAME` | Organización de los datos migrados | `Organización principal` |
| `VIE_DEFAULT_CONJUNTO_NAME` | Conjunto de los datos migrados | `Conjunto principal` |
| `VIE_DEFAULT_CONJUNTO_CODE` | Código de login de ese conjunto | `principal` |
| `VIE_GITHUB_TOKEN` | Token para publicar los reportes de soporte; sin él quedan pendientes | vacío |
| `VIE_GITHUB_REPO` | Repositorio donde se crean los issues de soporte | `mapacho314/VIE` |
| `VIE_FEEDBACK_DIR` | Carpeta local de adjuntos, fuera de `app/static` | `data/feedback` |
| `VIE_DEVELOPER_EMAIL` | Correo que recibe las capturas enviadas a soporte desde `/developer` | `soporte@vie-app.co` |
| `VIE_AGENTE_API_KEY` | Clave del modelo del asistente como respaldo si no hay una guardada en el panel; sin ninguna de las dos responde no disponible | vacío |
| `VIE_AGENTE_MODELO` | Modelo del asistente | `deepseek-v4.1-flash` |
| `VIE_AGENTE_URL` | Base compatible OpenAI del proveedor | `https://opencode.ai/inference/go/openai/v1` |
| `VIE_AGENTE_VISION` | `1` solo si el modelo configurado admite imágenes; las fotos se envían al modelo con visión y, si no, quedan para el borrador de Soporte | `0` |
| `VIE_WIKI_DIR` | Directorio local de wiki inyectable (pruebas/operación local) | vacío |
| `VIE_WIKI_REMOTE` | Repositorio Git de la wiki que lee el asistente | `https://github.com/mapacho314/VIE.wiki.git` |
| `VIE_WIKI_BRANCH` | Rama de la wiki | `master` |
| `VIE_WIKI_ALLOW_LOCAL` | Solo pruebas/desarrollo: `1` permite remotos `file://`/`http://` y rutas locales fuera de producción | `0` |
| `VIE_WIKI_CACHE_DIR` | Caché del clon de la wiki | temporal del sistema |

La mensajería se configura desde `/plataforma → Integraciones de mensajes`. Las variables
`VIE_SMTP_*` y `VIE_WHATSAPP_*` solo se importan una vez al arrancar si la base aún no tiene
credenciales; la guía completa está en [docs/integraciones.md](docs/integraciones.md). En
Railway los planes Free, Trial y Hobby bloquean la salida SMTP; el plan Pro o superior la
habilita tras redesplegar el servicio.

## Demo desde el celular

Para probar el escáner en el celular, la app debe servirse por HTTPS: la cámara solo
funciona en un contexto seguro. En local, uvicorn usa un certificado autofirmado emitido para
la IP de la LAN (`192.168.x.x`). El navegador muestra un aviso de conexión no privada
("Connection is not secure", "La conexión no es privada") porque el certificado lo firmó tu
PC, no una autoridad certificadora que el navegador reconozca. **Es esperado y no es un
fallo de la app.**

En producción (Railway), el certificado lo emite una CA pública y el navegador lo valida sin
aviso. El aviso solo existe en la demo local.

### Quitar el aviso con mkcert

[mkcert](https://github.com/FiloSottile/mkcert) crea una CA propia, la instala en el PC y
emite un certificado para la IP. El celular debe confiar en esa misma CA.

Con el celular y el PC en la **misma red Wi-Fi**:

1. Instala mkcert en el PC (`choco install mkcert` o el binario de
   [releases](https://github.com/FiloSottile/mkcert/releases)) y crea la CA local:

   ```powershell
   mkcert -install
   ```

2. Emite el certificado para la IP del PC. Cambia `192.168.1.50` por la que muestre
   `ipconfig` (Dirección IPv4). Los archivos van fuera del repo, en tu perfil:

   ```powershell
   mkdir $env:USERPROFILE\certs -Force
   mkcert -key-file $env:USERPROFILE\certs\192.168.1.50-key.pem `
     -cert-file $env:USERPROFILE\certs\192.168.1.50.pem `
     192.168.1.50
   ```

3. Copia la CA al celular e instálala como certificado de confianza. `mkcert -CAROOT` muestra
   la carpeta; el archivo es `rootCA.pem`.
   - **Android**: Ajustes → Seguridad → Cifrado y credenciales → Instalar un certificado →
     Certificado de CA → elige `rootCA.pem`. La ruta cambia según el fabricante.
   - **iOS**: envía `rootCA.pem` por AirDrop o Correo, instálalo en Ajustes → Perfil
     descargado y luego actívalo en Ajustes → General → Información → Ajustes de confianza de
     certificados.

4. Reinicia uvicorn con esos archivos, escuchando en la red:

   ```powershell
   .venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers `
     --ssl-keyfile $env:USERPROFILE\certs\192.168.1.50-key.pem `
     --ssl-certfile $env:USERPROFILE\certs\192.168.1.50.pem
   ```

5. Abre `https://192.168.1.50:8000` en el celular. El aviso desaparece y la cámara funciona.

Si el celular no carga la página, revisa que esté en la misma red (una red de invitados o
una VLAN puede aislarlo) y que el firewall del PC permita el puerto 8000. El certificado
vale para esa IP: si el router se la cambia al PC, vuelve a emitirlo.

### Lo que no se hace

No desactives la verificación TLS para quitar el aviso: ni `verify=False` en código, ni
`curl -k`, ni flags del navegador como `--ignore-certificate-errors`, ni marcar la
excepción permanente de Chrome ("You have chosen to turn off security warnings for this
site"). Eso debilita la conexión y oculta un problema real; la CA de mkcert es la solución.

`VIE_COOKIE_SECURE=1` se mantiene en la demo por HTTPS: con esa variable las cookies de
sesión solo viajan por HTTPS. No la bajes a `0` para sortear el aviso (el aviso es del
certificado, no de la cookie): el certificado de mkcert permite usar HTTPS sin aviso. En el
flujo HTTP de [Empezar en local](#empezar-en-local), en cambio, la variable va en `0`: el
navegador no envía cookies `Secure` por HTTP y el login falla.

## Despliegue gratuito

Railway ejecuta el servicio y el Postgres del proyecto. El repo incluye
[`railpack.json`](railpack.json), que fija el arranque de uvicorn con `--no-proxy-headers`, y
[`.python-version`](.python-version), que fija Python 3.15.3. Railpack detecta
`pyproject.toml` y `uv.lock` y construye la imagen con uv sin `Dockerfile` propio. El plan Free de Railway
cuesta 0 USD al mes, incluye 5 USD de uso mensual y suspende los servicios tras 5–10
minutos sin tráfico saliente; la siguiente solicitud los despierta.

> **Correo SMTP en el plan gratuito.** En Railway los planes Free, Trial y Hobby bloquean
> la salida SMTP; el plan Pro o superior la habilita y exige redesplegar el servicio para
> aplicar el cambio. `Probar conexión` y los envíos SMTP fallan aunque Gmail esté bien
> configurado, y las invitaciones quedan disponibles como enlace manual. Para correo
> automático, sube al plan Pro o integra un proveedor por API HTTPS, que hoy no está
> implementado. Requisitos de Gmail y alternativas en
> [docs/integraciones.md](docs/integraciones.md#requisitos-del-proveedor-y-de-red).

### Paso 1 — Proyecto y base de datos en Railway

1. Crea una cuenta en [railway.com](https://railway.com) con tu cuenta de GitHub y un
   proyecto nuevo.
2. En el proyecto, **New → Database → PostgreSQL**. Railway crea el servicio Postgres con
   `DATABASE_URL` en la red privada y `DATABASE_PUBLIC_URL` en el proxy TCP público.
3. Copia el nombre del servicio Postgres (por defecto `Postgres`). En el servicio web lo
   usarás en la referencia `${{Postgres.DATABASE_URL}}`.

### Paso 2 — Crear el servicio web desde el repo

1. En el proyecto, **New → GitHub Repo** → selecciona `mapacho314/VIE`. Railway construye
   con Railpack usando `railpack.json`.
2. En **Settings → Networking → Public Networking**, pulsa **Generate Domain**. Railway
   asigna una URL como `https://vie-production-xxxx.up.railway.app` y expone
   `RAILWAY_PUBLIC_DOMAIN` sin esquema: la app le antepone `https://` y la usa como
   respaldo para los enlaces de invitación aunque no guardes una URL. Si quieres confirmar
   una URL o usar un dominio propio, guárdala en `/plataforma → Integraciones de mensajes`;
   la URL guardada tiene prioridad sobre el dominio de Railway.
3. En **Variables** del servicio web define:
   - `VIE_DATABASE_URL` = `${{Postgres.DATABASE_URL}}` (referencia al servicio Postgres;
     ajusta el nombre si lo cambiaste).
   - `VIE_SECRET`, `VIE_CREDENTIALS_KEY` y `VIE_PII_KEY`: genera cada una con
     `python -c "import secrets; print(secrets.token_urlsafe(48))"` para `VIE_SECRET` y
     `secrets.token_urlsafe(32)` para las otras dos. `VIE_CREDENTIALS_KEY` cifra las
     credenciales SMTP/Twilio y la clave API del asistente; `VIE_PII_KEY` cifra la PII y
     debe guardarse fuera de Railway (sin ella no se descifra la PII; si falta, la app la
     deriva de `VIE_SECRET` con aviso).
   - `VIE_COOKIE_SECURE=1`.
   - `VIE_CLIENT_IP_HEADER=x-real-ip` y `VIE_PROXY_CONFIABLE=1`: Railway termina TLS en su
     borde y reenvía `X-Real-IP` con la IP del cliente (ver
     [docs/seguridad-ddos.md](docs/seguridad-ddos.md)).
   - `VIE_GITHUB_REPO=mapacho314/VIE` y, si quieres publicar reportes de soporte,
     `VIE_GITHUB_TOKEN` con `issues:write` y `contents:write`; sin token los reportes
     quedan pendientes.
   - `VIE_FEEDBACK_DIR=data/feedback`. Sin volumen el disco es efímero: si quieres
     conservar adjuntos entre redespliegues, monta un volumen en **Settings → Volumes** y
     apunta `VIE_FEEDBACK_DIR` a una ruta dentro de él.
   - Si usas el modo developer, el video y su JSON se guardan en el equipo local que se
     elige en el navegador; el servidor no necesita un volumen ni espacio para las
     capturas.
   - Opcionales: `VIE_MERCADOPAGO_ACCESS_TOKEN_PROD`,
     `VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD` y las variables heredadas `VIE_SMTP_*` y
     `VIE_WHATSAPP_*` si vienes de configuración por entorno.
   - No definas `RAILWAY_PUBLIC_DOMAIN`, `RAILWAY_GIT_COMMIT_SHA` ni `PORT`: Railway las
     inyecta. La app usa `RAILWAY_GIT_COMMIT_SHA` en `/health` y en los reportes.
4. En **Settings → Deploy → Healthcheck Path**, define `/health`. El endpoint valida app,
   base de datos y commit, y no consume el límite de tasa.
5. Haz **Deploy**. El primer build instala las dependencias fijadas en `uv.lock`. HTTPS está
   incluido, así que la cámara del guarda funciona. Si el deploy falla, revisa los logs de
   build; si la app arranca pero `/health` da 503, revisa `VIE_DATABASE_URL` y que el
   servicio Postgres esté activo.

> **Variables y blueprint.** El repo no incluye un blueprint de Railway: la build y el
> arranque viven en `railpack.json`, y las variables y secretos se definen en el panel del
> servicio. `railpack.json` instala `git` en el runtime para que el asistente de soporte
> clone la wiki.

### Paso 3 — Crear el superadministrador

Copia `DATABASE_PUBLIC_URL` del servicio Postgres (o abre un túnel con
`railway connect postgres --tunnel-only` desde la CLI de Railway) y ejecuta desde tu PC:

```powershell
$env:VIE_DATABASE_URL = "<DATABASE_PUBLIC_URL de Railway>"
$env:VIE_SEED_CLAVE = "una-clave-segura"
.venv\Scripts\python seed_platform.py --usuario jefe --nombres "María" --apellidos "Pérez"
```

Sin `VIE_SEED_CLAVE` el script pide la clave por consola. `--clave` sigue existiendo para
automatización, pero deja la clave en el historial del shell y en la lista de procesos.

Entra con código `plataforma` y crea desde `/plataforma` la organización, el conjunto y su
primer administrador por invitación. Ese administrador ya entra con el código del conjunto.

> El seed migra el esquema (columnas e índices). Detén el servicio antes de ejecutarlo
> contra una base en uso.

### Migrar datos desde Neon

Si ya tienes datos en Neon, expórtalos antes de cambiar el tráfico al servicio nuevo:

1. Genera un volcado lógico con `pg_dump` desde tu PC:
   `pg_dump "<connection string de Neon>" --format=custom --no-owner --file=vie-neon.dump`.
2. Crea una base vacía en Railway y restaura:
   `pg_restore --no-owner --dbname="<DATABASE_PUBLIC_URL de Railway>" vie-neon.dump`.
3. Detén el servicio web durante la copia final para no perder escrituras y luego apunta
   Railway a Postgres con `VIE_DATABASE_URL`. Si usas webhooks de Mercado Pago, actualiza
   la URL pública en su panel.

> Restaurar sobre una base en uso es una operación destructiva: requiere aprobación previa
> del mantenedor humano por operación (`AGENTS.md`). El procedimiento y la verificación de
> respaldos están en [docs/runbook-respaldos.md](docs/runbook-respaldos.md).

## Importar usuarios por CSV

Administración → "Importar usuarios desde CSV". Hay un archivo de ejemplo listo para copiar
en la propia app: `/static/ejemplo_usuarios.csv`.

### Formato

La primera fila debe ser exactamente el encabezado, en este orden:

| Columna | Obligatoria | Reglas |
|---|---|---|
| `nombres` | Sí | Nombres de pila |
| `apellidos` | Sí | Apellidos |
| `usuario` | Sí | snake_case: minúsculas y dígitos, palabras separadas por un guion bajo (`laura_restrepo`); 3 a 50; no puede repetirse dentro del conjunto |
| `clave` | Sí | Mínimo 8 caracteres. El usuario puede cambiarla después en "Mi clave" |
| `rol` | Sí | `residente`, `guarda`, `piscina` o `admin` |
| `torre` | Solo residentes | Cadena alfanumérica de la torre, por ejemplo `B`, `A1` o `PH` (vacía para guarda, piscina y admin). Si el conjunto no usa torre, la columna debe existir pero su valor se ignora |
| `apartamento` | Solo residentes | Cadena alfanumérica, por ejemplo `502`, `A1` o `101-A` (vacío para guarda, piscina y admin) |
| `celular` | No | WhatsApp de los avisos de paquetes: 7 a 15 dígitos; el perfil del país decide el prefijo y las reglas (Colombia: 10 dígitos que empiezan por 3 reciben 57; México: 10 nacionales reciben 52; Estados Unidos y Canadá: 10 nacionales reciben 1, con `+1` compartido; Brasil: 11 nacionales reciben 55) |
| `email` | No | Correo de los avisos de paquetes. Solo si antes viene `celular`. Se guarda en minúsculas |

Ejemplo de 8 columnas, sin correo:

```csv
nombres,apellidos,usuario,clave,rol,torre,apartamento
Camila,Rojas,camilar,clave123,residente,3,301
Pedro,Gómez,pgomez,clave456,guarda,,
Laura,Restrepo,lrestrepo,clave789,residente,5,1204
Sofía,Marín,smarin,clave321,piscina,,
```

Con correo, el archivo agrega `celular` y `email` después de `apartamento`:

```csv
nombres,apellidos,usuario,clave,rol,torre,apartamento,celular,email
Camila,Rojas,camilar,clave123,residente,3,301,300 123 4567,persona@correo.com
Pedro,Gómez,pgomez,clave456,guarda,,,,
```

### Reglas y consejos

- Se toleran espacios alrededor de los valores, pero lo limpio es no ponerlos.
- El usuario va en **snake_case**: minúsculas y dígitos, palabras separadas por un solo
  guion bajo. Mayúsculas se convierten a minúsculas; guiones, puntos, espacios o guiones
  bajos seguidos se rechazan con el número de línea.
- Codificación UTF-8. Desde Excel: "Guardar como → **CSV UTF-8 (delimitado por comas)**".
  Ojo: en Excel en español NO uses "CSV (delimitado por punto y coma)" — el importador espera
  comas (también acepta el CSV clásico de Windows, codificación cp1252).
- Las líneas vacías se ignoran. `celular` y `email` son opcionales; si usas `email`, la
  columna `celular` debe venir antes. No agregues más columnas ni cambies el orden.
- Un correo inválido rechaza solo esa fila; el resto del archivo se importa igual.
- El CSV crea cuentas activas con la clave indicada. Para cuentas nuevas una a una, usa
  **Crear cuenta** en `/admin/cuentas`: quedan pendientes hasta aceptar su invitación.
- Un residente requiere apartamento; si el conjunto usa torre, también la torre. Guarda,
  piscina y admin dejan esos campos vacíos. Si el conjunto desactivó torre, la columna
  `torre` debe existir pero puede ir vacía (su valor se ignora; ver
  [docs/configuracion-conjunto.md](docs/configuracion-conjunto.md)).
- Si una fila falla (usuario repetido, rol inválido, clave corta, correo inválido...), el
  resto se importa igual y al final se listan los errores con su número de línea.

Listo: entra a `https://vie-XXXX.up.railway.app` con el código del conjunto y el
administrador invitado (o crea residentes y guardas por CSV), y configura las integraciones
de mensajes en `/plataforma` cuando quieras envíos automáticos.

### Despertar del servicio gratuito

Railway suspende el servicio gratuito tras 5–10 minutos sin tráfico saliente y lo reactiva
con la siguiente solicitud; el primer arranque puede tardar. Al arrancar, la app abre el
puerto HTTP sin esperar a las migraciones: la preparación de la base corre en segundo
plano, `/health`, `/i18n` y `/static` responden de inmediato, y las demás rutas esperan
hasta que el esquema está listo (o devuelven 503 con `Retry-After` si la espera supera 75
segundos). La conexión a Postgres tiene un timeout de 10 segundos, cada intento de arranque
se corta a los 60 segundos y los errores de conexión se reintentan cada 5 segundos hasta
12 intentos, para que un Postgres de Railway suspendido no deje el arranque colgado sin
abrir el puerto. Si se agotan los intentos, las rutas devuelven 503 de inmediato y el log
registra `arranque_db_fallo`.

Si el servicio no responde o responde `503`, revisa los logs del deploy y de la app en
Railway y que el servicio Postgres esté activo. El plan Free incluye 5 USD de uso mensual;
si se agotan, los servicios se detienen hasta el siguiente ciclo. Este comportamiento de la
app no evita la suspensión del plan gratuito.

## Importar paquetes por CSV durante una caída

Si la app no está disponible, portería registra las recepciones en la plantilla CSV
[`docs/plantilla-paquetes-contingencia.csv`](docs/plantilla-paquetes-contingencia.csv)
(descargable en `/admin/paquetes/csv` con **Descargar plantilla CSV**). Al volver el
servicio, administración entra a `/admin/paquetes/csv`, sube el archivo, revisa la vista
previa fila por fila y confirma la importación. La guía completa para portería y
administración está en
[`docs/contingencia-paquetes-csv.md`](docs/contingencia-paquetes-csv.md) y su versión en
inglés en
[`docs/contingencia-paquetes-csv-en.md`](docs/contingencia-paquetes-csv-en.md).

- **Formato:** CSV UTF-8 separado por comas, máximo 1 MB y 1000 filas de datos. El
  encabezado es
  `fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica`.
  La fecha y hora se escriben en la zona horaria efectiva del conjunto (`AAAA-MM-DD
  HH:MM`). Si el conjunto no usa torre, `torre` puede ir vacía u omitirse; se aceptan las
  etiquetas configuradas de torre y apartamento y valores alfanuméricos como `A1`, `PH` o
  `101-A`.
- **Residentes y terceros:** el residente se identifica por `usuario` o por coincidencia
  exacta de nombres, apellidos y ubicación; si no existe o es ambigua, la fila se rechaza.
  Los terceros se crean con `tercero=True` y los datos disponibles.
- **Estado:** solo se importan recepciones (`estado` vacío o `en_porteria`). Las filas con
  `entregado`, `devuelto` o `cancelado` se rechazan con un motivo claro: la entrega o
  cancelación se completa en portería con el flujo normal. Los paquetes importados quedan
  en `en_porteria`, aparecen en el historial y se entregan como cualquier otro.
- **Idempotencia:** volver a subir el mismo archivo no duplica paquetes. Cada fila se
  reconoce por `marca_unica` o por un hash determinista de su contenido, y una guía de un
  paquete que sigue en portería también impide duplicar; una guía de un paquete entregado,
  cancelado o histórico puede reutilizarse.
- **Sin avisos:** los paquetes importados de una contingencia no disparan avisos inmediatos
  ni recordatorios automáticos al residente.
- **Auditoría:** cada importación confirmada queda en el control de ediciones con el
  usuario, la fecha, cuántas filas se crearon, duplicaron o rechazaron y la referencia del
  archivo; no se guarda el contenido de las filas.
- **Permisos:** solo el rol `admin` del conjunto puede previsualizar e importar, y los
  datos quedan aislados por `conjunto_id`.

## Seguridad

- Claves con bcrypt (mínimo 8), sesiones firmadas con expiración, autorización por conjunto,
  por rol y por propietario.
- 2FA TOTP obligatorio para administración y plataforma ([guía](docs/2fa-admin.md)); QR
  firmados con HMAC (sal separada) y un solo uso.
- Sesión única por cuenta: completar el inicio de sesión en otro dispositivo cierra las
  sesiones anteriores ([guía](docs/sesion-unica.md)); el dispositivo desplazado recibe un
  aviso en `/login` y sus acciones JSON responden `401` con un detalle propio.
- Límite global por IP (token bucket configurable, `429` con `Retry-After`), límites por
  ruta para login, 2FA, invitación, escaneos, cambio de clave e integraciones, y tamaño
  máximo de solicitud (`413`) con memoria acotada o backend distribuido en Redis
  (`VIE_REDIS_URL`, política `fail_closed` por defecto en rutas críticas). La IP del
  cliente se resuelve con política de proxy para Railway (`X-Real-IP` y uvicorn sin proxy
  headers); ver [docs/seguridad-ddos.md](docs/seguridad-ddos.md).
- Monitoreo en solo lectura de secuencias `INT4` en PostgreSQL (`/api/plataforma/secuencias`
  y mantenimiento periódico) con runbook y script opt-in de migración a `BIGINT`; ver
  [docs/runbook-bigint.md](docs/runbook-bigint.md).
- Almacenamiento de objetos opcional compatible con S3/Cloudflare R2/MinIO (`VIE_STORAGE_BACKEND=s3`)
  vía SigV4 sobre `httpx`, con cifrado PII verificado previo a la subida, lectura dual, cola
  transaccional de purga (`storage_delete_queue`) y caché `ETag`/`304` en logos; ver
  [docs/almacenamiento-objetos.md](docs/almacenamiento-objetos.md).
- Cabeceras de seguridad (CSP, HSTS...), fotos validadas y sin EXIF.
- Invitaciones de un solo uso con token HMAC y vencimiento a 72 horas; los enlaces
  activos anteriores se siguen verificando hasta regenerarse.
- PII cifrada en reposo y con HMAC ciego para búsquedas exactas, con migración
  idempotente, rotación de clave y redacción en logs ([política](docs/pii.md)).
- Logs JSON, `/health`, retención de 12 meses para visitas y paquetes, 30 días para
  fotos de paquetes y 12 meses para fotos de soporte de documento (cifradas), CI con
  pytest, Bun (lint, check, test y formato), pip-audit y respaldos verificados.

**Análisis estático.** CodeQL revisa `main` con [Code Scanning](https://github.com/mapacho314/VIE/security/code-scanning).
Después de cada merge se revisan las alertas abiertas: se corrigen o se descartan con la
justificación técnica registrada en la alerta. Los comentarios `codeql[...]` en el código no
silencian el análisis.

Auditoría completa y mapeo a SOC 2 / Ley 1581 en
[auditoria_seguridad.md](auditoria_seguridad.md). Cómo reportar una vulnerabilidad:
[SECURITY.md](SECURITY.md).

## Tests y CI

```powershell
.venv\Scripts\python -m pytest
bun install
bun run hooks:install
bun test
bun lint
bun check
bun fmt --check
```

`bun run hooks:install` configura `core.hooksPath=.githooks` de forma local en el clon.
A partir de ahí, `.githooks/pre-commit` ejecuta `bun install --frozen-lockfile
--ignore-scripts` y `bun run precommit` (`bun fmt --check`, `bun lint`, `bun check` y
`bun test`) en cada commit, las mismas comprobaciones del job `js`; no ejecuta `pytest`
para no bloquear el commit con la suite completa, que sigue corriendo en CI. Si
`bun fmt --check` falla, ejecuta `bun fmt`, añade los cambios y vuelve a intentar el
commit. El hook se puede saltar con `git commit --no-verify`; CI sigue siendo el guardia
final.

Cada push y cada PR ejecutan en [`.github/workflows/ci.yml`](.github/workflows/ci.yml) la
suite completa de `pytest` contra SQLite y contra PostgreSQL, las comprobaciones de
JavaScript/TypeScript con Bun (`js`: `bun fmt --check`, `bun lint`, `bun check`, `bun test`)
y `pip-audit`. Los checks requeridos son `tests` y `pip-audit`: una actualización de
dependencias que rompa PostgreSQL o introduzca una vulnerabilidad conocida no se fusiona.
`pip-audit` corre después de `tests` y `js` (`needs: [tests, js]`) y, si terminó hace más
de 10 minutos o `main` recibió commits nuevos, el CI se reejecuta sobre el SHA de la PR
antes de mergear; GitHub no ofrece
cola de merge para repositorios de cuentas personales. Las actions están fijadas por SHA y
Dependabot activa auto-merge en sus PRs y el workflow los aprueba automáticamente salvo que
una persona haya solicitado cambios; el merge espera esos checks.

Mientras Pillow 13.0.0 no tenga una versión corregida publicada para `CVE-2026-137940`,
`pip-audit` ignora ese ID con una excepción justificada en `ci.yml` y registrada en
[`SECURITY.md`](SECURITY.md); el issue #293 sigue su retiro.

El workflow que activa ese auto-merge,
[`.github/workflows/dependabot-auto-merge.yml`](.github/workflows/dependabot-auto-merge.yml),
usa `pull_request_target` porque necesita el token de escritura del repo base y no ejecuta
código del PR. Desde el 2 de diciembre de 2026 GitHub bloquea ese evento por defecto en los
repos públicos; el repo lo permite solo para ese archivo con una política de Actions
(`Permitir pull_request_target en dependabot-auto-merge`) que no vive en Git. Si falta, cada
run termina en `startup_failure`, con 0 jobs y sin logs. Para recrearla, y para ver por qué se
descartaron `pull_request` y `workflow_run`, consulta
[`docs/dependabot-auto-merge.md`](docs/dependabot-auto-merge.md).

[OpenCodeReview](https://open-codereview.ai/) revisa además el diff de una PR y publica los
hallazgos como comentarios (`.github/workflows/ocr-review.yml`). La revisión se invoca con
un comentario explícito: abrir o actualizar una PR no la dispara por sí solo, porque cada
ejecución consume presupuesto del modelo. Solo un mantenedor del repositorio con permiso
`admin`, `maintain` o `write` —o un agente u orquestador autorizado por él que comenta con
su cuenta— la invoca escribiendo `/open-code-review` o `@open-code-review` en la PR. El
mantenedor preautoriza a sus agentes a hacerlo tras cada apertura, actualización o push,
sin intervenir en cada ronda; el flujo es automático para sus agentes. El guardrail es que
solo una cuenta de mantenedor puede invocarlo: el workflow consulta el permiso con la API
de GitHub e ignora bots, comentarios fuera de una PR y autores sin permiso de mantenedor.
Para activarlo, configura en GitHub → *Settings → Secrets and variables → Actions*:

| Tipo | Nombre | Valor |
|---|---|---|
| Secret | `OCR_LLM_URL` | Endpoint del modelo (por ejemplo, `https://api.openai.com/v1/chat/completions`) |
| Secret | `OCR_LLM_AUTH_TOKEN` | Token del proveedor |
| Variable | `OCR_LLM_MODEL` | Nombre del modelo |
| Variable | `OCR_LLM_USE_ANTHROPIC` | `true` para Claude; `false` o vacío para OpenAI-compatible |

Sin esas credenciales el job de OCR se omite con un aviso y el CI sigue en verde.
OpenCodeReview revisa el diff con un modelo; no ejecuta la app ni reemplaza los tests. El
detalle del disparo, la verificación de permisos y el motivo del control de costo están en
[`docs/revision-opencode-review.md`](docs/revision-opencode-review.md).

Si usas **OpenCode Go**, el endpoint es
`https://opencode.ai/inference/go/openai/v1/chat/completions`, el modelo
`deepseek-v4.1-flash` y `OCR_LLM_USE_ANTHROPIC=false`. Crea una **service account key** en
OpenCode Console para CI. El workflow ya envía el header `x-opencode-session` que Go
requiere.

## Contribuir

Cualquier persona puede abrir un issue o una PR; no hace falta autorización previa. Quien no
tiene permiso de escritura trabaja desde un fork.

El proyecto sigue estas reglas:

- **Issue y PR**: todo cambio nace de un issue. La PR lo enlaza con `Closes #N` y sigue la
  [plantilla](.github/PULL_REQUEST_TEMPLATE.md). Nunca se empuja directo a `main`.
- **Documentación en la misma PR**: `README.md`, `docs/`, `.env.example` y `/acerca` se
  actualizan cuando el cambio los afecta. Si no aplica, la PR lo dice con el motivo.
- **Calidad**: antes de pedir revisión, el CI debe pasar y OpenCodeReview no debe tener
  hallazgos pendientes (la invoca el agente autorizado del mantenedor con
  `/open-code-review` en la PR). Después de cada merge se revisan las alertas de
  [Code Scanning](#seguridad) y se corrigen o descartan con justificación.
- **Frontend**: Jinja2 y JavaScript vanilla, sin bundler ni framework, con el Zen de Python
  como guía de estilo.
- **Merge**: solo el mantenedor (`@mapacho314`) aprueba o fusiona PRs. Si el mantenedor
  pide activar auto-merge, esa solicitud equivale a su aprobación; el agente completa el
  merge cuando los checks, Code Scanning y OpenCodeReview estén en verde.

Las reglas completas —documentación, stacks de PRs, modo asamblea con perfiles funcionales
y frontend— están en [AGENTS.md](AGENTS.md); el protocolo, las plantillas y el plan de
evaluación de la asamblea están en [docs/modo-asamblea.md](docs/modo-asamblea.md)
([English](docs/modo-asamblea-en.md)). Los problemas de seguridad no van a un issue
público: usa [SECURITY.md](SECURITY.md).

## Licencia

[MIT](LICENSE) — úsalo, adáptalo y mejóralo. Hecho con el corazón, para los que cuidan la
puerta.
