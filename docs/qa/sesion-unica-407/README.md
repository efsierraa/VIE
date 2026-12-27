# QA visual y funcional — Sesión única por cuenta (#407)

Verificación en navegador real del aviso de sesión reemplazada y del flujo de
desplazamiento entre dos dispositivos, sobre una base SQLite aislada y una
instancia local de VIE. No se usaron secretos, datos personales reales ni
producción. Fecha: 2026-12-27.

- Rama verificada: `efsierraa/issue-407-sesion-unica`
- Commit probado: `e1eefa39b288fa7bf752f42691497d57de72be2b`
- Worktree de trabajo: `efsierraa/asamblea-407-ux` (reseteado al commit anterior)
- Servidor: `uvicorn` en `127.0.0.1:8797` con `--no-proxy-headers`
- Base de datos: SQLite en `ignored/qa_sesion_unica_407/vie-qa.db`, eliminada al
  terminar la corrida
- Navegador: Orca browser (Chromium embebido) con dos perfiles aislados
  (`QA 407 A` y `QA 407 B`) para que las cookies de cada dispositivo no se
  mezclen

## Datos sintéticos

Se creó con `Base.metadata.create_all` y un script temporal (eliminado) una
organización `Organización QA 407`, el conjunto `qasesion` (país `CO`) y la cuenta
activa `residente_qa` con rol `residente`, clave de prueba propia y torre 1,
apartamento 101. No se usó PII real ni se tocó `vie.db`.

## Resultados

1. **Desplazamiento en navegador real.** El dispositivo A inició sesión como
   `residente_qa` y llegó a `/residente`. El dispositivo B inició sesión completa
   con la misma cuenta y llegó a `/residente`. Al navegar A a `/residente`, la
   respuesta lo dejó en `/login` con el texto completo del aviso en español,
   dentro de `.card.narrow`, antes del formulario y con `role="alert"`.
   - Al recargar `/login` sin iniciar sesión, el aviso sigue presente.
   - Tras un POST a `/login` con clave incorrecta, el aviso sigue presente junto
     al error `Usuario o clave incorrectos`; el usuario escrito se conserva y el
     foco queda en el campo del código del conjunto.
   - Tras iniciar sesión correctamente desde el estado con aviso, el navegador
     termina en `/residente` y el aviso ya no se muestra.
   - En la misma sesión desplazada, `fetch('/api/packages/mine')` devolvió `401`,
     cabecera `X-Vie-Error: sesion_reemplazada`, `content-type: application/json`
     y `detail` en español: «Tu cuenta inició sesión en otro dispositivo y esta
     sesión se cerró. Vuelve a iniciar sesión.».
   - **Salir** (`GET /logout`, el `href` del enlace de la cabecera) desde el
     dispositivo A desplazado no cerró la sesión vigente del dispositivo B: la
     consulta de B a `/api/me/2fa/status` respondió `200` antes y después. En A,
     tras `/logout` la cookie se borró y `/login` quedó sin aviso.
2. **Cuatro idiomas.** El aviso se verificó en `es`, `en-US`, `pt-BR` y `fr-CA`
   a 1280 × 900 y a 390 × 844 con viewport móvil. En los cuatro casos conserva
   `role="alert"`, está dentro de la tarjeta, aparece antes del formulario y no
   produce desborde horizontal (`scrollWidth == clientWidth`). Los textos
   completos verificados están en los catálogos `app/i18n/*.json` (clave
   `login.sesion_reemplazada`) y en la sección «Textos verificados por idioma»;
   captura en español de escritorio y móvil, y captura en inglés en móvil.
3. **Escritorio y móvil.** Las métricas están en `medidas.json`:
   - Escritorio 1280 × 900: cabecera hasta 74.38 px; tarjeta desde 122.38 px;
     aviso de 201.56 a 306.75 px (346 × 105.19); formulario desde 322.75 px; sin
     solape con la cabecera; `scrollWidth` y `clientWidth` iguales (1265 px por
     la barra de desplazamiento de 15 px).
   - Móvil 390 × 844: cabecera hasta 117.19 px (el selector de idioma baja de
     línea, como en el resto de la app); tarjeta desde 165.19 px; aviso de 244.38
     a 370.56 px (324 × 126.19); formulario desde 386.56 px; sin solape con la
     cabecera; `scrollWidth` y `clientWidth` iguales (390 px). La tarjeta sigue
     por debajo del alto de pantalla y la página se desplaza con normalidad.
   - Contraste calculado con los colores renderizados: texto `rgb(141, 110, 0)`
     sobre fondo `rgb(255, 248, 225)` = **4.53:1**; cumple WCAG AA para texto
     normal (umbral 4.5:1).
4. **Accesibilidad.**
   - El aviso tiene `role="alert"` y clase `alert alerta`; su contenido es texto
     explícito, no depende solo del color.
   - El campo `conjunto` conserva `autofocus` y es el foco inicial al llegar a
     `/login`. El orden de los controles de la plantilla es:
     `input[name=conjunto]` → `input[name=username]` → `input[name=password]` →
     `button[type=submit]`. El icono de mostrar clave del navegador no forma
     parte de `login.html`.
   - El aviso sobrevive a la recarga y a un intento fallido de clave mientras la
     sesión sigue desplazada, y desaparece al iniciar sesión.

