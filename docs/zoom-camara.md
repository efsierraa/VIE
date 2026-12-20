# Zoom de cámara en los escáneres

En portería, los códigos de barras pequeños —etiquetas de paquete impresas en tamaño
reducido o con poco contraste— pueden quedar fuera de foco con el lente ancho de la
cámara trasera o de una webcam. El zoom de cámara permite acercar el encuadre desde la
app, sin acercar físicamente el teléfono ni la etiqueta, hasta `10×` respecto del nivel
base. En la cámara web de escritorio, que normalmente no expone zoom nativo, se activa el
zoom digital con todos los niveles hasta `10×`; al acercar se aplica un realce de imagen
para que el encuadre ampliado conserve nitidez.

La app usa dos mecanismos:

- **Zoom nativo**: se aplica sobre la pista de video (`MediaStreamTrack`) mediante
  `applyConstraints({advanced: [{zoom}]})`. El `<video>` y el detector reciben el encuadre
  ampliado desde la cámara.
- **Zoom digital**: cuando la pista no expone un rango de zoom utilizable, la app recorta
  el centro del cuadro y lo escala. En el escáner de guías el recorte se aplica antes de
  decodificar; los demás visores amplían la vista del video.

No agrega dependencias ni requiere configuración.

Si un código de barras o un QR no queda bien enfocado o no se lee al primer intento,
prueba distintos niveles de zoom y aleja o acerca el celular (o la etiqueta). La nitidez
cambia con la distancia y el nivel de zoom; no conviene quedarse en el primer nivel ni
en la primera distancia. Como el zoom digital solo amplía los píxeles disponibles, si
el código se ve borroso a un nivel alto, baja el zoom o acerca la etiqueta; si el
recorte corta las barras o su zona de silencio, centra el código o baja el zoom.

## Visores

Tres visores de cámara comparten el mismo control:

| Pantalla | Visor | Qué lee | Implementación | Cierre |
|---|---|---|---|---|
| `/guarda` | `#reader` | QR y códigos de barras | Camino directo con `BarcodeDetector` (QR + barras) + `EscaneoBarras`; respaldo `html5-qrcode` + `EscaneoBarras` si no hay QR nativo | `cerrarEscaner()` con `#reader` |
| `/guarda/paquetes` | `#reader-guia` | Guía por código de barras (y QR si el navegador trae `BarcodeDetector`) | Camino directo + `EscaneoBarras` (sin `html5-qrcode`) | `detenerCamaraGuia()` |
| `/guarda/paquetes` | `#reader-pkg` | QR y códigos de barras | Camino directo con `BarcodeDetector` (QR + barras) + `EscaneoBarras`; respaldo `html5-qrcode` + `EscaneoBarras` si no hay QR nativo | `cerrarEscaner()` con `#reader-pkg` |
| `/guarda`, `/guarda/paquetes`, `/residente`, `/admin/historial` | `[data-id-camara] .reader` | QR y PDF417 de documentos | `BarcodeDetector` con `qr_code`/`pdf417` o ZXing (`Html5Qrcode.scanFileV2`) sobre el cuadro recortado | `detenerCamara()` de `identificacion.js` |

Cada `.camara-contenedor` recibe la píldora mediante el macro Jinja
`app/templates/_zoom_camara.html` (o el DOM que crea `identificacion.js` dentro de su
`.camara-contenedor`). El marcado nace oculto (`hidden` y clase `.hidden`) y con los
botones deshabilitados, de modo que no es enfocable ni visible mientras no haya una
cámara activa. El botón `✕` de cada visor sigue siendo el `.cerrar-camara` de siempre.

## Cómo funciona

### Cuándo aparece

Al abrir una cámara, `activarZoomCamara()` decide el modo:

1. Si la pista del `<video>` expone `getCapabilities()` y `applyConstraints()`, y
   `getCapabilities().zoom` es un objeto con `max` numérico finito mayor que el nivel base,
   y se pueden formar al menos dos niveles distintos, se usa **zoom nativo**.
