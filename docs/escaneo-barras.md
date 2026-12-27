# Escaneo de guías y códigos de barras en portería

En `/guarda` y `/guarda/paquetes` el método predeterminado para leer códigos de barras es
un **lector USB en modo teclado (USB-KB)**. El lector de referencia es el **SAT LD101R
PLUS 1D láser USB**, que de fábrica envía el código como teclado y termina con Enter
(CR). La cámara del computador o del celular queda como respaldo: la lectura de cámara
ocurre en el navegador, no sube cuadros al servidor y no depende de bibliotecas externas.
Funciona con una webcam estándar como la Logitech Brio 100 (1080p, foco fijo y sin zoom
nativo), que no es un lector dedicado.

La tarjeta **Escanear código** de `/guarda/paquetes` tiene un selector de destino
**Guía del paquete** / **Código de entrega**. La cámara se abre con **Iniciar cámara** en
cada destino y comparte con los visores de QR la **Configuración de cámara** (la elección
de cámara y la restauración experimental con IA). Todos los visores aceptan QR y códigos
de barras. El formato con el que se generan los pases de visita y los reclamos de paquete
lo elige la administración del conjunto en **Mi perfil** y aplica a todos los roles del
conjunto; el formato por defecto es código de barras. Ver
[codigos-generados.md](codigos-generados.md).

## Lector USB

```mermaid
flowchart TD
  K[Lector USB escribe código + Enter, Tab o pausa] --> M{¿Diálogo modal abierto?}
  M -->|sí| X[Ignorar]
  M -->|no| R{¿Ráfaga rápida de 6+ caracteres?}
  R -->|no| T[Teclado normal]
  R -->|sí| P[Evitar Enter/Tab nativo]
  P --> G{¿Página y destino?}
  G -->|/guarda| V[POST /api/scan/qr con acción Entrada/Salida]
  G -->|Paquetes · Guía del paquete| Y[Capturar guía y mostrar Registrar/Entregar]
  G -->|Paquetes · Código de entrega| Z[POST /api/packages/scan]
```

El capturador vive en `app/static/js/lector_usb.js` y se carga en `/guarda` y
`/guarda/paquetes`. Un lector HID de teclado no se expone por WebHID, así que el
navegador no puede enumerarlo antes de una lectura: la interfaz lo presenta como método
predeterminado, no afirma que esté conectado y deja la cámara visible como respaldo.

- Reconoce una ráfaga de al menos `6` caracteres imprimibles con huecos máximos de `90 ms`
  y promedio de `50 ms`, terminada en Enter, Tab o, si el lector no configura sufijo,
  tras `120 ms` de silencio dentro del campo `[data-lector-usb]`. Fuera de ese campo se
  exige Enter o Tab. La escritura humana lenta no se intercepta.
- Funciona con lectores que emulan un teclado (USB-KB o Bluetooth HID) y envían el código
  como ASCII. Un lector configurado solo en USB-COM/serie, HID POS o un protocolo propio
  no se captura por teclado; se cambia a modo teclado en su manual o se usa la cámara.
- Al recibir la lectura evita el Enter/Tab nativo para que no se dispare el botón o
  formulario que tenga el foco. Si el foco estaba en una búsqueda o un select ajeno,
  restaura su valor; si estaba en un campo `[data-lector-usb]`, la página toma el texto y
  deja listo el campo de escaneo.
- Ignora lecturas con un `<dialog>` modal abierto (configuración de cámara, confirmación
  de entrega o visor de imagen) y descarta el Enter/Tab repetido de un sufijo CRLF.
  Los `confirm()`/`alert()` nativos bloquean la página y no se pueden detectar desde
  JavaScript; no se debe disparar el lector mientras estén abiertos.
- Deduplica la misma lectura durante `700 ms` y procesa una lectura a la vez.
- Si la cámara del destino está abierta, la detiene antes de procesar la lectura USB.
- En `/guarda` usa el mismo flujo que la cámara (`/api/scan/qr`): resuelve pases de visita
  por token o por código corto/Code128 con marca de tiempo, y códigos de reclamo de
  paquete. Respeta el modo **Entrada** / **Salida**.
- En `/guarda/paquetes`, **Guía del paquete** pasa la lectura por `mostrarOpcionesGuia()`
  y deja las acciones **Registrar paquete** / **Entregar paquete**. **Código de entrega**
  la pasa por `procesarCodigoEntrega()` y `POST /api/packages/scan`.
