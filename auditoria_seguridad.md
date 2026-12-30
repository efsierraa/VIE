# Auditoría de seguridad — VIE

**Fecha:** septiembre de 2026 · **Alcance:** código de `main` (commit `20d458a` y anteriores) + despliegue en Render/Neon
**Método:** revisión manual de código, pruebas automatizadas (pytest), mapeo a los Criterios de Confianza (TSC) de SOC 2, OWASP Top 10 y ASVS nivel 1-2.

---

## 1. Veredicto sobre SOC 2 (la respuesta honesta)

**SOC 2 no se "cumple" con código.** Es una auditoría de la **organización** que opera el servicio: políticas escritas, gente responsable, procesos repetibles, evidencia durante meses y un auditor externo (AICPA) que emite un dictamen Tipo I o Tipo II.

Lo que sí se puede —y es lo que hicimos— es auditar si el **software** implementa los controles técnicos que el criterio de **Seguridad** de SOC 2 (Common Criteria CC6-CC9) espera de una aplicación web. Conclusión:

> **VIE implementa hoy los controles técnicos esenciales del criterio de Seguridad** para una app de su tamaño. La conformidad formal SOC 2 exige una entidad operadora con gestión de riesgos documentada — algo que corresponde a quien despliegue y opere la app (una administración de conjunto, una empresa de software), no al software libre en sí.

Para VIE el marco de referencia práctico es doble:

1. **OWASP ASVS nivel 1-2**: requisitos técnicos verificables en código (donde este trabajo se enfoca).
2. **Ley 1581/2012 (habeas data, Colombia)**: el responsable es quien decide el tratamiento. En el modelo multiempresa, la empresa de seguridad lo es de la operación que administra, y la administración y el consejo de los datos que deciden. VIE es la herramienta. Ver §7.

## 2. Controles verificados y vigentes (lo que ya cumplía)

| Control | Evidencia en el código | Criterio SOC 2 |
|---|---|---|
| Claves con hash bcrypt (nunca en texto plano) | `app/auth.py` | CC6.1 |
| Sesiones firmadas: HttpOnly, SameSite=Lax, Secure en producción, expiración 12 h; atadas a una huella de la clave para invalidarlas al cambiarla | `app/auth.py` | CC6.1 |
| Autorización por rol (admin/guarda/residente/piscina) y por propietario del recurso — sin IDOR: residente solo accede a sus visitas/paquetes; el rol piscina solo registra entradas y salidas del área común | `app/auth.py`, routers | CC6.2, CC6.3 |
| QR firmados con HMAC; **sal separada por dominio** (visita ≠ paquete); un solo uso verificado en BD; vigencia en BD, no en el papel; **marca de tiempo de emisión validada** contra la vida del registro (margen de reloj de 5 min) | `app/security.py`, `api.py` | CC6.1, CC6.7 |
| Consultas parametrizadas con ORM (sin inyección SQL); SQL crudo solo en migraciones con cadenas fijas | `app/database.py`, `main.py` | CC7.1 |
| HTTPS obligatorio (Render) + cookies Secure en producción + TLS hacia la base (Neon `sslmode=require`) | `render.yaml`, `database.py` | CC6.6 |
| Datos mínimos: identificación del visitante opcional; visitantes no crean cuentas; el rol piscina se crea sin torre ni apartamento | `api.py` | C8.1 (privacidad) |
| Retención: fotos de paquetes entregados se borran a los 30 días; visitas y paquetes terminales se purgan a los 12 meses (automático) | `api.py::limpiar_fotos_vencidas`, `purgar_visitas_antiguas`, `purgar_paquetes_antiguos` | C8.1 |
| Foto de soporte del documento: se valida/re-codifica sin EXIF y se cifra en `document_evidence_photos` (clave derivada de `VIE_SECRET`), retención 12 meses, solo guarda/admin del conjunto, purga con el registro o por vencimiento | `app/evidencia_foto.py`, `app/models.py`, `app/routers/api.py`, `tests/test_documentos_identidad.py` | CC6.1, CC6.3, CC6.7, C8.1 |
| Evidencia de documento de no registrado: el servidor analiza el contenido y calcula un HMAC-SHA-256 canónico (no confía en una firma del cliente); solo guarda la firma, no el contenido crudo ni fotos de cédula. Cada cotejo posterior de guarda o administración se agrega a `package_document_checks` (append-only: quién, cuándo, formato, coincide), no sobrescribe los anteriores y también queda en el control de ediciones; el residente ve el resultado sin número ni firma. Las respuestas de confirmar, disputar y resolver usan `para_residente=True` para el residente | `app/documentos.py`, `app/models.py`, `app/routers/api.py`, `tests/test_documentos_identidad.py` | CC6.1, CC6.3, CC6.7, C8.1 |
| Secretos por variables de entorno, nunca en el repo; `generateValue` en Render | `security.py`, `render.yaml` | CC6.1 |
| Protección contra abuso: límite global por IP (token bucket con `429` y `Retry-After`), límites por ruta, tamaño máximo de solicitud (`413`), memoria acotada e IP real detrás de Render (`CF-Connecting-IP` y uvicorn sin proxy headers) | `app/limitador.py`, `app/main.py`, `render.yaml`, `tests/test_proteccion_ddos.py`, `docs/seguridad-ddos.md` | CC6.6, CC7.1, A1.3 |
| Plan de contingencia operativo si el servicio cae (método manual de siempre) | `pitch.md`, README | A1.3 (disponibilidad) |

