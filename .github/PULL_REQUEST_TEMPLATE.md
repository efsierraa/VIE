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

## Documentación

<!--
Revisa README.md, docs/ y .env.example si el cambio toca comportamiento,
configuración, interfaz o despliegue (regla en AGENTS.md, "Documentación por PR").
Si es un cambio mayor (datos, roles, autenticación, API, entorno, despliegue,
respaldos, retención o flujos de usuario), actualiza toda la documentación
afectada en esta PR. Si no aplica, escribe: "Documentación: no aplica" y el motivo.
-->

## Checklist

- [ ] El cuerpo enlaza el issue con `Closes #N`.
- [ ] Si hay dependencia, la PR está apilada sobre su base y la sección **Stack** lo declara.
- [ ] Los tests pasan en local (`python -m pytest -q`).
- [ ] OpenCodeReview no tiene hallazgos pendientes: los corregí o justifiqué en esta PR.
- [ ] La sección de documentación está completa: archivos actualizados o “no aplica” con motivo.
- [ ] Si es un cambio mayor, actualicé toda la documentación afectada en esta PR.
