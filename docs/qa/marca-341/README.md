# QA visual — marca por Organización y Conjunto (#341)

Capturas tomadas en Chromium sobre una base SQLite local temporal (`ignored/marca-qa/vie.db`)
con datos sintéticos (organización «Seguridad QA» y conjunto «QA»), servidor local en
`http://127.0.0.1:8010` y `VIE_ENFORCE_ADMIN_2FA=0`. No son datos de producción. Se
retomaron sobre el estado final de la rama `feat/marca-org-conjunto-341`, posterior a
`787bd18f`, con las correcciones de la asamblea de QA UX/UI.

- `preview-escritorio.png` (910×913): tarjeta **Marca del conjunto** con el tema
  **Granate** y un archivo de logo seleccionado antes de guardar. La vista previa pinta
  el archivo local en un `<canvas>` de resolución acotada (213×64 px en esta prueba).
- `admin-guardado-escritorio.png` (1365×1500): `/admin` tras guardar el tema y logo del
  Conjunto; cabecera con logo y `body[data-tema="granate"]`, `meta theme-color`
  `#8e1b3a`; la tarjeta de marca queda debajo del pliegue de esta captura.
- `marca-movil-aviso.png` (780×1688 = 390×844 DPR 2): móvil tras guardar; el aviso
  **Marca guardada.** queda en la tarjeta, dentro del viewport, y no se desplaza fuera
  del resultado.
- `marca-movil-error.png` (780×1688 = 390×844 DPR 2): móvil tras elegir un SVG inválido;
  el error **Elige una imagen PNG, JPG o WebP.** aparece junto al campo de logo y queda
  visible en el viewport (sin guardar nada).
- `organizacion-plataforma.png` (694×786): tarjeta **Marca de la organización** en
  `/plataforma`; tras guardar tema y logo base muestra **Azul corporativo
  (personalizado de la organización)**, la vista previa y el aviso **Marca guardada.**
  La cabecera global de `/plataforma` conserva VIE.
- `preview-heredado.png` (728×730): tarjeta del Conjunto con logo propio; al marcar
  **Quitar logo de este conjunto (volver a heredar)** la vista previa oculta el logo
  propio y muestra el logo base heredado de la Organización, no el texto VIE.

Comprobado además en el navegador: el selector de tema actualiza la vista previa sin
recargar; el archivo seleccionado se previsualiza antes de subir; el servidor rechaza
SVG/HTML y volver a subir el mismo logo no duplica filas; `/marca/logo/organizacion`
exige sesión del Conjunto para mostrar el logo base heredado; el aviso de éxito recarga
la página y queda dentro de la tarjeta.

## Plan de reversión

1. Revertir el despliegue al commit anterior de `main`; el código previo ignora las
   columnas nullable `organizations.tema`, `organizations.logo_sha256`, `conjuntos.tema`
   y `conjuntos.logo_sha256`, y las tablas nuevas `marca_logos` y
   `auditoria_marca_organizacion`.
2. No se requiere migración inversa para operar: las columnas y tablas nuevas son
   inertes para la versión anterior. Se conservan para permitir un redeploy sin pérdida
   de marcas ni de auditoría.
3. Una limpieza física de columnas/tablas sería destructiva y fuera de este plan:
   requiere respaldo verificado, aprobación explícita del mantenedor por operación y el
   procedimiento de `docs/runbook-respaldos.md`. No se ejecutó ninguna limpieza.
