# Retención y privacidad (Ley 1581 + SOC2 CC)

- Responsable: quien decide el tratamiento. En el modelo multiempresa, la empresa de seguridad para la operación que administra; la administración y el consejo para los datos que deciden. VIE es la herramienta; el proveedor que la opera es encargado.
- Fotos de paquetes: se borran 30 días post-entrega (`photo_delete_after`). Automático al arrancar.
- Visitas finalizadas/canceladas: se purgan a los 12 meses (`VIE_RETENTION_MONTHS=12`, `POST /api/admin/retencion/ejecutar` para manual). Pendientes/dentro nunca se purgan.
- EditLog y conteos: se conservan como evidencia de auditoría.
- Paquetes terminales: se purgan a los 12 meses junto con sus avisos (`notification_logs`), sus cotejos de documento (`package_document_checks`) y su foto de soporte (`document_evidence_photos`).
- Visitas terminales: se purgan a los 12 meses junto con su foto de soporte (`document_evidence_photos`).
- Documento de reclamo: tipo, número, método y un HMAC-SHA-256 del código o de la foto normalizada; sin contenido crudo del QR. La **foto de soporte** se guarda cifrada en `document_evidence_photos` (clave derivada de `VIE_SECRET`), vence a los **12 meses** y tiene un barrido propio (`limpiar_fotos_documento_vencidas`); solo la pueden ver guarda y administración del conjunto, no el residente. El número y la firma son visibles para guarda y administración; el residente solo ve tipo, método y el resultado del cotejo posterior. Los cotejos de guarda o administración quedan en `package_document_checks` (append-only) mientras viva el paquete.
- Minimización: ID de visitante opcional, visitantes sin cuenta; celular del visitante obligatorio en visitas activas y del destinatario en paquetes de no registrados (móvil con WhatsApp), y opcional en perfiles.
- Soporte: el issue y los assets son públicos; el formulario exige consentimiento. Los reportes y adjuntos se conservan para seguimiento y **no tienen purga automática**: definir plazo y borrado.
- Asistente de soporte: al proveedor del modelo solo se envían la pregunta escrita por la persona y extractos de la wiki pública; no se envían datos de residentes, visitas, paquetes, cuentas ni documentos. El contador diario (`asistente_uso_diario`) guarda solo la fecha UTC y la cantidad de solicitudes; la configuración no incluye datos personales.
- Pendiente del responsable (empresa y/o administración, no del software): aviso de privacidad en portería, autorización de visitantes, canal de derechos y contrato de encargo con el proveedor.
