# Sesión única por cuenta

[Español](sesion-unica.md) | [English](sesion-unica-en.md) | [Português](sesion-unica-pt.md) | [Français](sesion-unica-fr.md)

Cada cuenta de VIE tiene una sola sesión activa a la vez. Cuando la misma cuenta completa un inicio de sesión en otro dispositivo, la sesión anterior deja de servir en su siguiente petición. Este documento explica el flujo para personas usuarias y soporte: qué ve el dispositivo desplazado, cómo se comporta con 2FA, qué acciones cierran la sesión y cómo se revierte el cambio.

## Qué es «sesión única»

Una cuenta es personal: no está pensada para usarse al mismo tiempo en dos puestos. El inicio de sesión completo más reciente gana. Se considera completo cuando la persona escribe su clave y, si la cuenta tiene 2FA activo, también supera el segundo factor con su app o con un código de respaldo.

Al completar ese inicio de sesión, el servidor emite una sesión nueva y reemplaza la anterior. El dispositivo anterior no se entera hasta su siguiente petición: una página lo redirige a `/login` y una acción JSON responde `401`. En ambos casos debe volver a iniciar sesión para continuar; al hacerlo, la sesión que estaba vigente en el otro dispositivo se cierra.

```mermaid
sequenceDiagram
  participant A as Dispositivo A
  participant S as Servidor
  participant B as Dispositivo B
  A->>S: Inicia sesión completo (clave y 2FA si aplica)
  S-->>A: Sesión vigente
  Note over A,B: La cuenta solo admite una sesión activa
  B->>S: Inicia sesión completo (clave y 2FA)
  S-->>B: Sesión nueva; la anterior queda reemplazada
  A->>S: Siguiente petición
  S-->>A: Redirige a /login o responde 401
```

## Qué ve el dispositivo desplazado

- En `/login` aparece un aviso fijo con `role="alert"`: «Tu cuenta inició sesión en otro dispositivo y esta sesión se cerró. Si estabas escribiendo algo, esos datos no se guardaron. Si no fuiste tú, cambia tu clave.»
- El aviso sigue visible si se recarga `/login` o si un intento de inicio de sesión falla. Desaparece cuando el inicio de sesión termina bien.
- En las acciones que envían datos sin recargar la página (por ejemplo, guardar un formulario o un botón de una tabla), la app muestra un error con el detalle de que la sesión fue reemplazada y pide volver a iniciar sesión; no lo presenta como un vencimiento normal de sesión.
- Lo que la persona estaba escribiendo en ese dispositivo no se guarda. Si iba a cambiar de dispositivo a mitad de una tarea, conviene guardar antes.
- Si no reconoce el inicio de sesión, debe cambiar su clave desde **Mi perfil** o pedir a administración que la asigne; el cambio cierra todas las cookies de la cuenta.
- Al iniciar sesión de nuevo se llega al inicio del rol, no a la pantalla donde estaba antes.
- El aviso de «otro dispositivo» solo aparece cuando la sesión fue reemplazada por un inicio de sesión completo. Si la sesión se cerró por cerrar sesión, por un reinicio de 2FA, por desactivación, por cambio de clave o porque la cookie es anterior al despliegue, la app pide iniciar sesión de nuevo sin ese aviso.

## Con 2FA activo

Cuando la cuenta tiene 2FA, escribir la clave en otro dispositivo **no** desplaza la sesión vigente: el servidor solo guarda una sesión previa de corta duración para pedir el código.

La sesión anterior se reemplaza únicamente al completar el segundo factor:

- con el código de 6 dígitos de la app de autenticación;
- o con un código de respaldo de un solo uso.

Cada código de respaldo sirve una vez. El consumo del código y la sesión nueva se guardan juntos: si la creación de la sesión falla, el código no se quema y puede reintentarse.

## Cerrar sesión

- **Cerrar sesión** invalida la sesión en el servidor además de borrar la cookie del navegador. Una cookie copiada antes del cierre ya no sirve después.
- Cerrar sesión desde un dispositivo desplazado no cierra la sesión vigente de la cuenta: solo limpia la cookie local de ese navegador.
- El cierre condicional solo borra la sesión si la cookie coincide con la sesión vigente en la cuenta.
- El enlace **Salir** usa `GET /logout`, igual que antes. La cookie `SameSite=Lax` no viaja en peticiones de terceros como `<img>`, así que otro sitio no puede invalidar la sesión en el servidor con un subrecurso; una navegación de nivel superior desde otro sitio sí puede llevar a `/login` y cerrar la sesión (sin exponer datos), y la persona vuelve a entrar cuando quiera.
- Si la base de datos no responde al invalidar la sesión en el servidor, el navegador borra igualmente su cookie; el hash de la sesión queda hasta el siguiente inicio de sesión de la cuenta o hasta que expire la cookie (12 h).

## Dispositivo perdido o cambio de clave

- Si se pierde un dispositivo, entrar desde otro desplaza la sesión del dispositivo perdido en cuanto la cuenta completa el inicio de sesión.
- Si se sospecha que otra persona conoce la clave, cambiarla cierra todas las sesiones y cookies de la cuenta; hay que volver a entrar con la clave nueva.
- Administración puede cerrar la sesión de una cuenta sin esperar a que la persona la use: al asignar una clave, al reiniciar su 2FA (por administración o por consola de plataforma), al desactivar la cuenta o, en plataforma, al devolver un administrador activo a estado pendiente con una invitación nueva.

| Acción | Sesión activa |
|---|---|
| Cambiar la clave propia | Se cierra |
| Administración asigna una clave | Se cierra |
| Administración o consola de plataforma reinicia el 2FA | Se cierra; hay que entrar de nuevo y reconfigurar el 2FA |
| Desactivar la cuenta | Se cierra |
| Regenerar la invitación de un administrador activo (queda pendiente) | Se cierra; además pierde el 2FA |
| Editar perfil, contactos, torre o apartamento | Se conserva |
| Cambiar idioma, cámara, tema o modo developer | Se conserva |
| Activar o desactivar el 2FA propio, o regenerar códigos de respaldo | Se conserva |

## Despliegue y reversión

- Al desplegar este cambio, las sesiones abiertas antes piden iniciar sesión de nuevo.
- El dato nuevo es la columna `users.sesion_hash` (nullable, solo el hash del identificador de sesión). No cambia el vencimiento de 12 horas, ni el 2FA, ni los roles, ni las cookies de conjunto.
- Para revertir, se revierte el cambio de código: la columna nullable queda sin efecto y no hay que borrar datos ni deshacer migraciones. Un retroceso de emergencia deja de aplicar la sesión única; las cookies emitidas antes del despliegue podrían volver a valer hasta 12 horas con el código anterior.

## Documentos relacionados

- [Cuentas e invitaciones](https://github.com/mapacho314/VIE/wiki/cuentas) (wiki)
- [2FA para administración y plataforma](2fa-admin.md)
- [Política de PII](pii.md)
