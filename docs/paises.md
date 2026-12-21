# Países y reglas locales

[Español](paises.md) | [English](paises-en.md) | [Português](paises-pt.md) | [Français](paises-fr.md)

VIE guarda el país en el **conjunto** (`Conjunto.pais`) como código ISO 3166-1 alfa-2 de
dos letras. El país no se guarda en la organización, la cuenta, la visita ni el paquete:
todas las reglas dependientes del territorio se resuelven con el conjunto dueño del
registro o, cuando actúa la superadministración, con el conjunto que se está creando o
administrando.

## Alcance actual

La lista inicial de países habilitados incluye **Colombia (`CO`)**, **México (`MX`)**,
**Estados Unidos (`US`)**, **Canadá (`CA`)** y **Brasil (`BR`)**, en ese orden en el
selector. Un código fuera del catálogo se rechaza con `400` en la API y no aparece en los
selectores. No hay perfiles parciales ni países “en preparación”.

| Regla | Colombia (`CO`) | México (`MX`) | Estados Unidos (`US`) | Canadá (`CA`) | Brasil (`BR`) |
|---|---|---|---|---|---|
| Código ISO | `CO` | `MX` | `US` | `CA` | `BR` |
| Nombre visible | Colombia | México | Estados Unidos | Canadá | Brasil |
| Prefijo de celular | `57` | `52` | `1` | `1` | `55` |
| Celular nacional | 10 dígitos; para WhatsApp debe empezar por `3` | 10 dígitos | 10 dígitos | 10 dígitos | 11 dígitos (DDD + 9 dígitos de móvil) |
| Contacto guardado | 7 a 15 dígitos; los 10 nacionales reciben `57` | 7 a 15 dígitos; los 10 nacionales reciben `52` | 7 a 15 dígitos; los 10 nacionales reciben `1` | 7 a 15 dígitos; los 10 nacionales reciben `1` | 10 a 15 dígitos; los 11 nacionales reciben `55` |
| WhatsApp | 10 a 15 dígitos; se descartan fijos con `57` sin `3`, ambiguos y 7–9 dígitos; internacionales explícitos de 11–15 se conservan | 10 a 15 dígitos; el nacional de 10 recibe `52`; internacionales explícitos de 11–15 se conservan | 10 a 15 dígitos; el nacional de 10 recibe `1`; internacionales explícitos de 11–15 se conservan | 10 a 15 dígitos; el nacional de 10 recibe `1`; internacionales explícitos de 11–15 se conservan | 12 a 15 dígitos; el nacional de 11 recibe `55`; internacionales explícitos de 12–15 se conservan |
| Documentos | `CC` (cédula de ciudadanía), `CE` (cédula de extranjería), `PAS` | `INE` (credencial para votar), `CURP`, `PAS` | `DL` (licencia de conducir), `ID` (identificación estatal), `PAS` | `DL` (licencia de conducir), `PID` (identificación provincial), `PAS` | `CPF` (predeterminado), `RG` (Registro Geral), `CNH` (Carteira Nacional de Habilitação), `PAS` |
| Tipo por defecto | `CC` | `INE` | `DL` | `DL` | `CPF` |
| Zona horaria del perfil | `America/Bogota` | `America/Mexico_City` | `America/New_York` | `America/Toronto` | `America/Sao_Paulo` |
| Placeholder de celular | `Ej: 300 123 4567` | `Ej: 55 1234 5678` | `Ej: 212 555 1234` | `Ej: 416 555 1234` | `Ej: 11 91234 5678` |

En Brasil, un número con prefijo `55` solo sirve para WhatsApp si la parte nacional tiene
`DDD + 9 + 8 dígitos` (móvil); los fijos con `55` se descartan como en Colombia.

Estados Unidos y Canadá comparten el prefijo `1`: VIE no distingue ambos países por los
dígitos. Un número nacional de 10 dígitos recibe `1` en cualquiera de los dos perfiles y
un contacto guardado en un conjunto `US` sigue siendo válido como nacional en `CA` y
viceversa. No se aplica una validación NANP adicional solo para Canadá.

