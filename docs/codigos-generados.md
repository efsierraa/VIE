# Códigos generados: QR o código de barras

[Español](codigos-generados.md) | [English](codigos-generados-en.md) | [Português](codigos-generados-pt.md) | [Français](codigos-generados-fr.md)

Los pases de visita y los códigos de reclamo de paquetes se generan en dos formatos
posibles: **QR** o **código de barras Code128**. La administración del conjunto elige el
formato y este aplica a todos los roles del conjunto. El valor por defecto es el código
de barras. Los visores de portería aceptan ambos formatos siempre.

## Dónde se elige

En **Mi perfil** (`/cuenta`), sección **Formato de los códigos del conjunto**, la
administración del conjunto (rol `admin`) tiene dos opciones excluyentes:

- **Código de barras** (valor `barras`, predeterminado): el código lleva el código corto
  con una marca de tiempo.
- **QR** (valor `qr`): el código lleva el token firmado que ya usaba la app.

La preferencia se guarda en el conjunto (`conjuntos.formato_codigo`) y se lee y escribe
con `PATCH /api/perfil` (`{"formato_codigo": "qr"|"barras"}`). Solo el rol `admin` puede
enviar ese campo; cualquier otro rol recibe `403` y el formato del conjunto no cambia.
Enviar `null` o `""` como administración restablece `barras`. La respuesta devuelve el
formato efectivo en `formato_codigo`. Los cambios quedan registrados en el control de
ediciones del conjunto.

El resto de las cuentas ve la sección **Formato de los códigos del conjunto** con el
formato actual y un aviso: solo la administración del conjunto puede cambiarlo. Esas
cuentas no tienen radios ni botón de guardado. La superadministración de plataforma no
tiene datos operativos y no muestra este control.

El formato elegido por administración aplica a los códigos generados de todo el conjunto,
sin importar el rol que los cree, reemita, comparta o descargue:

| Pantalla / acción | Rol que genera | Formato efectivo | Punto de generación |
|---|---|---|---|
| Residente crea, muestra o descarga un pase de visita | Residente | El del conjunto | `POST /api/visits`, `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Guarda registra una entrada manual, reenvía o descarga un pase | Guarda | El del conjunto | `POST /api/visits/manual`, `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Administración reemite o descarga un pase de visita | Admin | El del conjunto | `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Residente ve el código de un paquete en portería | Residente | El del conjunto | `GET /api/packages/mine` y `/residente` |
| Residente, guarda o administración muestra el reclamo de un paquete | Residente, guarda o admin | El del conjunto | `GET /api/packages/{uuid}/pass` |
| Guarda registra un paquete de no registrado | Guarda | El del conjunto | `POST /api/packages/manual` |
| Administración reemite una visita o un paquete desde el historial | Admin | El del conjunto | `GET /api/visits/{uuid}/pass`, `GET /api/packages/{uuid}/pass` |

**Excepción en los avisos de paquete.** Todo aviso por correo o WhatsApp (a residente
registrado o a no registrado) incluye siempre el **QR firmado** de reclamo, aunque el
conjunto use `barras`; si el conjunto usa `barras`, añade además el Code128 del código
corto. El QR de un no registrado es una alternativa que no exonera. El resto de códigos
generados sigue el formato efectivo.

El QR para activar la verificación en dos pasos (`/api/me/2fa/setup/start`) y los códigos
de documentos de identidad no cambian: no dependen de este formato.

## Contenido y unicidad

```mermaid
flowchart TD
  A[Cuenta que genera el código] --> B{¿conjuntos.formato_codigo == qr?}
  B -->|sí| T[Token firmado con uuid y timestamp]
  B -->|no| C[Código corto + '-' + timestamp UTC en milisegundos base36]
  T --> I[PNG con leyenda: Código y destino configurado]
  C --> I
  I --> S[El guarda escanea con cámara: QR o Code128]
  S --> L{¿Es código corto o barras?}
  L -->|no| V[Validar token firmado]
  L -->|sí| C2[Buscar código corto en visitas o paquetes]
  C2 --> U[Validar timestamp dentro de la vida del registro]
  U --> R[Procesar entrada/salida o mostrar paquete]
