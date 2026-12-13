# Capturas: botones del escáner y resumen de la guía (issues #75 y #76)

Comprobación a 390 × 844 y 610 × 844 en Chromium headless, sobre una base SQLite
de QA (conjunto Norte, usuario `guarda_norte`). La app corrió en
`http://127.0.0.1:8005` con `VIE_ENFORCE_ADMIN_2FA=0` y `VIE_COOKIE_SECURE=0`.

La guía se capturó enviando el formulario con el campo lleno. Es la misma función
(`mostrarOpcionesGuia`) que invoca el detector de la cámara, y Chromium headless no
expone `BarcodeDetector`, así que la cámara no se abrió.

| Captura | Qué muestra |
|---|---|
| `antes-sin-guia-390.png`, `antes-sin-guia-610.png` | Antes: **Continuar** y **Escanear código de barras** se tocaban, ambos verdes y primarios. |
| `despues-sin-guia-390.png`, `despues-sin-guia-610.png` | Después: separación de 0.6 rem y **Escanear** con contorno verde sobre fondo claro. |
| `despues-guia-capturada-390.png`, `despues-guia-capturada-610.png` | Guía `AMZ-QA-001` capturada: **Continuar** oculto; el panel muestra la guía y las acciones **Registrar paquete** / **Entregar paquete**. |
| `despues-guia-editada-390.png`, `despues-guia-editada-610.png` | Al escribir de nuevo en la guía, el panel se oculta y **Continuar** vuelve. |
| `despues-guia-vacia-390.png` | Guía vacía: aviso «Digita o escanea el número de guía.», panel limpio y **Continuar** visible. |
| `despues-registro-sin-guia-390.png`, `despues-registro-sin-guia-610.png` | Tarjeta **Registrar paquete** sin guía: «Sin guía capturada» y enlace **Capturar guía**. |
| `despues-registro-con-guia-390.png`, `despues-registro-con-guia-610.png` | Tarjeta **Registrar paquete** con `AMZ-QA-001`: resumen en solo lectura y enlace **Cambiar**. |
| `despues-registro-guia-larga-390.png` | Guía de 40 caracteres: el resumen la parte en varias líneas sin desbordar la tarjeta. |

## Medición

`getBoundingClientRect` de `#guia-form button[type="submit"]` y `#btn-cam-guia`:

| Ancho | Antes: borde inferior del submit / inicio de Escanear | Después | Separación |
|---|---|---|---|
| 390 px | 364.30 / 364.30 | 364.30 / 373.89 | 9.59 px |
| 610 px | 295.55 / 295.55 | 295.55 / 305.14 | 9.59 px |

En ambos anchos la comprobación de intersección de los dos rectángulos da `false`:
no se superponen ni se tocan.

## Recorrido

- **Continuar** con una guía válida oculta el submit y deja el foco en el panel de
  acciones.
- Editar la guía devuelve el submit y oculta el panel.
- Enter con el submit oculto sigue enviando el formulario: el panel vuelve a
  mostrarse con la misma guía.
- Guía vacía por submit o por Enter: aviso visible, panel oculto y submit visible.
- El input de la guía nunca se oculta.
- **Registrar paquete** y una entrega encontrada limpian el panel del escáner; la
  guía sigue en el campo y en el resumen, y **Continuar** vuelve. Un error de
  entrega mantiene el panel visible y también devuelve **Continuar**.
- **Cambiar** y **Capturar guía** ocultan el panel vigente, enfocan `#pkg-guia` y
  seleccionan su texto para reemplazarlo al escribir.

## Resumen de la guía en Registrar paquete

- El resumen se sincroniza al escribir en `#pkg-guia`, al capturar la guía, al
  pulsar **Registrar paquete** y al limpiarla después de registrar.
- **Cambiar** y **Capturar guía** llevan el foco a `#pkg-guia`.
- La región viva `#pkg-guia-resumen-live` empieza vacía; recibe
  «Guía capturada: …» o «Sin guía capturada.» solo cuando el valor cambia.
- A 390 px el resumen mide 324 px y a 610 px mide 544 px;
  `document.documentElement.scrollWidth` queda en 390 y 610. La guía de 40
  caracteres ocupa dos líneas dentro del resumen y no desplaza la página.

## Otras pantallas

- `guarda.html` y `piscina.html` no tienen una fila de botones inmediatamente
  después de un formulario; sus grupos ya tienen una sola acción primaria.
- `admin_cuentas.html` y `admin_historial.html`: **Limpiar** deja de ser un botón
  verde primario y usa el estilo secundario, junto a **Buscar** / **Filtrar**.
- `cuenta.html`: **Regenerar códigos de respaldo** pasa a secundario frente a
  **Reconfigurar segundo factor** cuando el 2FA está activo.

## Verificación

- `node --check` de `app/static/js/*.js`, `app/static/app.js` y `app/static/sw.js`.
- `pytest -q`: 285 pruebas, 2 avisos (dependencias y adaptador de fecha de SQLite,
  ya existentes).