Los tipos nuevos `INE`, `CURP`, `DL`, `PID`, `ID`, `CPF`, `RG` y `CNH` no tienen lector de
código específico: la interfaz oculta el escaneo, pide el número manual y una foto de
soporte. `PID` es la identificación provincial canadiense; los formatos provinciales
varían y pueden incluir guiones, así que la app pide omitir guiones y espacios y rechaza el
número si se escriben. En Canadá no se recogen el número de seguro social (SIN) ni las
tarjetas de salud provinciales. `PAS` tampoco ofrece lector en la interfaz; su chip NFC no
se lee desde el navegador. `CC` y `CE` conservan los lectores PDF417/QR/MRZ de Colombia.
Los códigos de documento son globales y estables: un registro guardado con un tipo que el
país actual ya no ofrece conserva su etiqueta y su validación histórica.

**Zona horaria del perfil:** cada perfil usa una sola zona IANA por defecto para todo el
país. México se representa con `America/Mexico_City`, Estados Unidos con
`America/New_York`, Canadá con `America/Toronto` y Brasil con `America/Sao_Paulo`. El
conjunto puede elegir otra zona curada de su país (ver abajo).

## Zona horaria por conjunto

Cada conjunto guarda una zona horaria IANA opcional en `Conjunto.zona_horaria`
(`VARCHAR(64)`, `NULL` por defecto). Un valor `NULL` hereda la zona por defecto del perfil
del país (`Conjunto.pais`): `America/Bogota` en Colombia, `America/Mexico_City` en México,
`America/New_York` en Estados Unidos, `America/Toronto` en Canadá y `America/Sao_Paulo` en
Brasil. La administración del conjunto puede elegir otra zona curada de su país para
operar en territorios con varias zonas (por ejemplo `America/Cancun` o
`America/Monterrey` en México, `America/Los_Angeles` en Estados Unidos, `America/Vancouver`,
`America/Edmonton`, `America/Halifax` o `America/St_Johns` en Canadá, o `America/Manaus`,
`America/Cuiaba`, `America/Rio_Branco` y `America/Noronha` en Brasil). Canadá tiene
catorce zonas curadas: `America/Toronto`, `America/Vancouver`, `America/Edmonton`,
`America/Winnipeg`, `America/Regina`, `America/Whitehorse`, `America/Yellowknife`,
`America/Iqaluit`, `America/Moncton`, `America/Halifax`, `America/St_Johns`,
`America/Goose_Bay`, `America/Cambridge_Bay` y `America/Rankin_Inlet`; cada una tiene su
etiqueta `zona.lugar.<IANA>` en los cuatro catálogos.

La lista curada vive en `ZONAS_POR_PAIS` (`app/paises.py`) por país habilitado. Al guardar
se valida que la zona pertenezca al catálogo del país del conjunto y que exista en
`zoneinfo`; no se aceptan cadenas arbitrarias. Para leer, `zona_horaria_efectiva(conjunto)`
usa la zona guardada si es un identificador IANA válido, aunque sea histórica y ya no esté
en la lista curada; si es `NULL` o inválida cae a la zona del perfil del país y, por
último, a Colombia. Las instancias de `ZoneInfo` se cachean por nombre. El origen efectivo
es «según el país» cuando se hereda o «personalizada» cuando hay override válido.

Todo lo que depende de la hora local usa la zona efectiva del conjunto: fechas y horas
mostradas (`fmt_dt`/`fmt_date`), «hoy» de las pantallas, límites de día para historial,
métricas y exportaciones, `fecha_hoy`, recordatorios de paquetes y su clave diaria, y la
validación, vista previa y formato de fechas del CSV de contingencia. Los datos que recibe
el navegador (`data-perfil-pais`, `perfil_ui` y `perfil_json`) llevan la zona efectiva del
conjunto. Las marcas guardadas siguen en UTC y cambiar la zona no modifica los instantes
existentes; los vencimientos, códigos QR y tokens de seguridad no se reinterpretan en hora
local.