2. En cualquier otro caso con `<video>` disponible se usa **zoom digital** con los niveles
   `1×`, `1,5×`, `2×`, `3×`, `4×`, `5×`, `6×`, `7×`, `8×`, `9×` y `10×`.

La **pista** es el `MediaStreamTrack` que entrega `video.srcObject.getVideoTracks()[0]`,
venga del camino directo o de `html5-qrcode`. Si no hay pista, o si la pista no reporta
zoom (escritorio, navegadores sin soporte, cámara sin esa capacidad), se activa el modo
digital en lugar de ocultar el control.

El **nivel base** nativo no se asume `1×`: es `getSettings().zoom` si es un número finito;
si no, `capabilities.zoom.min`; si tampoco existe, `1`.

Los **niveles nativos** se construyen desde el base con los multiplicadores `1,5`, `2`,
`3`, `4`, `5`, `6`, `7`, `8`, `9` y `10`, descartando los que superan `max` o `base × 10`.
Si la cámara informa `step`, los valores se alinean a ese paso; sin `step`, se redondean
de forma estable. Si no hay un segundo nivel, se agrega el mayor valor alineado al paso
que supere el base y no exceda `max` ni `base × 10`. Si con `step` no existe ninguno y
`max` no quedó recortado por `base × 10`, se conserva `max` informado por la cámara como
respaldo (la pista puede redondearlo o rechazarlo con `ErrorZoom`). Si el tope artificial
`base × 10` no deja ningún nivel alineado por encima del base, no se inventa un valor
fuera de la retícula: se usa el zoom digital hasta `10×`. Los niveles se deduplican y
ordenan. La etiqueta muestra el nivel actual con `×`: los enteros sin
decimales (`2×`) y los no enteros con coma (`1,5×`, hasta dos decimales).

### Estado en el DOM

El control usa `data-*` para que el estado sea visible y comprobable:

- En la píldora: `data-modo` (`nativo` o `digital`), `data-niveles` (lista JSON),
  `data-indice`, `data-aplicando`, `data-error` y `data-sesion`.
- En `.camara-contenedor`: `data-zoom-modo`, `data-zoom-nivel`, `data-zoom-niveles` (lista
  de niveles permitidos que publica `porteria.js`), `data-zoom-mejora="1"` cuando el nivel
  vigente supera el base (y se elimina al volver al base) y la variable CSS
  `--zoom-digital` que escala el video de la vista.
- El lector de cámara compartido lee `data-zoom-nivel` de la caja, lo valida contra
  `data-zoom-niveles` y solo recorta si pertenece a esa lista. El atributo
  `data-zoom-mejora` controla el realce visual del `<video>` y no altera el recorte.

### Cambiar de nivel

Los botones `−` y `+` mueven el índice un nivel abajo o arriba. El botón `−` se deshabilita
en el primer nivel y `+` en el último; en modo nativo ambos se deshabilitan mientras
`data-aplicando="1"` para evitar dos aplicaciones simultáneas.

#### Zoom nativo

Aplicar un nivel llama a:

```js
await track.applyConstraints({advanced: [{zoom: valor}]});
```

El índice y la etiqueta se actualizan solo si la promesa resuelve. Si `applyConstraints`
rechaza —o no resuelve en 3 segundos, lo que se trata igual—, el índice y la etiqueta
vuelven al nivel anterior, se registra el error con `console.error`, la píldora muestra
`Sin zoom` en una región `role="status"` con `aria-live="polite"`, ambos botones quedan
deshabilitados y la cámara sigue abierta: no se cierra el escáner ni se recarga la
página. Al cerrar la cámara y abrir una nueva, el control se reinicia en el índice 0 (el
nivel base de la pista nueva) y se limpia el error.

#### Zoom digital

Sin zoom nativo, el nivel se aplica de inmediato en tres lugares coordinados:

