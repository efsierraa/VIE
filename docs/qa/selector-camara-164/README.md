# QA: selector de cámara de portería (issue #164)

Comprobación funcional, de accesibilidad y visual del menú **Configuración de cámara** en
`/guarda` y `/guarda/paquetes`, hecha por dos workers independientes en Chromium real por
CDP. La implementación está documentada en
[docs/configuracion-camara.md](../../configuracion-camara.md).

## Reportes

- [movil.md](movil.md): 390 × 844, teclado, toque, foco, estados de permiso y apariencia
  móvil; 15 capturas `movil-*.png`.
- [escritorio.md](escritorio.md): 1100 × 900, selección persistente, restricciones reales
  de los tres visores, respaldo de cámara y estados de error; 21 capturas
  `escritorio-*.png`.

## Qué se verificó

| Área | Resultado |
|---|---|
| Menú flotante con teclado, clic y toque; `aria-expanded` y cierre con Escape | OK en móvil y escritorio |
| Entrada «Configuración de cámara» y diálogo modal `#dialogo-config-camara` | OK; foco inicial y retorno al FAB |
| Lista `Automática` + cámaras, filtrado de `audioinput` | OK con dispositivos simulados |
| Guardar, Cancelar, ✕, Escape y clic en backdrop | OK; solo Guardar persiste `vie_camara_id` |
| Persistencia tras recargar y entre `/guarda` y `/guarda/paquetes` | OK |
| Los tres visores usan `deviceId: {exact: id}` al iniciar cámara | OK en guía y QR de paquetes/ingresos |
| Cámara guardada desaparecida: aviso y respaldo con `facingMode: "environment"` | OK en los tres visores, incluido `Html5Qrcode` |
| Permitir cámara con etiquetas/IDs vacíos; pistas detenidas tras el permiso | OK |
| Permiso denegado, sin cámaras, error de enumeración y sin API | OK; «Reintentar» en error de enumeración |
| Alineación, desborde horizontal, objetivos táctiles (✕ y botones 44 px) | OK a 390 px y 1100 px |
| Errores de consola inesperados | 0 al cierre; solo los provocados por stubs de error |

## Bugs e iteraciones corregidas durante la revisión

1. **Respaldo de cámara en los visores QR (alta)**: `Html5Qrcode.start()` rechaza con un
   string que contiene `NotFoundError`, no con un objeto con `.name`. Se amplió
   `esErrorCamaraNoDisponible()` y se confirmó el reintento con `facingMode: "environment"`
   y el aviso `#aviso-camara` en `/guarda`, `#reader-pkg` y `#reader-guia`.
2. **Foco tras conceder permiso**: al ocultarse **Permitir cámara**, el foco pasa al
   selector habilitado; tras `NotFoundError` pasa al botón cerrar del diálogo.
3. **Error de enumeración**: se añadió **Reintentar**; el selector se limpia al reabrir para
   no mostrar opciones obsoletas.
4. **Guardar en estados sin enumeración**: permanece deshabilitado para no borrar por
   accidente una preferencia guardada; la decisión quedó documentada en
   [docs/configuracion-camara.md](../../configuracion-camara.md).
5. **Cierre de un escáner QR que no llegó a iniciar**: se evita el `console.error`
   esperado «Cannot stop, scanner is not running or paused.».
6. **Ajustes visuales móviles**: ✕ del diálogo a 44 × 44 px, **Permitir cámara** a ancho
   completo, panel del menú de 13 rem para que «Configuración de cámara» no se parta y
   anillo de foco del FAB con contraste verde oscuro/blanco.

## Qué fue simulado

- `navigator.mediaDevices.enumerateDevices()` y `getUserMedia()` se sustituyeron en el
  navegador por stubs con 2 cámaras (`cam-frontal-qa`, `cam-trasera-qa`), etiquetas vacías
  o con nombre, y errores `NotAllowedError`/`NotFoundError`/`NotSupportedError` según el
  caso. El stream de cámara es un `canvas.captureStream()` real.
- En `/guarda` y `/guarda/paquetes` se interceptó el CDN de `html5-qrcode` para usar
  `ignored/html5-qrcode.min.js` sin depender de la red.
- No se probó una cámara física con dos dispositivos reales; la lógica de selección y las
  restricciones enviadas sí se ejecutaron con el código de producción.

## Entorno y reproducción

Copia de `vie_qa.db` bajo `ignored/qa-config-camara/`; app en `http://127.0.0.1:8130`
(móvil) y `8131` (escritorio), con `VIE_SECRET=qa-selector-camara-164`,
`VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0` y `VIE_RATE_LIMIT=0`. Los scripts y
resultados crudos quedan en `ignored/qa-config-camara/`; no se tocó `vie_qa.db` ni el
servicio `vie-qa-wifi`.
