# Control de accesos (multi-conjunto)

- Alcance: cada cuenta pertenece a un conjunto. Visitas, paquetes, piscina, cuentas e historial se consultan filtrados por conjunto; cruzar devuelve 404.
- Plataforma: el superadministrador crea organizaciones, conjuntos y admins. No tiene conjunto y no ve datos operativos.
- Alta: admin crea la cuenta (una a una o CSV). Revisa torre/apto en residentes
  según la configuración de torre y etiquetas del conjunto
  (`docs/configuracion-conjunto.md`).
- Clave inicial: admin la asigna (`Clave`). El usuario la cambia en Mi perfil. Mínimo 8.
- Invitación de administradores: la plataforma crea la cuenta pendiente y entrega un enlace de un solo uso, vigente 72 h, que solo define la clave.
- 2FA: admin lo activa en su primer login. Pérdida de teléfono: otro admin usa **Cuentas → 2FA** con motivo. Queda en log y EditLog. El superadministrador también lo exige; su recuperación es `seed_platform.py --reset-2fa --usuario <usuario>`.
- Baja/cambio de turno: admin desactiva (`Desactivar`) el mismo día. Las sesiones mueren al desactivar (`active=false`); desactivar el conjunto bloquea a todos sus usuarios.
- Revisión trimestral: exporta cuentas, desactiva inactivos, confirma guardas vigentes. Anota fecha y quién en el historial de cambios de este archivo.
- Prohibido compartir usuarios. Un usuario = una persona.
- Datos personales: los campos PII se guardan cifrados en reposo o con HMAC ciego y se descifran solo en el servidor para roles autorizados; las exportaciones, notificaciones y logs aplican la política de [`docs/pii.md`](../pii.md). Las búsquedas parciales y el orden se conservan dentro del conjunto.
