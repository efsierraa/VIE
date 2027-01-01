# VIE — reglas para agentes

## Reglas y forma de trabajo

Las reglas permanentes y la forma de trabajar viven en `AGENTS.md`, no en archivos de
memoria del agente. Los archivos de memoria no son fuente de verdad para reglas; toda
regla nueva o cambio de regla se añade o actualiza en `AGENTS.md` mediante una PR. Esta
instrucción es sí misma una regla documentada.

## Escritura

Todo texto dirigido a personas pasa por la skill **clarity** antes de darse por
terminado: README, `docs/`, avisos y textos de interfaz, mensajes de commit, descripción
de la PR y respuestas al operador. El modo depende del material: `write` para redactar
desde hechos del repo, `rewrite` para editar un borrador, `review` para criticar sin
tocar archivos.

La claridad no autoriza cambiar hechos, cifras, alcances ni atribuciones. Si falta un
dato, se marca o se pregunta; no se inventa.

### Contexto completo en el documento en curso

Quien lee no tiene el chat, el issue ni la PR: el documento debe explicarse solo. Define
en el documento en curso los actores, términos, alcance, requisitos, estados y decisiones
que usa. No remitas a “lo hablado” ni des por hecho que leyó otro archivo. Si un dato vive
en otro documento, enlázalo y di qué aporta; si el documento depende de una decisión, deja
la decisión y su motivo, no solo el resultado.

Un documento sin contexto se reconoce porque usa “el sistema”, “el módulo” o “el proceso”
sin decir cuál, o porque empieza en el paso 3.

### Diagramas antes que párrafos

