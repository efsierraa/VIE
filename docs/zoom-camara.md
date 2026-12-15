# Zoom de cámara en los escáneres

En portería, los códigos de barras pequeños —etiquetas de paquete impresas en tamaño
reducido o con poco contraste— pueden quedar fuera de foco con el lente ancho de la
cámara trasera. El zoom de cámara permite acercar el encuadre desde la app, sin acercar
físicamente el teléfono.

El zoom se aplica sobre la **pista de video** (`MediaStreamTrack`) de la cámara, no sobre
el CSS ni sobre la página: el `<video>` y el detector que lee de él reciben el encuadre
ampliado. No agrega dependencias ni requiere configuración.

## Visores

Tres visores de cámara comparten el mismo control:

| Pantalla | Visor | Qué lee | Implementación | Cierre |
|---|---|---|---|---|
| `/guarda` | `#reader` | QR de visitas y de paquetes | `html5-qrcode` en `app/static/js/guarda_ingresos.js` | `cerrarEscaner()` con `#reader` |
| `/guarda/paquetes` | `#reader-guia` | Código de barras de la guía (Code128, EAN, QR) | `BarcodeDetector` + lector Code128 propio en `app/static/js/escaneo_barras.js` desde `guarda_paquetes.js` | `detenerCamaraGuia()` |
| `/guarda/paquetes` | `#reader-pkg` | QR del paquete para entrega | `html5-qrcode` en `app/static/js/guarda_paquetes.js` | `cerrarEscaner()` con `#reader-pkg` |

Cada `.camara-contenedor` recibe la píldora mediante el macro Jinja
`app/templates/_zoom_camara.html`. El marcado nace oculto (`hidden` y clase `.hidden`) y
con los botones deshabilitados, de modo que no es enfocable ni visible mientras no haya
una cámara activa. El botón `✕` de cada visor sigue siendo el `.cerrar-camara` de siempre.

## Cómo funciona

### Cuándo aparece

El control se muestra solo si la pista del `<video>` del visor cumple todas estas
condiciones:

- Expone `getCapabilities()` y `applyConstraints()`.
- `getCapabilities().zoom` es un objeto con `max` numérico finito mayor que el nivel base.
- Se pueden formar al menos dos niveles distintos.

La **pista** es el `MediaStreamTrack` que entrega `video.srcObject.getVideoTracks()[0]`,
venga de `html5-qrcode` o de la cámara de guía. Si no hay pista, o si la pista no reporta
zoom (escritorio, navegadores sin soporte, cámara sin esa capacidad), el control queda
oculto sin mensaje visible y el escaneo sigue funcionando igual.

El **nivel base** no se asume `1×`: es `getSettings().zoom` si es un número finito; si no,
`capabilities.zoom.min`; si tampoco existe, `1`.

Los **niveles** se construyen desde el base: `base`, `base * 2`, `base * 3` y `base * 4`
filtrando los que superan `max`. Si la cámara informa `step`, los valores se alinean a
ese paso; sin `step`, se redondean de forma estable. Si no hay un segundo nivel y
`max > base`, se agrega `max` como segundo nivel. Los niveles se deduplican y ordenan; si
solo queda el base, el control no aparece. La etiqueta muestra el nivel actual con `×`:
los enteros sin decimales (`2×`) y los no enteros con coma (`1,5×`, hasta dos decimales).

### Cambiar de nivel

Los botones `−` y `+` mueven el índice un nivel abajo o arriba. El estado del control vive
en atributos `data-*` del propio control: `data-niveles` (lista JSON), `data-indice`,
`data-aplicando`, `data-error` y `data-sesion`. El botón `−` se deshabilita en el primer
nivel y `+` en el último; ambos se deshabilitan mientras `data-aplicando="1"` para evitar
dos aplicaciones simultáneas.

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

### Doble toque y doble clic

Un gesto en el visor alterna entre el nivel base (índice 0) y el siguiente (índice 1);
desde cualquier otro nivel vuelve al 0. Se usa el mismo camino de aplicación y de error
que los botones.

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

Al ocultarse se eliminan los `data-*` dinámicos del control y del gesto, se restablece la
etiqueta a `1×`, se limpia el estado `Sin zoom` y se deshabilitan los botones. Si una
aplicación de zoom estaba pendiente cuando la cámara se cerró o se reactivó, su resultado
tardío se descarta para no pisar el estado de la sesión nueva.

## Estados

```mermaid
stateDiagram-v2
    [*] --> Cerrada
    Cerrada --> SinZoom: inicia cámara sin zoom utilizable
    Cerrada --> ConZoom: inicia cámara con zoom utilizable
    ConZoom --> ConZoom: +, − o doble gesto resuelven
    ConZoom --> ErrorZoom: applyConstraints rechaza
    SinZoom --> Cerrada: cierre de cámara
    ConZoom --> Cerrada: cierre de cámara
    ErrorZoom --> Cerrada: cierre de cámara
```

- **Cerrada**: no hay cámara activa; el control está oculto y sin foco.
- **SinZoom**: la cámara está activa pero la pista no ofrece un rango de zoom utilizable;
  el control sigue oculto y el escaneo funciona sin cambios.
- **ConZoom**: la píldora está visible con el nivel base; `−`, `+` y el doble gesto cambian
  el nivel.
- **ErrorZoom**: `applyConstraints` rechazó el último cambio; el nivel anterior quedó
  restaurado y la píldora muestra `Sin zoom` con los botones deshabilitados hasta que se
  cierre la cámara.

## Soporte por navegador

No hay una lista fija de navegadores: la app decide con lo que reporta la pista. En
navegadores y dispositivos donde `MediaStreamTrack` no expone `zoom` —por ejemplo, en
escritorio y en iOS sin esa capacidad— el control no aparece y el escáner se comporta como
antes. En Android/Chrome con cámara que soporte zoom nativo, la píldora aparece al abrir la
cámara. Si la pista anuncia zoom pero `applyConstraints` falla (por ejemplo, porque la
cámara lo rechaza o lo retira), se aplica la degradación de **ErrorZoom**: se conserva el
zoom anterior, se muestra `Sin zoom` y la cámara sigue operativa.

## Dónde vive el código

- `app/templates/_zoom_camara.html`: macro de la píldora.
- `app/templates/guarda.html` y `app/templates/guarda_paquetes.html`: inserción del control
  en los tres `.camara-contenedor`.
- `app/static/js/porteria.js`: controlador compartido (`activarZoomCamara`,
  `ocultarZoomCamara`, niveles, `applyConstraints`, estado `data-*`, gestos y cableado).
- `app/static/js/guarda_ingresos.js` y `app/static/js/guarda_paquetes.js`: llamadas a
  `activarZoomCamara()` al abrir cada cámara y a `ocultarZoomCamara()` al cerrar la guía.
- `app/static/style.css`: píldora `.zoom-camara`, botones `.zoom-btn`, valor `.zoom-valor`,
  estado `.zoom-estado` y `touch-action: manipulation`.

La verificación funcional y visual, con la capacidad de zoom simulada y las capturas a
390 y 610 px, está en [docs/qa/zoom-camara-150/README.md](qa/zoom-camara-150/README.md).