- La cámara, el lector USB y el campo manual comparten la misma clasificación de código
  corto/Code128 y token QR (`esCodigoCortoEscaneado` y `procesarCodigoPorteria`).

## Flujo

```mermaid
flowchart TD
  V[Video de la cámara] --> D{¿BarcodeDetector disponible?}
  D -->|sí| DR[Detector sobre video crudo, canvas preparado y recorte del marco]
  D -->|no| C[Canvas acotado a 1920 px y cuadro en gris]
  DR -->|rawValue| L[Guía entregada]
  DR -->|sin lectura| C
  C --> F[Semáforo de foco sobre el marco: mide nitidez de barras en la imagen]
  F --> S[Rojo, amarillo o verde con dos vueltas de consistencia]
  C --> P[Promedio de cuadros si la escena está quieta]
  P --> R[Marco de guía y cuadro completo: filas o columnas, ambos sentidos]
  R --> E[Enfoque suave y ampliación 1×, 2× o 4×]
  E --> B[Umbral adaptativo subpíxel y lectura Code128 con checksum]
  B --> A{¿Mismo texto en 2 filas o columnas?}
  A -->|no, una sola| X[Verificar con configuración vecina]
  X --> Y{¿Coincide el texto?}
  Y -->|no| R
  A -->|sí| K[Candidato válido]
  Y -->|sí| K
  K -->|600 ms sostenidos| L
  X -->|sin consenso| IA{¿Restauración experimental con IA activada?}
  IA -->|no| R
  IA -->|sí| Z[Lector directo CTC 1D sobre bandas de filas: redes B y D, beam Code128 y acuerdo]
  Z -->|mismo texto en 2 cuadros| L
  Z -->|sin acuerdo| R
```

El semáforo de foco depende solo de la imagen del marco y se actualiza en cada vuelta;
no espera a que el decodificador entregue un candidato ni a que el restaurador termine.

Cuando la binarización normal no alcanza un consenso y la restauración experimental con
IA está activada, el lector llama al módulo `LectorCTC` descrito en
[restauracion-barras.md](restauracion-barras.md): dos redes CTC 1D leen el perfil crudo
de cada banda, cada una decodifica con beam restringido a Code128B y checksum, y se
acepta el texto común o el del mayor puntaje si supera el umbral calibrado en
validación. Si la restauración está desactivada en **Configuración de cámara**, el
lector no solicita `modelo_lector_ctc_b*.json/.bin` ni `modelo_lector_ctc_d*.json/.bin`,
no ejecuta las redes y no acumula cuentas ni consenso; el lector Code128, las pasadas de
imagen y `mejorarCuadroGris` siguen disponibles. Ese respaldo trabaja sobre el mismo
cuadro gris, reduce el ancho a `640` px si hace falta, extrae perfiles por bandas de
filas alineadas y solo entrega un texto cuando el mismo candidato aparece en dos cuadros
distintos. Se ejecuta cada `400 ms` (`INTERVALO_RESTAURACION_MS`) y no cambia la lectura
normal de QR ni de los visores. La cadena anterior de U-Net 32 (`modelo_restauracion*`)
no se carga en la ruta nueva y queda conservada para la bandera de reversión de una
release.

Cada vuelta de `detectar()` dura lo que una pasada de la lista interna: las pasadas se
turnan para repartir el costo y cubrir recortes, enfoques, ampliaciones y orientaciones.
Cuando ya hay un candidato, las vueltas siguientes lo confirman sin recorrer la lista
completa.

Los tres visores de portería (`#reader` en `/guarda`, `#reader-guia` y `#reader-pkg`
en `/guarda/paquetes`) usan el mismo motor de cámara y el mismo bucle
`crearBucleLectorBarras()` de `porteria.js`: resolución ideal `1920×1080`, cámara elegida
con respaldo automático, controles continuos de enfoque/exposición/balance de blancos,
zoom nativo o digital, lector `EscaneoBarras` con `BarcodeDetector` cuando existe y el
semáforo de foco que se describe abajo. Si `BarcodeDetector` no soporta `qr_code`,
`#reader` y `#reader-pkg` usan `html5-qrcode` como respaldo para QR y el bucle procesa
códigos de barras y el semáforo sobre el mismo `<video>`; `#reader-guia` conserva el
camino directo sin `html5-qrcode`.

