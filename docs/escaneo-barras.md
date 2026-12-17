# Escaneo de guías con lector Code128 propio

El escáner de guías de `/guarda/paquetes` lee el código de barras de la etiqueta.
Primero usa `BarcodeDetector` del navegador sobre el video en vivo; si el cuadro crudo
no devuelve una guía, `app/static/js/escaneo_barras.js` busca un Code128 con un lector
propio. El lector trabaja en el navegador, sin dependencias externas y sin subir frames a
ningún servidor.

Una etiqueta de baja resolución, con arrugas, brillo o una impresión despareja puede
leerse aunque `BarcodeDetector` no la encuentre en el cuadro crudo. La guía de ejemplo
`JTC000282490061` está en las capturas de
[`docs/qa/escaneo-barras-157/`](qa/escaneo-barras-157/); las dos se usan como prueba de
regresión.

## Flujo

```mermaid
flowchart TD
  V[Video de la cámara] --> B[BarcodeDetector sobre el video]
  B -->|rawValue| G[Guía capturada]
  B -->|sin lectura o sin BarcodeDetector| C[Canvas en resolución nativa]
  C --> R[50 % central del cuadro + 24 filas de mayor variación]
  R --> N[Umbral adaptativo + lectura Code128]
  N -->|sin lectura| A[Ampliación horizontal 4× bicúbica + lectura]
  N -->|lectura| P[Candidato]
  A -->|lectura| P
  P --> S[Indicador verde: «Mantén quieto»]
  S -->|mismo candidato 600 ms| G
  S -->|se pierde el candidato| N
```

## Captura y filas candidatas

- `guarda_paquetes.js` abre la cámara trasera con `facingMode: "environment"` y pide una
  resolución ideal de `1920×1080`. El zoom de cámara actúa sobre la pista de video o,
  cuando no hay zoom nativo, recorta el centro del cuadro antes de la captura; ver
  [zoom-camara.md](zoom-camara.md).
- El canvas dibuja el cuadro completo con el lado mayor acotado a `1920` píxeles. No se
  reduce un video vertical `1080×1920` a `960` de alto: se conserva la resolución nativa
  hasta el límite de `1920` para no perder módulos del código.
- El lector recorta la mitad central vertical del cuadro (de `25 %` a `75 %` de la altura)
  y trabaja sobre todo el ancho. En esa banda calcula, para cada fila, la variación total
  del canal verde; las filas del código concentran muchas transiciones oscuro/claro y
  quedan entre las 24 con mayor puntaje. El resto de la escena no se decodifica.

## Lectura Code128

Para cada fila candidata y cada configuración:

1. **Umbral adaptativo por fila.** Un píxel es oscuro si está por debajo de una fracción
   (`0.90`, `0.92`, `0.94`, `0.96` o `0.98`) de la media local. El radio de la ventana se
   deriva del ancho del cuadro: `ancho / 200` píxeles, más variantes de `0.67×`, `1.5×`
   y un píxel menos. La media local sigue sombras y brillos suaves; la fracción separa
   barras de etiquetas con poco contraste.
2. **Tramos.** Se convierten los píxeles binarios en anchos de barras y espacios.
3. **Inicio, parada y silencio.** Se buscan los patrones de inicio Code128 A/B/C
   (`103`, `104`, `105`) y el patrón de parada con un error normalizado menor o igual a
   `0.01`. Antes del inicio y después de la parada tiene que haber al menos `10` módulos
   de zona de silencio; los tramos oscuros menores a medio módulo se toleran como ruido
   aislado, pero una barra real corta la zona.
4. **Símbolos, geometría y checksum.** Para cada símbolo de 6 tramos se guardan hasta dos
   candidatos cuyo error no supere `0.025` y estén a menos de `0.002` del mejor. Antes de
   aceptar la secuencia, cada símbolo debe sumar `11` módulos y la parada `13`, con una
   desviación máxima de `0.30` respecto del módulo estimado al inicio (`desvioModulo()`).
   Esta validación se activa en el lector cuando hay zoom digital mayor que `1×`; en `1×`
   y zoom nativo no cambia el camino histórico. Descarta coincidencias numéricas sobre
   barras fundidas que aparecían al recortar mucho (por ejemplo a `4×` o `5×`) aunque el
   checksum diera bien. Una programación
   dinámica sobre el checksum módulo `103` elige la secuencia de costo mínimo que cumple
   el checksum Code128. Se descartan los símbolos de inicio dentro de los datos.