1. `.camara-contenedor[data-zoom-modo="digital"] video` se escala con
   `transform: scale(var(--zoom-digital))` y se recorta dentro del `.reader`
   (`overflow: hidden`), de modo que la vista muestra el centro ampliado sin desbordar.
2. En `app/static/js/escaneo_barras.js`, `capturarCuadro()` recorta el rectángulo central
   `ancho / zoom × alto / zoom` del video y lo dibuja escalado al canvas del lector. El
   lector añade radios de binarización proporcionales al zoom para los módulos más anchos.
   El marco de guía y el indicador se dibujan sobre el visor ya recortado; el área que
   decodifica el lector es la banda central de ese mismo visor, con el mismo centro.
3. Cuando `data-zoom-mejora="1"`, el `<video>` recibe el filtro CSS
   `contrast(1.08) brightness(1.03)`: es económico, se aplica solo a la vista acotada del
   visor y no agrega dependencias ni filtros SVG por cuadro. La nitidez de lectura la
   aporta el realce 1D del lector, no la vista. Al volver al nivel base se retira el
   atributo y el filtro desaparece.
4. En el lector de cámara, con zoom digital mayor que `1×` y la opción `realceFilas` activa
   (por defecto), `realzarFila()` aplica un unsharp 1D anti-halo sobre la fila en grises
   antes de binarizarla: mueve los bordes borrosos hacia su extremo local sin salirse del
   rango de los vecinos, de modo que no crea halos que crucen el umbral adaptativo.

   lector busca primero en el marco de guía y luego en el cuadro completo de ese mismo
   recorte; las pasadas amplían la línea `1×`, `2×` o `4×` y escalan los radios de
   binarización con la ampliación y con el largo de la línea. El marco de guía y el
   indicador se dibujan sobre el visor ya recortado, con el mismo centro. En los visores
   que combinan `html5-qrcode` con el bucle de `EscaneoBarras`, el bucle lee
   `data-zoom-nivel` de la caja y recorta el mismo centro que muestra el `<video>`.

Cuando hay `BarcodeDetector`, con zoom digital se ejecuta sobre el canvas ya recortado, no
sobre el video crudo. En el respaldo con `html5-qrcode` de `#reader` y `#reader-pkg`
(solo cuando el navegador no soporta QR nativo), el zoom digital amplía la vista del video;
el lector de esa librería sigue analizando el cuadro completo, por lo que el QR debe
permanecer dentro del encuadre visible.

Los niveles digitales son `1×`, `1,5×`, `2×`, `3×`, `4×`, `5×`, `6×`, `7×`, `8×`, `9×` y
`10×`; el primero no recorta ni escala. Con zoom `z` se conserva el `1/z` central del
cuadro: a `3×`, un tercio; a `10×`, una décima parte. El código debe quedar centrado y con
su zona de silencio dentro de ese recorte, porque una etiqueta cuyas barras superan el
ancho visible se corta en los bordes y el lector exige 10 módulos de silencio a cada lado.

El recorte no aumenta la resolución óptica de la cámara: amplía los píxeles disponibles.
Para que un Code128 se pueda leer, sus barras deben ocupar en el cuadro original al menos
unos dos píxeles por módulo; en una webcam de `1200×1600`, a `10×` el recorte central mide
`120×160` px, suficiente para un QR o para un código corto si la cámara entrega detalle,
pero no para una guía Code128 larga que ocupa la décima parte del encuadre. El realce de
contraste del visor y el realce 1D del lector mejoran los bordes de lo que sí está dentro
del recorte; si faltan píxeles, hay que bajar el zoom o acercar la etiqueta. Esta
comprobación está en [docs/experimentos-zoom.md](experimentos-zoom.md).

### Lecturas espurias con zoom alto