## Qué ve el guardia

El video se muestra dentro de `.camara-contenedor`. Sobre él se dibuja el **recuadro de
guía** (`--marco-guia-x: 6 %`, `--marco-guia-y: 22 %` en `app/static/style.css`), con una
máscara tenue fuera del recuadro para señalar la zona de lectura. El mismo recuadro y el
mismo semáforo aparecen en los tres visores de cámara, no solo en el de guías. Si la
restauración experimental con IA está desactivada, arriba de la página aparece la línea
`#estado-restauracion` —«Restauración experimental con IA desactivada: el lector usa solo
procesamiento de imágenes.»—; el flujo de escaneo no cambia. El semáforo de foco se
ancla **encima del recuadro** para no tapar el código y combina color, texto y forma;
el recuadro del visor también cambia de estilo:

| Estado | Texto | Señal visual | Qué significa |
|---|---|---|---|
| **Rojo** | «Apunta al código» | Fondo `#b71c1c`, texto blanco y punto hueco; marco blanco de 2 px | No hay un código reconocible en el marco, o la imagen no tiene contraste suficiente. |
| **Amarillo** | «Sostén, acerca o aleja» | Fondo `#f9a825`, texto `#111111`, punto cuadrado oscuro; marco ámbar discontinuo de 3 px | Hay barras de código en el marco, pero se ven borrosas o movidas: falta nitidez o la etiqueta no está quieta. |
| **Verde** | «Mantén quieto» | Fondo `#1b5e20`, texto blanco, punto blanco con pulso; marco verde de 3 px | El código está enfocado y estable; el guardia sostiene la etiqueta mientras se cumplen los `600 ms` de confirmación. |

El semáforo no depende de una lectura previa: el verde aparece en cuanto la imagen del
marco tiene barras nítidas, aunque el decodificador todavía no haya entregado el código. Los
cambios de estado exigen dos vueltas consecutivas (`150 ms` por vuelta) con el mismo
objetivo, salvo cerrar la compuerta (sin código o sin contraste), que devuelve a rojo en
la misma vuelta:

```mermaid
stateDiagram-v2
  [*] --> Rojo
  Rojo --> Verde: 2 vueltas con S >= 2,0 y compuerta
  Rojo --> Amarillo: 2 vueltas con 0,8 <= S < 2,0
  Verde --> Amarillo: 2 vueltas con 0,6 <= S < 1,4
  Verde --> Rojo: compuerta fallida (inmediato) o 2 vueltas con S < 0,6
  Amarillo --> Verde: 2 vueltas con S >= 2,0
  Amarillo --> Rojo: compuerta fallida (inmediato) o 2 vueltas con S < 0,6
```

El pulso del punto verde y las transiciones se desactivan con
`prefers-reduced-motion: reduce`. Al leer el código, cerrar la cámara o detenerla, el
semáforo se oculta y el estado vuelve a rojo. El indicador mantiene `role="status"` y
`aria-live="polite"`; el texto cambia en cada estado para que el estado no dependa solo
del color.

### Proceso interno de decodificación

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

La ayuda bajo el visor pide poner el código dentro del recuadro y mantener la etiqueta
quieta. Si un código de barras o un QR no queda bien enfocado o no se lee al primer
intento, el guardia prueba distintos niveles de zoom y acerca o aleja el celular (o la
etiqueta) hasta que el código se vea nítido. La Brio 100 tiene foco fijo y no tiene zoom
nativo; el zoom digital de la app recorta el centro del cuadro y el lector usa ese mismo
recorte.
Si aun así no se lee, la guía se puede digitar y **Continuar** sigue disponible. La
cámara se detiene al leer y la tarjeta muestra **Registrar paquete** y **Entregar
paquete**; no se envía nada solo.

El recuadro y la máscara son la guía visual del recorte principal que analiza el lector.
El lector busca primero en ese marco y, si no encuentra una lectura con consenso, amplía
la búsqueda al cuadro completo.

## Captura, promedio y zonas de búsqueda

- **Canvas acotado**: el video se dibuja en un canvas cuyo lado mayor no supera `1920`
  píxeles. No se reduce un video vertical `1080×1920` a `960` de alto porque los módulos
  del código se perderían.
