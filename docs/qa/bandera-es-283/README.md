# QA visual: bandera híbrida de español en el selector (#283)

Comprobación en Chrome 159.0.8154.113 headless controlado por Chrome DevTools Protocol
sobre un servidor uvicorn local (`http://127.0.0.1:8791`) con SQLite aislada en
`ignored/qa-283/qa.db`. No se usaron datos reales ni secretos de `.env`.

## Entorno y recorrido

- Variables de QA: `VIE_COOKIE_SECURE=0`, `VIE_RATE_LIMIT=0`, `VIE_ENFORCE_ADMIN_2FA=0`,
  un `VIE_SECRET` de QA, `VIE_WIKI_DIR=docs/wiki` y `VIE_WIKI_ALLOW_LOCAL=1`.
- Se abrió `GET /login` con la cookie de idioma por defecto (`es`) a 390 × 844 px (móvil)
  y 1100 × 900 px (escritorio) con emulación de métricas por CDP.
- El activo `app/static/bandera-es.svg` se capturó ampliado a 600 × 400 px y a 24 × 16 y
  48 × 32 px, con una ampliación de 24 × 16 a 10× sin suavizado para revisar el pixelado.
- Las medidas completas están en [`medidas.json`](medidas.json). El guion local y la base
  de QA quedaron en `ignored/qa-283/` (ignorado por git).

## Capturas

- [`selector-idioma-390.png`](selector-idioma-390.png): móvil 390 × 844 px, español
  activo; el botón `ES` muestra la bandera híbrida y el pie conserva la bandera de
  Colombia.
- [`selector-idioma-1100.png`](selector-idioma-1100.png): escritorio 1100 × 900 px,
  español activo; el selector queda alineado a la derecha y el pie conserva la bandera de
  Colombia.
- [`bandera-es-ampliada.png`](bandera-es-ampliada.png): SVG ampliado a 600 × 400 px,
  tamaños reales de 24 × 16 y 48 × 32 px, y el tamaño de 24 × 16 ampliado 10× con píxeles
  visibles.

## Resultados

La diagonal divide el rectángulo: arriba a la izquierda quedan el amarillo dominante, el
azul y el rojo de Colombia; abajo a la derecha, el verde, blanco y rojo de México con un
águila marrón mínima en la franja blanca. A 24 × 16 px se distinguen las dos mitades y el
detalle no genera ruido; en grande el híbrido y el escudo se leen con claridad.

| Vista | Viewport | `clientWidth` / `scrollWidth` | Desborde horizontal | Selector | Bandera `ES` | Bandera del pie |
|---|---:|---|---:|---|---|---|
| Móvil | 390 × 844 | 390 / 390 | 0 px | 241,36 × 50 px | 24 × 16 px, `bandera-es.svg` | 19,19 × 12,8 px, `bandera-co.svg` |
| Escritorio | 1100 × 900 | 1100 / 1100 | 0 px | 288,55 × 52 px | 24 × 16 px, `bandera-es.svg` | 19,19 × 12,8 px, `bandera-co.svg` |

No hay desbordamiento horizontal (`overflowing` vacío en `medidas.json`) y todos los
botones del selector miden al menos 44 px de alto. Las demás banderas no cambian:
`EN` usa `/static/bandera-us.svg`, `PT` usa `/static/bandera-br.svg` y `FR` usa
`/static/bandera-ca.svg`. El pie de página y `/acerca` conservan `/static/bandera-co.svg`
para Colombia como país, también cubierto por `tests/test_idiomas.py` y
`tests/test_acerca.py`.

## Límites

- Las capturas cubren `GET /login` en español; los otros idiomas comparten el mismo
  marcado y las pruebas verifican `src`, `content-type` y estructura del SVG.
- La comprobación visual no sustituye las pruebas automáticas de i18n, acerca y wiki.