### Módulo de soporte

Cualquier cuenta autenticada envía reportes con hasta cuatro imágenes o videos. El
servidor valida el MIME real, los límites por archivo y el total, y limita a cinco
reportes por hora por cuenta. Los adjuntos se guardan fuera de `app/static` con un nombre
aleatorio y solo se descargan con sesión de administración del mismo conjunto (el
superadministrador ve todos). El token de GitHub se lee del entorno y no se registra.

El issue y los assets son públicos. El formulario exige consentimiento explícito y
neutraliza las menciones `@`; aun así, una captura o un video puede contener datos
personales. Es una transferencia a GitHub (EE. UU.) que debe quedar cubierta por el aviso
de privacidad y el contrato de encargo del responsable.

**Pendiente**: los reportes y adjuntos no tienen purga automática. El disco de Render es
efímero, pero los assets ya publicados permanecen en GitHub. Falta definir plazo de
retención y borrado.

## 3. Hallazgos corregidos en esta auditoría

| ID | Severidad | Hallazgo | Corrección aplicada |
|---|---|---|---|
| H1 | **Alta** | Sin límite de intentos: fuerza bruta posible sobre login, códigos cortos y cambio de clave | `app/limitador.py`: login 10 fallos/10 min (por IP), escaneos 120/10 min, paquetes 60/10 min, cambio de clave 10 fallos/10 min → HTTP 429. Test incluido |
| H2 | **Alta** | Fotos de paquetes sin validación de contenido real y **con EXIF intacto** (¡incluía GPS y datos del dispositivo!) | `decodificar_foto()` con Pillow: valida imagen real, **re-codifica a JPEG eliminando todo EXIF**, reescala a máx. 1200 px en el servidor (el cliente no es de confianza). Tests incluidos |
| H3 | Media | Sin cabeceras de seguridad (CSP, nosniff, frame-options...) | Middleware en `main.py`: CSP estricta, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy (cámara solo misma origen), HSTS en producción |
| H4 | Media | JavaScript inline en plantillas impedía una CSP sin `unsafe-inline` | Todo el JS movido a `/static/js/*.js` con `defer`; el CDN del escáner va con **SRI** (integridad verificada) |
| H5 | Media | Política de claves débil (mínimo 6) | Mínimo **8** en API, formularios y CSV; documentado |
| H6 | Media | Secreto por defecto (`dev-secret-change-me`) operaba en silencio si no se configuraba | El arranque falla sin `VIE_SECRET`; `VIE_DEV=1` permite el modo local explícito |
| H7 | Media | Cero trazabilidad de eventos de seguridad | Logging estructurado: logins fallidos/exitosos, cambios y asignaciones de clave, altas/bajas de cuentas, importaciones CSV, entregas y cancelaciones de paquetes |

