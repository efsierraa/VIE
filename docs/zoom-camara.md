# Zoom de cámara en los escáneres

En portería, los códigos de barras pequeños —etiquetas de paquete impresas en tamaño
reducido o con poco contraste— pueden quedar fuera de foco con el lente ancho de la
cámara trasera o de una webcam. El zoom de cámara permite acercar el encuadre desde la
app, sin acercar físicamente el teléfono ni la etiqueta.

La app usa dos mecanismos:

- **Zoom nativo**: se aplica sobre la pista de video (`MediaStreamTrack`) mediante
  `applyConstraints({advanced: [{zoom}]})`. El `<video>` y el detector reciben el encuadre
  ampliado desde la cámara.
- **Zoom digital**: cuando la pista no expone un rango de zoom utilizable, la app recorta
  el centro del cuadro y lo escala. En el escáner de guías el recorte se aplica antes de
  decodificar; los demás visores amplían la vista del video.

No agrega dependencias ni requiere configuración.

## Visores

Tres visores de cámara comparten el mismo control:

| Pantalla | Visor | Qué lee según **Tipo de código** | Implementación | Cierre |
|---|---|---|---|---|
| `/guarda` | `#reader` | QR, código de barras o ambos | `html5-qrcode` y/o `EscaneoBarras` según el modo; ver [configuracion-camara.md](configuracion-camara.md) | `cerrarEscaner()` con `#reader` |
| `/guarda/paquetes` | `#reader-guia` | Guía por código de barras, QR o ambos | `BarcodeDetector` + lector Code128 propio; `html5-qrcode` en los modos que incluyen QR | `detenerCamaraGuia()` |
| `/guarda/paquetes` | `#reader-pkg` | QR, código de barras o ambos | `html5-qrcode` y/o `EscaneoBarras` según el modo | `cerrarEscaner()` con `#reader-pkg` |

Cada `.camara-contenedor` recibe la píldora mediante el macro Jinja
`app/templates/_zoom_camara.html`. El marcado nace oculto (`hidden` y clase `.hidden`) y
con los botones deshabilitados, de modo que no es enfocable ni visible mientras no haya
una cámara activa. El botón `✕` de cada visor sigue siendo el `.cerrar-camara` de siempre.

## Cómo funciona

### Cuándo aparece

Al abrir una cámara, `activarZoomCamara()` decide el modo:

1. Si la pista del `<video>` expone `getCapabilities()` y `applyConstraints()`, y
   `getCapabilities().zoom` es un objeto con `max` numérico finito mayor que el nivel base,
   y se pueden formar al menos dos niveles distintos, se usa **zoom nativo**.
2. En cualquier otro caso con `<video>` disponible se usa **zoom digital** con los niveles
   `1×`, `1,5×`, `2×` y `3×`.

La **pista** es el `MediaStreamTrack` que entrega `video.srcObject.getVideoTracks()[0]`,
venga de `html5-qrcode` o de la cámara de guía. Si no hay pista, o si la pista no reporta
zoom (escritorio, navegadores sin soporte, cámara sin esa capacidad), se activa el modo
digital en lugar de ocultar el control.

El **nivel base** nativo no se asume `1×`: es `getSettings().zoom` si es un número finito;
si no, `capabilities.zoom.min`; si tampoco existe, `1`.

Los **niveles nativos** se construyen desde el base: `base`, `base * 2`, `base * 3` y
`base * 4` filtrando los que superan `max`. Si la cámara informa `step`, los valores se
alinean a ese paso; sin `step`, se redondean de forma estable. Si no hay un segundo nivel
y `max > base`, se agrega `max` como segundo nivel. Los niveles se deduplican y ordenan.
La etiqueta muestra el nivel actual con `×`: los enteros sin decimales (`2×`) y los no
enteros con coma (`1,5×`, hasta dos decimales).

### Estado en el DOM

El control usa `data-*` para que el estado sea visible y comprobable:

- En la píldora: `data-modo` (`nativo` o `digital`), `data-niveles` (lista JSON),
  `data-indice`, `data-aplicando`, `data-error` y `data-sesion`.
- En `.camara-contenedor`: `data-zoom-modo`, `data-zoom-nivel`, `data-zoom-niveles` (lista
  de niveles permitidos que publica `porteria.js`) y la variable CSS `--zoom-digital` que
  escala el video de la vista.
- El lector de guías lee `data-zoom-nivel` de la caja, lo valida contra
  `data-zoom-niveles` y solo recorta si pertenece a esa lista.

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
   lector busca primero en el marco de guía y luego en el cuadro completo de ese mismo
   recorte; las pasadas amplían la línea `1×`, `2×` o `4×` y escalan los radios de
   binarización con la ampliación y con el largo de la línea. El marco de guía y el
   indicador se dibujan sobre el visor ya recortado, con el mismo centro. En el modo
   **Código de barras y QR** del visor de guías, el bucle de `EscaneoBarras` lee
   `data-zoom-nivel` de la caja y recorta el mismo centro que muestra el `<video>` de
   `html5-qrcode`.

Cuando hay `BarcodeDetector`, con zoom digital se ejecuta sobre el canvas ya recortado, no
sobre el video crudo. En los visores que usan `html5-qrcode` (`#reader` y `#reader-pkg`)
el zoom digital amplía la vista del video; el lector de esa librería sigue analizando el
cuadro completo, por lo que el QR debe permanecer dentro del encuadre visible.

Los niveles digitales son `1×`, `1,5×`, `2×` y `3×`; el primero no recorta ni escala.
`3×` es el máximo y recorta al tercio central, así que el código debe quedar centrado y
con su zona de silencio dentro de ese tercio: una etiqueta cuyas barras ocupan más de un
tercio del encuadre se corta en los bordes, y el lector exige 10 módulos de silencio a
cada lado. El detalle de QA está en [docs/qa/zoom-digital-162/README.md](qa/zoom-digital-162/README.md).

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
`data-zoom-modo`, `data-zoom-nivel`, `data-zoom-niveles` y `--zoom-digital`, se restablece
la etiqueta a `1×`, se limpia el estado `Sin zoom` y se deshabilitan los botones. Si una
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
- **Digital**: la píldora está visible con niveles `1×`, `1,5×`, `2×` y `3×`; el video y el
  lector de guías comparten el recorte central.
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
- `app/static/js/porteria.js`: controlador compartido (`activarZoomCamara`,
  `ocultarZoomCamara`, niveles nativos y digitales, estado `data-*`, gestos y cableado).
- `app/static/js/escaneo_barras.js`: recorte central del cuadro para zoom digital y
  detección sobre el canvas recortado.
- `app/static/js/guarda_ingresos.js` y `app/static/js/guarda_paquetes.js`: llamadas a
  `activarZoomCamara()` al abrir cada cámara y a `ocultarZoomCamara()` al cerrar la guía.
- `app/static/style.css`: píldora `.zoom-camara`, botones `.zoom-btn`, valor `.zoom-valor`,
  estado `.zoom-estado`, recorte `.reader` y transformación de la vista digital.

La verificación del zoom nativo está en
[docs/qa/zoom-camara-150/README.md](qa/zoom-camara-150/README.md). La verificación del
zoom digital, con imágenes de ensayo y navegador simulado, está en
[docs/qa/zoom-digital-162/README.md](qa/zoom-digital-162/README.md). La lectura de
`JTC000282490061` con el lector actual en los niveles `1×`, `1,5×`, `2×` y `3×` se midió
en [`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
