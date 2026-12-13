# Subrayado del pie (issue #87)

El subrayado de «hecho con amor en» termina 2 px antes del borde del avance de la «n»,
no en el borde de su tinta. El texto y la bandera no se mueven: a 390 y 610 px el ancla
conserva 109,20 px de ancho y la bandera empieza 3,51 px después de su borde derecho.

La regla vive en `app/static/style.css`:

```css
.foot a {
  color: var(--verde-oscuro);
  text-decoration: none;
  background-image: linear-gradient(currentColor, currentColor);
  background-repeat: no-repeat;
  background-position: left bottom;
  background-size: calc(100% - 2px) 1px;
  -webkit-box-decoration-break: clone;
  box-decoration-break: clone;
}
.foot a:focus-visible { outline: 2px solid var(--verde); outline-offset: 2px; }
```

`box-decoration-break: clone` repite el subrayado en cada fragmento cuando el enlace
envuelve. `:hover` conserva el color y el subrayado; `:focus-visible` añade un contorno
verde de 2 px con 2 px de separación.

## Capturas

Chromium, escala 3×, sobre una página mínima con el marcado real del pie y
`app/static/style.css`.

| Archivo | Ancho | Qué muestra |
|---|---:|---|
| `pie-390.png` | 390 px | El subrayado termina antes del borde de la «n»; la bandera queda en x = 320,17 px. |
| `pie-610.png` | 610 px | La misma terminación con el pie centrado en ancho de escritorio. |
| `pie-240-envoltura.png` | 240 px | El enlace envuelve en «hecho» / «con amor en»; cada línea lleva su subrayado y la bandera queda fuera. |

## Medidas

A 390 px el ancla ocupa de x = 207,45 a 316,66 px y la bandera de x = 320,17 a
339,36 px. A 610 px el ancla ocupa de x = 317,45 a 426,66 px y la bandera de
x = 430,17 a 449,36 px. Con el subrayado nativo anterior las posiciones son idénticas:
el cambio no mueve la bandera.

## Verificación

- `pytest -q`: 285 pruebas, 2 avisos.
- `git diff --check`: sin avisos.
