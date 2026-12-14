# Retención y privacidad (Ley 1581 + SOC2 CC)

- Responsable: quien decide el tratamiento. En el modelo multiempresa, la empresa de seguridad para la operación que administra; la administración y el consejo para los datos que deciden. VIE es la herramienta; el proveedor que la opera es encargado.
- Fotos de paquetes: se borran 30 días post-entrega (`photo_delete_after`). Automático al arrancar.
- Visitas finalizadas/canceladas: se purgan a los 12 meses (`VIE_RETENTION_MONTHS=12`, `POST /api/admin/retencion/ejecutar` para manual). Pendientes/dentro nunca se purgan.
- EditLog y conteos: se conservan como evidencia de auditoría.
- Cédula de reclamo: solo número, solo visible para guarda en entrega y admin en Excel. Sin fotos de cédulas.
- Minimización: ID de visitante opcional, visitantes sin cuenta; celular del visitante obligatorio en visitas activas y del destinatario en paquetes de no registrados (móvil con WhatsApp), y opcional en perfiles.
- Soporte: el issue y los assets son públicos; el formulario exige consentimiento. Los reportes y adjuntos se conservan para seguimiento y **no tienen purga automática**: definir plazo y borrado.
- Pendiente del responsable (empresa y/o administración, no del software): aviso de privacidad en portería, autorización de visitantes, canal de derechos y contrato de encargo con el proveedor.