**Límite diario del asistente (#212):** el límite de solicitudes del asistente de soporte
sigue siendo global para toda la plataforma y se reinicia a medianoche UTC; no se reinicia
ni se corta por la zona horaria del conjunto (decisión explícita de #258).

## Migración y registros existentes

`_ensure_schema()` agrega la columna `pais VARCHAR(2) NOT NULL DEFAULT 'CO'` en SQLite y
PostgreSQL de forma idempotente, antes de cualquier lectura del ORM. El `ALTER` y la
normalización de filas nulas ocurren una sola vez, dentro de la misma transacción; si la
columna ya existe, el arranque no abre una transacción de escritura. Los conjuntos que ya
existían quedan en `CO` y no se reescriben ni se revalidan sus visitas, paquetes,
cuentas, documentos, firmas, fotos ni historial.

El default se toma de `PAIS_DEFECTO` en `app/paises.py`; el modelo `Conjunto` y la
migración usan la misma constante. Al importar el módulo se valida que todo código de
`PAISES_HABILITADOS` tenga perfil en `PERFILES`, que el país por defecto esté habilitado y
que sus tipos de documento existan en `REGISTRO_DOCUMENTOS`. Un código histórico o
deshabilitado en un conjunto existente no rompe el render: `perfil_seguro` y
`perfil_json` degradan explícitamente a Colombia. `zona_horaria_de` devuelve una
instancia de `ZoneInfo` cacheada por nombre de zona; los filtros de fecha de plantilla
resuelven el perfil desde `perfil`, `user` o el `conjunto` del contexto antes de caer al
valor por defecto documentado.

Al editar un registro histórico:

- Si el celular o el documento no cambian, el valor guardado se conserva sin revalidarlo,
  aunque no cumpla la regla actual.
- Si el campo cambia, se valida con el país actual del conjunto.
- Las etiquetas de tipos de documento salen del registro global
  (`REGISTRO_DOCUMENTOS`), no de la lista del país actual: un registro con un tipo que
  el país ya no ofrece se sigue mostrando con su nombre y su etiqueta.
- Cambiar el país de un conjunto no bloquea la operación por visitas o paquetes activos y
  no modifica los datos ya guardados.

## Permisos

Solo la superadministración de plataforma crea conjuntos y cambia `pais` desde
`/plataforma`. La administración del conjunto ve el país en modo lectura en
`/admin/cuentas`; cualquier intento de administración, guarda, residente o piscina de
cambiar el país responde `403`.

## Interfaz

### Recomendación de las consultas UI/UX y decisión final

Las tres consultas de UI/UX de #226 coincidieron en el mismo esquema y el coordinador lo
adoptó como decisión final:

- **Nivel:** un solo campo `pais` en el conjunto. La organización puede tener conjuntos
  en países distintos; no se duplica el país en cuentas, visitas ni paquetes.
- **Edición:** solo la superadministración lo cambia en `/plataforma`, con un selector
  `<select name="pais" required>` en «Nuevo conjunto» y en la edición del conjunto. Las
  opciones salen del catálogo del servidor y muestran país e indicativo (`Colombia
  (+57)`, `México (+52)`, `Estados Unidos (+1)`, `Canadá (+1)`, `Brasil (+55)`). El alta
  preselecciona `CO`; la interfaz siempre envía el país explícito. El selector no muestra
  banderas de país; la bandera de Canadá (`bandera-ca.svg`) pertenece al selector de
  idioma francés.
- **Cambio:** al cambiar el país de un conjunto existente se pide confirmación explícita
  y se avisa que los datos ya guardados no se modifican. El cambio queda en el control de
  ediciones y la página recarga llevando la vista al conjunto.
- **Lectura:** la tarjeta del conjunto muestra el país como chip y el buscador de
  plataforma lo encuentra. `/admin/cuentas` muestra `País: Colombia` en la línea de
  contexto del conjunto y usa el placeholder y la ayuda del perfil, sin selector.
  `/cuenta` muestra `País: Colombia` en «Mis datos» cuando la cuenta tiene conjunto; la
  superadministración sin conjunto no muestra país.
- **Formularios operativos:** `/guarda`, `/guarda/paquetes`, `/residente`, `/piscina` y
  `/login` no llevan campo país. Solo adaptan placeholders, etiquetas de documento,
  ayudas y textos desde el perfil. `/admin` no cambia.
- **JavaScript:** el perfil del país llega por `data-perfil-pais` y alimenta el selector
  de tipos, las ayudas, las etiquetas y el comportamiento de escaneo. Un tipo sin lector
  no ofrece escaneo y conserva número manual y foto. Si la página no trae el atributo o
  el perfil no trae `tipos`, el cliente usa un fallback explícito: deriva opciones
  manuales de `etiquetas_tipo` o muestra un único tipo genérico; nunca un selector vacío.
  Los tipos históricos ausentes del perfil se muestran en modo manual, sin métodos de
  código ni escaneo.
- **Plantillas:** las macros de entrega y el diálogo de cotejo reciben el `perfil`
  resuelto explícitamente por la plantilla que los usa; no resuelven `user` por su cuenta.
  `/admin/cuentas` evalúa el canal de cada cuenta con el perfil de su propio conjunto y la
  consulta carga `User.conjunto` con `joinedload`.
- **Móvil y escritorio:** los formularios nuevos reutilizan las clases existentes
  (`form inline form-conjunto`): a 390 px se apilan a ancho completo con objetivos
  táctiles de 44 px, y a 610/1100 px las filas envuelven sin scroll horizontal.

### Verificación de render

Las pruebas de `tests/test_paises.py` comprueban el selector, el chip y el buscador de
`/plataforma`; el país en modo lectura en `/admin/cuentas` y `/cuenta`; la ausencia de
selector en las páginas operativas y en `/login`; que las páginas operativas sirven el
perfil al JavaScript; que un país histórico inválido no rompe el render; y el fallback
del cliente sin perfil o con `tipos` vacío. La verificación visual de `/plataforma` en
Chrome headless a 390, 610 y 1100 px, con sesión de superadministración y los cuatro
idiomas, está en [`docs/qa/canada-277/README.md`](qa/canada-277/README.md): confirma las
cinco opciones del selector, la etiqueta localizada de Canadá y la ausencia de
desbordamiento horizontal.

## Cómo agregar un país nuevo

1. **Tipos de documento:** si el país necesita tipos que no existen, agrega su
   `TipoDocumento` en `REGISTRO_DOCUMENTOS` de `app/paises.py` con nombre, etiqueta corta,
   expresión regular del número, mensaje de error, métodos de código admitidos, lectores,
   modo de teclado, pistas y ayudas. No quites los tipos históricos del registro.
2. **Perfil:** crea su `PerfilPais` en `PERFILES` con prefijo (uno a tres dígitos),
   longitudes de celular, `movil_nacional_empieza` (vacío si el país no separa un prefijo
   móvil), `ambiguo_nacional` (verdadero solo si un nacional que empieza por el indicativo
   debe conservarse como ambiguo), zona horaria, placeholder y textos de ayuda en los
   cuatro catálogos de idioma (español, inglés, portugués y francés).
3. **Catálogo:** agrega el código a `PAISES_HABILITADOS` en el orden en que debe aparecer
   en el selector.
4. **Lector:** si el país necesita un formato de código que VIE todavía no lee, agrega el
   método en `app/documentos.py` y en `app/static/js/identificacion.js`. El perfil indica
   qué tipos tienen lector; los que no lo tienen mantienen número manual y foto.
5. **Pruebas:** agrega casos de normalización de celular, documentos, etiquetas, zona
   horaria y render del selector. Mantén `python -m pytest -q` y `node --check` en verde.
   Si añades un tipo de documento, agrégalo a `REGISTRO_DOCUMENTOS`, a `_CLAVES_TIPO_UI` y
   a los cuatro catálogos (`doc.tipo.*`, `doc.etiqueta.*`, `error.doc.*_formato` y
   `js.id.*`).
6. **Documentación:** actualiza este archivo, `docs/documentos-identidad.md`,
   `docs/whatsapp-twilio.md`, `README.md` y `/acerca`.

No agregues un país al catálogo sin perfil, validaciones, pruebas y documentación: la app
no muestra países incompletos.

## Pruebas

- `tests/test_paises.py`: catálogo inicial CO/MX/US/CA/BR, perfiles y configuración JS de
  los cinco países, celular nacional e internacional (incluido `+1` compartido entre
  Estados Unidos y Canadá), documentos y etiquetas globales (incluido `PID`), migración
  de una base existente,
  compatibilidad histórica, permisos de API, creación/edición con auditoría, render de
  `/plataforma`, `/admin/cuentas`, `/cuenta` y páginas operativas, fallback seguro ante
  país histórico inválido, validación de celular al editar cuentas, fallback JS sin
  perfil, y zona horaria. Incluye el render de Canadá en `/guarda`, `/admin`, `/admin/cuentas`
  y `/cuenta`.
- `tests/test_zona_horaria.py`: zona por defecto y curadas de Canadá, validación, opciones
  traducidas y cambio de país.
- `tests/test_paquetes_csv_244.py`: la importación CSV valida el celular con el perfil del
  conjunto dueño (regresión de Colombia y caso Canadá).
- `tests/test_idiomas.py`: paridad de los cuatro catálogos y claves nuevas de Canadá, `PID`
  y zonas.
- `tests/test_sintaxis_js.py`: `node --check` de todos los JS.
- `tests/test_paises.py::test_identificacion_js_tiene_fallback_explicito_sin_perfil`:
  ejecuta `identificacion.js` en Node con un DOM mínimo y comprueba las opciones y el tipo
  por defecto cuando falta el perfil o `tipos`.