5. **Texto de guía.** Los valores se traducen según el juego activo (A, B o C, con
   cambios de juego y Shift). La lectura se acepta si tiene entre 6 y 40 caracteres y solo
   contiene letras, dígitos o guion (`[A-Za-z0-9-]`), que es el formato de las guías que
   acepta el campo.
6. **Ampliación y realce para baja resolución.** Si la pasada nativa no encuentra ninguna
   lectura, se repite la búsqueda sobre las mismas filas ampliadas horizontalmente `4×` con
   interpolación bicúbica. Los radios de ventana se multiplican por la amplitud
   (`3×` y `4×` el radio base) y se prueban las fracciones `0.94`, `0.96` y `0.98`. Con
   zoom digital mayor a `2×` se añade la combinación de radio `round(base * 4 * 2)` y
   fracción `0.97`, que recupera la lectura a `3×`. En la captura de pantalla de la guía
   `JTC000282490061`, la fila 749 solo se decodifica con esta ampliación.
7. **Realce de fila con zoom digital.** Cuando el visor tiene un nivel digital mayor que
   `1×` y la opción `realceFilas` está activa (por defecto), cada fila en grises pasa por
   `realzarFila()` antes de binarizarse: un unsharp 1D de 3 vecinos que mueve el borde hacia
   su extremo local sin salir del rango de vecinos, para no crear halos. El realce no
   cambia el recorte; la vista usa además el filtro CSS `contrast(1.08) brightness(1.03)`.

La ampliación a `10×` y las pruebas de lecturas con recorte alto están en
[docs/experimentos-zoom.md](experimentos-zoom.md): el realce conserva las guías
históricas y la validación de ancho elimina las lecturas espurias de `4×` a `6×`, pero el
zoom digital no puede inventar resolución cuando el código ocupa menos de dos píxeles por
módulo en el cuadro de la cámara.

## Confirmación

Una lectura aislada no se entrega. Un texto candidato aparece cuando se lee en al menos
dos filas distintas del mismo cuadro o cuando se repite en el cuadro siguiente; el
lector guarda el texto, la fila y la configuración que lo encontraron y revisa las filas
cercanas con esa misma configuración en las vueltas siguientes. Si el candidato no se
repite durante `2` segundos, se descarta. Esta confirmación evita entregar una guía
parcial cuando una arruga o un reflejo corta el código.

El candidato también tiene que sostenerse `600 ms` (`ESTABILIDAD_CANDIDATO_MS`) antes de
entregar la guía. La cuenta empieza cuando aparece la primera lectura, se mantiene en
cada vuelta confirmada y se reinicia si el candidato se pierde o cambia. Una lectura
confirmada por dos filas en el mismo cuadro pasa por la misma espera; así el indicador
verde siempre alcanza a verse. `BarcodeDetector` sobre el video crudo sigue entregando
la guía de inmediato porque no necesita confirmar el candidato.

Mientras la cámara está abierta, el visor muestra un indicador de estado en la esquina
superior izquierda del marco de guía: **rojo** con «Apunta al código» mientras busca, y
**verde** con «Mantén quieto» cuando hay un candidato esperando la confirmación estable.
El estado vive en `data-estado` del indicador `#indicador-guia` y de su envoltura
`#vista-camara-guia`; el texto se anuncia con `role="status"`. En verde la píldora es
verde sólida con texto blanco y pulso en el punto, y el marco del visor cambia a verde
(`3 px`). El pulso se desactiva con `prefers-reduced-motion: reduce`. Al detener la
cámara o cerrar el escáner, el indicador se oculta, ambos `data-estado` quedan en
`inactivo` y el marco vuelve a blanco.

