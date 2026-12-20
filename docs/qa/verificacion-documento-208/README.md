# QA UX/UI — Cotejo posterior del documento en disputas (issue #208)

Revisión de la verificación posterior del documento entregado en un paquete de no
registrado: quién puede cotejarlo, cómo se conserva la evidencia y qué ve cada rol
cuando hay una disputa.

- **Rama:** `efsierraa/feat-verificacion-evidencia-documento`, apilada sobre la PR #206
  (`efsierraa/feat-identificacion-documentos`, commit base `40e29a5`).
- **App «después»:** `http://127.0.0.1:8141` con `VIE_ENFORCE_ADMIN_2FA=0`, base
  `ignored/qa-verificacion-208/vie_qa_despues.db`.
- **App «antes»:** `http://127.0.0.1:8142` desde un worktree en el commit `40e29a5`
  con una copia de la misma base (`vie_qa_antes.db`).
- **Navegador:** Chrome headless vía CDP, perfiles en `ignored/qa-verificacion-208/`,
  390×844 con táctil emulado y 1100×900.
- **Guion:** `ignored/qa-verificacion-208/qa.py`; resultados en `resultados.json` de
  esta carpeta.

## Antes y después

| Pantalla | Antes | Después |
|---|---|---|
| `/guarda/paquetes` · disputas abiertas | `antes-guarda-paquetes-390.png`, `antes-guarda-paquetes-1100.png` | `despues-guarda-paquetes-390.png`, `despues-guarda-paquetes-1100.png` |
| `/admin/historial` · disputas | `antes-admin-disputa-390.png`, `antes-admin-disputa-1100.png` | `despues-admin-disputa-390.png`, `despues-admin-disputa-1100.png` |
| `/residente` · mis paquetes | `antes-residente-paquetes-390.png`, `antes-residente-paquetes-1100.png` | `despues-residente-paquetes-390.png`, `despues-residente-paquetes-1100.png` |
| `/guarda/paquetes` · cotejo | — | `despues-verificar-dialogo-*.png`, `despues-verificar-coincide-*.png`, `despues-verificar-no-coincide-*.png`, `despues-guarda-verificado-*.png` |
| `/admin/historial` · cotejo | — | `despues-admin-verificado-*.png` |
| `/residente` · cotejo visible | — | `despues-residente-verificado-*.png` |

Cambios visibles principales:

- **Guarda:** sección **Disputas abiertas** con paquetes en disputa de cualquier fecha,
  separada de **Entregados hoy**. Cada fila muestra evidencia, último cotejo (resultado,
  formato, quién y cuándo), **Cotejar documento** y **Resolver disputa**. Los documentos
  digitados a mano dicen «Sin firma de código: no se puede cotejar de nuevo» y no
  muestran el botón de cotejo.
- **Administración:** la tabla de paquetes muestra el cotejo y el número de veces que se
  cotejó; el botón **Cotejar documento** vive junto al documento y las acciones quedan
  fijas en escritorio. En móvil las tablas de guarda, administración y residente pasan a
  tarjetas, sin desplazamiento horizontal.
- **Diálogo de cotejo:** identifica el paquete y el destinatario, abre con el foco en
  **Número leído del documento**, permite pegar el código o leer con cámara/lector 2D,
  y explica que el cotejo no valida la identidad ni consulta a la Registraduría o
  Migración. Al no coincidir muestra el documento presentado (tipo, número y nombre).
- **Residente:** ve el tipo y método de la evidencia de quien reclamó sin el número ni la
  firma, y el resultado del cotejo posterior con fecha y responsable. El aviso de disputa
  aclara que aceptar confirma la recepción cuando portería también confirme.

## Hallazgos de los tres revisores y cambios aplicados

Se lanzaron tres revisores independientes (celador, administración y residente) sobre
capturas y código. Se aplicaron:

