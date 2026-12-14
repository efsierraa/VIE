# Capturas: targets táctiles, scroll de tablas y menú flotante (issue #134)

Comprobación a 390 × 844 y 610 × 1000 (CSS) en Chrome 159 headless por CDP, DPR 1,25,
sobre una copia de `vie_qa.db` con el conjunto Norte. La app corrió en
`https://127.0.0.1:8443` (main, antes) y `https://127.0.0.1:8454` (worktree, después)
con `VIE_SECRET=qa-ui-targets-134`, `VIE_ENFORCE_ADMIN_2FA=0`, `VIE_COOKIE_SECURE=0`
y `VIE_RATE_LIMIT=0`.

Las capturas de página completa se tomaron con la página en scroll 0. Las de
`*-fab-*` muestran la primera pantalla; las de `*-final-*` muestran el final de la
página. Las cuentas usadas fueron `admin_norte`, `guarda_norte`, `res_norte` y `jefe`
con código `plataforma`, todas con clave `clave123`. No se creó ni modificó data.

## Capturas

| Ruta y rol | Antes 390 | Después 390 | Antes 610 | Después 610 |
|---|---|---|---|---|
| `/login`, anónimo | `antes-login-390.png` | `despues-login-390.png` | `antes-login-610.png` | `despues-login-610.png` |
| `/admin`, `admin_norte` | `antes-admin-390.png` | `despues-admin-390.png` | `antes-admin-610.png` | `despues-admin-610.png` |
| `/admin/cuentas`, `admin_norte` | `antes-cuentas-390.png` | `despues-cuentas-390.png` | `antes-cuentas-610.png` | `despues-cuentas-610.png` |
| `/admin/historial`, `admin_norte` | `antes-historial-390.png` | `despues-historial-390.png` | `antes-historial-610.png` | `despues-historial-610.png` |
| `/cuenta`, `admin_norte` | `antes-cuenta-390.png` | `despues-cuenta-390.png` | `antes-cuenta-610.png` | `despues-cuenta-610.png` |
| `/guarda`, `guarda_norte` | `antes-guarda-390.png` | `despues-guarda-390.png` | `antes-guarda-610.png` | `despues-guarda-610.png` |
| `/guarda/paquetes`, `guarda_norte` | `antes-paquetes-390.png` | `despues-paquetes-390.png` | `antes-paquetes-610.png` | `despues-paquetes-610.png` |
| `/residente`, `res_norte` | `antes-residente-390.png` | `despues-residente-390.png` | `antes-residente-610.png` | `despues-residente-610.png` |
| `/plataforma`, `jefe` | `antes-plataforma-390.png` | `despues-plataforma-390.png` | `antes-plataforma-610.png` | `despues-plataforma-610.png` |

El menú flotante se documenta aparte porque el FAB queda fijo sobre la primera
pantalla y sobre el pie:

| Ruta y ancho | Estado | Antes | Después |
|---|---|---|---|
| `/admin/historial` 390 | primera pantalla | `antes-fab-historial-390.png` | `despues-fab-historial-390.png` |
| `/admin/historial` 390 | final de la página | `antes-final-historial-390.png` | `despues-final-historial-390.png` |
| `/admin/cuentas` 610 | primera pantalla | `antes-fab-cuentas-610.png` | `despues-fab-cuentas-610.png` |
| `/admin/cuentas` 610 | final de la página | `antes-final-cuentas-610.png` | `despues-final-cuentas-610.png` |

La affordance de scroll de una tabla con overflow se ve en
`despues-tabla-cuentas-390-inicio.png` y desaparece del borde derecho en
`despues-tabla-cuentas-390-final.png`, tomadas sobre `.table-wrap` con la tabla al
inicio y al final de su scroll interno.

## Medidas

Los valores crudos están en `medidas-antes.json` y `medidas-despues.json`, tomados
con `getBoundingClientRect` y `getComputedStyle`. Cada entrada incluye `viewport`;
las alturas de 44 px se repiten en 390 y 610 porque el CSS es el mismo, pero los
anchos de tabla y el viewport distinguen cada medida.

### Objetivos táctiles

| Control | Antes | Después |
|---|---|---|
| Inputs de `.form` (texto y fecha; sin archivo) | 37,6 px en escritorio | 44 px a 390/610 |
| Selects de `.form` | 38,6 px en escritorio | 44 px a 390/610 |
| Botones principales | 37,2 px en escritorio | 44 px a 390/610 |
| `summary` de una línea (`/guarda` 610) | 21 px | 44 px |
| `summary` envuelto (`/guarda` 390) | 42 px | 44 px |
| `summary` de `/plataforma` a 610 | 22,4 px | 44 px |
| `summary` de `/plataforma` a 390 | 68,4 px | 47,4 px |
| Etiqueta de checkbox (`label.check`) | 20-60 px | mínimo 44 px |
| Etiqueta del interruptor (`label.switch`, `/admin`) | 22,4 px | 44 px; el riel sigue en 22,4 px |
| Caja del checkbox | 13 o 20 px | 13 o 20 px, sin cambio |
| Ojo de clave (`.pw-eye`) | 28 × 28 px | 28 × 28 px, sin cambio |
| Acciones de tabla (`td button.small`) | 44 px a 390/610 | 44 px, sin cambio |