## 4. Riesgos aceptados con justificación

- **CSRF sin tokens**: los formularios con efectos usan JSON (no enviable cross-site sin CORS) y las cookies son SameSite=Lax. Aceptado para MVP; añadir tokens si algún día hay formularios POST con efectos que no sean JSON.
- **Códigos cortos adivinables**: 31^6 ≈ 887 millones de combinaciones + un solo uso + vigencia horaria + límite de 60 intentos/10 min por IP. Riesgo residual bajo para el contexto (portería de un conjunto).
- **Limitador en memoria**: se reinicia al redeploy o al despertar del servicio gratuito. Suficiente con una instancia; con varias, migrar a Redis (documentado en el módulo y en `docs/seguridad-ddos.md`).
- **IP detrás del proxy de Render**: resuelta con `VIE_CLIENT_IP_HEADER=cf-connecting-ip` y `uvicorn --no-proxy-headers` en `render.yaml`; en local se ignora la cabecera y se usa la IP del socket; con `X-Forwarded-For` se cuentan saltos desde la derecha. Detalle y fuentes en `docs/seguridad-ddos.md`.

## 5. Hallazgos pendientes (política, no código)

| Pendiente | Recomendación |
|---|---|
| Backups: Neon gratuito incluye restauración puntual (PITR) | Probar una restauración real cada trimestre y documentarla |
| Dependencias | Dependabot + `pip-audit` bloqueante después de `tests`; tests en SQLite y PostgreSQL; actions fijadas por SHA; autoaprobación de Dependabot por su workflow y auto-merge tras checks verdes; rama actualizada con `main` y reejecución del CI sobre el SHA de la PR si `pip-audit` tiene más de 10 minutos; excepción temporal justificada para `CVE-2026-137940` (issue #293) |
| Cuentas inactivas | Revisión trimestral por administración (la app ya permite desactivar) |
| 2FA | Obligatorio para administración y plataforma; opcional para los demás roles y exigido si se activa. El superadministrador se recupera por consola (`seed_platform.py --reset-2fa`) |
| Monitoreo | Revisar los logs de Render semanalmente (7 días de retención en el plan gratis) |
| Retención de soporte | Definir plazo y borrado de reportes y adjuntos; hoy no hay purga automática |

## 6. Camino para formalizar SOC 2 (si algún día se exige)

1. Definir alcance (el servicio VIE + los procesos de quien lo opera)
2. Gap assessment contra el TSC con un auditor
3. Escribir y ejecutar políticas 3-6 meses (acceso, incidentes, continuidad, proveedores Render/Neon, desarrollo seguro)
4. Auditoría **Tipo I** (diseño) → 6+ meses de evidencia → **Tipo II** (operación)
5. Costo realista: decenas de miles de dólares — solo tiene sentido para un operador comercial, no para el proyecto comunitario

## 7. Habeas data (Ley 1581/2012, Colombia)

La Ley 1581 distingue dos figuras: el **responsable** decide sobre la base de datos y el tratamiento; el **encargado** trata por cuenta del responsable. El rol no se deduce del nombre del software ni de quién opera la portería: depende de quién define para qué se usan los datos y cómo se tratan, y de lo que diga el contrato.

Con el modelo multiempresa de VIE, la **empresa de seguridad** es responsable de la operación que administra: crea organizaciones y conjuntos, gestiona las cuentas de su personal y decide cómo se registran visitas, paquetes y entregas. La **administración y el consejo** del conjunto son responsables de los datos sobre los que deciden —residentes, áreas comunes, PQRS y CCTV si el conjunto es el titular del sistema— y pueden ser corresponsables de la operación según el contrato. La supervisión del consejo, por sí sola, no la convierte en responsable.

| Rol | Quién | Qué implica |
|---|---|---|
| Titular | residentes, visitantes, domiciliarios, guardas | Conocer, actualizar, rectificar, revocar la autorización y presentar quejas ante la SIC. |
| Responsable | empresa de seguridad para la operación que decide; administración y consejo para los datos que deciden | Política y aviso de privacidad, autorización, atención de derechos, retención, seguridad e incidentes. |
| Encargado | proveedor que opera VIE por cuenta de la empresa o del conjunto; Render y Neon como subencargados | Tratar solo bajo instrucciones, con contrato, medidas de seguridad y devolución o borrado al terminar. |

VIE es el software. Si el proveedor que lo despliega u opera trata datos por cuenta de la empresa o del conjunto, actúa como encargado y necesita un contrato de encargo o transmisión con instrucciones, subencargados, transferencia internacional y devolución o borrado. Si la empresa o el conjunto lo autoalojan, no hay un encargado separado: el operador es el responsable.

**Datos tratados**: nombres y apellidos, usuario, clave (hasheada), cédula *opcional* del visitante, registro de entradas y salidas, fotos de paquetes y, en el módulo de soporte, los datos que el usuario decida adjuntar en un reporte.

**Medidas alineadas**: minimización (identificación opcional, visitantes sin cuenta), EXIF/GPS eliminado de las fotos, retención de fotos 30 días después de la entrega, acceso restringido por rol y base operada por la empresa o el conjunto.

**Dato personal — cédula en paquetes de no registrados**: el paquete llega por transportadora, así que al registrar solo se anota el nombre del destinatario (el de la etiqueta). Al reclamar, el guarda coteja el nombre con el documento físico que presenta la persona (CC, CE o pasaporte) y registra el **tipo, número, método y la evidencia**: un HMAC-SHA-256 del código o de la foto normalizada. El contenido crudo del código no se almacena. Si el documento no tiene código legible, se toma una **foto de soporte** (obligatoria sin código; opcional con código), que el servidor re-codifica sin EXIF/GPS y guarda **cifrada** en `document_evidence_photos`, separada de la foto del paquete, con retención de **12 meses** y acceso exclusivo de guarda/administración del conjunto (endpoint autenticado `no-store`); no se incluye en HTML/JSON ni se expone al residente. La entrada manual de un invitado no registrado exige la misma evidencia (código o foto). El número y la firma son visibles para guardas en la tarjeta de entrega y para administración en el historial y el Excel; el residente solo ve tipo, método y el resultado del cotejo posterior, sin número ni firma. Ante una disputa, guarda o administración pueden cotejar de nuevo el documento con la evidencia; el intento queda en el historial append-only `package_document_checks`. La foto de soporte no se presenta como validación biométrica ni oficial.

**Pendiente del responsable** (empresa y/o administración, no del software): aviso de privacidad en portería y recepción, autorización de tratamiento para visitantes, canal para derechos de los titulares, revisión del contrato de encargo y evaluación de registro en el RNBD cuando corresponda.

El reparto final depende del contrato y de la revisión legal de cada operación. Este documento describe el modelo técnico y no sustituye asesoría jurídica.

## 8. Cómo verificar tú mismo

```powershell
.venv\Scripts\python -m pytest tests -q   # suite local, incluidas las de seguridad
```

Revisa `SECURITY.md` (reporte de vulnerabilidades), `app/limitador.py`, `decodificar_foto()` en `app/routers/api.py` y el middleware de cabeceras en `app/main.py`. Los límites de tasa, la política de IP, el benchmark local reproducible y las fuentes de Render/Cloudflare están en `docs/seguridad-ddos.md`.

## 9. Actualización: Code Scanning (diciembre de 2026)

| ID | Severidad | Hallazgo | Corrección aplicada |
|---|---|---|---|
| H8 | Media | `POST /api/users/csv` devolvía el texto crudo de cualquier `ValueError` al crear una cuenta, aunque una dependencia pudiera incluir detalle interno | `UsuarioInvalido` lleva un código estable; `_mensaje_error_usuario()` traduce solo códigos conocidos. El resto queda en el log del servidor y al cliente le llega un texto genérico. El duplicado conserva el nombre de usuario tomado de la fila o del formulario |
| — | Alta (falso positivo) | `js/xss-through-dom` en `app/static/js/soporte.js`: CodeQL sigue el flujo de `input.files` a `img.src`, `video.src` y `a.href` | Las URLs nacen de `URL.createObjectURL` y siempre son `blob:`; no son HTML ni JavaScript. Se descarta con esa justificación en la alerta |

## 10. Actualización: protección contra abuso y DDoS (diciembre de 2026)

- `app/limitador.py` añade un token bucket global por IP (`429` con `Retry-After`), conserva los límites por ruta con la IP resuelta y añade `Retry-After`, acota claves y eventos por mapa, limpia claves vencidas y expone `MAX_SOLICITUD_BYTES` con `LimiteSolicitudMiddleware` (`413` sin acumular el cuerpo).
- `app/main.py` aplica el límite global a las rutas dinámicas (excluye `/health` y `/static` normalizados), el middleware de tamaño y propaga `X-Request-Id` y cabeceras de seguridad a los `429`/`413`.
- `render.yaml` arranca uvicorn con `--no-proxy-headers` y define `VIE_CLIENT_IP_HEADER=cf-connecting-ip`; `VIE_TRUSTED_PROXIES` permite restringir el peer que puede presentar la cabecera. La decisión, las fuentes de Render/Cloudflare y el benchmark local están en `docs/seguridad-ddos.md`.
- `tests/test_proteccion_ddos.py` prueba `429`/`Retry-After`, aislamiento y anti-spoofing, tope/limpieza de memoria, concurrencia, `413` y compatibilidad con endpoints existentes.
- Límite conocido: el estado es por proceso y se pierde al reiniciar; para escalar a varias instancias hay que migrar los contadores a un almacén compartido.

## 11. Actualización: cifrado de PII y encaje SOC 2/Ley 1581 (#263)

- **Política e inventario.** [`docs/pii.md`](docs/pii.md) (con `pii-en.md` y `pii-pt.md`) clasifica cada campo PII por tabla, exportación, notificación, auditoría y log, y documenta tratamiento, búsqueda, retención, respaldos, claves, rotación y excepciones con riesgo y control compensatorio.
- **Capa común.** `app/pii.py` cifra texto y binarios con Fernet en formato versionado `enc:v1:` usando `VIE_PII_KEY` (o derivación avisada de `VIE_SECRET`), descifra valores legados para migración, evita doble cifrado, calcula HMAC-SHA-256 con clave separada (`*_hash`) normalizado por campo, redacta logs/errores y falla de forma explícita ante una clave incorrecta.
- **Aplicación.** Se cifran usuarios, visitas, paquetes (incluida la foto), piscina, avisos, feedback, edición y `totp_secret`; los campos buscados por igualdad tienen índice ciego y las búsquedas parciales/orden se resuelven en el servidor acotadas al conjunto para conservar la UX. Los tokens nuevos de invitación usan `hmac:v1:` y los enlaces legados SHA-256 siguen verificándose.
- **Migración y claves.** `_migrar_pii()` es idempotente en SQLite y PostgreSQL, cifra datos legados, re-cifra tokens de `VIE_PII_KEY_PREVIA`, recalcula HMAC y crea índices; una clave incorrecta aborta el arranque. `scripts/rotar_clave_pii.py` permite rotar sin levantar la app. Los respaldos heredan el cifrado y se cifran antes de salir del servidor (ver `docs/runbook-respaldos.md`).
- **SOC 2 y Ley 1581.** SOC 2 no exige literalmente cifrar todo el PII: los criterios CC6.1/CC6.7 y C1.1/C1.2 piden identificar datos sensibles, restringir el acceso, proteger en reposo y en tránsito y conservar evidencia. VIE aplica cifrado reversible a lo que muestra o envía, HMAC con clave a lo que compara, hashes existentes a credenciales, redacción en logs y excepciones justificadas. El responsable conserva aviso, autorización, derechos, retención y contrato de encargo.
- **Pruebas.** `tests/test_pii.py` cubre ida y vuelta, no doble cifrado, clave ausente/incorrecta, migración legada y vacía idempotente, inspección directa de la base, búsquedas y orden de la UI, exportaciones por rol, logs redactados, invitaciones/2FA y foto de paquete cifrada.