Al subir el zoom, los radios de binarización crecen y una imagen borrosa puede parecerse
a una secuencia Code128 con checksum válido por azar. Para que eso no entre como guía,
cuando hay zoom digital mayor que `1×` el lector valida la geometría de cada símbolo: cada
símbolo Code128 debe sumar `11` módulos y la parada `13`, con una desviación máxima de
`0.30` respecto del módulo estimado en el patrón de inicio (`desvioModulo()`). Una lectura
que no cumple esa consistencia se descarta aunque el checksum dé bien. En `1×` y con zoom
nativo la validación no se aplica, de modo que las lecturas históricas conservan su camino
anterior. Además, el lector mantiene la confirmación de `600 ms` y la repetición en filas o
cuadros que ya existían. La regresión de lectura y los casos de `4×` a `10×` están en
[docs/experimentos-zoom.md](experimentos-zoom.md).

El detalle de QA de la ampliación a `10×` está en
[docs/qa/zoom-webcam-10x/README.md](qa/zoom-webcam-10x/README.md); el QA histórico de la
primera versión digital de `3×` está en
[docs/qa/zoom-digital-162/README.md](qa/zoom-digital-162/README.md).

### Doble toque y doble clic

Un gesto en el visor alterna entre el nivel base (índice 0) y el siguiente (índice 1);
desde cualquier otro nivel vuelve al 0. En modo digital, desde `1×` pasa a `1,5×` y un
segundo gesto vuelve a `1×`. Se usa el mismo camino de aplicación y de error que los
botones.

- **Táctil**: dos eventos `pointerup` con `pointerType !== "mouse"` separados por 320 ms o
  menos y a 30 px o menos de distancia.
- **Ratón**: `dblclick`.
- Se ignora el gesto si el control está oculto, si `data-aplicando="1"`, si hay un error
  activo o si el `target` está dentro de `button`, `a`, `input`, `select`, `textarea`,
  `.zoom-camara` o `.cerrar-camara`.
- El doble toque táctil llama a `preventDefault()` en el segundo `pointerup` y marca una
  ventana breve para que el `dblclick` sintetizado por el navegador no aplique el zoom dos
  veces. La marca y el último toque se guardan en `data-*` del `.camara-contenedor`.

El visor (`.reader` y sus `<video>`) usa `touch-action: manipulation` para que el doble
toque no active el zoom de la página.

### Cierre y reinicio

El control se oculta y se limpia en los mismos puntos en que se cierra la cámara:

- `cerrarEscaner()` llama a `ocultarZoomCamara()` antes de detener el escáner o liberar el
  video, con el contenedor del visor o, si no llega, con el botón `✕` como respaldo. Cubre
  el botón `✕`, un acierto de escaneo, un error terminal, un fallo de arranque y el
  reemplazo del nodo `#reader`/`#reader-pkg` por su clon.
- `detenerCamaraGuia()` llama a `ocultarZoomCamara("#reader-guia")` antes de limpiar el
  `<video>` y detener las pistas. Cubre el botón `✕`, una guía detectada, el cambio de guía
  y `pagehide`.

Al ocultarse se eliminan los `data-*` dinámicos del control y del gesto, se restablecen
`data-zoom-modo`, `data-zoom-nivel`, `data-zoom-niveles`, `data-zoom-mejora` y
`--zoom-digital`, se restablece la etiqueta a `1×`, se limpia el estado `Sin zoom` y se
deshabilitan los botones. Si una
aplicación de zoom nativo estaba pendiente cuando la cámara se cerró o se reactivó, su
resultado tardío se descarta para no pisar el estado de la sesión nueva.

## Estados

```mermaid
stateDiagram-v2
    [*] --> Cerrada
    Cerrada --> Nativo: inicia cámara con zoom nativo utilizable
    Cerrada --> Digital: inicia cámara sin zoom nativo
    Nativo --> Nativo: +, − o doble gesto resuelven
    Nativo --> ErrorZoom: applyConstraints rechaza
    Digital --> Digital: +, − o doble gesto cambian el nivel
    Nativo --> Cerrada: cierre de cámara
    Digital --> Cerrada: cierre de cámara
    ErrorZoom --> Cerrada: cierre de cámara
```

