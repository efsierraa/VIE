# Códigos generados: QR o código de barras

Los pases de visita y los códigos de reclamo de paquetes se generan en dos formatos
posibles: **QR** o **código de barras Code128**. El formato por defecto es el código de
barras. Solo la administración del conjunto (rol `admin`) puede cambiarlo; residentes,
guardas, piscina y demás roles operativos generan siempre código de barras, y la
superadministración de plataforma no tiene la opción. Los visores de portería aceptan
ambos formatos siempre.

## Dónde se elige

En **Mi perfil** (`/cuenta`), sección **Formato de mis códigos**, la administración del
conjunto (rol `admin`) tiene dos opciones excluyentes:

- **Código de barras** (valor `barras`, predeterminado): el código lleva el código corto
  con una marca de tiempo.
- **QR** (valor `qr`): el código lleva el token firmado que ya usaba la app.

La preferencia se guarda por usuario en `users.formato_codigo` y se lee y escribe con
`PATCH /api/perfil` (`{"formato_codigo": "qr"|"barras"}`). Solo el rol `admin` puede
enviar ese campo; cualquier otro rol recibe `403` y sus códigos se generan siempre en
formato `barras`, aunque la fila tenga otro valor. Los cambios quedan registrados en el
control de ediciones.

El resto de las cuentas ve la sección **Formato de los códigos** con un aviso: residentes,
guardas y demás roles operativos leen que sus códigos se emiten siempre como código de
barras; piscina y la superadministración de plataforma leen que no generan pases ni
reclamos y que el formato lo elige la administración de cada conjunto. Esas cuentas no
tienen radios ni botón de guardado.

El formato elegido por administración aplica a los códigos que administración genera,
reemite, comparte por WhatsApp o descarga para visitantes y paquetes:

| Pantalla / acción | Rol que genera | Formato efectivo | Punto de generación |
|---|---|---|---|
| Residente crea o muestra un pase de visita | Residente | `barras` | `POST /api/visits`, `GET /api/visits/{uuid}/pass` |
| Guarda registra una entrada manual o reenvía un pase | Guarda | `barras` | `POST /api/visits/manual`, `GET /api/visits/{uuid}/pass` |
| Administración reemite un pase de visita | Admin | El de su perfil (`barras` por defecto) | `GET /api/visits/{uuid}/pass` |
| Residente ve el código de un paquete en portería | Residente | `barras` | `GET /api/packages/mine` y `/residente` |
| Guarda o administración muestra el reclamo de un paquete | Guarda o admin | `barras` para el guarda; el del perfil para administración | `GET /api/packages/{uuid}/pass` |
| Guarda registra un paquete de no registrado | Guarda | `barras` | `POST /api/packages/manual` |

El QR para activar la verificación en dos pasos (`/api/me/2fa/setup/start`) no cambia:
siempre es QR.

## Contenido y unicidad

```mermaid
flowchart TD
  A[Cuenta que genera el código] --> B{¿Es admin con formato qr?}
  B -->|sí| T[Token firmado con uuid y timestamp]
  B -->|no| C[Código corto + '-' + timestamp UTC en milisegundos base36]
  T --> I[PNG con leyenda: Código y torre·apto]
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
  Un código corto escrito a mano sin timestamp sigue funcionando como antes.
- **Imagen**: el PNG mide `404`–`448` px de ancho aproximadamente según la longitud del
  código y lleva las mismas líneas de leyenda que el QR (código y torre·apto). En la
  interfaz se muestra a ancho completo de la tarjeta (`formato-barras`) y los botones
  dicen «Ver código» o «Descargar código».

## Seguridad y efecto en la entrega

El código de barras usa el **código corto**, no el token firmado. En visitas sirve igual
que digitar el código corto para entrada o salida. En paquetes, escanear un código de
barras se procesa como la entrega por código: es una **alternativa válida** para reclamar
con una webcam estándar, pero **no es tan seguro como el QR**, porque no lleva la firma
del residente y no exonera al celador en una disputa. La pantalla de perfil lo advierte
antes de cambiar el formato. El código de barras es el formato por defecto; el QR es el
único que produce la entrega verificada (`metodo_entrega = "qr"`).

## Dónde vive el código

- `app/codigos.py`: generador QR y Code128, `formato_efectivo`, `codigo_barras_unico`,
  separación y validación del timestamp.
- `app/models.py` y `app/main.py`: columna `users.formato_codigo`, migración con valor
  por defecto `barras` y normalización de los roles que no son `admin` y de los valores
  fuera de `qr`/`barras`.
- `app/routers/api.py`: `PATCH /api/perfil` (solo `admin` cambia `formato_codigo`),
  generación en los endpoints de visitas y paquetes, y lectura de códigos cortos o con
  timestamp en `/api/scan`, `/api/scan/qr` y `/api/packages/scan`.
- `app/templates/cuenta.html` y `app/static/js/cuenta.js`: selector **Formato de mis
  códigos** solo para administración; aviso de formato fijo para el resto de las cuentas.
- Plantillas y JS de residente, guarda, paquetes, administración y `porteria.js`: formato
  de imagen, etiquetas «Ver código» / «Descargar código» y detección de código corto o
  barras al escanear.
- `app/static/js/escaneo_barras.js`: lector Code128 propio que decodifica el código de
  barras en el navegador, además del QR.

## Verificación

```powershell
.venv\Scripts\python -m pytest tests/test_codigos_generados.py tests/test_configuracion_camara.py tests/test_escaneo_barras.py
```

`tests/test_codigos_generados.py` comprueba que solo administración ve y guarda la
preferencia, que residentes y guardas reciben `403` y generan siempre código de barras
aunque la fila tenga otro valor, que el formato por defecto es `barras`, y que un pase de
visita y un reclamo de paquete se decodifican con el lector Code128 propio. También prueba
que el timestamp hace único cada código, que un timestamp viejo o futuro se rechaza y que
los códigos cortos sin timestamp siguen funcionando. La QA en Chromium está en
[`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
