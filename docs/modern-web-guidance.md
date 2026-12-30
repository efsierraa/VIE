# Modern Web Guidance en VIE

VIE usa **Modern Web Guidance** de Google Chrome para consultar prácticas actuales de la
plataforma web antes de modificar HTML, CSS o JavaScript del navegador. La skill reúne
guías de accesibilidad, formularios, diálogos, CSS, rendimiento, seguridad y privacidad, y
el CLI incluye `legacy-scan` para auditar patrones legados en el código.

El repositorio de origen es
[`GoogleChrome/modern-web-guidance`](https://github.com/GoogleChrome/modern-web-guidance).
El software del proyecto se distribuye bajo Apache License 2.0 y las guías de
`skills/modern-web-guidance/guides/` bajo Creative Commons Attribution 4.0
Internacional (CC-BY 4.0).

## Qué quedó instalado

| Ruta | Contenido |
|---|---|
| `.agents/skills/modern-web-guidance/` | Skill, guías y referencias versionadas para los agentes que leen `.agents/skills/`. |
| `skills-lock.json` | Origen, commit, ruta y hash de la skill instalada. `skillPath` es la ruta dentro del repositorio fuente (`skills/modern-web-guidance/SKILL.md`); la copia local instalada vive en `.agents/skills/modern-web-guidance/`. |
| `.mwgrc` | Configuración del proyecto; desactiva la telemetría del CLI. |
| `.gitignore` | Ignora `.claude/skills/modern-web-guidance`, el enlace local con ruta absoluta que crea el instalador. |

La regla operativa vive en `AGENTS.md`. La skill se carga en OpenCode, Pi y OMP desde
`.agents/skills/modern-web-guidance/SKILL.md` mediante `skill://modern-web-guidance`.

## Flujo de uso

```mermaid
flowchart LR
  A[Cambio en HTML, CSS o JS] --> B[Cargar skill y ejecutar search/retrieve]
  B --> C{Compatibilidad Baseline}
  C -->|Widely available| D[Usar sin fallback]
  C -->|Newly available| E[Detección de soporte y degradación ligera]
  C -->|Origin Trial o volátil| F[Issue y aprobación explícita]
```

Antes de tocar el frontend, el agente consulta el patrón concreto:

```txt
bunx modern-web-guidance@latest search "<patrón>"
bunx modern-web-guidance@latest retrieve "<id>"
```

Las consultas usan el caché local de `bunx`; si no hay red, el comando falla hasta
recuperar conexión. La telemetría está desactivada en `.mwgrc` y se pasa
`--telemetry=false` en cada comando.

La política de compatibilidad de VIE es:

- **Baseline Widely available**: se usa sin fallback.
- **Baseline Newly available**: se adopta solo con detección de soporte y una degradación
  ligera, sin polyfills pesados ni dependencias externas nuevas.
- **Origin Trial o features volátiles**: no se habilitan sin un issue que justifique el
  uso y aprobación explícita del mantenedor. `.mwgrc` no activa `allowOriginTrials` ni
  `allowVolatileFeatures`.

Para actualizar la skill en una PR:

```txt
bunx modern-web-guidance@latest update --telemetry=false
```

El lockfile y los archivos de `.agents/skills/modern-web-guidance/` se actualizan juntos.

## Auditoría inicial

El 2026-12-28 se ejecutó sobre la base de `main` (`39949d2a`):

```txt
bunx modern-web-guidance@latest legacy-scan . --json --telemetry=false
```

El escaneo revisó 98 archivos y 38 guías con 52 reglas deterministas (alrededor del 20 %
del catálogo de guías) y encontró 22 hallazgos en 6 guías. Cada hallazgo se contrastó con
su rúbrica `keepWhen`/`dropWhen` antes de editar.

| Guía | Hallazgo | Decisión |
|---|---|---|
| `animate-to-intrinsic-sizes` | Transición de `max-height` en `.disputa-caso-saliendo` (`app/static/style.css:3456`). | Corregido: `.disputa-caso` activa `interpolate-size: allow-keywords` y la salida anima `block-size` hasta `0px`; en navegadores sin soporte, `@supports not (interpolate-size: allow-keywords)` usa `block-size: auto` y `max-height` con la altura medida por `admin_disputas.js`, y el temporizador de 220 ms sigue retirando la tarjeta. |
| `autofill-sign-in-form` | Tres campos de contraseña en `app/templates/cuenta.html:70-72` sin `autocomplete`. | Corregido: `actual` usa `current-password`; `nueva` y `repetir` usan `new-password`. |
| `autofill-sign-in-form` | `conjunto_codigo` en `app/templates/plataforma.html:83` sin `current-password`. | Falso positivo: es un código de conjunto que un superadministrador escribe para habilitar una cuenta developer, no una contraseña de inicio de sesión. Se conserva `autocomplete="off"`. |
| `dialog` | Listener manual de clic en el fondo de `#visor-imagen` (`app/static/app.js:1007`). | Corregido: el diálogo usa `closedby="any"` y un fallback con `click` sobre el diálogo y `pointerdown`/`pointerup` fuera del rectángulo solo cuando `closedBy` no existe. |
| `js` / `error-cause` | `errorLectorBarras` asignaba `.cause` después de crear el error (`app/static/js/porteria.js:477`). | Corregido: usa `new Error(mensaje, { cause })` cuando hay causa. |
| `js` / `replace-children` | `limpiarHijosUso` quitaba hijos uno por uno (`app/static/js/asistente_uso.js:146`). | Corregido: usa `replaceChildren()`. |
| `js` / `replace-children-innerhtml` | Cuatro asignaciones `innerHTML = ""` en `app/static/js/guarda_paquetes.js` (líneas 441, 592, 629 y 852). | Corregido: las cuatro usan `replaceChildren()`, sin invocar el parser HTML. |
| `switch` | Diez `input[type="checkbox"][role="switch"]` sin el atributo nativo `switch` en `admin.html`, `admin_asistente.html` y `plataforma.html`. | Corregido: se agrega `switch` como enhancement progresivo y se conserva `role="switch"` con el CSS propio como fallback. Safari 17.4+ reconoce el atributo; Chrome, Edge y Firefox lo ignoran y mantienen la semántica de `role`. El input está oculto y el riel se pinta con `.switch-pista`, así que no hay un control nativo visible ni un área de clic duplicada. No se carga `input-switch-polyfill` porque no hay bundler y el componente ya cumple en todos los navegadores soportados. |

Además de los hallazgos del escáner, la guía de `dialog` indicó dos correcciones directas:

- Se retiró `aria-modal="true"` de los `<dialog>` nativos: el modal nativo ya expone esa
  semántica. Los diálogos modales que no usan light dismiss declaran
  `closedby="closerequest"` para documentar que solo se cierran con Esc o con sus acciones.
- Se agregaron `dialog:modal { overscroll-behavior: contain; }` y
  `dialog::backdrop { overflow: hidden; overscroll-behavior: contain; }` para evitar que
  el desplazamiento del diálogo se encadene con la página de fondo.

`legacy-scan` solo cubre las reglas deterministas de una parte del catálogo. Las guías no
cubiertas por el escáner se consultan con `search` y `retrieve` cuando se toca el patrón
correspondiente.

## Verificación

Comprobaciones ejecutadas el 2026-12-28 sobre la rama de la PR:

- `node --check` de `app/static/app.js`, `asistente_uso.js`, `guarda_paquetes.js` y
  `porteria.js`: sin errores.
- Pruebas focalizadas (`test_plataforma_uso_ui.py`, `test_suscripciones.py`,
  `test_asistente_conjunto_282.py`, `test_asistente_soporte.py`,
  `test_whatsapp_toggle.py`, `test_idiomas.py`, `test_wiki.py`,
  `test_sintaxis_js.py`): 271 passed.
- Suite completa: 1534 passed y 1 fallo local preexistente de SRI por CRLF en
  `tests/test_estaticos.py::test_librerias_qr_locales_se_sirven_con_la_version_fijada`
  (el mismo fallo de Windows que documentan las sesiones anteriores).
- `legacy-scan` final sobre el repositorio: 1 hallazgo, el falso positivo documentado de
  `conjunto_codigo`; los otros 21 hallazgos quedaron resueltos.
- QA visual en `docs/qa/modern-web-guidance-413/` con capturas a 1280 × 900 y
  390 × 844 y `medidas.json`.

La optimización de tests no aplicó cambios: la línea base fue 109,23 s y el cuello de
botella está en pruebas de integración reales (restauración de video, sincronización de la
wiki con subprocesos git y `node --check` de todos los JavaScript), sin un cambio seguro
que no debilite la cobertura.
