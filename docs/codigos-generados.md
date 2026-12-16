# Códigos generados: QR o código de barras

Los pases de visita y los códigos de reclamo de paquetes se generan en dos formatos
posibles: **QR** o **código de barras Code128**. La elección es una preferencia de cada
usuario, no del lector de cámaras: quien genera, comparte o descarga el pase decide cómo
se representa. Los visores de portería aceptan ambos formatos siempre.

## Dónde se elige

En **Mi perfil** (`/cuenta`), sección **Formato de mis códigos**, hay dos opciones
excluyentes:

- **QR** (valor `qr`, predeterminado): el código lleva el token firmado que ya usaba la
  app.
- **Código de barras** (valor `barras`): el código lleva el código corto con una marca de
  tiempo.

La preferencia se guarda por usuario en `users.formato_codigo`, se lee y escribe con
`PATCH /api/perfil` (`{"formato_codigo": "qr"|"barras"}`) y queda registrada en el control
de ediciones cuando cambia. Aplica a los códigos que ese usuario genera, reemite,
comparte por WhatsApp o descarga para visitantes y paquetes:

| Pantalla / acción | Punto de generación |
|---|---|
| Residente crea o muestra un pase de visita | `POST /api/visits`, `GET /api/visits/{uuid}/pass` |
| Guarda registra una entrada manual o reenvía un pase | `POST /api/visits/manual`, `GET /api/visits/{uuid}/pass` |
| Administración reemite un pase de visita | `GET /api/visits/{uuid}/pass` |
| Residente ve el código de un paquete en portería | `GET /api/packages/mine` y `/residente` |
| Guarda o administración muestra el reclamo de un paquete | `GET /api/packages/{uuid}/pass` |
| Guarda registra un paquete de no registrado | `POST /api/packages/manual` |

El QR para activar la verificación en dos pasos (`/api/me/2fa/setup/start`) no cambia:
siempre es QR.

## Contenido y unicidad

```mermaid
flowchart TD
  P[Preferencia del usuario: qr o barras] --> Q{¿Formato?}
  Q -->|qr| T[Token firmado con uuid y timestamp]
  Q -->|barras| B[Código corto + '-' + timestamp UTC en milisegundos base36]
  T --> I[PNG con leyenda: Código y torre·apto]
  B --> I
  I --> S[El guarda escanea con cámara: QR o Code128]
  S --> L{¿Es código corto o barras?}
  L -->|no| V[Validar token firmado]
  L -->|sí| C[Buscar código corto en visitas o paquetes]
  C --> U[Validar timestamp dentro de la vida del registro]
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
antes de cambiar el formato. El QR sigue siendo el formato por defecto y el único que
produce la entrega verificada (`metodo_entrega = "qr"`).

## Dónde vive el código

- `app/codigos.py`: generador QR y Code128, `codigo_barras_unico`, separación y
  validación del timestamp.
- `app/models.py` y `app/main.py`: columna `users.formato_codigo` y migración.
- `app/routers/api.py`: `PATCH /api/perfil`, generación en los endpoints de visitas y
  paquetes, y lectura de códigos cortos o con timestamp en `/api/scan`, `/api/scan/qr` y
  `/api/packages/scan`.
- `app/templates/cuenta.html` y `app/static/js/cuenta.js`: selector **Formato de mis
  códigos**.
- Plantillas y JS de residente, guarda, paquetes, administración y `porteria.js`: formato
  de imagen, etiquetas «Ver código» / «Descargar código» y detección de código corto o
  barras al escanear.
- `app/static/js/escaneo_barras.js`: lector Code128 propio que decodifica el código de
  barras en el navegador, además del QR.

## Verificación

```powershell
.venv\Scripts\python -m pytest tests/test_codigos_generados.py tests/test_configuracion_camara.py tests/test_escaneo_barras.py
```

`tests/test_codigos_generados.py` guarda la preferencia desde `/cuenta`, genera un pase de
visita y un reclamo de paquete en código de barras, decodifica la imagen generada con el
lector Code128 propio, prueba que el timestamp hace único cada código y que un timestamp
viejo o futuro se rechaza, y comprueba que los códigos cortos sin timestamp siguen
funcionando. La QA en Chromium está en
[`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
