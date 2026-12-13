# Capturas: acciones de cuentas, formulario de plataforma y espaciado (issue #133)

Comprobación a 390 × 844 y 610 × 1000 (CSS) en Chrome 159 headless por CDP, DPR 1.25,
sobre una copia de `vie_qa.db` con el conjunto Norte. La app corrió en
`https://127.0.0.1:8443` (main, antes) y `https://127.0.0.1:8454` (worktree, después)
con `VIE_SECRET=qa-ui-layout-133`, `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`
y `VIE_RATE_LIMIT=0`.

Cada captura es de página completa. Las de `/admin/cuentas`
desplazan `.table-wrap` hasta el final para dejar a la vista la columna de acciones;
el scroll interno de la tabla no se tocó en este cambio.

| Ruta y rol | Recorrido |
|---|---|
| `/admin/cuentas`, `admin_norte` | Sesión de administración; la fila medida es la de `guarda_norte`, que tiene las cinco acciones. |
| `/cuenta`, `admin_norte` | Perfil con «Verificación en dos pasos» y «Cambiar mi clave» en la misma tarjeta. |
| `/guarda/paquetes`, `guarda_norte` | Panel abierto con el código `Z55BPG`, un paquete de no registrado que ya existía en la QA. No se pulsó «Marcar entregado». |
| `/plataforma`, `jefe` con código `plataforma` | Formulario «Nuevo conjunto» visible; no se envió. |

No se creó ni modificó data para la prueba.

## Capturas

| Ruta | Antes 390 | Después 390 | Antes 610 | Después 610 |
|---|---|---|---|---|
| `/admin/cuentas` | `antes-cuentas-390.png` | `despues-cuentas-390.png` | `antes-cuentas-610.png` | `despues-cuentas-610.png` |
| `/plataforma` | `antes-plataforma-390.png` | `despues-plataforma-390.png` | `antes-plataforma-610.png` | `despues-plataforma-610.png` |
| `/cuenta` | `antes-cuenta-390.png` | `despues-cuenta-390.png` | `antes-cuenta-610.png` | `despues-cuenta-610.png` |
| `/guarda/paquetes` | `antes-paquetes-390.png` | `despues-paquetes-390.png` | `antes-paquetes-610.png` | `despues-paquetes-610.png` |

## Medidas

Los valores crudos están en `medidas.json`, tomados con `getBoundingClientRect` y
`getComputedStyle`.

### Acciones de `/admin/cuentas`

| Medida | Antes | Después |
|---|---|---|
| Alto de las cinco acciones a 390 px | 44 px | 44 px |
| Alto a 610 px | 18,2 px | 44 px |
| Alto a 700 px | 18,2 px | 44 px |
| Alto a 701 px | 18,2 px | 18,2 px |
| Ancho de la celda de acciones a 390 px | 101 px | 169,3 px |
| Ancho de la celda a 610 px | 93 px | 175,8 px |
| Alto de la fila de acciones a 390 px | 232,2 px | 160,2 px |
| Alto de la fila a 610 px | 118,3 px | 163,4 px |
| Disposición de los cinco botones | Una columna, cinco filas | Dos columnas, tres filas |
| Hueco horizontal entre columnas | — | 8 px |
| Hueco vertical entre filas | 0 px a 390 / 2,4 px a 610 | 8 px |
| Ancho total de la tabla a 390 / 610 px | 606 / 636 px | 674 / 719 px |

A 610 px el alto de la fila pasa de 118,3 px a 163,4 px porque cada acción mide 44 px;
la rejilla de dos columnas evita que los cinco botones se apilen en una sola. La
tabla desplaza 68 px más en 390 y 83 px más en 610 para dar a la celda el ancho de
10 rem mínimo; el scroll interno sigue dentro de `.table-wrap` y la página no
desborda.

El corte de 44 px pasa de 600 a 700 px. Por encima de 700 px se mantiene el tamaño
compacto de 18,2 px; en el ancho 700 la regla todavía aplica. En 700 y 701 solo se
midió `/admin/cuentas` para comprobar ese corte; los valores están en
`corteAcciones` y no se mezclan con la comparación antes/después de 390 y 610.

### «Nuevo conjunto» de `/plataforma`

| Medida | Antes 610 | Después 610 | Antes 390 | Después 390 |
|---|---|---|---|---|
| Ancho de Organización, Conjunto y Código | 126,6 px | 176 px | 324 px | 324 px |
| Texto útil del select (ancho interior) | 105 px | 152,8 px | 300,8 px | 300,8 px |
| Texto de la opción «Seguridad Demo» | 120,1 px, se corta | 120,1 px, cabe | cabe | cabe |
| Botón «Crear conjunto» | Comparte fila con los campos | Fila propia debajo | Apilado | Apilado |

A 610 px los tres campos quedan en la primera fila y el botón en la segunda. A 390 px
los cuatro elementos se apilan como antes. El orden de los controles no cambió:
Organización, Conjunto, Código, botón.

En anchos intermedios el formulario no desborda: a 481 y 500 px los dos primeros
campos comparten fila y el tercero queda con el botón; a 550, 600 y 650 px los tres
campos comparten fila y el botón va debajo; a 700 y 760 px los cuatro caben en una
fila. El campo más angosto de esa muestra mide 156 px (550 px de ancho). A 390 px
los cuatro elementos se apilan a 324 px. El ancho mínimo del campo es
`min(9rem, 100%)`, así que en una pantalla más estrecha cede con el contenedor: a
320 px los campos miden 254 px y no desbordan.

### Etiqueta y campo

| Medida | Antes | Después |
|---|---|---|
| `.form` normal: separación texto de etiqueta → campo | 4 px | 6,4 px |
| `.form.inline`: misma separación | 0 px | 0 px (se mantiene el reset) |
| `#tercero-cedula` dentro de su `.form` | 4 px | 6,4 px |

El campo de cédula conserva el alto de 37,6 px y el `.form` que se agregó en #132;
solo recibe el espacio nuevo de la regla general. Los formularios en línea mantienen
su reset de `margin-top` porque su botón se alinea por la base. Los formularios
apilados —login, cuentas, perfil, cédula— sí cambian de 4 a 6,4 px.

### Encabezados

| Medida | Antes | Después |
|---|---|---|
| `margin-top` de `h2` y `h3` dentro de tarjeta | 3,2 px | 12,8 px |
| «Verificación en dos pasos» → bloque anterior | 3,2 px | 12,8 px |
| «Cambiar mi clave» → bloque anterior | 3,2 px | 12,8 px |
| «No registrado (entrega con cédula)» → bloque anterior | 3,2 px | 12,8 px |

El margen superior se agrega cuando el encabezado sigue a contenido dentro de una
tarjeta, sea `<section>` o `<div>`. Si el encabezado abre la tarjeta, sigue a otro
encabezado o a la ✕ de cierre, no se agrega: el padding de 16 px o el encabezado
anterior ya separan. La regla usa
`.card > :not(.cerrar-tarjeta, h1, h2, h3) + :is(h2, h3)`. Los formularios en línea
mantienen su reset de `margin-top`; los apilados pasan de 4 a 6,4 px.

### Desborde

`document.documentElement.scrollWidth` no superó `clientWidth` en las cuatro rutas,
en ninguno de los dos anchos y en ninguno de los dos servidores. Las tablas siguen
recortando dentro de `.table-wrap`, como antes.
