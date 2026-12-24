# QA visual — marca por Organización y Conjunto (#341)

Capturas tomadas en Chromium sobre una base SQLite local temporal (`ignored/marca-qa/vie.db`)
con datos sintéticos (organización y conjunto «QA»), servidor local en
`http://127.0.0.1:8010` y `VIE_ENFORCE_ADMIN_2FA=0`. No son datos de producción.

- `preview-escritorio.png`: tarjeta **Marca del conjunto** con el tema **Azul corporativo**
  y un logo seleccionado en el navegador antes de guardar. La vista previa muestra la
  cabecera simulada y el logo desde `blob:`.
- `admin-guardado-escritorio.png`: `/admin` recargado tras guardar tema y logo del
  Conjunto; `body[data-tema="azul"]`, `meta theme-color` `#1565c0` y logo servido por
  `/marca/logo?v=<sha>`.
- `marca-movil-aviso.png`: tarjeta en móvil (390×844, DPR 2) tras guardar el tema
  Granate; el aviso **Marca guardada.** aparece dentro de la tarjeta y no mueve la vista
  fuera del resultado.
- `organizacion-plataforma.png`: tarjeta **Marca de la organización** en `/plataforma`
  (superadministración), con vista previa y estado actual; la base de Organización no se
  tiñe por el override del Conjunto.

Comprobado además en el navegador: el selector de tema actualiza la vista previa sin
recargar; el archivo seleccionado se previsualiza antes de subir; al guardar se recarga la
página con la marca real; el aviso de éxito se muestra en el contenedor de la tarjeta.
