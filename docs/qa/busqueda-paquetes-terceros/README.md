# Búsqueda de paquetes de no registrados

En `/guarda/paquetes`, la sección **Entregar paquete → No registrado (entrega con documento)** pasó de buscar solo por nombre del destinatario y mostrar solo ese nombre a buscar por todos los datos disponibles del paquete y mostrar la ficha completa antes de confirmar la entrega.

## Qué cambió

| Antes | Después |
|---|---|
| La API `GET /api/packages/terceros` filtraba solo `nombre_tercero`. | Busca por **código corto** (con prioridad para el código exacto), nombre y apellidos, **torre y apartamento**, número de guía, celular y descripción. |
| El resultado era un botón con el nombre y, si existía, la descripción. | Cada resultado muestra miniatura de la foto, **código**, nombre, **torre y apartamento**, guía, celular, fecha de recepción y descripción. |
| La ficha del paquete seleccionado mostraba nombre, descripción y foto; no mostraba código, destino, guía, celular ni fecha. | La ficha muestra código, nombre, destino, descripción, guía, celular, fecha de recepción y foto, en ese orden; luego el formulario del documento de quien reclama. |
| El campo de búsqueda no tenía etiqueta visible y el placeholder solo pedía el nombre. | Etiqueta visible, campo `type="search"`, placeholder con ejemplos y ayuda que indica que el código es la búsqueda principal. |
| No había texto de carga, contador ni manejo de errores de red en la búsqueda. | Muestra “Buscando paquetes…”, contador de resultados, mensaje sin coincidencias y error de conexión visible; ignora respuestas viejas si se hacen búsquedas seguidas. |
| La ficha de un residente registrado mostraba nombre, destino y foto. | Muestra también el **código** y la guía del paquete antes de la foto. |

La búsqueda por código exacto queda primero aunque otro paquete mencione ese código en su descripción; se verifica en `tests/test_paquetes.py::test_busqueda_paquetes_terceros_por_codigo_nombre_destino_guia_celular_y_descripcion`. La entrega sigue exigiendo documento de identidad (código o foto) en el servidor; esta mejora no cambia las reglas de evidencia de las issues #208 y #210.

## QA antes/después

- **Escenario:** base local con tres paquetes de no registrados en portería:
  - `K7M2PA` · Tercero Demo · T4 · 1005 · guía `GUIA-DEMO-001` · celular `311 222 3344` · “Caja Amazon farmacia”.
  - `H4B9QX` · Ana María Gómez · T7 · 702 · guía `ENV-88231` · celular `300 555 1122` · “Documentos notaría”.
  - `N8W3ZR` · Carlos Pérez · T2 · 203 · celular `315 777 8899` · “Ropa”.
- **Antes:** servidor desde `dc97344` (PR #213 sin esta mejora). **Después:** rama local con esta mejora.
- **Resultados** (`resultados.json`): antes, las búsquedas por código, destino, guía, celular y descripción devolvían 0 resultados; la ficha no tenía el bloque de código. Después, todas devuelven el paquete correcto, la ficha tiene código, no hay desbordamiento horizontal a 390 px, los botones miden al menos 44 px, el foco cae en el número del documento y no hay errores de consola.
- **Capturas:** `antes-busqueda-nombre-390.png`, `antes-busqueda-nombre-1100.png`, `antes-ficha-tercero-390.png`, `despues-busqueda-codigo-390.png`, `despues-busqueda-codigo-1100.png`, `despues-busqueda-destino-390.png`, `despues-ficha-tercero-390.png`, `despues-ficha-tercero-1100.png`.

## Límites

- La foto del paquete usada en QA es una imagen JPEG sintética; no se probó con una foto de cámara real ni con un lector físico.
- La búsqueda no ignora tildes ni mayúsculas no ASCII en SQLite; coincide con el comportamiento del buscador de residentes existente.
- La entrega de un paquete de no registrado sigue siendo una alternativa que no exonera al celador en una disputa.

El guion reproducible está en `ignored/qa-busqueda-paquetes/qa.py` (servidores temporales en los puertos 8154/8155; no se versionan las bases de QA).
