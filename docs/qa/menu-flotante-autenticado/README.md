# Menú flotante en páginas autenticadas (#449)

El superadministrador `jefe` (`role=superadmin`) conserva el menú flotante en
`/plataforma`, `/admin/soporte` y `/condiciones`. En `/admin/soporte` la pestaña
**Soporte** queda activa y el asistente de soporte sigue ausente por diseño; en
`/condiciones` el menú muestra la navegación del rol y el asistente.

Capturas tomadas con Chromium headless contra un uvicorn local con SQLite aislada
(`ignored/debug_menu.db`), `VIE_ENFORCE_ADMIN_2FA=0` y sesión de `jefe` en el
código `plataforma`.

| Pantalla | 1280×800 | 390×844 |
|---|---|---|
| `/admin/soporte` con el menú abierto | `superadmin-admin-soporte-1280.png` | `superadmin-admin-soporte-390.png` |
| `/condiciones` con el menú abierto | `superadmin-condiciones-1280.png` | `superadmin-condiciones-390.png` |

## Medidas y comprobaciones

- `/admin/soporte` a 1280 px: panel del menú 208 × 178 px dentro del viewport;
  enlace activo **Soporte**; `scrollWidth - innerWidth = 0`.
- `/admin/soporte` a 390 px: FAB en `(316,4; 770,4)` con 54,4 px; panel 208 × 178 px;
  `scrollWidth - innerWidth = 0`.
- `/condiciones` a 390 px: pestañas **Plataforma**, **Estadísticas web**, **Soporte**
  y **Acerca de**; diálogo del asistente presente; `scrollWidth - innerWidth = 0`.
- `/admin/soporte` no emite `dialogo-asistente` ni `asistente.js`; el menú conserva
  las pestañas de navegación.
- `/soporte` sigue sin menú flotante ni asistente por la exclusión documentada de
  #148 (el FAB tapaba los controles del formulario).
