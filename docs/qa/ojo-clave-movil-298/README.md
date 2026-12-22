# QA: ojo de mostrar u ocultar clave en móvil (issue #298)

En `/admin/asistente` con 390 px de ancho, el botón con ojo para mostrar u ocultar la clave
quedaba centrado sobre el campo y tapaba el texto del placeholder. En `antes-390.png` el
ojo aparece sobre «no se mostrará después»; en `despues-390.png` queda dentro del campo, en
el extremo derecho.

![Antes: el botón del ojo ocupa todo el campo](antes-390.png)

![Después: el botón del ojo queda a la derecha dentro del campo](despues-390.png)

## Causa

`app/static/app.js` envuelve cada `input[type=password]` en `.pw-field` y agrega el botón
`.pw-eye`. En móvil (`<= 700 px`), las reglas de `app/static/style.css` para
`.form-clave button` aplicaban `width: 100%` y `min-height: 44px` también a `.pw-eye` y
pisaban su `min-height: 0` y su ancho compacto. Los tres formularios de clave de
`/admin/asistente` usan `.form-clave`.

## Arreglo

`app/static/style.css` excluye `.pw-eye` de los dos selectores móviles de `.form-clave`
con `:not(.pw-eye)`. Los botones de envío y las acciones de `.form-clave` conservan su
ancho completo y su objetivo táctil de 44 px.

## Mediciones

Ventana de 390 × 844 px, formulario `#form-clave-onboarding` de `/admin/asistente`:

| Estado | Campo `.pw-field` | Botón `.pw-eye` | Posición |
|---|---|---|---|
| Antes | x=31, 329 × 44 px | 329 × 44 px | x=25; cubre todo el campo |
| Después | x=31, 329 × 44 px | 28 × 28 px | x=326; centrado a 5,6 px del borde derecho |

El botón de envío sigue midiendo 329 × 44 px. Al pulsar el ojo, el campo alterna entre
`type="password"` y `type="text"` y la etiqueta accesible alterna **Mostrar clave** y
**Ocultar clave**; el botón permanece dentro del rectángulo del campo.

## Documentación

- `docs/wiki/asistente-de-soporte.md`, `-en.md`, `-pt.md` y `-fr.md`: el campo de la clave
  lleva un ojo dentro del campo a la derecha para mostrar u ocultar la clave en móvil y
  escritorio.
- `docs/asistente-soporte.md` y `docs/asistente-soporte-en.md`: el control conserva su
  tamaño compacto y no se estira sobre el campo.
- `README.md`, `README.en.md`, `README.pt.md` y `README.fr.md`: la misma descripción del
  control.