| Hallazgo | Cambio aplicado |
|---|---|
| El lector USB 2D no entregaba lecturas con el diálogo de cotejo abierto | `lector_usb.js` acepta la ráfaga si el foco está en un campo `data-lector-usb`; el campo Número del diálogo lleva ese atributo y recibe el foco inicial. Administración incluye `lector_usb.js` e instala su capturador de cotejo. |
| Las disputas de días anteriores no aparecían en portería | Nueva consulta y sección **Disputas abiertas** (`/guarda/paquetes`), paginada y con los mismos datos y acciones que la tabla de entregados. |
| La verificación se sobrescribía y no quedaba auditable | Tabla append-only `package_document_checks` (quién, cuándo, formato, coincide); cada cotejo también se agrega al control de ediciones; se eliminaron los campos mutables `doc_verificado_*`. El Excel agrega Verificada el, Verificada por, Formato verificado y N.º de verificaciones. |
| Los endpoints de confirmar, disputar y resolver filtraban cédula y firma al residente | Los tres responden `package_dict(..., para_residente=True)` cuando el rol es residente; prueba dedicada verifica que la cédula y la firma no aparecen en el JSON. |
| El diálogo no decía qué paquete se cotejaba | Cada botón lleva `data-contexto`; el resumen del diálogo incluye paquete, destinatario, destino, fecha de entrega y evidencia guardada. |
| «NO coincide» no mostraba el documento presentado | El resultado de error agrega tipo, número y nombre completo devueltos por el servidor. |
| Las acciones quedaban fuera del área visible en móvil y en administración a 1100 px | Tablas como tarjetas por debajo de 700 px con etiquetas por celda; columna de acciones fija en la tabla de administración; botones de escaneo/cotejo con altura mínima de 44 px en táctil. |
| El cotejo prometía verificar más de lo que hace | Textos visibles usan «Cotejar documento»; el diálogo y las tablas aclaran que compara con la evidencia guardada y no valida la identidad ni consulta a la Registraduría o Migración. |
| El QR de la cédula digital no se auto-consumía por lector 2D en el diálogo | `Identificacion.recibirLectura` acepta cualquier lectura no vacía solo cuando el foco está en el campo de solo lectura del modo cotejo; en los formularios normales sigue exigiendo PDF417/MRZ fuerte. |
| El estado de cotejo anterior quedaba visible durante el análisis | `Identificacion.fijarEstado` limpia el estado intermedio antes de mostrar el resultado; el selector de tipo queda deshabilitado en modo cotejo. |
| Respuestas viejas o dobles envíos podían pisar el cotejo | `verificacion_documento.js` usa un token por comparación, invalida respuestas si cambió el paquete o se cerró el diálogo y deshabilita el botón mientras hay una petición; el análisis avisa inicio y error al diálogo para limpiar el resultado anterior. |
| Un campo de escaneo fuera del diálogo podía recibir la ráfaga | `lector_usb.js` exige que el campo `[data-lector-usb]` esté dentro de `dialog[open]` cuando hay un diálogo abierto. |
| El cotejo no exigía el mismo formato registrado | La API agrega `formato_ok` (PDF417/QR/MRZ) a la comparación y al mensaje de no coincidencia. |
| Contenido hecho solo de NUL podía saltarse el análisis del servidor | Las visitas, ediciones y entregas envían cualquier contenido no vacío (aunque sea solo NUL o espacios) al analizador; nunca aceptan una firma del cliente sin contenido analizado. |
| El QR no ligaba el número escrito a la evidencia y el cotejo podía declarar coincidencia sin comprobarlo | En cotejo de QR la interfaz pide el número, el servidor lo normaliza y lo compara con `cedula_tercero`; sin número responde `requiere_numero: true` y no registra cotejo. |
| Firmas legadas del contenido crudo (PR #206) dejarían de cotejar | El endpoint acepta la firma legada solo si coincide con el texto crudo exacto (`firma_legada: true`); las nuevas usan la firma canónica. |

| El historial de cotejos se cargaba entero en cada render | `_ultimas_verificaciones` agrega en SQL (`MAX(id)` y `COUNT`) y trae solo la última fila por paquete. |
| Sólo se ocultaban disputas resueltas por estado | «Disputas abiertas» filtra además `resuelta_at IS NULL`. |
| El historial de cotejos podía quedar bloqueado al borrar una cuenta y las filas de disputa podían confundir selectores | `package_id` usa `ON DELETE CASCADE`, `verifier_id` es nullable con `SET NULL`; el selector de recarga y de portería se prefija por sección; el resumen de «Entregado a» y el contexto de confirmación se comparten en macros/JS. |
| La lectura de QR de cotejo no pedía el número y el lector USB podía confundir teclas | El servidor exige número normalizado para declarar coincidencia en QR (`requiere_numero`), la UI habilita el campo tras leer el QR, y una ráfaga numérica en ese campo se toma como número escrito; el formato y la firma se validan en servidor. |
| Faltaban guardas de lectura y de ciclo de vida en JS | Lecturas de `Identificacion.leer` en edición/entrega/residente van en `try/catch`; el diálogo espera a `DOMContentLoaded`, registra capturadores por documento y los destruye en `pagehide`; las respuestas de cotejo se invalidan por token y se valida el paquete antes del `fetch`. |

## Resultados

- **Flujo completo en navegador (`resultados.json`):**
  - guarda coteja desde **Disputas abiertas** con una ráfaga real de lector USB
    (`Input.dispatchKeyEvent`) con el diálogo abierto; la lectura llega al servidor y
    muestra **NO coincide**;
  - el mismo diálogo coteja el PDF417 de la evidencia y muestra **coincide**; al cerrar
    recarga y la fila muestra «Documento cotejado: coincide · código PDF417 · Guarda ·
    fecha (2 veces)»;
  - al comparar otro PDF417 desde el campo de texto, el error dice «NO coincide» e
    incluye «Documento presentado: C.C. 51907053 · DAYFENIX GABRIELA VALENCIA BENITEZ»;
  - administración repite el cotejo con ráfaga USB y PDF417; la fila queda con
    «Documento cotejado: coincide» y «5 veces»;
  - el residente ve «Cotejo posterior: coincide», la evidencia sin número de documento y
    el botón **Resolver disputa** visible, sin que aparezca `1150940755`;
  - el paquete manual de hace dos días aparece en **Disputas abiertas** con la nota
    «Sin firma de código: no se puede cotejar de nuevo» y sin botón de cotejo.
- **Móvil 390×844:** desbordamiento horizontal 0 en guarda, administración y residente;
  el botón **Cotejar documento** queda dentro del ancho visible con altura de 44 px y sin
  desplazamiento interno de la tabla (`scrollWidth - clientWidth = 0`) en guarda y
  administración.
- **Errores de consola:** 0 en ambos navegadores.
- **Capturas:** 6 «antes» y 18 «después» a 390 y 1100 px.
- **Pruebas automáticas:** `tests/test_documentos_identidad.py` (67 pruebas, incluye
  historial append-only, privacidad de los tres endpoints de residente, disputa de días
  anteriores en portería, rechazo de contenido solo NUL con firma del cliente, límite de
  largo y formato del cotejo, y columnas nuevas del Excel), `tests/test_lector_usb.py`
  (ráfaga en diálogo con campo de escaneo dentro del diálogo y fuera de él) y
  `tests/test_retencion.py` (los cotejos se purgan con el paquete). **Nota:** la primera
  corrida completa encontró una prueba previa (`test_admin_pases.py`) que buscaba `<tr>`
  sin atributos; se ajustó el selector de la prueba para aceptar los atributos nuevos de
  fila.

## Límites conocidos

- El cotejo compara el código o la firma HMAC con la evidencia guardada; no valida la
  identidad de la persona, no descifra el QR de la cédula digital y no consulta a la
  Registraduría o Migración Colombia.
- El historial de cotejos es append-only en `package_document_checks` y cada cotejo
  también queda en el control de ediciones de la ficha; se muestra en las tablas, el
  conteo y el Excel.
- La ráfaga USB se probó con eventos de teclado reales de Chrome y texto ASCII; no se
  probó con un lector 2D físico ni con los bytes de control de un PDF417 real.
- La firma HMAC continúa siendo determinista; no promete resistencia a correlación.
