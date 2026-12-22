# QA visual — centro de costos del asistente por conjunto (#282)

Capturas de `/admin/asistente` y de la tarjeta de acceso de `/admin` tomadas con Chrome headless controlado por CDP (viewport exacto, `deviceScaleFactor: 1`) sobre una base SQLite aislada. El conjunto de prueba **Parque Norte** tiene clave API propia y configuración de costos; **Los Olivos** no tiene clave y muestra el onboarding de herencia.

## Capturas

- `activo-escritorio-1280.png`: `/admin/asistente` con clave propia a 1280 × 1000 (resumen, serie, clave, configuración resumida y exportación).
- `configuracion-escritorio-1280.png`: formulario de configuración de costos a 1280 × 1000.
- `activo-movil-390.png`: `/admin/asistente` con clave propia a 390 × 1200 (una columna, anclas desplazables y tarjeta de gasto).
- `configuracion-movil-390.png`: configuración de costos a 390 × 1200.
- `heredada-escritorio-1280.png`: `/admin/asistente` sin clave propia (onboarding) a 1280 × 1000.
- `heredada-movil-390.png`: onboarding sin clave propia a 390 × 1200.
- `admin-tarjeta-movil-390.png`: tarjeta `#asistente-acceso` en `/admin` a 390 × 1000.

## Medidas y resultado

`medidas.json` registra `scroll_width`, `client_width`, `scroll_height`, `body_scroll_width` y `overflow` por captura, con bloque `metadata` de fecha, rama, commit, servidor y navegador. En las siete vistas `scroll_width === client_width` y `body_scroll_width === client_width`: no hay desbordamiento horizontal del documento a 1280 ni a 390 px. Las tablas anchas (precios, usuarios y eventos) quedan dentro de `.table-wrap` con desplazamiento interno.

Estados cubiertos en las capturas: clave propia activa, onboarding por herencia de plataforma, tarjeta de acceso en `/admin`. Los estados de clave ilegible, plataforma desactivada y error de carga están cubiertos por `tests/test_asistente_conjunto_282.py` (HTML y API); no se incluyó captura de esos estados para no dejar bases o sesiones de QA manipuladas.

## Límites de esta QA

- Las métricas de uso son eventos sintéticos deterministas con precios propios; no se llamó al proveedor real.
- El login y las cookies de sesión se prepararon contra el servidor local de QA; la clave API usada en la base de QA es de prueba y se eliminó junto con el resto de archivos temporales de `ignored/`.
- La prueba no evalúa lectores de pantalla reales ni dictado por voz; la verificación de foco, `aria-live`, `prefers-reduced-motion` y diálogos destructivos se cubre con pruebas de plantilla y navegación por teclado.