- **Zoom digital**: si el nivel digital es mayor que `1×`, el video se recorta al centro
 (`ancho / zoom × alto / zoom`) y se escala al canvas. El lector lee
  `data-zoom-nivel` de `.camara-contenedor`, lo valida contra `data-zoom-niveles` y usa el
  mismo recorte visible. El detalle está en [zoom-camara.md](zoom-camara.md).
- **Cuadro en gris**: se combinan los canales RGB con la luminancia usual
  (`0,30 R + 0,59 G + 0,11 B`) en un `Uint8Array`.
- **Promedio temporal**: se comparan bloques de `16×16` píxeles contra el cuadro anterior.
  Si la diferencia media es `≤ 3` y el zoom no cambió, se promedian hasta `8` cuadros
  consecutivos; mientras haya al menos `2`, se decodifica el promedio. Si la escena se
  mueve o cambia el zoom, el promedio se reinicia con el cuadro crudo. Así baja el ruido
  del sensor cuando el guardia sostiene la etiqueta quieta sin arrastrar movimiento.
- **Líneas candidatas**: se puntúan las filas (o columnas) con la suma de gradientes
  suavizados y acotados (`umbral 14`, `tope 64` por transición) y se eligen las `32` de
  mayor puntaje. El suavizado y el tope evitan que el ruido de una etiqueta lavada o una
  línea de texto ganen a las barras.
- **Orientaciones**: cada pasada lee filas de izquierda a derecha, filas en sentido
  inverso (código girado `180°`), columnas de arriba abajo o columnas en sentido inverso
  (código girado `90°`). Un código inclinado en el plano sigue funcionando en filas
  porque la inclinación escala los anchos de todos los tramos por el mismo factor.

## Preparación y lectura Code128

Para cada línea candidata y cada pasada:

1. **Enfoque suave opcional.** Se aplica un unsharp de caja en una dimensión:
   `píxel + 1,5 × (píxel − promedio_local)`, con radio `1` o `2`. Recupera bordes que la
   cámara de foco fijo dejó suaves sin cambiar el ancho relativo de las barras.
2. **Ampliación horizontal.** La pasada nativa usa la línea tal cual; las pasadas de
   respaldo la amplían `2×` o `4×` con interpolación bicúbica.
3. **Umbral adaptativo.** Un píxel es oscuro si queda por debajo de una fracción
   (`0.97`, `0.94`, `0.90` o `0.99`) de la media local. El radio de la ventana se deriva
   del largo de la línea (`largo / 200`) y se prueban multiplicadores de `0.33` a `12`
   (multiplicados por la ampliación). Los radios grandes actúan como umbral casi global
   cuando la etiqueta tiene luz despareja.
4. **Tramos subpíxel.** En vez de contar píxeles enteros, cada transición se ubica entre
   los centros de dos píxeles interpolando el margen contra el umbral local. Los anchos
   de barra y espacio quedan fraccionarios, lo que reduce el error de cuantización cuando
   el módulo mide pocos píxeles.
5. **Inicio, parada y checksum.** Se buscan los patrones de inicio Code128 A/B/C y el de
   parada con error normalizado menor o igual a `0.01`; la zona de silencio exige `10`
   módulos con `1,5 px` de tolerancia de redondeo. Para cada símbolo de seis tramos se
   guardan hasta dos candidatos (`error ≤ 0.025`, a menos de `0.002` del mejor) y una
   programación dinámica sobre el checksum módulo `103` elige la secuencia de menor costo.
   Se admiten hasta `128` símbolos para códigos que llevan un pase firmado completo.
6. **Texto aceptado.** El lector de guías valida con `guiaEscaneadaValida()`: normaliza
   como el campo de guía y acepta de `6` a `40` caracteres `A-Z`, `0-9` o guion para no
   aceptar lecturas parciales o ruido; si una etiqueta real es más corta, se digita. Los
   visores de pases y paquetes pasan un validador de texto imprimible
   (`textoLibreValido`, entre `6` y `400` caracteres imprimibles) porque el código puede ser el token
   firmado del QR o un código corto con timestamp; el servidor valida la firma o el
   código y su vigencia. El formato generado se explica en
   [codigos-generados.md](codigos-generados.md).

Cuando el navegador trae `BarcodeDetector`, se usa primero sobre el video crudo (solo con
zoom `1×`), luego sobre el canvas preparado y por último sobre el recorte del marco de
guía. Si el detector no lee, el lector Code128 propio sigue disponible. En los visores de
pases y paquetes el detector se instancia con los formatos lineales; el QR lo resuelve
`html5-qrcode` sobre el mismo video.