## Capturas

| Archivo | Vista | Qué demuestra |
|---|---|---|
| `escritorio-1280-aviso-sesion-reemplazada.png` | `/login` a 1280 × 900, español | Aviso completo en español dentro de la tarjeta, encima de los campos, sin solape ni desborde. |
| `movil-390-aviso-sesion-reemplazada.png` | `/login` a 390 × 844 con viewport móvil, español | Aviso legible arriba del formulario; cabecera y selector de idioma sin tapar el contenido; sin desborde horizontal. |
| `movil-390-aviso-sesion-reemplazada-en.png` | `/login` a 390 × 844 con viewport móvil, inglés (`en-US`) | Mismo aviso traducido en inglés, sin desborde y antes del formulario. |

## Textos verificados por idioma

- **es:** «Tu cuenta inició sesión en otro dispositivo y esta sesión se cerró.
  Si estabas escribiendo algo, esos datos no se guardaron. Si no fuiste tú,
  cambia tu clave.»
- **en-US:** «Your account signed in on another device, so this session was
  closed. Anything you were typing was not saved. If it wasn't you, change your
  password.»
- **pt-BR:** «Sua conta entrou em outro dispositivo e esta sessão foi encerrada.
  Se você estava preenchendo algo, esses dados não foram salvos. Se não foi
  você, altere sua senha.»
- **fr-CA:** «Votre compte s'est connecté sur un autre appareil et cette session
  a été fermée. Ce que vous étiez en train de saisir n'a pas été enregistré. Si
  ce n'était pas vous, changez votre mot de passe.»

## Revisión visual y hallazgos

No se encontraron defectos bloqueantes de layout, texto o accesibilidad en los
tamaños y flujos probados. Observaciones:

| Severidad | Observación | Propuesta |
|---|---|---|
| Baja | El contraste del aviso (4.53:1) supera el mínimo AA (4.5:1) con poco margen; un ajuste de paleta futuro podría bajarlo. | Si se toca `.alert.alerta`, mantener el texto igual o más oscuro que `rgb(141, 110, 0)` sobre `rgb(255, 248, 225)` y volver a medir. |
| Baja | El `role="alert"` se renderiza en la carga inicial de `/login` y el foco queda en el campo de código; algunos lectores de pantalla solo anuncian regiones vivas cuando cambian después de cargar la página. No se probó con lector real. | Asociar el aviso al título o a la tarjeta (`aria-describedby` con un `id` en el aviso) y probar con NVDA, JAWS, VoiceOver y TalkBack; mantener `autofocus` en el campo de código. |
| Baja | Tras el desplazamiento, `/login` precarga el código del conjunto pero no el usuario; la persona debe escribirlo otra vez. | Opcional: precargar el usuario en servidor a partir del `uid` de la cookie desplazada ya validada, sin agregar datos a la URL ni a la cookie. |

## Límites de esta QA

- Solo se probó en Orca browser (Chromium embebido); no en Firefox, Safari ni
  dispositivos físicos.
- La accesibilidad se verificó por DOM, atributos, foco y mediciones visuales; no
  con lector de pantalla real.
- Solo se probó el rol `residente`; los flujos con 2FA y los avisos dentro de las
  pantallas que usan `fetch` (residente, guarda, administración) no se
  ejercitaron visualmente. El 401 y su JSON sí se verificaron directamente.
- La base fue SQLite local; no se probó PostgreSQL ni el entorno de producción.
- Los tamaños probados fueron 1280 × 900 y 390 × 844; no se probaron 320 px,
  zoom del 200 % ni orientación horizontal.
 - Los scripts temporales, la base y los perfiles de navegador usados para la
   corrida se eliminaron al terminar; solo quedan los artefactos de esta carpeta.
 - Las tres capturas son una muestra representativa (español en escritorio y
   móvil, inglés en móvil); las ocho combinaciones de idioma y vista se
   midieron en `medidas.json`, pero no todas tienen captura individual.

## Esquema de `medidas.json`

`metadata.esquema` versiona el formato (`qa-sesion-unica-407-v1`). Cada entrada de
`mediciones_por_vista_e_idioma` es autocontenida: `vista`, `idioma`, `captura`
(nombre de la imagen o `null`) y `motivo_sin_captura` (`"muestra_representativa"`
cuando no hay imagen, `null` si existe), `cabecera` y
`aviso_solapado_por_cabecera`, `aviso` (con `contraste` numérico y `contraste_aa`
derivado), `formulario`, `tarjeta`, `desborde` (`scroll_width`,
`client_width` y `desborde_horizontal`) y `foco_inicial` (`tag` y `name`).
`accesibilidad` resume `contraste_min`, `contraste_aa_min` y remite a las
entradas para el resto de métricas.
