# Configuración de torre y etiquetas por conjunto

[Español](configuracion-conjunto.md) | [English](configuracion-conjunto-en.md) | [Português](configuracion-conjunto-pt.md) | [Français](configuracion-conjunto-fr.md)

Cada conjunto decide si sus residencias usan torre y cómo se llaman los campos de torre y
apartamento. La configuración se guarda en el registro del conjunto y aplica a todas las
pantallas de ese conjunto: residencia, portería, piscina, paquetes, cuentas, historial,
pases y exportación.

## Quién la cambia y dónde

La administración del conjunto (rol `admin`) la edita en **Administración → Configuración
del conjunto**, en `/admin`. La superadministración de plataforma no tiene datos operativos
y no puede cambiar estos valores; guarda, piscina y residentes tampoco.

El formulario tiene cuatro controles:

- **El conjunto usa torre**: activa o desactiva el campo de torre.
- **Etiqueta para torre**: nombre visible del campo (máximo 40 caracteres, solo letras y espacios).
- **Etiqueta para apartamento**: nombre visible del campo (máximo 40 caracteres, solo letras y espacios).
- **Zona horaria**: zona IANA del conjunto; vacía hereda la del país (ver más abajo).

Los dos campos de etiqueta se apilan a ancho completo en móvil (hasta 560 px) y, desde
561 px, comparten dos columnas de igual ancho con los controles alineados en la misma
línea visual. En pantallas de hasta 700 px los campos conservan 44 px de alto y el foco
muestra el contorno y el borde verdes; la disposición no genera desbordamiento
horizontal. Las capturas y medidas están en
[`docs/qa/campos-configuracion-245/`](qa/campos-configuracion-245/README.md).

Al guardar se llama a `PATCH /api/admin/configuracion` con
`{"usa_torre": bool, "etiqueta_torre": str, "etiqueta_apartamento": str, "zona_horaria": str}`.
La respuesta devuelve los valores guardados, `zona_horaria` y `zona_horaria_efectiva`, y la
edición queda en el control de ediciones del conjunto con el resto de cambios auditados.
Si `zona_horaria` no viene en el JSON se conserva el valor actual; `""` o `null` limpia el
override.

## Zona horaria del conjunto

El selector `#config-zona-horaria` (`name="zona_horaria"`) está a ancho completo bajo las
etiquetas de torre y apartamento, fuera de la rejilla de dos columnas. La opción vacía
**Según el país** muestra la zona del perfil del país; las demás opciones son las zonas
curadas del país con su etiqueta localizada e ID IANA visible. Una zona histórica fuera de
la lista aparece seleccionada como opción personalizada. Debajo, `#config-zona-efectiva`
(`role="status"`) indica la zona efectiva y su origen y se actualiza al cambiar el selector.
Los controles miden al menos 44 px de alto y 16 px de texto, con foco visible, y se apilan
sin desbordamiento horizontal en móvil.

La zona efectiva se usa en todas las fechas y horas dependientes de la hora local; las
marcas guardadas siguen en UTC y los vencimientos, QR y tokens no cambian. El límite diario
del asistente de soporte sigue siendo global en UTC. Detalle del catálogo y los fallbacks
en [docs/paises.md](paises.md).

## Comportamiento con torre desactivada

```mermaid
flowchart TD
  A[Guardar configuración] --> B{usa_torre}
  B -->|true| C[Formularios, tablas, filtros y CSV muestran torre y apartamento]
  B -->|false| D[La torre desaparece de formularios, filtros y validaciones]
  D --> E[Un residente se guarda solo con apartamento]
  D --> F[El CSV mantiene su estructura: la columna torre debe existir; puede ir vacía y se ignora]
  D --> G[Los registros existentes conservan su torre]
  G --> H[El historial y la exportación siguen mostrando la torre guardada cuando existe]
```

- Con torre desactivada, el campo de torre no se renderiza en los formularios de cuentas,
  portería, paquetes ni piscina, ni en los filtros del historial; los registros que
  conservan torre la siguen mostrando en tablas, pases y resultados.
- Un residente requiere el campo de apartamento; en altas y edición de cuentas la torre se
  ignora si llega en la petición.
- Los registros históricos no se modifican: usuarios, visitas, paquetes y accesos a
  piscina conservan su torre. Las vistas, el historial y la exportación muestran la torre
  cuando el registro la tiene. Si administración edita un registro existente con la torre
  desactivada, se conserva la torre previa.
- Las visitas, paquetes y accesos a piscina nuevos derivados de un residente con torre
  histórica conservan esa torre para trazabilidad y se muestran cuando existe. Un cliente
  legado que envíe torre al registrar una visita o un paquete de tercero también la
  conserva; el formulario actual no la envía porque el campo está oculto.
