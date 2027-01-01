**Idioma / Language:** Español | [English](cuentas-en) | [Português](cuentas-pt) | [Français](cuentas-fr)

# Cuentas e invitaciones

**Ejemplos de la app:** cada funcionalidad descrita incluye capturas reales de la app en este idioma; el asistente de soporte puede devolverlas en sus respuestas.

Las cuentas pertenecen a un conjunto y tienen uno de estos roles: `admin` (administración), `guarda`, `residente` o `piscina`. La superadministración de plataforma usa un código de acceso aparte (`plataforma`) y no es una cuenta de conjunto. Ver [Empresa de seguridad y plataforma](empresa-de-seguridad).

| Rol | Dónde trabaja | Torre/apto |
|---|---|---|
| `admin` | `/admin`, `/admin/cuentas`, `/admin/historial`, `/admin/soporte`. | No requeridos. |
| `guarda` | `/guarda` y `/guarda/paquetes`. | No requeridos. |
| `residente` | `/residente`. | Apartamento obligatorio; torre si el conjunto la usa. |
| `piscina` | `/piscina`. | No requeridos. |

La administración decide en `/admin` → **Configuración del conjunto** si el conjunto usa torre y cómo se llaman los campos de torre y apartamento. Las etiquetas cambian formularios, tablas, filtros, pases, mensajes y exportación sin reescribir datos históricos. Si la torre está desactivada, el campo desaparece de altas y edición, los residentes se guardan solo con apartamento y las cuentas históricas conservan su torre visible. Ver [`docs/configuracion-conjunto.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto.md) y su versión en inglés [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md).

![Inicio de sesión con código del conjunto, usuario, clave y selector de idioma en la cabecera.](login-es.webp)

*Ejemplo de la app: Inicio de sesión con código del conjunto, usuario, clave y selector de idioma en la cabecera.*

## Alta de una cuenta

Desde `/admin/cuentas` (administración del conjunto) o `/plataforma` (primer administrador de un conjunto):

1. Se crea la cuenta **inactiva** con nombres, apellidos, usuario, rol y al menos un contacto: correo o celular móvil con WhatsApp.
2. La app intenta enviar la invitación por **correo** y, si falta, está apagado o falla, por **WhatsApp**. Nunca envía ambos si el primero tuvo éxito.
3. Si no hay canal configurado o falla, la cuenta no se revierte: se muestra el enlace de invitación una sola vez con **Copiar enlace**, **Abrir WhatsApp** y **Abrir correo**.
4. El invitado abre `/invitacion/<token>`, define su clave (8 a 72 caracteres; los acentos y emojis cuentan como varios), queda activo y entra por `/login` con el código del conjunto.

```mermaid
stateDiagram-v2
  [*] --> pendiente: Cuenta creada con invitación
  pendiente --> activa: Invitado define su clave
  pendiente --> pendiente: Reenviar / nueva invitación (invalida la anterior)
  pendiente --> inactiva: Desactivar (revoca el enlace)
  activa --> inactiva: Desactivar
  inactiva --> activa: Activar
```

![Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.](admin-cuentas-es.webp)

*Ejemplo de la app: Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.*

![Lista de cuentas del conjunto con rol, estado, invitación y acciones de administración.](admin-cuentas-lista-es.webp)

*Ejemplo de la app: Lista de cuentas del conjunto con rol, estado, invitación y acciones de administración.*

![Página de invitación donde la persona invitada define su clave antes de su primer ingreso.](invitacion-es.webp)

*Ejemplo de la app: Página de invitación donde la persona invitada define su clave antes de su primer ingreso.*

## Invitaciones

- La invitación dura **72 horas**, sirve una sola vez y se regenera desde la misma cuenta.
- **Reenviar invitación** o **Nueva invitación** genera un enlace nuevo e invalida el anterior.
- Mientras la cuenta esté pendiente de invitación **no se puede asignar clave manualmente ni activar**.
- La lista de cuentas muestra el estado `pendiente de invitación`, `invitación vencida` o `invitación revocada`.
- La lista de cuentas se pagina de 50 en 50 con el total ya visible en el resumen, «Página X de Y» y salto directo a la página; los filtros se conservan y la vista vuelve a **Cuentas** al cambiar de página.
- Desactivar la cuenta revoca el enlace pendiente.
- La invitación se envía solo si hay una URL pública HTTPS válida; si no, queda el enlace manual (en HTTP local usa el origen del navegador).
- La invitación se redacta en el idioma guardado en la cuenta invitada; si no tiene preferencia, usa el idioma activo de la petición de quien la envía y, por defecto, español. El selector de la cabecera actualiza la preferencia de la cuenta con sesión iniciada.

![Página de invitación donde la persona invitada define su clave antes de su primer ingreso.](invitacion-es.webp)

*Ejemplo de la app: Página de invitación donde la persona invitada define su clave antes de su primer ingreso.*

![Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.](admin-cuentas-es.webp)

*Ejemplo de la app: Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.*

## Contraseña y 2FA

- La clave debe tener entre 8 y 72 caracteres; los acentos y emojis cuentan como varios. Se cambia en **Mi perfil** (`/cuenta` → **Cambiar mi clave**).
- Cuando la cuenta ya está activa, administración puede asignar una clave desde **Cuentas**.
- **2FA TOTP obligatorio** para administración y plataforma: sin código de 6 dígitos no se entra a `/admin` ni a `/plataforma`. Guarda y residente pueden activarlo u omitirlo.
- Cada cuenta que activa 2FA recibe 8 códigos de respaldo de un solo uso. Administración puede reiniciar el 2FA de otra cuenta de su conjunto con un motivo; el superadministrador de plataforma se recupera por consola (`seed_platform.py --reset-2fa`). Ver [`docs/2fa-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/2fa-admin.md).