La caja nativa del checkbox no crece: el objetivo táctil es la etiqueta, que pasa a
tener 44 px como mínimo. El valor de 60 px de antes y después es la etiqueta de
`/guarda/paquetes` a 390, que ya envolvía en dos líneas. Los `button.small` fuera
de tabla pasan a 44 px en móvil; en escritorio conservan su altura compacta. Los de
tabla conservan 18,2 px por encima de 700 px y 44 px en móvil, así que la densidad
de la tabla no cambia. La paginación (`a.small` dentro de `.paginador`) también es
un control de 44 px; el enlace inline dentro de un párrafo sigue siendo texto y no
crece. El ojo dentro del campo de clave mantiene 28 × 28 px para no tapar el texto.
El `input[type="file"]` no recibe el mínimo forzado: mantiene el botón nativo del
navegador; en el formulario CSV abierto mide 43,6 px. La regla de las etiquetas
con checkbox usa `:has()`, que ya era requisito de la app en
`label.switch:has(input:disabled)`. No se añade fallback porque, sin `:has`, no se
puede distinguir una etiqueta con checkbox sin tocar el marcado; los navegadores
objetivo lo soportan.

En `/plataforma` el checkbox «Activo» quedó con la caja en 13 × 13 px y la etiqueta
en 44 px, igual que los filtros. Los formularios de plataforma conservan su
disposición de #133. Los botones principales vuelven a 37,2 px a partir de 701 px;
a 390 y 610 mantienen 44 px. Los inputs y selects vuelven a 37,6/38,6 px en
escritorio; a 390 y 610 conservan 44 px.

Los `summary` de las tarjetas usan `display: flex` con `align-items: center` para
centrar el texto en un área de al menos 44 px. Como flex elimina el marcador
nativo de `<summary>`, el triángulo se dibuja con `::before` y gira al abrir; se
neutraliza el marcador nativo con `list-style: none` y `::-webkit-details-marker`
para que no aparezcan dos. El `details` mantiene su semántica. Con un nombre
largo a 390, el centro del `summary` y el de `.org-linea` coinciden: el triángulo
queda centrado con el bloque.

### Scroll de tablas

`.table-wrap` usa cuatro capas de fondo: dos blancas con `background-attachment:
local` y dos sombras con `attachment: scroll`. La sombra aparece en el borde derecho
cuando la tabla desborda y se esconde al llegar al final; no se agregó texto ni se
tocó el contenido de las tablas. La capa base y las cortinas blancas usan
`--superficie` porque las tablas viven dentro de `.card`, de fondo blanco; si cambia
el fondo de la tarjeta, hay que cambiar esas capas.

| Ruta y ancho | Ancho visible | `scrollWidth` | Sombra |
|---|---|---:|---|
| `/admin/cuentas` 390 | 324 px | 674 px | derecha |
| `/admin/cuentas` 610 | 544 px | 719 px | derecha |
| `/admin/historial` 390 | 324 px | 734 / 770 px | derecha en ambas tablas |
| `/admin/historial` 610 | 544 px | 795 / 812 px | derecha en ambas tablas |
| `/guarda/paquetes` 390 | 324 px | 560 px | derecha en la primera tabla |
| `/guarda/paquetes` 610 | 544 px | 560 px | derecha en la primera tabla |
| `/residente` 390 | 324 px | 560 px | derecha en la primera tabla |
| `/residente` 610 | 544 px | 560 px | derecha en la primera tabla |
| `/plataforma` 390 | 290 px | 560 px | derecha en las tres tablas |
| `/plataforma` 610 | 510 px | 560 px | derecha en las tres tablas |

Las tablas que no desbordan no muestran sombra: `/guarda` a 390 y 610, la segunda
tabla de `/guarda/paquetes` y la segunda de `/residente` tienen
`clientWidth == scrollWidth`. A 760 px `/residente` tampoco desborda y la sombra no
aparece.

En las capturas de 390, el píxel del borde derecho de la primera tabla mide
`rgb(211, 211, 211)` al inicio frente a `rgb(255, 255, 255)` al final; en el final,
el borde izquierdo pasa a `rgb(221, 221, 221)`. El ancho de la tabla y su contenido
no cambiaron entre antes y después.

### Menú flotante

El `body` pasó de 4,5 rem a 5,6 rem de relleno inferior (72 a 89,6 px). La reserva
se calcula como `calc(var(--fab-alto) + var(--fab-margen) + 1rem)` con las
variables del FAB: 3,4 rem de alto, 1,2 rem de margen y 1 rem de aire. El panel
abre con `calc(var(--fab-alto) + var(--fab-hueco))`, donde `--fab-hueco` es el
0,8 rem de separación sobre el FAB.

| Ruta y ancho | Solape pie/FAB antes | Hueco pie/FAB después |
|---|---:|---:|
| `/admin/historial` 390 | 110,5 px² | 16 px |
| `/admin/cuentas` 610 | 94,3 px² | 16,4 px |
| `/cuenta` 610 | 58,6 px² | 16,5 px |

Al llegar al final de la página el pie ya no queda debajo del FAB. El solape a mitad
de scroll no se eliminó: a 390, `/admin/historial` sigue con el FAB sobre «Filtrar»
al inicio de la página (1086 px² después, 1785 px² antes); a 610, `/admin/cuentas`
lo deja sobre el selector de archivo CSV y «Importar». Evitarlo exigiría mover u
ocultar el FAB, que taparía otro control, o cambiar el patrón de navegación. El FAB
sigue accesible y el contenido final ya se puede desplazar por encima.

### Desborde de página

`document.documentElement.scrollWidth` fue igual a `innerWidth` en las nueve rutas
y en los dos anchos, antes y después. Las tablas siguen recortando dentro de
`.table-wrap`.

## Verificación

- `pytest -q`: 347 pruebas, 2 avisos.
- `node --check`: no aplica; el cambio es solo CSS y no toca JavaScript.
- Las capturas y medidas se repitieron después del último cambio de CSS.