## Respaldo por lectura directa CTC 1D

El respaldo se activa cuando la búsqueda normal termina sin candidato y la página cargó
`lector_ctc.js` con los pesos `modelo_lector_ctc_b.{json,bin}` y
`modelo_lector_ctc_d.{json,bin}`. El flujo completo de extracción, inferencia,
entrenamiento, controles y límites está en [restauracion-barras.md](restauracion-barras.md).
La prueba del módulo está en `tests/test_lector_ctc.py`, la de la cadena histórica de
restauración en `tests/test_restauracion_barras.py`, el lector conserva sus pruebas de QR
y consenso en `tests/test_escaneo_barras.py`, y la restricción del formato a
administración y su valor por defecto están en `tests/test_codigos_generados.py`.

## Estabilización de imagen

La preferencia `vie_estabilizacion_imagen` (casilla **Estabilización por ráfaga** en
**Configuración de cámara**) está desactivada por defecto y es del dispositivo. El
módulo `app/static/js/estabilizacion_imagen.js` se carga en `base.html`; si falta, la
casilla queda deshabilitada y el lector conserva su camino actual.

Con el modo activo, cada intento de lectura captura una ráfaga de 3 cuadros separados por
un fotograma de vídeo (`requestVideoFrameCallback`; si no existe, sigue con el cuadro actual). El
módulo puntúa la nitidez de cada cuadro por gradiente, estima la traslación global con
una búsqueda gruesa por bloques y refinamiento por gradiente (Lucas–Kanade sobre pirámide
reducida), arma la fusión alineada ponderada por nitidez en la zona de lectura y usa la
fusión si su nitidez no baja del mejor cuadro; si no, usa el mejor cuadro. Si la espera
no entrega cuadros nuevos o el vídeo no está listo, sigue con el cuadro actual. El
método no corrige rotación, escala ni desenfoque severo dentro de un cuadro; para eso
sigue el respaldo de restauración 1D y las pasadas de zoom.

`EscaneoBarras` usa el cuadro estabilizado para el semáforo de foco, el escaneo Code128,
el respaldo de restauración y el canvas que lee `BarcodeDetector` (incluido QR). En el
respaldo QR con `html5-qrcode` (`porteria.js`), `jsQR` decodifica ese canvas cuando no hay
`BarcodeDetector` de QR, como máximo una vez cada `300 ms`. La cámara de documentos (`identificacion.js`) captura su propia
ráfaga con el mismo módulo antes de `jsQR`, `BarcodeDetector` (PDF417) y ZXing. El modo
es independiente de `vie_restauracion_ia`: funciona con la restauración apagada o
encendida; si está encendida, la restauración se aplica al cuadro ya estabilizado.

El banco reproducible `scripts/restauracion/bench_estabilizacion.js` (756 ráfagas
sintéticas Code128 de 3 cuadros a 30 fps, módulos `1,6–2,4 px`, amplitud `2–6 px`,
exposición `8–24 ms`, consenso de ≥2 filas de 5) da lectura exacta del `54,2 %` con un
cuadro crudo, `75,9 %` con el mejor cuadro de la ráfaga y `76,2 %` con el selector
alineado (la fusión solo se elige si supera en 2 % la nitidez del mejor cuadro); las
fusiones alineadas solas quedan en `61,9–70,4 %`, el promedio sin alinear en `6,1 %` y
la acumulación de Fourier 1D en `5,6 %`. La gráfica está en
`docs/evidencia/estabilizacion-imagen-2026-12-26.png`; la bitácora en
`docs/experimentos-restauracion.md` (E27). El costo del modo es una pausa de hasta ~70 ms
por intento por los cuadros extra y el registro/fusión; es opt-in y no se activa por
defecto.

Interfaz del módulo:

