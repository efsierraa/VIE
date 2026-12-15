# Escaneo de guías con mejora de imagen

El escáner de guías de `/guarda/paquetes` usa el `BarcodeDetector` del navegador
sobre el video de la cámara. Una etiqueta impresa con poca resolución, poco contraste,
arrugas, reflejos o marcas encima del código puede no leerse en el cuadro crudo, aunque
el guarda vea el código.

`app/static/js/escaneo_barras.js` es un módulo propio, sin dependencias externas, que se
coloca encima del escáner actual: primero prueba el cuadro crudo y, si no encuentra un
código, procesa el cuadro en un canvas local y vuelve a consultar al detector. No sube
frames a ningún servidor; todo ocurre en el navegador.

## Flujo

```mermaid
flowchart LR
  V[Video de la cámara] --> R[BarcodeDetector sobre el cuadro crudo]
  R -->|rawValue| F[Guía capturada]
  R -->|sin lectura| C[Canvas hasta 1280×960]
  C --> G[Gris + estiramiento de contraste]
  G --> V1[Enfoque 3×3]
  G --> V2[Umbral adaptativo]
  G --> V3[Umbral Otsu]
  G --> V4[Suavizado vertical + adaptativo]
  V1 --> D[BarcodeDetector sobre el canvas]
  V2 --> D
  V3 --> D
  V4 --> D
  D -->|rawValue| F
```

## Captura y cámara

- `guarda_paquetes.js` pide la cámara trasera con `facingMode: "environment"` y una
  resolución ideal de `1920×1080`. La resolución es una sugerencia: el navegador elige la
  que la cámara soporte.
- El módulo toma `videoWidth × videoHeight` y lo ajusta a un máximo de `1280×960`. Si el
  video es más pequeño, lo amplía hasta 3 veces; si es más grande, lo reduce. La escala
  se mantiene mientras la cámara no cambie de tamaño.
- El botón de zoom de cámara sigue actuando sobre la pista de video antes de que el
  módulo capture el cuadro. Ver [zoom-camara.md](zoom-camara.md).

## Pipeline de mejora

1. **Cuadro crudo**: `detector.detect(video)` se intenta en cada vuelta. Si devuelve un
   `rawValue`, el módulo lo entrega sin procesar nada.
2. **Captura**: si el cuadro crudo no tiene lectura y pasaron al menos 250 ms desde la
   última mejora, se dibuja el video en un canvas fuera del DOM y se leen sus píxeles.
3. **Gris**: se calcula la luminancia con pesos Rec. 601
   (`77·R + 150·G + 29·B`, dividido por 256).
4. **Contraste**: se estiran los percentiles 1 % y 99 % del histograma a `0..255`. Si la
   imagen ya es casi uniforme, se deja igual.
5. **Variantes**: en cada intento se captura el cuadro una sola vez y se prueban hasta
   cuatro variantes sobre el mismo gris y contraste. El intento tiene un presupuesto de
   120 ms; si se agota, el siguiente intento empieza por la variante donde quedó:
   - **Enfoque**: máscara `5·centro − arriba − abajo − izquierda − derecha`, con los
     bordes repetidos y el resultado acotado a `0..255`. Puede saturar zonas de bajo
     contraste; por eso es una variante separada y no reemplaza a las demás.
   - **Umbral adaptativo**: umbral local por imagen integral; un píxel queda negro si es
     menor que el 86 % de la media de su ventana. El radio es
     `mínimo(25, máximo(7, mínimo(ancho, alto) / 32))`.
   - **Umbral Otsu**: un umbral global que maximiza la varianza entre fondo y frente.
   - **Suavizado vertical + adaptativo**: promedio vertical con pesos `[1, 2, 1] / 4`
     para reducir arrugas y ruido de filas, seguido del umbral adaptativo.
6. **Detección**: cada variante se escribe en el canvas como imagen gris o binaria y se
   pasa a `detector.detect(canvas)`. El primer `rawValue` no vacío gana y se devuelve sin
   probar las restantes.

El canvas se reutiliza cuando cambia el tamaño del video: se ajustan `width` y `height` y se
conservan los buffers, que solo se recrean con las dimensiones nuevas. Al detener la cámara,
`guarda_paquetes.js` llama `liberar()` para soltar el canvas, el contexto y los cinco arreglos
de píxeles más la imagen integral. `liberar()` incrementa un contador de generación: una
detección que estaba en vuelo comprueba ese contador después de cada `await` y se cancela sin
tocar los buffers liberados. El estado interno no se expone mutable; el lector ofrece una
copia de solo lectura con `diagnostico()`.

## Interfaz del módulo

```js
const lector = window.EscaneoBarras.crearLector({video, detector});
const resultado = await lector.detectar();
// {valor, ejecutado, error, motivo}
const diagnostico = lector.diagnostico(); // copia congelada del estado
lector.liberar(); // suelta canvas y buffers al cerrar la cámara
```

`detectar()` no lanza hacia el llamador. Si el detector crudo falla, registra el error y
devuelve `{valor: null, ejecutado: true, error: "...", motivo: "error"}` sin destruir el
canvas. Si falla una operación de canvas, libera el canvas y los buffers para que el
siguiente intento los recree. El último error queda en `resultado.error` y en
`diagnostico().ultimoError`; el `console.error` se limita a uno cada 5 segundos. Si hay una
detección en curso, las llamadas siguientes se saltan y devuelven
`{valor: null, ejecutado: false, error: null, motivo: "ocupado"}` (`diagnostico().llamadasOmitidas`
las cuenta). `guarda_paquetes.js` usa `resultado.error` para cambiar una sola vez el texto de
ayuda de la guía sin mover la vista.

`resultado.motivo` distingue `lectura`, `sin-lectura`, `ocupado`, `cancelado`,
`video-no-listo`, `sin-canvas` y `error`.

Acepta tanto arreglos normales de resultados como resultados con forma inesperada (`null`,
elementos vacíos o sin `rawValue`), y toma el primer `rawValue` no vacío.

`window.EscaneoBarras.utilidades` expone las funciones puras de imagen
(`aGrises`, `canalAImagenData`, `estirarContraste`, `enfocar`, `primerCodigo`,
`suavizarVertical`, `umbralAdaptativo`, `umbralOtsu`) para las pruebas de píxeles sintéticos de
`tests/test_escaneo_barras.py`.

## Límites

- El módulo no implementa un decodificador propio de códigos de barras: sigue dependiendo
  de `BarcodeDetector` y de los formatos que ese navegador soporte. Si el navegador no lo
  tiene, se mantiene el aviso actual y el ingreso manual de la guía.
- Una etiqueta con barras destruidas, borradas o cubiertas en exceso puede seguir sin
  leerse. El campo de la guía y **Continuar** siguen disponibles como respaldo.
- La detección no envía el formulario ni avanza sola: el guarda elige **Registrar
  paquete** o **Entregar paquete** como antes.
- El costo de las variantes se limita con el intervalo de 250 ms, el presupuesto de 120 ms
  por captura, el máximo de `1280×960` y el bloqueo de llamadas solapadas. En equipos lentos
  se procesan menos variantes por segundo, sin detener la cámara.

## Verificación

```powershell
.venv\Scripts\python -m pytest tests/test_escaneo_barras.py tests/test_sintaxis_js.py
node --check app/static/js/escaneo_barras.js
```

La prueba de píxeles comprueba el gris, el contraste, el enfoque, el suavizado, el umbral
adaptativo con fondo degradado, Otsu y que el lector use el cuadro crudo cuando hay
lectura y caiga al canvas cuando no la hay.
