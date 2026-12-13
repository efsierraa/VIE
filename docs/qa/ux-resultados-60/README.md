# Capturas: llevar al resultado (issue #60)

Comprobación a 390 × 844 (CSS) en Chromium headless, sobre una base `vie_qa.db`
con el conjunto `norte` y cuentas de QA (`jefe`, `admin_norte`, `guarda_norte`,
`piscina_norte`, `residente_norte`).

| Captura | Qué muestra |
|---|---|
| `plataforma-invitacion-390.png` | Tras crear `admin_maria` desde la tarjeta del conjunto: la caja del enlace queda a la vista y el foco está en «Copiar enlace». |
| `admin-cuenta-390.png` | Tras crear `residente_901` en `/admin/cuentas`: la fila nueva queda a la vista y enfocada. |
| `paquetes-registro-390.png` | Tras registrar un paquete: la confirmación queda a la vista y enfocada. |
| `paquetes-entrega-390.png` | Tras entregar ese paquete por código corto: la fila aparece en «Entregados hoy», a la vista y enfocada después de la recarga. |

También se comprobó, sin captura: crear organización y conjunto (la tarjeta o el
conjunto nuevo queda a la vista; el `<details>` de la organización se abre solo),
entrada y salida de piscina, crear visita en `/residente`, guardar el contacto en
`/cuenta`, el mensaje de clave asignada en administración, el aviso de enlace
copiado sin `alert`, y que un error de formulario no cambia el scroll ni el foco.

La cámara no se ejercitó: la entrega se hizo por código corto y la foto del paquete
se subió desde un archivo.