```js
window.EstabilizacionImagen.estabilizacionActiva(); // boolean
window.EstabilizacionImagen.guardarEstabilizacion(true); // persisted in localStorage
window.EstabilizacionImagen.grisDeRgba(datosRgba, destinoGris, total);
window.EstabilizacionImagen.evaluarNitidez(cuadro, ancho, alto, { roi, paso });
window.EstabilizacionImagen.estabilizarRafaga(cuadros, ancho, alto, {
  roi,                  // {x0, y0, x1, y1} en píxeles; por defecto, cuadro completo
  paso,                 // paso de muestreo de nitidez; por defecto, según el tamaño
  maxCuadros,           // tope de cuadros usados; por defecto, 4
  radio,                // radio de búsqueda del registro; por defecto, 3 % del lado mayor
  maxDesplazamiento,    // rechazo de desplazamientos mayores; por defecto, 25 % del lado
  sinAlineacion,        // true = solo elige el mejor cuadro, sin registrar ni fusionar
});
// { cuadro, indice, indiceNitido, metodo: "nitido" | "fusion" | "unico",
//   puntajes, desplazamientos, nitidez, nitidezFusion } (nitidezFusion null si
//   no se probó la fusión)
window.EstabilizacionImagen.siguienteFotograma(video, { timeoutMs });
// Resuelve true al llegar un fotograma nuevo por requestVideoFrameCallback;
// false si la API no existe o vence timeoutMs (no añade espera artificial).
```

`crearLector` acepta opcionalmente `decodificarQr` (usado por `porteria.js` en el
respaldo `html5-qrcode`); `diagnostico()` expone `estabilizacion`, `rafagas`,
`cuadrosRafaga`, `rafagaElegida` y `rafagaMetodo` además de sus campos anteriores.

## Confirmación y verificación

Un texto solo se entrega si hay evidencia suficiente:

- En una pasada, cada fila o columna vota una vez por texto. El ganador necesita al menos
  **dos filas o columnas distintas** con el mismo texto y más votos que cualquier otro;
  un empate se descarta.
- Una lectura en **una sola fila** —por ejemplo, una foto con una arruga que corta las
  barras en casi toda la altura— se acepta solo si la misma fila también la lee una
  configuración vecina: otro radio (`±2` píxeles en la línea procesada) o factor
  (`±0.01`). Un falso positivo aislado no sobrevive a ese segundo umbral.
- El candidato debe sostenerse `600 ms` (`ESTABILIDAD_CANDIDATO_MS`). La cuenta empieza
  con la primera lectura con consenso, se conserva mientras las vueltas siguientes lo
  confirmen y se reinicia si el texto cambia. La vigencia interna es de `2 s`: un cuadro
  ruidoso no borra el candidato, pero si no vuelve a confirmarse se descarta.
- El semáforo de foco se calcula con `medirFoco(gris, ancho, alto, memoria)` sobre el
  cuadro crudo (no el promedio temporal, para reaccionar al desenfoque) y el ROI del
  marco (`x: 6 %`, `y: 22 %`, ancho `88 %`, alto `56 %`). El
  cuadro se normaliza a `640` px de ancho para que los umbrales no dependan de la
  resolución de la cámara. En el ROI se calcula:
  - `R`: contraste robusto `P95 - P5` de los píxeles grises.
  - `T = max(2,5; 0,03 · R)`: umbral de transición horizontal.
  - `F`: percentil 75 de las transiciones de signo por fila con `|gx| > T`.
  - `C`: fracción de columnas con una racha vertical de al menos `40` filas del mismo
    signo con `|gx| > 2,5`.
  - `G`: gradiente horizontal medio `|gx|` en los píxeles de esas rachas.
  La compuerta exige `R ≥ 25` y `C ≥ 0,18`; con ella se obtiene
  `S = F · G / max(R, 1)`. `S ≥ 2,0` es verde, `0,8 ≤ S < 2,0` es amarillo y el resto
  (o una compuerta fallida) es rojo. Verde se sostiene con `S ≥ 1,4` y amarillo con
  `S ≥ 0,6`; cada cambio exige `2` vueltas consecutivas, salvo cerrar la compuerta
  (sin código o sin contraste), que devuelve a rojo en la misma vuelta.
- Las compuertas de cobertura vertical y contraste descartan texto, ruido, paño plano y
  código fuera del marco. Un código demasiado pequeño, inclinado o con barras muy
  borrosas puede quedarse en amarillo o rojo aunque el restaurador 1D logre leerlo; el
  semáforo es una señal de foco, no una prueba de que exista una lectura.
- `calidadCode128(costo, símbolos)` y `calidadResiduo(resid)` siguen disponibles para
  ordenar candidatos y para la entrega del restaurador, pero no iluminan el semáforo.
  `calidadCode128` normaliza el costo con `1 - (costo / (símbolos + 1)) / 0.025` y
  `calidadResiduo` lleva el umbral fuerte `0,048` a `0,5`, el objetivo `0,04` a `1` y el
  aceptable `0,075` a `0`.