- **Cerrada**: no hay cámara activa; el control está oculto y sin foco.
- **Nativo**: la píldora está visible con el nivel base; `−`, `+` y el doble gesto cambian
  el nivel mediante `applyConstraints`.
- **Digital**: la píldora está visible con niveles `1×`, `1,5×`, `2×`, `3×`, `4×`, `5×`,
  `6×`, `7×`, `8×`, `9×` y `10×`; el video y el lector de cámara comparten el recorte
  central y el realce se activa al superar `1×`.
- **ErrorZoom**: `applyConstraints` rechazó el último cambio nativo; el nivel anterior
  quedó restaurado y la píldora muestra `Sin zoom` con los botones deshabilitados hasta
  que se cierre la cámara.

## Soporte por navegador

No hay una lista fija de navegadores: la app decide con lo que reporta la pista. En
navegadores y dispositivos donde `MediaStreamTrack` no expone `zoom` —por ejemplo, en
escritorio y en iOS sin esa capacidad— se usa el zoom digital y la píldora aparece igual.
En Android/Chrome con cámara que soporte zoom nativo, se usa el zoom nativo. Si la pista
anuncia zoom pero `applyConstraints` falla (por ejemplo, porque la cámara lo rechaza o lo
retira), se aplica la degradación de **ErrorZoom**: se conserva el zoom anterior, se
muestra `Sin zoom` y la cámara sigue operativa. Si `getCapabilities()` lanza al
consultar la pista, se trata como una cámara sin zoom nativo y se usa el zoom digital.

## Dónde vive el código

- `app/templates/_zoom_camara.html`: macro de la píldora.
- `app/templates/guarda.html` y `app/templates/guarda_paquetes.html`: inserción del control
  en los tres `.camara-contenedor`.
- `app/static/js/zoom_camara.js`: controlador compartido (`activarZoomCamara`,
  `ocultarZoomCamara`, niveles nativos hasta `10×`, niveles digitales, estado `data-*`,
  gestos y cableado), cargado en `base.html` para todos los visores.
- `app/static/js/identificacion.js`: crea la píldora en la cámara de documentos, aplica
  sus controles de enfoque/exposición/balance y usa el recorte del zoom digital al
  decodificar QR/PDF417.
- `app/static/js/escaneo_barras.js`: recorte central del cuadro para zoom digital,
  `realzarFila()` sobre las filas con zoom, `desvioModulo()` para descartar lecturas
  espurias y detección sobre el canvas recortado.
- `app/static/js/guarda_ingresos.js` y `app/static/js/guarda_paquetes.js`: llamadas a
  `activarZoomCamara()` al abrir cada cámara y a `ocultarZoomCamara()` al cerrar la guía.
- `app/static/style.css`: píldora `.zoom-camara`, botones `.zoom-btn`, valor `.zoom-valor`,
  estado `.zoom-estado`, recorte `.reader`, transformación de la vista digital y filtro de
  contraste/brillo `[data-zoom-mejora="1"]`.

La verificación del zoom nativo está en
[docs/qa/zoom-camara-150/README.md](qa/zoom-camara-150/README.md). La verificación del
zoom digital hasta `10×`, con navegador simulado, está en
[docs/qa/zoom-webcam-10x/README.md](qa/zoom-webcam-10x/README.md). La bitácora de
experimentos, lecturas y límites está en [docs/experimentos-zoom.md](experimentos-zoom.md).
zoom digital, con imágenes de ensayo y navegador simulado, está en
[docs/qa/zoom-digital-162/README.md](qa/zoom-digital-162/README.md). La lectura de
`JTC000282490061` con el lector actual en los niveles `1×`, `1,5×`, `2×` y `3×` se midió
en [`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