- En almacenamiento, `tower` es `NULL` en usuarios, paquetes y accesos a piscina cuando
  no hay torre. `visits.tower` es `NOT NULL` por diseño histórico, así que una visita sin
  torre guarda la cadena vacía; `normalizar_destino_visita()` centraliza esa conversión.
- La importación CSV mantiene exactamente su encabezado
  `nombres,apellidos,usuario,clave,rol,torre,apartamento` (con las columnas opcionales
  `celular` y `email`). Con torre desactivada, la columna `torre` debe existir pero puede
  ir vacía (su valor se ignora); el apartamento sigue siendo obligatorio para residentes.

## Etiquetas configurables

Las etiquetas reemplazan los textos fijos «Torre» y «Apartamento» en títulos,
placeholders, ayudas, cabeceras de tablas y exportación, mensajes de error visibles,
leyendas de pases y mensajes de JavaScript. El backend expone la configuración efectiva a
las plantillas y a `app/static/app.js` mediante los atributos
`data-usa-torre`, `data-etiqueta-torre`, `data-etiqueta-apartamento`, `data-formato-compacto`
y `data-max-largo-etiqueta` del `<body>`.

Las etiquetas admiten solo letras (incluidas tildes y ñ) y espacios simples entre palabras.
El formulario lo indica con `pattern` y `PATCH /api/admin/configuracion` lo valida en el
servidor; así no inyectan marcado en HTML, atributos `data-*` ni mensajes.

La captura manual de visitas y la asignación de paquetes de terceros conservan una torre
heredada aunque el conjunto tenga la torre apagada; el formulario oculta el campo, pero
la API la guarda para migraciones e integraciones y las vistas la muestran cuando existe.

Renombrar un campo no reescribe datos guardados: cambia solo la presentación. Por ejemplo,
un registro con `tower = "4"` y `apartment = "1005"` se sigue mostrando como `T4 · 1005`
con la etiqueta exacta «Torre»; si la torre se renombra a «Bloque» se muestra como
`Bloque 4 · 1005`. Con etiquetas compuestas («Torre Central») el formato es
`Torre Central 4 · 1005`.

Las búsquedas de residentes, piscina, paquetes de terceros, cuentas, historial y disputas
usan términos clave: cada palabra debe coincidir en algún campo, incluidos torre,
apartamento y el destino compuesto con la etiqueta efectiva. La etiqueta configurada se
acepta junto a la torre o el apartamento (por ejemplo `Bloque 4`, `Bloque 4 1005`, `1005`,
`101-A`, `4-1005` o `4.1005`), exige al menos 2 caracteres y no lista a todos los residentes
cuando se escribe sola. La etiqueta o un fragmento suyo usados solos (por ejemplo `Blo` o
`Tor`) tampoco listan residentes; si el fragmento se combina con otros términos (por ejemplo
`Blo 4`), la búsqueda sigue funcionando y los campos reales (nombre, usuario, torre,
apartamento) conservan su coincidencia.
Los formatos heredados `T4 1005` y `T4.1005` se siguen aceptando. Los textos visibles
(ayuda de búsqueda, placeholders, CSV y documentación) usan la etiqueta configurada y no
anuncian `T4` cuando la etiqueta no es «Torre». Las etiquetas pueden ser cualquier palabra
válida, por ejemplo `A`, `B`, `Torre` o `Bloque`; no hay una lista cerrada. Los filtros
separados de torre y apartamento se conservan donde existen.

## Valores alfanuméricos

`tower` y `apartment` son cadenas (`String(10)` en `app/models.py`), no números. Los
formularios, la API, la búsqueda y el CSV aceptan valores como `B`, `A1`, `PH` o `101-A`.
No hay validación numérica; se conserva el límite de 10 caracteres de las columnas.

## Migración y valores por defecto

La migración vive en `app/main.py::_agregar_configuracion_ubicacion()` y la ejecuta
`_ensure_schema()` en cada arranque. Agrega de forma idempotente a `conjuntos`:

| Columna | Tipo | Valor por defecto |
|---|---|---|
| `usa_torre` | `BOOLEAN NOT NULL` | `TRUE` |
| `etiqueta_torre` | `VARCHAR(40) NOT NULL` | `Torre` |
| `etiqueta_apartamento` | `VARCHAR(40) NOT NULL` | `Apartamento` |

Los conjuntos existentes conservan el comportamiento anterior (usan torre y etiquetas
«Torre»/«Apartamento»); los datos de usuarios, visitas, paquetes y piscina no se tocan.
Funciona igual en SQLite y PostgreSQL.