![Segundo factor: la app pide el código de 6 dígitos de la app TOTP.](login-2fa-es.webp)

*Ejemplo de la app: Segundo factor: la app pide el código de 6 dígitos de la app TOTP.*

![Primer acceso de administración: QR y secreto para activar el segundo factor en una app TOTP.](login-2fa-setup-es.webp)

*Ejemplo de la app: Primer acceso de administración: QR y secreto para activar el segundo factor en una app TOTP.*

![Códigos de respaldo de un solo uso que se muestran una sola vez al activar el segundo factor.](login-2fa-respaldo-es.webp)

*Ejemplo de la app: Códigos de respaldo de un solo uso que se muestran una sola vez al activar el segundo factor.*

![Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.](cuenta-es.webp)

*Ejemplo de la app: Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.*

## Sesión única

- Cada cuenta tiene una sola sesión activa: al completar el inicio de sesión en otro dispositivo (clave y, si hay 2FA, también el segundo factor) se cierra la sesión anterior. La cuenta es personal; no la compartas en dos puestos a la vez.
- El dispositivo desplazado ve un aviso en `/login` («Tu cuenta inició sesión en otro dispositivo y esta sesión se cerró…») y, si intenta una acción, la app muestra un error de sesión reemplazada. Lo que no se haya guardado se pierde: guarda antes de cambiar de dispositivo.
- Con 2FA activo, escribir la clave sola no desplaza la sesión vigente; hace falta completar el segundo factor (código de la app o respaldo de un solo uso).
- Cerrar sesión invalida la sesión en el servidor. Si se pierde el dispositivo, entrar desde otro lo invalida; si sospechas que alguien conoce tu clave, cámbiala desde **Mi perfil** para cerrar todas las cookies de la cuenta.
- Administración también cierra la sesión de una cuenta al asignarle una clave, al reiniciar su 2FA, al desactivarla o, en plataforma, al regenerar la invitación de un administrador activo.
- Detalle técnico y operativo: [`docs/sesion-unica.md`](https://github.com/mapacho314/VIE/blob/main/docs/sesion-unica.md).

![Aviso en el inicio de sesión cuando la cuenta inició sesión en otro dispositivo y esta sesión se cerró.](sesion-reemplazada-es.webp)

*Ejemplo de la app: Aviso en el inicio de sesión cuando la cuenta inició sesión en otro dispositivo y esta sesión se cerró.*

## Importar usuarios por CSV

Administración → **Importar usuarios desde CSV** crea cuentas **activas** con la columna `clave`; es distinto de **Nueva cuenta**, que crea cuentas pendientes de invitación.

- Encabezado obligatorio, en orden: `nombres,apellidos,usuario,clave,rol,torre,apartamento`; opcionalmente `celular,email` al final (si usas `email`, `celular` debe venir antes).
- `usuario`: snake_case, de 3 a 50 caracteres, único dentro del conjunto.
- `clave`: mínimo 8 caracteres.
- `rol`: `residente`, `guarda`, `piscina` o `admin`.
- `torre` y `apartamento`: para residentes, apartamento obligatorio y torre obligatoria solo si el conjunto usa torre; vacíos para los demás roles. Con torre desactivada, la columna `torre` debe existir pero puede ir vacía y su valor se ignora.
- `celular`: 7 a 15 dígitos; el perfil del país decide el prefijo y las reglas (Colombia: 10 dígitos que empiezan por 3 reciben 57; México: 10 nacionales reciben 52; Estados Unidos y Canadá: 10 nacionales reciben 1; Brasil: 11 nacionales reciben 55). Estados Unidos y Canadá comparten el indicativo `+1` y no se distinguen por los dígitos. `email` se guarda en minúsculas.
- Si una fila falla, el resto se importa igual y al final se listan los errores con su número de línea.
- Archivo UTF-8 (o CSV clásico de Windows); el importador espera comas. Hay un ejemplo en `/static/ejemplo_usuarios.csv` y el formato completo en el [README](https://github.com/mapacho314/VIE#importar-usuarios-por-csv).

![Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.](admin-cuentas-es.webp)

*Ejemplo de la app: Pantalla /admin/cuentas con el alta de una cuenta y la importación de usuarios desde CSV.*

## Contactos y perfil

La administración del conjunto ve el país en modo lectura en `/admin/cuentas`, y cada persona lo ve en **Mi perfil** (`/cuenta`) cuando su cuenta tiene conjunto. Solo la superadministración cambia el país desde `/plataforma`. Detalle en [`docs/paises.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises.md).

Cada persona actualiza sus datos en **Mi perfil** (`/cuenta`):

- **Mi celular y correo:** opcionales en el perfil. El celular es el WhatsApp para avisos de paquetes y el correo es el otro contacto para recibirlos; los avisos al residente salen a los contactos de su cuenta si el canal está activo, y el QR firmado del residente solo se envía a esos contactos. Los destinatarios no registrados pueden recibir el aviso en el correo o celular indicados al registrar el paquete, sin usar el contacto del guarda. El correo de la cuenta no es el correo del visitante: el del visitante se guarda por visita, cifrado, y solo lo ve y corrige el residente dueño en sus visitas activas (el guarda o la administración en ingresos manuales según sus reglas).
- **Formato de los códigos del conjunto:** solo administración elige entre **código de barras** (predeterminado) y **QR**. La elección aplica a todos los pases y reclamos del conjunto, sin importar el rol; el resto de las cuentas ve el formato actual sin control. Los cambios de administración quedan en el control de ediciones.
- **Verificación en dos pasos** y **Cambiar mi clave**. Los botones de acción de cada sección, como **Reconfigurar segundo factor** y **Regenerar códigos de respaldo**, quedan separados entre sí y envuelven sin tocarse en móvil y escritorio.

Detalle técnico de mensajería e invitaciones: [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.](cuenta-es.webp)

*Ejemplo de la app: Pantalla Mi perfil con datos, contactos, formato de códigos del conjunto, 2FA y cambio de clave.*
