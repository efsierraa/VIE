# Administrador de organización (`org_admin`)

El rol `org_admin` permite que una persona de una empresa de seguridad, inmobiliaria o administración multi-sitio opere varios **conjuntos** pertenecientes a una misma **organización** con una sola cuenta y un solo segundo factor TOTP, sin tener acceso a `/plataforma` ni a conjuntos de otras organizaciones.

## Problema que resuelve y alcance

Antes de `org_admin` (#467), administrar 100 o 500 conjuntos dentro de la misma organización exigía mantener 100 o 500 cuentas `admin` separadas con 2FA independiente.

- **Qué puede hacer un `org_admin`:** operar cualquier conjunto **activo** de su propia organización en `/admin`, `/admin/cuentas`, `/admin/historial`, `/admin/paquetes/csv`, `/suscripcion`, `/cuenta`, `/soporte` y las APIs administrativas asociadas, cambiando de conjunto activo desde la cabecera sin cerrar sesión ni repetir el 2FA.
- **Qué no puede hacer:** acceder a `/plataforma` ni a `/api/plataforma/*` (`403`), ver o cambiar a conjuntos de otra organización (`404`), desactivar su propio 2FA obligatorio (`400`) ni operar conjuntos inactivos.

## Modelo de datos e identidad

- `Organization.code` (`VARCHAR(40)`, único sin distinguir mayúsculas): código de acceso exclusivo de la organización con formato `org-...` (`^org-[a-z0-9][a-z0-9-]{1,35}$`). En el alta autoservicio del **plan Organización** (`/suscribirse`, 2–10 conjuntos), el comprador elige su propio `codigo_organizacion` (autocompletado editable `org-<slug>`); en organizaciones creadas por `/plataforma` o de un solo conjunto se genera automáticamente con `generar_codigo_organizacion_unico`. Ningún conjunto ni importación CSV puede usar el mismo código que una organización.
- `User.organization_id` (`INTEGER`, FK a `organizations.id`): solo se asigna cuando `User.role == "org_admin"`. Para `org_admin`, `User.conjunto_id` permanece siempre `NULL`. `User.pendiente_activacion_pago` (`BOOLEAN`, por defecto `False`) es `True` únicamente para cuentas `org_admin` nacidas inactivas en un alta pagada de `/suscribirse` esperando su primer pago aprobado o manual; se consume atómicamente en ese primer pago o al intervenir desde `/plataforma` para impedir reactivar cuentas revocadas. La limpieza de cuentas `org_admin` al purgar una prueba vencida (`app/pruebas_gratuitas.py`) o al cumplirse la retención de 6 meses sobre el 100 % de los conjuntos de la organización (`app/retencion_suscripciones.py`) se ejecuta explícitamente mediante `purgar_org_admins_organizacion` para garantizar el mismo comportamiento en PostgreSQL y SQLite.
- Índices únicos parciales separados:
  - `uq_users_superadmin_username_hash`: `username_hash` único para `superadmin` (`conjunto_id IS NULL AND organization_id IS NULL`).
  - `uq_users_org_admin_username_hash`: `(organization_id, username_hash)` único para `org_admin` (`organization_id IS NOT NULL AND conjunto_id IS NULL`).
  - Así un `org_admin` nunca colisiona con cuentas `admin`, `guarda` o `residente` locales dentro de los conjuntos ni con `superadmin`.

## Flujo de autenticación, sesión y contexto activo

```mermaid
sequenceDiagram
  autonumber
  actor OA as org_admin
  participant W as Web (/login, /org/cambiar-conjunto)
  participant A as Auth & Tenancy
  participant DB as Base de datos

  OA->>W: POST /login (código=org.code, usuario, clave)
  W->>DB: Busca Organization.code + User(role=org_admin, organization_id)
  W-->>OA: 303 /login/2fa-setup o /login/2fa (etiqueta usuario@org.code)
  OA->>W: Código TOTP (6 dígitos)
  W->>A: Firma cookie de sesión con {uid, v, sid, cid=primer_conjunto_activo}
  OA->>W: GET /admin
  A->>DB: Valida que cid pertenezca a user.organization_id y active=True
  A->>A: Fija user._conjunto_activo_id en memoria (NO muta user.conjunto_id)
  OA->>W: POST /org/cambiar-conjunto (conjunto_id=B, Origin verificado)
  W->>A: Re-firma cookie con cid=B preservando sid (sesión única vigente)
  OA->>W: Mutación desde pestaña vieja (X-Vie-Conjunto-Id=A)
  A-->>OA: 409 Conflict (X-Vie-Error: conjunto_cambiado)
```

### Reglas de seguridad clave

1. **Nunca mutar `User.conjunto_id`:** el conjunto activo del `org_admin` vive únicamente en los atributos en memoria `_conjunto_activo_id` y `_conjunto_activo`, accesibles mediante `app.tenancy.conjunto_activo(user)`, `conjunto_activo_id(user)` y `exigir_conjunto(user)`. `User.conjunto_id` en la base de datos permanece `NULL` en todo momento.
2. **Validación en cada petición:** `current_user_or_none` firma el `cid` dentro de la cookie de sesión y valida en la base de datos que ese conjunto siga perteneciendo a `user.organization_id` y esté `active=True`.
3. **Protección multi-pestaña (`409 Conflict` y formularios POST):** `app/static/js/org_switcher.js` intercepta las peticiones `POST`, `PUT`, `PATCH` y `DELETE` del mismo origen y adjunta la cabecera `X-Vie-Conjunto-Id` con el conjunto cargado al abrir la pestaña. Si otra pestaña cambió de conjunto activo, el servidor rechaza la mutación con `409 Conflict` y `X-Vie-Error: conjunto_cambiado`, y la interfaz muestra un aviso con botón de recarga para impedir escribir en el edificio equivocado. En `/suscripcion`, los formularios POST nativos (`/suscripcion/pagar`, `/suscripcion/cancelar`, `/suscripcion/manual` y `/suscripcion/organizacion/conjuntos`) envían además `conjunto_id_esperado` para rechazar cualquier acción lanzada desde una pestaña desactualizada.
4. **Sesión única preservada:** `POST /org/cambiar-conjunto` valida CSRF (`Origin`/`Referer`) y re-firma la cookie conservando el mismo `sid`, sin revocar la sesión actual ni romper el límite de sesión única.
5. **Auditoría en el conjunto activo:** toda operación administrativa del `org_admin` registra `EditLog` y eventos con el `conjunto_id` activo devuelto por `exigir_conjunto(user)`.

## Estados límite

| Estado | Comportamiento |
|---|---|
| **Conjunto activo con suscripción vencida** | `/admin` redirige a `/suscripcion`, pero el selector de conjunto (`/api/org/conjuntos/buscar` y `POST /org/cambiar-conjunto`) sigue habilitado (`permitir_vencida=True`) para que el `org_admin` nunca quede atrapado y pueda cambiar a otro conjunto vigente. |
| **Conjunto activo desactivado en caliente** | En la siguiente petición, la app reasigna automáticamente al primer conjunto activo restante de la organización y muestra un aviso en la parte superior. |
| **0 conjuntos activos en la organización** | Las pantallas operativas (`/admin*`) redirigen a `/org/sin-conjuntos` y las APIs operativas responden `403`. El `org_admin` conserva acceso a `/cuenta`, `/soporte` y `/api/me/*` para gestionar su perfil y contactar soporte. |

## Alta en autoservicio y gestión desde `/plataforma`

Existen dos vías de alta para `org_admin`:

1. **Autoservicio en `/suscribirse` (plan Organización, 2–10 conjuntos):** al seleccionar **VIE Organización**, el comprador define su `codigo_organizacion` (`org-...`) y la app crea una sola cuenta `org_admin` (sin duplicar cuentas `admin` locales por edificio). En prueba gratuita el `org_admin` y el primer conjunto nacen activos; en alta pagada el `org_admin` nace inactivo con `pendiente_activacion_pago=True` y se activa atómicamente con el primer pago aprobado o manual de cualquier conjunto del lote inicial. La cookie firmada corta `vie_org_alta` (`HttpOnly`, `path=/suscripcion`, sin PII) muestra únicamente `org.code` en `/suscripcion/estado/<token>` para comodidad del mismo navegador y nunca en `/suscripcion/confirmada` (donde carga GTM).
2. **Superadministración desde `/plataforma/organizaciones/{id}`:** puede crear, reenviar invitación, activar/desactivar y bloquear la auto-activación pendiente antes del primer cobro:

- `POST /api/plataforma/organizaciones/{org_id}/org-admins`
- `POST /api/plataforma/organizaciones/{org_id}/org-admins/{user_id}/invitar`
- `POST /api/plataforma/organizaciones/{org_id}/org-admins/{user_id}/toggle`
- `POST /api/plataforma/organizaciones/{org_id}/org-admins/{user_id}/bloquear-activacion`

Las cuentas creadas desde `/plataforma` nacen pendientes con invitación de un solo uso (`/invitacion/<token>`) válida por 72 horas. Al activar su contraseña, el usuario inicia sesión con el código de su organización (`org.code`) y activa su 2FA obligatorio con etiqueta `<usuario>@<org.code>`.

**Cupos y métricas:** las cuentas `org_admin` (`conjunto_id IS NULL`) no consumen el cupo local de cuentas de cada conjunto (25 en prueba gratuita / 10.000 en suscripción pagada), pero sí se contabilizan en los totales de usuarios de `/plataforma` para reflejar organizaciones operadas únicamente por `org_admin`.

## Selector accesible en la cabecera y pantallas de gestión

En `app/templates/base.html`, los usuarios `org_admin` ven un botón compacto con el conjunto activo que abre un diálogo nativo `<dialog id="dialogo-cambiar-conjunto" closedby="closerequest">` con búsqueda remota (`GET /api/org/conjuntos/buscar`, tope 20 resultados + indicador `has_more`), teclado completo (`ArrowDown`, `ArrowUp`, `Enter`, `Escape`) y controles táctiles de al menos 44 px en móvil.

- En `/cuenta`, el `org_admin` ve su organización, su código de acceso `org.code` con botón accesible para copiar (`command="--copy"` con respaldo de clic), su conjunto activo (o el aviso de 0 conjuntos activos), su formulario de contacto, el formato de códigos aclarando que aplica solo al conjunto activo y el enlace a `/admin/soporte`.
- En `/suscripcion`, el `org_admin` ve su código `org.code` copiable, puede saltar a cualquier otro conjunto activo de su organización con **Operar este conjunto** (`POST /org/cambiar-conjunto`), y al agregar conjuntos adicionales no se crean cuentas `admin` locales duplicadas (`Suscripcion.admin_id = None`).
- Al importar conjuntos por CSV desde `/plataforma`, `_correo_admin_organizacion` usa el correo de `org_admin` como respaldo cuando la organización no tiene cuentas `admin` locales.
