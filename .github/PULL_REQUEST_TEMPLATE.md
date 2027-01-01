## Qué cambia

<!-- Resume el cambio y por qué. -->

## Issue

Closes #N

<!-- Reemplaza N por el número del issue que describe el problema o la decisión. Si no
existe, se crea antes de abrir la PR. -->

## Stack

<!-- Si esta PR depende de otra, declara la base y el orden. Si no aplica, escribe
"No aplica". -->

- Base: `main` / `<rama de la PR inferior>`
- Depende de: `#N` / no aplica
- Encima: `#N` / no aplica

## Pruebas ejecutadas

<!-- Comandos o recorridos manuales y su resultado. Si no ejecutaste nada, dilo. -->

## Optimización de tests

<!--
Toda PR termina con la pasada de `.agents/skills/optimizar-tests/SKILL.md`: mide con
`python -m pytest -q --durations=20 --durations-min=0.5`, aplica una mejora segura y
vuelve a medir. Escribe aquí el tiempo base, el tiempo final y el cambio aplicado. Si
no hubo una mejora segura, deja la línea base y explica el motivo.
-->

## Documentación

<!--
Revisa README.md, docs/ y .env.example si el cambio toca comportamiento,
configuración, interfaz o despliegue (regla en AGENTS.md, "Documentación por PR").
Si el cambio amerita actualización de la wiki, incluye en esta PR la página de
`docs/wiki/` y sus copias en inglés, portugués y francés; si no lo amerita, dilo aquí.
Si es un cambio mayor (datos, roles, autenticación, API, entorno, despliegue,
respaldos, retención o flujos de usuario), actualiza toda la documentación
afectada en esta PR. Si no aplica, escribe: "Documentación: no aplica" y el motivo.
-->

## Checklist

- [ ] El cuerpo enlaza el issue con `Closes #N`.
- [ ] Si hay dependencia, la PR está apilada sobre su base y la sección **Stack** lo declara.
- [ ] Los tests pasan en local (`python -m pytest -q`).
- [ ] Ejecuté la pasada de optimización de tests y dejé el antes y el después en **Optimización de tests**.
- [ ] OpenCodeReview no tiene hallazgos pendientes: los corregí o justifiqué en esta PR.
- [ ] La sección de documentación está completa: archivos actualizados o “no aplica” con motivo.
- [ ] Si el cambio amerita actualización de la wiki, la PR incluye `docs/wiki/` en español, inglés, portugués y francés; si no, explica por qué no aplica.
- [ ] Si es un cambio mayor, actualicé toda la documentación afectada en esta PR.