```

- **QR**: el contenido es el mismo token firmado de siempre
  (`uuid.timestamp.firma`), que el servidor valida con su firma, vigencia y estado.
- **Código de barras**: se codifica en Code128B el texto
  `CODIGO-TIMESTAMP`, por ejemplo `K7M2PA-1A2B3C`. `CODIGO` es el código corto de seis
  caracteres del pase o del paquete; `TIMESTAMP` son los milisegundos UTC de la emisión
  en base36 mayúscula. El timestamp hace única cada emisión y permite acotar su uso a la
  vida del registro.
- **Validación al escanear**: cuando el lector recibe un texto sin puntos (código corto o
  `CODIGO-TIMESTAMP`), el servidor separa el código del timestamp, busca la visita o el
  paquete en el conjunto del guarda y exige que el timestamp caiga entre la creación del
  registro (con `5` minutos de margen) y el momento del escaneo (con el mismo margen).
  Un código corto escrito a mano sin timestamp sigue funcionando como antes. La lectura
  de ambos formatos no depende del valor actual de `conjuntos.formato_codigo`: un QR ya
  emitido se sigue validando aunque el conjunto haya cambiado a barras, y viceversa.
- **Imagen y descarga PNG**: el código de barras usa módulo de `3` px y `120` px de alto
  (`606`–`672` px de ancho aprox.), y el QR usa `box_size=8` con zona de silencio de `4`
  módulos para conservar legibilidad tras la recompresión JPEG de apps de mensajería y
  domicilios. La leyenda de visitas incluye únicamente código corto, destino con las
  etiquetas configuradas y vigencia local (`Vigente hasta`), sin PII (nombre, documento,
  contacto, asunto ni rol libre); en paquetes conserva código y destino. La leyenda se
  dibuja con `DejaVuSans-Bold.ttf` empaquetada en `app/static/fonts/` (cobertura latina
  completa, licencia en `LICENSE-DejaVu.txt`). `GET /api/visits/{uuid}/pass/imagen`
  devuelve el PNG autenticado con `Content-Disposition: attachment` (nombre sanitizado),
  `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`,
  `Cross-Origin-Resource-Policy: same-origin`, rechazo de peticiones `cross-site` y límite
  de `40` descargas por minuto por IP.
- **Sin código corto**: si el formato es `barras` y un registro no tiene código corto, el
  generador no cae a QR: levanta un error. Los paquetes históricos reciben su código
  corto en la limpieza de arranque (`asignar_codigos_faltantes`).

## Seguridad y efecto en la entrega

El código de barras usa el **código corto**, no el token firmado. En visitas sirve igual
que digitar el código corto para entrada o salida. En paquetes, escanear un código de
barras se procesa como la entrega por código: es una **alternativa válida** para reclamar
con una webcam estándar, pero **no es tan seguro como el QR**, porque no lleva la firma
del residente y no exonera al celador en una disputa. La pantalla de perfil lo advierte
antes de cambiar el formato. El código de barras es el formato por defecto; el QR es el
único que produce la entrega verificada (`metodo_entrega = "qr"`) del residente
registrado. El QR o código de barras de un paquete de no registrado siempre queda como
`busqueda` y exige documento.

## Migración y fuente de verdad

La fuente de verdad es `conjuntos.formato_codigo` (`VARCHAR(10) NOT NULL`, valor por
defecto `barras`). `users.formato_codigo` era la fuente anterior; en bases existentes su
columna puede seguir presente, pero la aplicación ya no la lee ni la escribe. No se
elimina ninguna columna ni se tocan registros operativos.

La migración vive en `app/main.py::_agregar_formato_codigo_conjunto()` y la ejecuta
`_ensure_schema()` en cada arranque. En SQLite y PostgreSQL:

1. Si `conjuntos.formato_codigo` ya existe, no hace nada: un cambio posterior de
   administración no se pisa con el valor viejo de `users.formato_codigo`.
2. Si falta, agrega la columna con valor por defecto `barras` y, en la misma transacción,
   hereda la elección de administración por conjunto.
3. Para heredar, toma el administrador con un valor válido (`qr` o `barras`) de mayor
   `users.id`, prefiriendo administradores activos sobre inactivos, y escribe
   explícitamente el formato de cada conjunto (incluido `barras`). Si no hay ningún
   administrador con valor válido, el conjunto queda en `barras`.
4. La herencia se lee dentro de la transacción. En PostgreSQL un advisory lock
   serializa el arranque de workers concurrentes y `ADD COLUMN IF NOT EXISTS` evita
   duplicar la columna; el segundo worker espera, ve la columna creada y no reaplica la
   herencia. En SQLite las escrituras se serializan en la base; si dos arranques chocan
   con la columna ya creada tras el commit del ganador, el perdedor tolera el error de
   columna existente porque el `ALTER` y la herencia del ganador se confirmaron juntos.
   Un bloqueo o fallo de conexión no se oculta: el arranque falla con el error original.
   El `ALTER` y la actualización de herencia se confirman juntos; si no hubo
   administrador válido, la columna conserva el valor por defecto `barras`.

`_ensure_schema()` ejecuta `_migrar_multiconjunto()` antes de esta migración: en una base
anterior a multi-conjunto, el conjunto por defecto ya existe y `users.conjunto_id` está
rellenado cuando se hereda la elección de administración, así no se pierde.

Si un paquete en portería no tiene código corto al listarse, la API añade
`codigo_error: "error.api.registro_sin_codigo"` y `/residente` muestra el aviso traducido
sin ocultar el resto de paquetes.

## Dónde vive el código

- `app/codigos.py`: generador QR y Code128, `formato_efectivo`, `codigo_barras_unico`,
  separación y validación del timestamp.
- `app/static/fonts/DejaVuSans-Bold.ttf` y `LICENSE-DejaVu.txt`: fuente empaquetada con la
  leyenda; `app/codigos.py` la carga antes de las fuentes del sistema y
  `scripts/make_icons.py` la usa al regenerar los iconos.
- `app/models.py` y `app/main.py`: columna `conjuntos.formato_codigo`, migración con valor
  por defecto `barras` y herencia desde la elección de administración.
- `app/routers/api.py`: `PATCH /api/perfil` (solo `admin` cambia `formato_codigo` del
  conjunto), generación en los endpoints de visitas y paquetes, y lectura de códigos
  cortos o con timestamp en `/api/scan`, `/api/scan/qr` y `/api/packages/scan`.
- `app/templates/cuenta.html` y `app/static/js/cuenta.js`: selector **Formato de los
  códigos del conjunto** solo para administración; formato actual y aviso para el resto
  de las cuentas.
- Plantillas y JS de residente, guarda, paquetes, administración y `porteria.js`: formato
  de imagen, etiquetas «Ver código» / «Descargar código» y detección de código corto o
  barras al escanear.
- `app/static/js/escaneo_barras.js`: lector Code128 propio que decodifica el código de
  barras en el navegador, además del QR.

## Verificación

```powershell
.venv\Scripts\python -m pytest tests/test_codigos_generados.py tests/test_configuracion_camara.py tests/test_escaneo_barras.py
```

`tests/test_codigos_generados.py` comprueba que solo administración ve y guarda el
formato, que residentes y guardas reciben `403` y ven el formato actual sin controles,
que el valor por defecto es `barras`, que el formato del conjunto se aplica a residente,
guarda, paquetes e historial y que al cambiarlo se genera el formato contrario, que la
migración conserva la elección de administración con una regla determinista, que ambos
formatos se escanean aunque cambie la configuración y que un pase de visita y un reclamo
 de paquete se decodifican con el lector Code128 propio. También prueba que el timestamp
 hace único cada código, que un timestamp viejo o futuro se rechaza y que los códigos
 cortos sin timestamp siguen funcionando, que la leyenda carga la fuente empaquetada
 cuando fallan las fuentes del sistema y que la etiqueta se traduce en inglés. La QA
 visual del formato está en [`docs/qa/qr-barras-248/README.md`](qa/qr-barras-248/README.md)
 y la de la leyenda en [`docs/qa/qr-leyenda-acentos/README.md`](qa/qr-leyenda-acentos/README.md).