Estas reglas evitan entregar una guía falsa por un patrón que el azar o el desenfoque
hicieron pasar el checksum. En el banco de pruebas descrito abajo, la línea base de
`main` entregaba `4` lecturas falsas en `25` fotogramas; con consenso, verificación y
lectura subpíxel el resultado es `0` falsas en `25` (`23` leídas correctamente).

## Cámara

Al abrir cualquiera de los tres visores de portería se piden `1920×1080` como resolución
ideal y se respeta la cámara elegida en **Configuración de cámara**; si esa cámara ya no
está disponible, se usa la automática y se muestra el aviso correspondiente. Después de
abrir el stream, si la pista expone `focusMode`, `exposureMode` o `whiteBalanceMode` en
`getCapabilities()`, se aplican en modo `continuous` con `applyConstraints`; si la pista
no los expone o los rechaza, la cámara sigue funcionando igual. La Brio 100 no expone
enfoque continuo porque su lente es de foco fijo; por eso la interfaz pide ajustar la
distancia cuando el código se ve borroso.

## Interfaz del módulo

```js
const lector = window.EscaneoBarras.crearLector({
  video,                 // <video> en reproducción
  detector,              // BarcodeDetector opcional
  maxLado: 1920,         // lado mayor máximo del canvas
  validarTexto: null,    // null = filtro de guía; función = texto libre (pases)
});
const resultado = await lector.detectar();
// {valor, ejecutado, error, motivo, estadoFoco, enfoque, calidad, estable}
const diagnostico = lector.diagnostico();
lector.liberar();
```

- `detector` es opcional. Si el navegador no trae `BarcodeDetector`, la cámara se abre
  igual y el lector propio busca Code128; si existe, se usa primero para leer el cuadro
  crudo (y otros formatos como QR o EAN-13).
- `realceFilas` es opcional y vale `true` por defecto; con zoom digital mayor que `1×`
  activa el realce 1D de filas descrito arriba. Solo se desactiva en pruebas comparativas;
  no controla el filtro visual del `<video>` (eso lo hace `data-zoom-mejora` en
  `porteria.js`).

- La restauración experimental se controla con la preferencia del dispositivo
  `vie_restauracion_ia` (`"1"` activada; `"0"` o ausente desactivada). El lector lee la
  preferencia en cada intento de respaldo; si está desactivada devuelve sin leer ni
  cargar modelos y vacía las cuentas y observaciones de restauración. Las funciones
  `RestauracionBarras.cargarModelo()` y `cargarModelos()` también devuelven `null` sin
  hacer `fetch` cuando la preferencia está desactivada.
- `detectar()` no lanza hacia el llamador. Devuelve `motivo` `lectura`, `sin-lectura`,
  `ocupado`, `cancelado`, `video-no-listo` o `error`. `estadoFoco` es `"rojo"`,
  `"amarillo"` o `"verde"` según el semáforo de foco de la imagen; `enfoque` es el
  puntaje `S` de la vuelta (`0` si la compuerta falla). `calidad` es la calidad del
  decodificador o del restaurador cuando se entrega una lectura y `estable` es la
  estabilidad del cuadro actual. La página pinta el indicador y el marco con
  `estadoFoco`. Si una detección en curso no terminó, las llamadas siguientes devuelven
  `{valor: null, ejecutado: false, error: null, motivo: "ocupado", estadoFoco: "rojo",
  enfoque: 0, calidad: 0}`.
- `diagnostico()` expone `ancho`, `alto`, `canvasListo`, `ocupado`, `ultimoError`,
  `intentos`, `aciertos`, `llamadasOmitidas`, `candidato`, `enfoque`,
  `estadoIndicador` (`"rojo"`, `"amarillo"` o `"verde"`) y `cuadrosPromediados`.
- `liberar()` incrementa un contador de generación, suelta canvas, buffers y candidato, y
  cancela una lectura que esté esperando a `BarcodeDetector`.