Somos visuales. Para flujos, secuencias, estados, arquitectura, dependencias y decisiones usa Mermaid (bloque ` ```mermaid `), que GitHub y el chat renderizan. Para capturas, layouts o diagramas que Mermaid no puede dibujar, usa PNG o SVG versionados en `docs/` y enlázalos con texto alternativo. Un visual por idea; no repitas en prosa lo que el diagrama ya muestra. Si el diagrama no aclara una relación, no lo pongas.

En `docs/wiki/` las capturas reales de la app son archivos planos versionados en la misma carpeta que las páginas (`*.png`, `*.jpg` o `*.webp`), se enlazan con ruta relativa y texto alternativo, y se actualizan en la misma PR que el flujo que muestran. La sincronización de la wiki copia esos archivos y el agente de soporte puede devolverlos al usuario; la guía está en [`docs/wiki-publicacion.md`](docs/wiki-publicacion.md).

## Idiomas

La app se sirve en español neutral de Latinoamérica (LATAM), inglés de Estados Unidos,
portugués de Brasil y francés de Canadá; el español es el idioma por defecto cuando no
hay preferencia guardada. La preferencia vive en la cookie `vie_idioma`, el selector está
en la cabecera de `app/templates/base.html` y `<html lang>` declara el idioma activo
(`es`, `en-US`, `pt-BR` o `fr-CA`).

Todo cambio que agregue, modifique o elimine texto visible en plantillas, JavaScript,
mensajes de error de la API o etiquetas de exportación actualiza `app/i18n/es.json`,
`app/i18n/en.json`, `app/i18n/pt.json` y `app/i18n/fr.json` en la misma PR. No se escribe
texto visible nuevo directamente en una plantilla o en un archivo JavaScript: se usa una
clave del catálogo.

Las claves son estables y planas; los marcadores `{nombre}` deben existir en todos los
idiomas. `app/i18n.py` valida la paridad al cargar los catálogos y `tests/test_idiomas.py`
falla si una clave existe en un idioma y falta en otro, si un valor está vacío o si los
marcadores no coinciden. La guía para agregar textos e idiomas está en
[`docs/idiomas.md`](docs/idiomas.md).

Todo cambio de interfaz, mensaje visible o documentación de usuario se actualiza en todos
los idiomas que la app tenga disponibles en la misma PR; no se considera terminado si
falta alguno. Hoy son español neutral de Latinoamérica (LATAM), inglés de Estados Unidos,
portugués de Brasil y francés de Canadá. Esto cubre plantillas, JavaScript, errores de la
API, exportaciones, `README.en.md`/`README.pt.md`/`README.fr.md`, las páginas de usuario de
`docs/wiki/` (con copias `<pagina>-en.md`, `<pagina>-pt.md` y `<pagina>-fr.md` y enlaces
de idioma en todas), las guías de usuario de `docs/` que tengan contraparte
`-en.md`/`-pt.md`/`-fr.md` y `/acerca` cuando aplique. El alcance cerrado de lo que está
traducido y lo que queda fuera por ser desarrollo interno, SOC 2, runbooks, QA o
configuración técnica de proveedores está en [`docs/idiomas.md`](docs/idiomas.md). El
agente de soporte (#212) usa y mantiene las versiones en inglés, portugués y francés de la
wiki y de las guías de soporte para atender a usuarios que no leen español; si cambia un
flujo o mensaje de soporte, actualiza todas las versiones en la misma PR.

## Issue y PR obligatorios

Ningún cambio se empuja directo a `main`, ni siquiera un arreglo de una línea. Todo cambio
—código, estilos, documentación, configuración y texto de producto— nace de un issue y
termina en un PR que lo referencia con `Closes #N` en el cuerpo.

El issue describe el problema o la decisión. El PR lo enlaza y cumple el resto de estas
reglas: escritura, documentación, revisión y frontend.

Si el cambio es urgente, el issue y el PR se abren igual. La urgencia puede dejar el
diagnóstico para después, pero no permite saltarse el proceso.

## Stacks de PRs

Cuando un cambio depende de otro —una API y su interfaz, una migración y el código que
la usa, una corrección y la prueba que la cubre— las PRs se apilan. La PR inferior apunta
a `main`; las siguientes apuntan a la rama de la inferior, no a `main`.

No se apilan cambios independientes solo para reducir el número de PRs. El stack existe
cuando hay una dependencia real, no cuando hay prisa.

- La PR inferior usa `Refs #N`; la que completa el issue usa `Closes #N`. Así el issue no
  se cierra mientras el stack sigue abierto.
- Cada PR declara en el cuerpo su base, de qué depende y qué PRs van encima.
- El merge es de abajo hacia arriba. Al borrar la rama base, GitHub retargetea la
  superior a `main`; si no lo hace, se rebasa.
- Si la base cambia, la superior se rebasa y se vuelven a correr checks y
  OpenCodeReview. No se mergea una superior con verificación de una base vieja.

## Merge

Solo el mantenedor (`@mapacho314`) aprueba PRs. Un agente no aprueba PRs ni activa
auto-merge por iniciativa propia. La única excepción es la autoaprobación de PRs de
Dependabot por `.github/workflows/dependabot-auto-merge.yml`, descrita abajo.

Cuando el mantenedor solicita activar auto-merge en una PR, esa solicitud incluye su
aprobación tácita de la PR. El agente puede activar auto-merge y completar el merge sin
pedir una segunda aprobación, siempre que verifique primero las condiciones de la lista
siguiente. La aprobación tácita no relaja checks, Code Scanning ni OpenCodeReview. Si la
política del repositorio exige una revisión formal que la cuenta del mantenedor no puede
registrar, el agente completa el merge con `gh pr merge --admin` solo después de verificar
esas condiciones.

Un agente puede ejecutar `gh pr merge` cuando el mantenedor aprobó la PR o pidió el merge
de forma explícita y le autorizó usar sus credenciales. Antes de mergear, el agente verifica
que:

- los checks requeridos y Code Scanning estén en verde;
- no queden hallazgos abiertos de OpenCodeReview;
- en un stack, el merge respete el orden de abajo hacia arriba;
- `tests` y `pip-audit` estén en verde; `pip-audit` corre después de `tests`
  (`needs: tests`). Si `pip-audit` terminó hace más de 10 minutos o `main` recibió
  commits nuevos, reejecuta el CI sobre el SHA exacto de la PR
  (`gh workflow run ci.yml --ref <rama>` o `gh run rerun <id>`) y espera a que termine
  antes de mergear. GitHub no ofrece cola de merge para repositorios de cuentas
  personales, así que no se usa un `pip-audit` viejo como prueba final.

Si falta alguna condición, el agente no mergea y lo dice. Los PRs de Dependabot se
autoaprueban con `.github/workflows/dependabot-auto-merge.yml` cuando ninguna persona
solicitó cambios, y el workflow activa auto-merge; el merge sigue esperando `tests`,
`pip-audit` y la rama actualizada con `main`. Si una persona solicitó cambios, la
aprobación vuelve a ser humana y, con su autorización, el agente puede ejecutar el merge.

Cuando el mantenedor escribe `enable automerge` (o pide activar auto-merge de forma
equivalente), autoriza al agente a activar auto-merge y a fusionar las PRs de la sesión en
curso, siempre que se cumplan las verificaciones anteriores. Esta autorización es para
mergear, no para aprobar PRs: la aprobación sigue siendo del mantenedor.

## Seguridad continua

Cada PR mergeada se revisa contra
[Code Scanning](https://github.com/mapacho314/VIE/security/code-scanning). Si hay
hallazgos abiertos, se corrigen en una PR nueva o se descartan con la justificación
técnica registrada en la alerta. Los comentarios `codeql[...]` en el código no
silencian el análisis.

No se añade `--ignore-vuln` a `pip-audit` sin un issue que registre la justificación
técnica y la condición de retiro. La excepción vigente es `CVE-2026-137940` (Pillow
13.0.0, sin versión corregida publicada) y su retiro se sigue en el issue #293.

## Secretos de base de datos y operaciones destructivas

Esta sección aplica a todo agente y worker que trabaja en el repositorio, aunque
ejecute con el usuario del sistema y pueda leer archivos ignorados o variables de
entorno del host.

- **Secretos de base de datos.** Un agente no lee, imprime, copia, registra ni usa
  secretos de base de datos de producción: `.env`, `ignored/secrets.env`, variables
  de entorno del host ni credenciales equivalentes. Solo puede usarlos con
  instrucción explícita del mantenedor para una tarea concreta. Los agentes usan
  únicamente bases de pruebas aisladas y ningún test apunta a producción:
  `tests/conftest.py` rechaza una `VIE_TEST_DATABASE_URL` cuyo nombre de base no
  contenga `test`, exige `VIE_TEST_DB_RESET=1` para vaciar su esquema y, si no hay
  URL de pruebas, usa SQLite local en lugar de `VIE_DATABASE_URL`. Los archivos
  `.env` e `ignored/` no se versionan ni se comparten.
- **Base de producción en Railway.** La URL de PostgreSQL de producción está en
  `RAILWAY_DATABASE_PUBLIC_URL`; `VIE_DATABASE_URL` en el entorno local puede
  apuntar a otra base, por ejemplo SQLite. Con instrucción explícita del mantenedor
  para una tarea concreta, el agente puede usar `RAILWAY_DATABASE_PUBLIC_URL` como
  `VIE_DATABASE_URL` del proceso, sin imprimir, copiar ni registrar el valor. Esta
  regla no amplía la autorización general para usar secretos de producción ni
  permite que las pruebas apunten a producción.
- **Operaciones destructivas.** Toda operación destructiva o potencialmente
  irreversible sobre una base de datos requiere aprobación explícita previa de un
  mantenedor humano, por operación. Incluye `DROP`, `TRUNCATE`, `DELETE` masivo o
  sin `WHERE`, purgas, resets, restauraciones, migraciones o `ALTER` que puedan
  perder datos y borrado de tablas o columnas. Antes de ejecutarla, el agente se
  detiene, expone el comando o SQL exacto, la base y el entorno objetivo y el
  impacto esperado, y espera la aprobación. Sin aprobación no ejecuta la operación
  ni la rodea con scripts u otras vías.

El manejo de secretos y las operaciones destructivas son responsabilidad humana.
El detalle operativo de respaldos y restauraciones está en
[`docs/runbook-respaldos.md`](docs/runbook-respaldos.md).

## Paralelismo

Quien coordina trabaja como orquestador: divide el trabajo en slices independientes
y los delega a workers en paralelo. El coordinador conserva el plan, la integración
y la decisión de alcance; un worker no redefine el problema.

Cuando el mantenedor pide crear uno o más workers, el agente actúa como orquestador y no
como ejecutor de la tarea: parte el trabajo en encargos autocontenidos, crea los workers
como hijos de su workspace (`--worktree new-child`) y les entrega el contexto, la rama, la
evidencia de aceptación y el flujo obligatorio del repositorio. No crea workers huérfanos
en worktrees existentes sueltos ni hace la tarea en paralelo con ellos. El coordinador
espera el reporte de cada worker y verifica los huecos o contradicciones antes de cerrar.

Ante errores 429 o rate limit del proveedor, los agentes y workers reintentan
automáticamente cada 30 s con intentos prácticamente ilimitados, sin detener la tarea
(configuración global de Pi/OMP).

## Conflictos de rebase y merge

Todo conflicto de merge o rebase se resuelve automáticamente en la rama de trabajo. El
agente o worker rebasa o integra la base vigente, resuelve cada conflicto conservando la
intención de ambos cambios, ejecuta las pruebas, `bun check` sobre los JavaScript
modificados y el ciclo de OpenCodeReview, y continúa sin pedir al mantenedor que resuelva
conflictos.

Si el conflicto es semánticamente ambiguo, elige la solución que preserve ambos
comportamientos y lo documenta en la PR. Solo escala al mantenedor si no existe una forma
segura de resolverlo. El procedimiento operativo está en
[`docs/resolucion-conflictos.md`](docs/resolucion-conflictos.md).

## UI y UX

Siempre que un cambio toque pantallas, diálogos, menús, formularios o flujos de
interacción, el coordinador crea workers de UI/UX cuando lo considere necesario para
revisar la propuesta y las capturas finales en móvil y escritorio. El coordinador integra
los hallazgos y conserva la decisión de alcance; los workers no editan código sin
coordinación.

Todo cambio que afecte UX/UI —pantallas, diálogos, menús, formularios, flujos de
interacción, textos visibles o accesibilidad— se documenta en la misma PR: actualiza
`docs/`, `docs/wiki/` según la regla de actualización de la wiki, `README.md` y
`app/templates/acerca.html` según aplique, con capturas o QA cuando corresponda. El
cambio no se considera terminado sin su documentación. Como regla, toda PR que tenga un
cambio que lo amerite incluye una actualización de la wiki en la misma PR: todo cambio
de flujo, estado, requisito, pantalla, texto visible u operación de la app actualiza la
página correspondiente de `docs/wiki/`, y la wiki se sincroniza desde `docs/wiki/`,
nunca editando directo en GitHub.

## QA visual obligatoria

Toda QA de un cambio de interfaz, interacción, texto visible o presentación se hace con
inspección visual cuando sea posible: abre la superficie real en el navegador o la app y
guarda o adjunta capturas de escritorio y móvil cuando apliquen. Las pruebas automatizadas
y la lectura de código no sustituyen esa inspección. Si el entorno impide capturar la
superficie, la PR registra el límite y el motivo.

## Estado de sesión

`ignored/estado-sesion.md` es el traspaso entre sesiones. Se actualiza cuando cambian
la rama o el commit de trabajo, las PRs abiertas, el entorno de QA, los pendientes o
los hallazgos de seguridad. Describe el estado actual, no el historial de la sesión.

## Documentación por PR

Toda PR actualiza `README.md`, `docs/`, `.env.example` y, cuando cambia el texto de
producto o la forma en que se presenta la app, `app/templates/acerca.html` (la página
`/acerca`). La documentación describe el cambio tal como queda en el repo.

Como regla, toda PR que tenga un cambio que lo amerite incluye una actualización de la
wiki en la misma PR. Amerita actualización de wiki todo cambio de flujo, estado,
requisito, pantalla, texto visible u operación de la app: la PR actualiza la página
correspondiente de `docs/wiki/` (y `_Sidebar.md`, `Home.md` o `Home-*.md` si añade una
página), además de `README.md`, `docs/`, `.env.example` y `/acerca` cuando aplique. Como
la página o la guía de usuario está en todos los idiomas disponibles, la PR actualiza
también `<pagina>-en.md`, `<pagina>-pt.md` y `<pagina>-fr.md`, sus enlaces de idioma y,
si cambia el README, `README.en.md`, `README.pt.md` y `README.fr.md`. Si la PR no actualiza
la wiki porque el cambio no lo amerita, lo indica en la sección **Documentación** de su
cuerpo. La wiki de GitHub se sincroniza desde `docs/wiki/` mediante
`scripts/sync_wiki.py` y el workflow; no se edita directamente en GitHub y el cambio de
la wiki viaja en la misma PR. La regla completa está en `docs/wiki-publicacion.md`.

Si el cambio afecta cómo se explica la app —quién la administra, quién la usa, qué rol
hace qué— la página `/acerca` se actualiza en la misma PR, con `clarity`.

Si no aplica, el cuerpo de la PR incluye **“Documentación: no aplica”** y el motivo. La
sección no se omite: quien revisa necesita saber que se consideró.

### Cambios mayores

Un cambio mayor no se mergea con documentación vieja. Se considera mayor: modelo de datos
o migración, roles o permisos, autenticación, contrato de API, variables de entorno,
despliegue, respaldos, retención, flujos o pantallas de usuario, y las integraciones de
soporte o notificaciones. La PR actualiza en el mismo cambio todo lo afectado: `README.md`,
`docs/`, `docs/wiki/`, `.env.example`, `app/templates/acerca.html`, la auditoría y los
runbooks. Si algún documento no aplica, se dice en la sección Documentación con el motivo.
“Después lo actualizamos” no es una opción.

La documentación se escribe con **clarity** y no inventa cifras, alcances ni
atribuciones. Si falta un dato, se marca o se pregunta.

## Resolver comentarios de revisión

Cuando se corrige o rechaza un hallazgo de revisión (OpenCodeReview u otro), hay que
responder en el hilo explicando el arreglo o el motivo técnico y resolver el
comentario en GitHub (`resolveReviewThread`) en la misma tarea. No basta con dejar el
cambio en el código: ningún hilo de revisión queda abierto si ya fue resuelto.

## Antes de una PR

Ninguna PR llega a revisión humana con hallazgos de
[OpenCodeReview](https://open-code-review.ai/) abiertos: se corrige todo lo que la
revisión marque y se vuelve a ejecutar.

- En GitHub la ejecuta `.github/workflows/ocr-review.yml` cuando un mantenedor —o un
  agente u orquestador autorizado por él que comenta con su cuenta— escribe
  `@open-code-review` (forma recomendada) o `/open-code-review` en la PR. Abrir o
  actualizar la PR no dispara la revisión por sí solo, y el workflow verifica el permiso
  (`admin`, `maintain` o `write`) con la API de GitHub; los comentarios de bots, de
  terceros sin permiso o fuera de una PR se ignoran. Sin las credenciales `OCR_LLM_*` el
  job se omite con un aviso. El mecanismo y su motivo están en
  [`docs/revision-opencode-review.md`](docs/revision-opencode-review.md).
- En Git Bash/MSYS de Windows, un argumento que empieza por `/open-code-review` se
  convierte en una ruta como `C:/Program Files/Git/open-code-review` y el workflow no lo
  reconoce. Usa siempre `@open-code-review` en ese entorno; `/open-code-review` solo es
  seguro con `MSYS_NO_PATHCONV=1` o mediante la API.
- El mantenedor autoriza explícitamente a sus agentes y orquestador a invocar la
  revisión en su nombre tras cada apertura o actualización de PR, sin que tenga que
  intervenir en cada ronda.
- Ciclo obligatorio: abrir o actualizar la PR → el agente u orquestador comenta
  `@open-code-review` en la PR con la cuenta del mantenedor → leer los hallazgos →
  corregirlos, responder y resolver los hilos → repetir hasta que no queden hallazgos
  pendientes → solo entonces pedir revisión humana.
- En local, si el CLI `ocr` está instalado, pásalo sobre el diff antes de subir. Si no
  está instalado, no lo instales a ciegas: dilo y usa la revisión de la PR.
- Si un hallazgo se rechaza, se explica en la PR con el motivo técnico; nunca se
  ignora en silencio.

## Optimización de tests al final de cada PR

Toda PR ejecuta una pasada de optimización de la suite de `pytest` al final, cuando el
cambio funcional ya está implementado y verificado, y antes de pedir revisión humana. La
pasada reduce el tiempo de la suite sin debilitar la cobertura ni volver inestables las
pruebas. El procedimiento operativo está en
[`.agents/skills/optimizar-tests/SKILL.md`](.agents/skills/optimizar-tests/SKILL.md).

Ciclo obligatorio:

1. **Medir.** Ejecutar `python -m pytest -q --durations=20 --durations-min=0.5` y
   guardar el tiempo total y las entradas más lentas.
2. **Clasificar.** Separar las entradas lentas en `setup` (fixtures), `call` (E/S real,
   esperas o cómputo repetido) y `teardown`.
3. **Cambiar una cosa por vez.** Subir el `scope` de un fixture inmutable, revisar
   fixtures `autouse`, aislar la base de datos con una transacción y rollback, reemplazar
   esperas o llamadas externas por mocks deterministas o separar con un marker las
   pruebas lentas. No se eliminan aserciones, no se omite cobertura y no se silencian
   fallos.
4. **Repetir.** Medir con el mismo comando y correr la suite completa en SQLite y, cuando
   haya PostgreSQL disponible, también contra PostgreSQL. `pytest-xdist` o cualquier
   plugin de paralelización solo se usa si cada worker aísla su base de datos y su
   estado, y si la suite no queda intermitente. `--lf`, `--testmon` y los markers
   aceleran la corrida local, pero no reemplazan la suite completa en CI.
5. **Reportar.** Dejar en el cuerpo de la PR, en la sección **Optimización de tests**, el
   tiempo base, el tiempo final y el cambio aplicado. Si no hay una mejora segura, se
   deja la línea base medida y se explica el motivo.

Un cuello de botella en código de producción o una dependencia nueva (como
`pytest-xdist`) se justifica en la PR y en el issue; no se cambia el comportamiento de
la app durante esta pasada.

## Modo asamblea: perfiles funcionales

Cuando la evidencia no alcance para tomar una decisión —un juicio de UX/UI con señales
contradictorias, un riesgo de seguridad o pérdida de datos, un requisito ambiguo o una
decisión de alto impacto— el coordinador puede convocar un modo asamblea con tres
workers independientes antes de implementar o mergear. La asamblea no reparte
personalidades inventadas: reparte **perfiles funcionales** con mandato, estándar de
evidencia y falla que deben vigilar. No se usan rasgos de personalidad ni
características protegidas para fabricar diversidad. El protocolo completo, las
plantillas de paquete y acta y el plan de evaluación están en
[`docs/modo-asamblea.md`](docs/modo-asamblea.md) y
[English](docs/modo-asamblea-en.md).

### Asientos funcionales

- **Persona usuaria o afectada:** representa a residente, guarda, administración o
  soporte según el caso; aporta escenario concreto, pasos, impacto en claridad,
  accesibilidad, flujos, roles e idiomas; vigila fricción innecesaria, mensajes
  confusos, pérdida de acceso o de datos.
- **Riesgo y seguridad:** protege integridad de datos, permisos, autenticación,
  acciones irreversibles y abuso; aporta amenaza concreta, activo afectado, condición
  de explotación, reversibilidad y control compensatorio; vigila tratar acciones
  externas, datos personales o merges como si fueran reversibles.
- **Operación y mantenimiento:** cuida complejidad, despliegue, migraciones, costo,
  soporte y capacidad de retirar el cambio; aporta migración necesaria, pruebas,
  impacto en `docs/`, wiki, i18n y runbooks, costo de mantenimiento y plan de
  reversión; vigila cambios difíciles de desplegar, documentar, operar o mantener.

En decisiones de arquitectura, investigación o dominio se puede sustituir un asiento
por un perfil experto en ese dominio, siempre que los tres sigan siendo funcionalmente
distintos. Para decisiones de alto riesgo, el coordinador puede asignar al asiento 3 o
a un cuarto asiento rotatorio el mandato de **abogado del diablo**: formular el mejor
argumento contra la opción líder y el escenario que la haría fallar. No es una
personalidad ni un voto de bloqueo; su challenge debe responderse con evidencia y, si
queda evidencia material sin responder, se escala al mantenedor.

### Protocolo

1. **Paquete común y contextos separados.** El coordinador define la decisión, las
   opciones en orden aleatorio, los criterios de éxito y la rúbrica, las restricciones
   y la evidencia verificable (archivos, pruebas, capturas, mediciones, documentación),
   sin secretos ni datos personales innecesarios. Los tres asientos reciben el mismo
   paquete y trabajan sin ver el borrador ni el voto de los otros.
2. **Ronda 0 independiente.** Cada asiento entrega: voto (**confirmo**, **rechazo** o
   **alternativa**), confianza informativa de 0 a 100, razones y evidencia verificable,
   el contraargumento más fuerte contra su propia postura y qué información cambiaría
   su voto (falsador).
3. **Intercambio estructurado.** El coordinador comparte las posturas anonimizadas y
   abre como máximo una o dos rondas. Cada asiento responde al argumento más fuerte
   contrario, corrige errores factuales y dice si mantiene, cambia o matiza su voto. No
   hay jerarquía ni líder; no se permiten afirmaciones nuevas sin evidencia o sin
   marcar la incertidumbre.
4. **Votación final y acta.** Voto final independiente con confianza y justificación
   breve. El coordinador registra en el issue/PR o acta enlazada: decisión, fecha,
   asientos y perfiles, paquete y evidencia, votos iniciales y finales, confianza,
   argumentos clave, disenso no resuelto, tiempo y costo aproximados.
5. **Regla de decisión.** Decide la mayoría (2 de 3) solo si no queda evidencia
   material sin responder. Empate 1-1-1, tres alternativas, desacuerdo de fondo,
   disidencia con evidencia material sin responder o riesgo alto se escalan al
   mantenedor con las tres posturas y evidencias. Si el cambio es irreversible, afecta
   seguridad, permisos o datos personales, o es un merge, el panel es asesor: la
   aprobación del mantenedor no se delega y no se mergea por votos. La evidencia
   (archivos, pruebas, mediciones, documentación) cuenta más que la retórica; una
   intuición se registra como intuición y no como prueba favorable.

La asamblea no reemplaza pruebas, OpenCodeReview ni revisión humana, y no se usa para
cambios rutinarios ni cuando una sola medición, prueba o captura resuelve la duda. Para
un cambio estético menor basta la inspección del coordinador y la captura que lo
demuestre. Cualquier cambio a este protocolo o a los asientos va en su propia PR, con
documentación bilingüe (español e inglés) y el plan o resultados del piloto descrito en
[`docs/modo-asamblea.md`](docs/modo-asamblea.md); no se presenta como mejora de
exactitud sin medición a igual presupuesto.

## Herramientas JS/TS con Bun

El código JavaScript/TypeScript del repo —frontend estático, `scripts/restauracion/`,
`tests/js/`, `tests/e2e/` y `e2e.config.ts`— usa Bun 1.5.0. Node y npm no forman parte del
flujo: `package.json` declara los scripts y `bunfig.toml` configura lint, formato y
descubrimiento de pruebas; `bun.lock` se versiona.

```txt
bun install --frozen-lockfile   # instala dependencias desde bun.lock
bun test                        # pruebas unitarias de tests/js/*.test.js
bun lint                        # lint de JS/TS del proyecto
bun check                       # sintaxis de los JS de tsconfig.json y tipos de los TS
bun fmt                         # formatea JS/TS
bun fmt --check                 # verifica el formato (comando de CI)
```

`bun lint` ignora `.agents/` y `app/static/js/vendor/`. Los scripts del navegador son
clásicos y comparten globals entre archivos; los globals compartidos se declaran en
`[lint.globals]` de `bunfig.toml`. `bun check` incluye los JS con `allowJs` y
`checkJs = false` (valida sintaxis) y los archivos TypeScript con `strict`. La suite de
pytest del backend invoca `bun -e` (o `bun check` para sintaxis) para ejecutar los módulos
JavaScript; uvicorn y el resto de Python siguen con uv.

El hook versionado `.githooks/pre-commit` ejecuta `bun install --frozen-lockfile
--ignore-scripts` y `bun run precommit` (`fmt:check`, `lint`, `check` y `test`) en cada
commit local. Se activa una vez por clon con `bun run hooks:install` (`git config --local
core.hooksPath .githooks`); si falta Bun o el lock no coincide, el hook rechaza el commit.
No ejecuta `pytest` para no bloquear los commits con la suite completa, que sigue
corriendo en CI.

## Frontend

El Zen de Python es la regla de estilo del frontend. Aplica a todo código nuevo o
modificado; no autoriza un refactor masivo del frontend existente.

- **Explícito mejor que implícito.** El estado vive en el DOM (`data-*`), en la URL o
  en el JSON del servidor. Sin variables globales compartidas entre archivos ni
  estado escondido en un closure.
- **Simple mejor que complejo; complejo mejor que complicado.** Jinja2 y JavaScript
  vanilla. Formularios que el servidor procesa cuando alcanzan; `fetch` solo cuando
  hace falta no recargar.
- **Plano mejor que anidado.** `async/await`, retornos tempranos y una acción por
  `if`. Sin pirámides de callbacks ni promesas encadenadas con `.then`.
- **La legibilidad cuenta.** Nombres del dominio en español (`guardarConjunto`,
  `invitacion_url`), una acción por función, líneas cortas.
- **Los errores nunca pasan silenciosamente.** Cada `fetch` revisa `r.ok` y muestra
  `detail` o un mensaje genérico con `alert`. Sin `catch` vacíos ni fallos tragados.
- **Una sola forma obvia de hacerlo.** Reutiliza `estatico()` para versionar
  estáticos y el patrón `fetch` + `alert` que ya usan los demás archivos de
  `app/static/js/`. No introduzcas una segunda convención para lo mismo.
- **El DOM antes que `innerHTML`.** Construye con `createElement` y `textContent`;
  usa `esc()` local solo cuando no haya otra forma de insertar texto en marcado.
- **Si es difícil de explicar, es mala idea.** Sin `eval`, sin magia, sin manipular
  el estado de otra página.
- **Los espacios importan.** 2 espacios en JS, 4 en Python, HTML indentado y una
  etiqueta o atributo por línea cuando la línea crece.
- **La practicidad le gana a la pureza.** Sin bundler, sin framework, sin paso de
  build: lo que sirve el navegador es lo que hay en `app/static`.
- **Ahora mejor que nunca.** No agregues campos, pantallas ni opciones
  especulativas; el backend y la plantilla se construyen cuando la pantalla existe.
- **El éxito lleva al resultado; el error no mueve la vista.** Tras una acción
  exitosa, cierra lo transitorio (cámara, tarjeta de edición) y llama
  `irAlResultado(destino)` de `app.js`: desplaza con `scrollIntoView` suave,
  enfoca con `preventScroll` y deja `tabindex=-1` solo mientras dura la guía.
  Si el contenido es nuevo, anúncialo con `aria-live`. Un error se muestra sin
  desplazar ni mover el foco. Si la acción recarga, llama `recordarDestino(selector)`
  antes de `location.reload()`: el helper lo guarda en `sessionStorage`, pone
  `history.scrollRestoration = "manual"` y lo consume en `load`. Para un foco más
  preciso dentro del resultado, escucha el evento `vie-destino-listo`. Para una
  confirmación junto al resultado, usa `avisarEnPagina(id, texto)` y deja el
  mensaje en un contenedor con `role="status"` y `aria-live="polite"`. Si debe
  sobrevivir una recarga, guárdalo con `recordarAviso(texto)` y recógelo con
  `consumirAviso()`; para ocultarlo, `ocultarAviso(id)`. No copies esta lógica en
  cada página.

La CSP de `app/main.py` prohíbe scripts inline y no admite orígenes externos en
`script-src`: el JavaScript propio va en un archivo servido desde `/static` y se enlaza
con `estatico()`. Las librerías del escáner QR (`html5-qrcode` 2.3.8 y `jsqr` 1.4.0) se
autoalojan en `app/static/js/vendor/` y se cargan desde el mismo origen
(`app/static/js/identificacion.js` y `app/static/js/porteria.js`); su versión y avisos de
licencia están en ese directorio.


## Modern Web Guidance

El frontend usa la skill **Modern Web Guidance** de Google Chrome
(`GoogleChrome/modern-web-guidance`), versionada en `.agents/skills/modern-web-guidance/`
y fijada en `skills-lock.json`. La guía operativa y el resultado de la auditoría están en
[`docs/modern-web-guidance.md`](docs/modern-web-guidance.md). La telemetría del CLI está
desactivada en `.mwgrc` y en cada invocación con `--telemetry=false`.

Antes de crear o modificar HTML, CSS o JavaScript del navegador, el agente carga
`skill://modern-web-guidance` y consulta el CLI con `search` y `retrieve` para el patrón
concreto. No escribe una solución ad hoc ni añade una dependencia sin revisar primero la
guía aplicable. La skill no aplica a backend, infraestructura, scripts de CI ni pruebas.

```txt
bunx modern-web-guidance@latest search "<patrón>"
bunx modern-web-guidance@latest retrieve "<id>"
```

Política de compatibilidad del navegador:

- **Baseline Widely available**: se usa sin fallback.
- **Baseline Newly available**: se adopta solo con detección de soporte y una degradación
  ligera, sin polyfills pesados ni dependencias externas nuevas.
- **Origin Trial o features volátiles**: no se habilitan sin un issue que justifique el
  uso y aprobación explícita del mantenedor. `.mwgrc` no activa `allowOriginTrials` ni
  `allowVolatileFeatures`.

`legacy-scan` se usa para auditorías abiertas del frontend, no para cambios puntuales.
Cada hallazgo se contrasta con su rúbrica `keepWhen`/`dropWhen`; se corrigen los
verdaderos positivos y se documentan los falsos positivos, el código vendorizado y los
fallbacks deliberados. No se edita código seguro ni se fuerza un resultado vacío.

Para actualizar la skill:

```txt
bunx modern-web-guidance@latest update --telemetry=false
```

El lockfile, `.agents/skills/modern-web-guidance/` y `.mwgrc` se versionan en la misma PR.
El enlace local `.claude/skills/modern-web-guidance` que crea el instalador no se versiona;
se ignora en `.gitignore`.

## Pruebas E2E

La skill `e2e` (`e2e-inc/e2e`, Apache-2.0) está versionada en `.agents/skills/e2e/` y
fijada en `skills-lock.json`. La guía operativa y el ejemplo de VIE están en
[`docs/e2e.md`](docs/e2e.md).

Antes de crear, migrar o depurar una prueba end-to-end, el agente carga `skill://e2e` y
lee la documentación versionada en `node_modules/e2e/docs/` para la versión instalada.
Las pruebas viven en `tests/e2e/*.e2e.ts` y se ejecutan con `bun run test:e2e` (o
`bunx --no-install e2e run`). Las pruebas de CI no usan pasos de agente ni modelos: solo
localizadores y aserciones deterministas; la telemetría se desactiva con
`E2E_TELEMETRY_DISABLED=1`.

La configuración `e2e.config.ts` levanta `tests/e2e/fixture_server.py` con SQLite aislada
en `ignored/`, un administrador de prueba y las variables de notificaciones vacías. No se
apunta a `vie.db`, a `.env`, a producción ni a cuentas reales. Todo cambio de flujo de
interfaz agrega o actualiza su prueba E2E y registra el resultado en la PR; si el entorno
no permite ejecutarla, la PR lo indica con el motivo.

## Revisión de seguridad

La skill `security-audit` (`cloudflare/security-audit-skill`, MIT) está versionada en
`.agents/skills/security-audit/` y fijada en `skills-lock.json`. La guía operativa y el
resultado de la ejecución inicial están en [`docs/security-audit.md`](docs/security-audit.md).

La skill se carga con `skill://security-audit` para preguntas de seguridad, revisiones
enfocadas, revisión de diff, modelos de amenaza y auditorías. Por defecto es modo guía:
no inicia una auditoría completa ni crea archivos de auditoría sin pedido explícito. Para
una auditoría completa se ejecuta primero `advise.cjs --repo .`, se acota el alcance si
hace falta y se registran los pasos, el presupuesto y los hallazgos.

Toda PR que toque autenticación, sesiones, permisos, PII, pagos, webhooks, CSP, subidas
de archivos o dependencias incluye una revisión con `security-audit` en modo diff review
(o justifica por qué no aplica). La revisión es de solo lectura: no lee `.env` ni
secretos, no usa producción ni endpoints vivos y no ejecuta código del objetivo fuera de
un sandbox con red bloqueada. Los hallazgos confirmados se corrigen en la PR o se
justifican con evidencia; los informes y baselines quedan fuera del repositorio, en
`ignored/` o en un directorio privado.

## Retención automática de suscripciones vencidas

Cuando una suscripción de Conjunto queda vencida o cancelada y han pasado 6 meses
calendario desde el fin efectivo del acceso, la app purga automáticamente los datos
operativos y PII del Conjunto: visitas, paquetes, piscina, cuentas, invitaciones,
ediciones, fotos documentales y configuración del asistente. Conserva la Organización,
el Conjunto, la Suscripción, los pagos, las solicitudes manuales, el feedback con sus
adjuntos y el uso/auditoría del asistente. La purga corre al arrancar y a diario
(`VIE_RETENCION_VENCIDA_MESES`, 6 por defecto); no requiere intervención manual. Es
comportamiento de producto aprobado: la aprobación previa por operación de la sección de
operaciones destructivas aplica a las acciones que un agente o worker lanza manualmente,
no a este barrido programado.

## Capturas del modo developer e ingesta desde carpeta o correo

Las capturas de `/developer` se guardan en la carpeta local elegida como
`captura-<uuid>.webm|mp4` y `captura-<uuid>.json`. `developer_captures` conserva
metadatos, logs y estados, no los bytes del video. La etiqueta de guía es
`capture.label` del sidecar; `capture.metadata.camara.etiqueta` es el nombre de la
cámara y no sirve como etiqueta.

Para ingerir capturas desde una carpeta local o desde el correo de capturas sin
descargar adjuntos a mano, un agente usa la skill
`.agents/skills/ingesta-capturas-developer/SKILL.md` y el comando:

```txt
python scripts/ingerir_capturas_developer.py --fuente carpeta --carpeta <ruta> [--registrar] [--aplicar]
python scripts/ingerir_capturas_developer.py --fuente correo [--limite 20] [--registrar] [--aplicar]
```

Por defecto es dry-run. La fuente `correo` lee por IMAP las carpetas configuradas con
`VIE_CORREO_IMAP_*` o las credenciales SMTP guardadas de la app, valida remitente
permitido, `X-Vie-Capture-UUID`, `Message-ID`, asunto y adjuntos, y con `--aplicar`
guarda una copia inmutable en `ignored/ingesta-correo/<uuid>/<hash-message-id>/` y
marca la fila igual que `scripts/marcar_captura_developer.py`. Es idempotente por UUID,
`Message-ID` y hashes; no guarda el video en la base, no confirma etiquetas y no cura
el dataset. La skill pide al mantenedor aprobación explícita con el resumen del dry-run
antes de ejecutar `--aplicar` en la base y otra confirmación de etiqueta antes de curar
el dataset. La validación de correo, el staging y la automatización se detallan en
`docs/modo-developer.md`.

Para marcar manualmente que una captura se subió a la base de datos, un agente usa:

```txt
python scripts/marcar_captura_developer.py --json <ruta>/captura-<uuid>.json [--video <ruta>] [--aplicar] [--registrar] [--dataset-version <versión>] [--forzar]
```

1. El comando valida el sidecar y el video local (UUID, `capture.label`, SHA-256,
   tamaño, MIME, metadatos y logs) y verifica que la fila de `developer_captures`
   coincida con ellos. Por defecto es dry-run.
2. Con `--aplicar` escribe `ingestado_at` e `ingested_from = "manual"` y, solo si se
   indica, `dataset_version`. Con `--registrar` crea la fila si falta para una cuenta
   activa con `developer_mode`; con `--forzar` corrige una `dataset_version` ya marcada
   y renueva `ingestado_at`.
3. La marca no guarda el video en la base, no cambia `email_status` ni `label_status`,
   no confirma la etiqueta y no modifica `datasets/escaneo-guias/`.
4. Para curar y versionar la captura en el dataset curado, un agente usa
   `scripts/curar_captura_developer.py --json <ruta>/captura-<uuid>.json --video <ruta> [--aplicar]`:
   valida sidecar, video y fila; extrae perfiles reales con filtro de calidad, splits
   por bloques de 8 y guarda de vecinos; actualiza `real/perfiles.npz`, muestras,
   `raw-material.json`, `manifest.json` y valida con `validar.py`. Por defecto es
   dry-run; `--aplicar` escribe el dataset y marca en la base `label_status =
   "confirmada"`, `dataset_version` e `ingestado_at`.
   **Confirmación obligatoria de etiqueta:** antes de usar `--aplicar`, el agente
   debe pedir explícitamente al mantenedor que confirme que `capture.label` es la
   etiqueta correcta de la captura. Solo si el mantenedor confirma, el agente ejecuta
   con `--etiqueta-confirmada <etiqueta>` usando exactamente el valor de
   `capture.label` (o deja que el mantenedor escriba la etiqueta en una terminal
   interactiva). El agente nunca confirma la etiqueta por sí mismo ni la
   supone confirmada por el sidecar, la fila o la coincidencia de lectura; sin esa
   confirmación no modifica el dataset ni la base. La curación no reentrena modelos;
   el cambio de dataset y su bitácora/headline siguen en PR con sus pruebas.
5. La base configurada por `VIE_DATABASE_URL` (en producción, PostgreSQL en
   `RAILWAY_DATABASE_PUBLIC_URL`) se usa solo con instrucción explícita del mantenedor
   para esa tarea concreta. No se lee `.env` ni `ignored/secrets.env` ni se imprimen la
   URL, secretos o PII de logs/metadatos; las pruebas usan SQLite aislado y las
   variables de credenciales se configuran en el proceso. `--dataset-version` solo se
   pasa cuando la captura realmente entró al dataset curado; el marcado manual o por
   correo no sustituye la confirmación ni la curación.

## Bitácora de experimentos

Todo intento de datos, modelo o decodificador se registra en
`docs/experimentos-restauracion.md`: commit, dataset, referencia, adaptación, métricas y
decisión. La bitácora se actualiza en cada intento y el intento debe tener su propio
commit de código, datos o modelo antes de cerrarse; los fracasos también se registran.

El **headline** de `docs/experimentos-restauracion.md` (tabla comparativa y gráfica de
robustez/generalización) es la vista vigente: se actualiza en el mismo commit que añade
o cambia un modelo, dataset, métrica o experimento comparativo. Debe reflejar el modelo
vigente y las métricas más recientes; si faltan mediciones, se marca como provisional
en lugar de dejar la tabla anterior como si fuera la actual.

Reglas de investigación del proyecto:

- **Dataset como artefacto de primera clase.** Todo dataset está versionado y mantiene
  manifiesto y procedencia, checksums, splits sin fuga, licencias o atribución,
  generadores deterministas y validación. Los datos reales, sintéticos y públicos forman
  parte del mismo dataset mantenido.
- **Prevenir sobreajuste.** Añade más datos públicos o sintéticos cuando aporten valor,
  augmentation realista, validación separada sin fuga, early stopping y controles de no
  regresión; no entrenes hasta memorizar un video de prueba.
- **Evidencia científica actual.** Cada mejora del framework de restauración o escaneo
  se apoya en literatura científica actual; si no hay solución directa, combina métodos y
  aporta evidencia reproducible (autoresearch/deepresearch). Revisa y actualiza la
  literatura y la bitácora en cada iteración, sin inventar citas ni resultados.