La detección no envía el formulario ni avanza sola: el guarda elige **Registrar paquete**
o **Entregar paquete**. El ingreso manual del campo y **Continuar** siguen disponibles si
el código está destruido o fuera de cuadro.

## Interfaz del módulo

```js
const lector = window.EscaneoBarras.crearLector({video, detector});
const resultado = await lector.detectar();
// {valor, ejecutado, error, motivo, confirmando}
const diagnostico = lector.diagnostico(); // copia congelada del estado
lector.liberar(); // suelta canvas y buffers al cerrar la cámara
```

- `detector` es opcional. Si el navegador no trae `BarcodeDetector`, la cámara se abre
  igual y el lector propio busca Code128; si existe, se usa primero para leer el cuadro
  crudo (y otros formatos como QR o EAN-13).
- `realceFilas` es opcional y vale `true` por defecto; con zoom digital mayor que `1×`
  activa el realce 1D de filas descrito arriba. Solo se desactiva en pruebas comparativas;
  no controla el filtro visual del `<video>` (eso lo hace `data-zoom-mejora` en
  `porteria.js`).
- `detectar()` no lanza hacia el llamador. Devuelve `motivo` `lectura`, `sin-lectura`,
  `ocupado`, `cancelado`, `video-no-listo` o `error`. `confirmando` es `true` cuando esta
  vuelta encontró un candidato que espera confirmación; la página usa ese campo para
  poner el indicador verde. Si una detección en curso no terminó, las llamadas siguientes
  devuelven `{valor: null, ejecutado: false, error: null, motivo: "ocupado", confirmando:
  false}`.
- `diagnostico()` expone `ancho`, `alto`, `canvasListo`, `ocupado`, `ultimoError`,
  `intentos`, `aciertos`, `llamadasOmitidas` y `candidato`.
- `liberar()` incrementa un contador de generación, suelta canvas, buffers y candidato, y
  cancela una lectura que esté esperando a `BarcodeDetector`.
- `window.EscaneoBarras.utilidades` expone `decodificarCode128(fila, opciones)` para
  pruebas y `primerCodigo(resultados)`. `decodificarCode128` acepta una fila en grises
  (`0..255`), opciones `radio`, `factor` y `ampliar` (por ejemplo `ampliar: 4`), y
  devuelve `{texto, costo}` o `null`.

## Límites

- El lector propio cubre **Code128**. QR, EAN-13 y los demás formatos siguen dependiendo
  de `BarcodeDetector` cuando el navegador lo soporta.
- La pasada propia espera códigos horizontales o con poca inclinación y etiquetas con
  zona de silencio visible a ambos lados. Un código muy girado, tapado o con barras
  destruidas puede no leerse; el campo de la guía sigue disponible como respaldo.
- Las lecturas del lector propio se limitan a guías alfanuméricas o con guion de 6 a 40
  caracteres. `BarcodeDetector` no aplica ese filtro en su lectura cruda.
- El costo por vuelta se acota a las 24 filas de mayor variación y sus configuraciones
  nativas o ampliadas; en un celular lento se prioriza no bloquear la vista previa sobre
  probar todas las filas.

## Verificación

```powershell
.venv\Scripts\python -m pytest tests/test_escaneo_barras.py tests/test_sintaxis_js.py
node --check app/static/js/escaneo_barras.js
```

Las pruebas de `tests/test_escaneo_barras.py` decodifican una fila Code128 sintética,
rechazan un código truncado y otro sin zona de silencio, y comprueban las dos capturas
de la guía `JTC000282490061`: la foto original y la captura del escáner con ampliación
`4×`. También verifican que el lector mantenga `confirmando` durante la espera de
`600 ms`, que una confirmación directa de dos filas también espere y que perder el
candidato devuelva el indicador a rojo; además comprueban que no se reduzca la
resolución vertical del video, que `liberar()` cancele una detección en vuelo y que la
página de paquetes incluya el indicador y la envoltura del visor.

La comprobación visual y la medición del verde están en
[`docs/qa/indicador-159/`](qa/indicador-159/).