- `window.EscaneoBarras.utilidades` expone `decodificarCode128(fila, opciones)`,
  `buscarCode128EnFila(...)`, `primerCodigo(resultados)`, `textoLibreValido(texto)`,
  `calidadCode128(costo, simbolos)`, `calidadResiduo(resid)`,
  `medirFoco(gris, ancho, alto, memoria)`, `clasificarFoco(puntaje, puerta)` y
  `parametrosFoco`. `decodificarCode128` acepta opciones `radio`, `factor`, `ampliar`,
  `subpixel` y `validarTexto`.

## Límites

- El lector Code128 propio cubre **Code128** (modos A, B y C). QR, EAN-13 y los demás
  formatos dependen de `BarcodeDetector` en el lector propio o de `html5-qrcode` en los
  visores de pases y entregas; el visor de guías lee QR cuando el navegador trae
  `BarcodeDetector`.
- Un código muy desenfocado, con movimiento fuerte o con barras destruidas puede no
  leerse en una pasada; si al mover la etiqueta se ve más nítido, conviene darle una
  segunda oportunidad, probando antes otros niveles de zoom y otras distancias del
  celular o la etiqueta, o digitar la guía. En el banco sintético fallan dos casos extremos:
  desenfoque de `2,6 px` sobre un módulo de `4,1 px` y barrido horizontal de `9 px`; en
  ambos la etiqueta conserva su tamaño pero el patrón de barras ya no se distingue.
- El lector de guías acepta textos que, normalizados como el campo de guía, quedan entre
  `6` y `40` caracteres `A-Z`, `0-9` o guion; el campo manual y el servidor admiten desde
  `1` carácter. Los visores de pases y entregas aceptan texto imprimible de `6` a `400`
  caracteres. Un QR o código de barras con otro contenido no se escribe en el campo de guía.
- Un código de barras de pase firmado ocupa muchas más barras que una guía (`~70`
  caracteres); necesita que el módulo mida al menos ~`2 px` en el cuadro. Si se ve muy
  pequeño o borroso, el modo QR es más tolerante.
- El semáforo exige rachas verticales de al menos `40` filas en el ROI normalizado a
  `640` px de ancho (con 16:9 el ROI mide unos `202` px de alto, así que `40` filas son
  cerca del `20 %` de su altura). Un código muy lejano, muy inclinado o con barras de altura menor
  puede quedar en rojo o amarillo aunque el decodificador logre leerlo con ayuda del
  restaurador; en las muestras reales del dataset la calibración deja 9 verdes, 2
  amarillos y 11 rojos. El umbral es conservador y evita que texto o ruido enciendan el
  verde.

## Verificación

```powershell
.venv\Scripts\python -m pytest tests/test_lector_usb.py tests/test_escaneo_barras.py tests/test_restauracion_barras.py tests/test_codigos_generados.py tests/test_configuracion_camara.py tests/test_sintaxis_js.py
node --check app/static/js/lector_usb.js app/static/js/escaneo_barras.js app/static/js/restauracion_barras.js
```

`tests/test_escaneo_barras.py` decodifica una fila Code128 sintética, rechaza un código
truncado y otro sin zona de silencio, comprueba las dos capturas históricas de
`JTC000282490061`, los fotogramas sintéticos del caso de webcam (`48751783997` y
`JTC000282490061`) y el código de barras de un token de pase con texto libre. También
verifica la espera de `600 ms`, los tres estados del semáforo de foco, la histéresis de
dos vueltas, la clasificación de muestras reales con desenfoque creciente y sin código,
que el verde aparezca sin lectura previa y en fotogramas de webcam, la conservación de
resolución, el promedio de cuadros estables, la cancelación con `liberar()` y que los
visores acepten QR y códigos de barras sin selector de modo. El formato generado por
usuario se prueba en `tests/test_codigos_generados.py`.

La QA del lector USB, el diseño previo y las capturas de 390 y 1100 px están en
[`docs/qa/lector-usb-202/`](qa/lector-usb-202/README.md). La QA real en Chromium de la
cámara, las condiciones medidas en el video de la Brio 100 y las capturas están en
[`docs/qa/escaneo-webcam-167/`](qa/escaneo-webcam-167/README.md). La simulación
y las capturas del semáforo de foco están en
[`docs/qa/indicador-foco-186/`](qa/indicador-foco-186/README.md). Las comprobaciones
anteriores del indicador (calidad de lectura y versión roja/verde) se conservan en
[`docs/qa/indicador-foco-172/`](qa/indicador-foco-172/README.md) y
[`docs/qa/indicador-159/`](qa/indicador-159/README.md).
