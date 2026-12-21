# Países y reglas locales

[Español](paises.md) | [English](paises-en.md)

VIE guarda el país en el **conjunto** (`Conjunto.pais`) como código ISO 3166-1 alfa-2 de
dos letras. El país no se guarda en la organización, la cuenta, la visita ni el paquete:
todas las reglas dependientes del territorio se resuelven con el conjunto dueño del
registro o, cuando actúa la superadministración, con el conjunto que se está creando o
administrando.

## Alcance actual

La lista inicial de países habilitados tiene **solo Colombia (`CO`)**. Un código fuera
del catálogo se rechaza con `400` en la API y no aparece en los selectores. No hay
perfiles parciales ni países “en preparación”.

| Regla | Colombia (`CO`) |
|---|---|
| Código ISO | `CO` |
| Nombre visible | Colombia |
| Prefijo de celular | `57` |
| Celular nacional | 10 dígitos; para WhatsApp debe empezar por `3` |
| Contacto guardado | 7 a 15 dígitos; los 10 nacionales reciben `57` |
| WhatsApp | 10 a 15 dígitos; se descartan los fijos con `57` sin `3` y los de 7 a 9 dígitos; los internacionales explícitos de 11 a 15 se conservan |
| Documentos | `CC` (cédula de ciudadanía), `CE` (cédula de extranjería) y `PAS` (pasaporte) |
| Tipo por defecto | `CC` |
| Zona horaria | `America/Bogota` |
| Placeholder de celular | `Ej: 300 123 4567` |
| Textos de ayuda | Los que ya usaba la app antes de #226, ahora en los catálogos de español e inglés |

El catálogo y los perfiles viven en [`app/paises.py`](../app/paises.py). El servidor es
la autoridad: valida con el perfil del conjunto destino y sirve al navegador la
configuración del perfil en el atributo `data-perfil-pais` de la página. Los archivos
`identificacion.js`, `porteria.js` y `verificacion_documento.js` no mantienen listas
propias de países ni de tipos.

```mermaid
flowchart TD
  C[Conjunto.pais] --> P[PerfilPais en app/paises.py]
  P --> T[Zona horaria: fechas, hoy y clave diaria de avisos]
  P --> M[Validación de celular y WhatsApp]
  P --> D[Tipos y reglas de documentos]
  P --> U[Selectores, placeholders, etiquetas y ayudas]
  D --> R[Registro global de códigos para etiquetas históricas]
```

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
  (+57)`). El alta preselecciona `CO`; la interfaz siempre envía el país explícito.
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
del cliente sin perfil o con `tipos` vacío. La verificación visual en navegador no se
ejecutó en este entorno: no hay capturas nuevas en `docs/qa/`.

## Cómo agregar un país nuevo

1. **Tipos de documento:** si el país necesita tipos que no existen, agrega su
   `TipoDocumento` en `REGISTRO_DOCUMENTOS` de `app/paises.py` con nombre, etiqueta corta,
   expresión regular del número, mensaje de error, métodos de código admitidos, lectores,
   modo de teclado, pistas y ayudas. No quites los tipos históricos del registro.
2. **Perfil:** crea su `PerfilPais` en `PERFILES` con prefijo, longitudes de celular,
   caracteres de móvil nacional, zona horaria, placeholder y textos de ayuda.
3. **Catálogo:** agrega el código a `PAISES_HABILITADOS` en el orden en que debe aparecer
   en el selector.
4. **Lector:** si el país necesita un formato de código que VIE todavía no lee, agrega el
   método en `app/documentos.py` y en `app/static/js/identificacion.js`. El perfil indica
   qué tipos tienen lector; los que no lo tienen mantienen número manual y foto.
5. **Pruebas:** agrega casos de normalización de celular, documentos, etiquetas, zona
   horaria y render del selector. Mantén `python -m pytest -q` y `node --check` en verde.
6. **Documentación:** actualiza este archivo, `docs/documentos-identidad.md`,
   `docs/whatsapp-twilio.md`, `README.md` y `/acerca`.

No agregues un país al catálogo sin perfil, validaciones, pruebas y documentación: la app
no muestra países incompletos.

## Pruebas

- `tests/test_paises.py`: catálogo inicial, perfil CO, configuración JS, celular nacional e
  internacional, documentos y etiquetas globales, migración de una base existente,
  compatibilidad histórica, permisos de API, creación/edición con auditoría, render de
  `/plataforma`, `/admin/cuentas`, `/cuenta` y páginas operativas, fallback seguro ante
  país histórico inválido, validación de celular al editar cuentas, fallback JS sin
  perfil, y zona horaria.
- `tests/test_sintaxis_js.py`: `node --check` de todos los JS.
- `tests/test_paises.py::test_identificacion_js_tiene_fallback_explicito_sin_perfil`:
  ejecuta `identificacion.js` en Node con un DOM mínimo y comprueba las opciones y el tipo
  por defecto cuando falta el perfil o `tipos`.
