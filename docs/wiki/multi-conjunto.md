**Idioma / Language:** Español | [English](multi-conjunto-en) | [Português](multi-conjunto-pt) | [Français](multi-conjunto-fr)

# Modo multi conjunto

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

El **modo multi conjunto** permite operar varios conjuntos de una misma **organización** con una sola cuenta de administración, el rol **administrador de organización (`org_admin`)**, un solo segundo factor TOTP y un selector de conjunto activo en la cabecera. Se usa cuando una empresa de seguridad, una inmobiliaria o una administración multi-sitio gestiona más de un conjunto y quiere evitar una cuenta `admin` con su propio 2FA por cada uno. Solo opera conjuntos activos de su propia organización y no da acceso a `/plataforma`.

## Cómo funciona

1. Entras por `/login` con el código de tu organización (`org-<slug>-<id>`), tu usuario y tu clave. El código no es el de un conjunto: es el de la organización.
2. Configuras o escribes tu único código TOTP de 6 dígitos. La etiqueta en tu app TOTP es `<usuario>@<org.code>`.
3. La app abre el conjunto activo en `/admin`. Desde la cabecera cambias a cualquier otro conjunto activo de la organización sin cerrar sesión ni pedir el 2FA otra vez.
4. Todas las operaciones se aplican al conjunto activo y quedan en su control de ediciones.

```mermaid
flowchart LR
  A[Ingreso con código org-...] --> B[Un solo 2FA TOTP]
  B --> C[Conjunto activo en la cabecera]
  C --> D[Operas /admin del conjunto activo]
  C --> E[Cambias a otro conjunto activo sin volver a iniciar sesión]
```

![Selector de conjunto activo en la cabecera con el buscador de conjuntos.](multi-conjunto-selector-es.webp)

*Ejemplo de la app: Selector de conjunto activo en la cabecera con el buscador de conjuntos.*

## Qué puede hacer la cuenta org_admin

- Operar cualquier conjunto **activo** de su propia organización en `/admin`, `/admin/cuentas`, `/admin/historial`, `/admin/paquetes/csv`, `/suscripcion`, `/cuenta` y `/soporte`.
- Ver en `/cuenta` el nombre de la organización, su código `org-...` con botón para copiar, el conjunto activo y el formulario de contacto.
- Cambiar de conjunto desde `/suscripcion` con el botón **Operar este conjunto**, o desde el selector de la cabecera en cualquier pantalla.
- Conservar las cuentas `admin` locales que ya existían en cada conjunto. La cuenta `org_admin` no duplica cuentas `admin` al agregar conjuntos adicionales.

**Límites:** la cuenta `org_admin` no entra a `/plataforma` ni a las APIs de plataforma; no ve ni puede cambiar a conjuntos de otra organización; no puede operar conjuntos inactivos ni desactivar su propio 2FA obligatorio. Las cuentas `org_admin` no consumen el cupo de cuentas de cada conjunto.

## Cómo cambiar de conjunto

En la cabecera hay un botón con el nombre del conjunto activo. Al pulsarlo se abre el diálogo **Cambiar de conjunto**, que permite:

- buscar por nombre o código del conjunto;
- ver hasta 20 conjuntos activos y escribir para filtrar el resto;
- elegir el conjunto destino y continuar en la misma pantalla administrativa.

El cambio conserva la sesión y el segundo factor: no hace falta salir ni volver a escribir el código TOTP.

## Protección entre pestañas

Si cambias de conjunto en otra pestaña, la app te avisa antes de guardar cambios desde una pestaña desactualizada. Esa pestaña muestra un aviso con un botón de recarga y rechaza las mutaciones para que no escribas en el conjunto equivocado. Recarga la pestaña y repite la acción. En `/suscripcion`, los formularios de pago, cancelación, pago manual y compra de conjuntos aplican la misma protección.

## Estados especiales

| Situación | Qué pasa |
|---|---|
| El conjunto activo tiene la suscripción vencida | Entrar a `/admin` redirige a `/suscripcion`, pero el selector sigue disponible para cambiar a otro conjunto vigente. |
| El conjunto activo se desactiva mientras trabajas | En la siguiente petición la app te pasa al primer conjunto activo que quede y muestra un aviso arriba. |
| La organización no tiene conjuntos activos | Las pantallas operativas redirigen a `/org/sin-conjuntos` y las APIs operativas responden `403`. Sigues teniendo acceso a `/cuenta`, `/soporte` y tus datos de perfil. |
| La cuenta intenta operar un conjunto de otra organización | La app responde `404`; el conjunto no aparece en el selector. |

## Cómo se obtiene

- **Autoservicio con el plan Organización:** desde `/suscribirse` eliges **VIE Organización**, defines tu código `org-...` y contratas entre 2 y el tope vigente (10 conjuntos por defecto). La app crea una única cuenta `org_admin` en lugar de duplicar administraciones locales. Puedes agregar conjuntos desde `/suscripcion` mientras no alcances el tope; al alcanzarlo, el aviso de ventas indica el correo de contacto.
- **Alta desde plataforma:** la superadministración crea la cuenta `org_admin` en `/plataforma/organizaciones/{id}` y envía la invitación de un solo uso, válida por 72 horas. Al activar su clave, el usuario entra con el código de la organización y configura su 2FA.

## Ver también

- [Administración](administracion): pantallas y tareas de cada conjunto.
- [Empresa de seguridad](empresa-de-seguridad): organizaciones, conjuntos y suscripciones desde `/plataforma`.
- [Cuentas](cuentas): invitaciones, contraseñas, 2FA y permisos por rol.
- Detalle técnico del rol en [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md).
