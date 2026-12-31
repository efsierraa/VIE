# QA visual — Búsqueda de residente con etiquetas configurables (#451)

## Escenario

Conjunto aislado del fixture E2E (`tests/e2e/fixture_server.py`, SQLite temporal en
`ignored/`) con torre activa y etiquetas `Bloque` y `Departamento`. Residente de prueba
`Residente E2E`, usuario `e2e_residente`, torre `4`, apartamento `1005`. Se inicia sesión
como guarda (`e2e_guarda`) y se abre `/guarda/paquetes`.

## Resultado

- En **Registrar paquete → Residente** se escribe `Bloque 4`.
- La ayuda visible muestra la etiqueta configurada y el mínimo de 2 caracteres:
  «Por nombre, apellido, usuario, bloque, departamento o palabras del destino: bloque 4,
  bloque 4 1005, T4 1005, 4-1005 o T4.1005; escribe al menos 2 caracteres.»
- Los resultados incluyen el botón «Residente E2E (e2e_residente) · Bloque 4 · Departamento
  1005».
- Al seleccionarlo, el campo queda en «Residente E2E · Bloque 4 · Departamento 1005» y el
  identificador oculto del residente se completa (lo verifica la prueba E2E).
- Sin errores de consola en escritorio ni en móvil.

## Capturas

| Vista | Captura |
|---|---|
| Escritorio 1280×900 | [`desktop-guarda-bloque.webp`](desktop-guarda-bloque.webp) |
| Móvil 390×844 | [`mobile-guarda-bloque.webp`](mobile-guarda-bloque.webp) |

## Automatización

- `E2E_TELEMETRY_DISABLED=1 PYTHON=.venv/Scripts/python.exe bun run test:e2e`:
  **3 passed** (incluye la búsqueda por `Bloque 4` y selección del residente).
- `pytest` sobre 13 archivos de búsqueda, piscina, paquetes, torre configurable, disputas,
  idiomas y wiki: **265 passed** en la primera corrida; los 2 fallos de aserción y clave
  del límite en las pruebas nuevas se corrigieron y las 2 pruebas se repitieron con
  **2 passed**.
- `pytest` adicional sobre códigos, paquetes por correo, recordatorios, pases, documentos,
  CSV, contactos, protección DDoS y sintaxis JS: **243 passed**.
- `pytest tests/test_wiki.py tests/test_idiomas.py`: **106 passed**.
- `bun run fmt:check`, `bun run lint`, `bun run check` y `bun test`: sin errores.
- Cobertura explícita de etiquetas arbitrarias de una letra (`A` y `B`) en
  `tests/test_torre_configurable.py::test_busqueda_con_etiquetas_de_una_letra`:
  búsqueda por `A B 101-A`, `A A 1005`, `B 101-A` y `A 1005`, además de validar el
  `PATCH /api/admin/configuracion`.
- Tras los ajustes de OpenCodeReview (mínimo 2 también en admin, inicialización de
  variables en piscina, `coincide` sin tokens vacíos, palabras por límite de puntuación,
  credenciales E2E separadas por rol, cookies limpias por prueba y aserciones E2E más
  estrictas): **200 passed** en `test_paquetes`, `test_piscina`,
  `test_torre_configurable`, `test_disputas_admin_281`, `test_historial`,
  `test_cuentas_editar`, `test_filtro_destino` y `test_idiomas`; E2E **3 passed**.

## Límites

- No se probó con lector USB, cámara ni impresión física.
- La pantalla de piscina no cambió de texto ni de disposición; su búsqueda con la etiqueta
  configurada queda cubierta por `tests/test_piscina.py::test_busqueda_pool_con_etiqueta_configurada_y_terminos_clave`.
