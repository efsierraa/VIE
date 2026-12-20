# Publicación de la wiki de usuario

La wiki de GitHub de `efsierraa/VIE` (`https://github.com/efsierraa/VIE/wiki`) es la referencia pública de consulta para usuarios y operación de la app. Sus páginas fuente viven en `docs/wiki/` y se publican en `https://github.com/efsierraa/VIE.wiki.git` mediante un workflow cuando un cambio llega a `main`.

## Qué va a la wiki y qué vive solo en el repositorio

| Lugar | Contenido |
|---|---|
| `docs/wiki/` → wiki | Flujos de usuario y operación por rol (guarda, administración, residente, empresa de seguridad) y por módulo (visitas QR, paquetes, piscina, cuentas, soporte, documentos de identidad), estados, requisitos, mensajes visibles y configuración operativa de alto nivel. |
| `README.md` | Presentación del proyecto, inicio rápido, despliegue gratuito, variables de entorno, importación CSV, seguridad, CI y contribución. Enlaza a la wiki para usuarios. |
| `docs/` del repositorio | Desarrollo, arquitectura, despliegue, respaldos y restauración, seguridad y auditoría, QA, experimentos, runbooks y configuración detallada de proveedores (SMTP, Twilio, token de GitHub). |

Una página de la wiki explica cómo se usa la app; no documenta codecs internos, tablas, endpoints de desarrollo ni cómo desplegarla. Si un dato técnico hace falta para operar, la página de la wiki resume el requisito visible y enlaza al documento del repositorio con una URL absoluta de `https://github.com/efsierraa/VIE/blob/main/...`.

## Regla de sincronización

1. Las páginas fuente son los archivos Markdown de `docs/wiki/`. `Home.md` es la portada y `_Sidebar.md` es la barra lateral.
2. Todo cambio de flujo, estado, requisito, pantalla o texto visible en la app actualiza en la misma PR la página correspondiente de `docs/wiki/` y, si afecta el uso de la app, el `README.md`. Todo cambio que afecte UX/UI (pantallas, diálogos, menús, formularios, flujos de interacción, textos visibles o accesibilidad) se documenta en la misma PR en `docs/`, `docs/wiki/` cuando sea relevante para usuarios, `README.md` y `/acerca.html` según aplique, con capturas o QA cuando corresponda; no está terminado sin su documentación.
3. Los cambios de la wiki se hacen por PR en el repositorio. **No se edita la wiki directamente en GitHub**: la siguiente sincronización reemplaza el contenido de la wiki con el de `docs/wiki/` y borra las páginas que ya no estén en la carpeta.
4. Al integrar en `main` un cambio en `docs/wiki/`, `docs/wiki-publicacion.md`, `README.md`, `scripts/sync_wiki.py` o `.github/workflows/wiki-sync.yml`, el workflow `wiki-sync` corre solo cuando `github.ref` es `refs/heads/main`, hace checkout de `github.sha` (el commit de `main` del evento) y copia el contenido de `docs/wiki/` al repositorio de la wiki con un commit que incluye ese mismo SHA, que llega al script por `VIE_WIKI_SHA`. `workflow_dispatch` solo ejecuta el job si se lanza desde `main`, así que nunca publica contenido de otra rama. No lleva credenciales adicionales: usa el `GITHUB_TOKEN` del workflow con `contents: write` a nivel del job `sync-wiki` (permiso necesario para empujar al repositorio `.wiki.git` de este mismo repositorio; a nivel de workflow queda `contents: read`), pasado aparte como `VIE_WIKI_TOKEN`; la URL del remoto (`VIE_WIKI_REMOTE`) no incluye credenciales y el script entrega el token a Git por `GIT_ASKPASS` solo a los comandos que contactan el remoto, nunca a `add`, `status`, `commit` ni `reset`, y sin escribirlo en la URL, en `.git/config` ni en los argumentos de los comandos. Cualquier aparición del valor del token en un mensaje de error se redacta como `***`, además de enmascarar credenciales en URLs. El workflow fija Python 3.13 con `actions/setup-python`, igual que el CI.
5. Las páginas se publican en la rama `master` del repositorio de la wiki; el workflow la fija con `VIE_WIKI_BRANCH: master`. El repositorio `VIE.wiki.git` usa `master`; si cambia su rama, hay que actualizar ese valor en el workflow o ejecutar el script manualmente con `--branch`. El script valida el remoto como URL `https://`, `http://` o `file://` y rechaza rutas locales y direcciones SCP/SSH. El nombre de la rama se valida con `git check-ref-format` y sin `..`, `//` ni `/` final antes de usarlo en cualquier comando Git. La sincronización es un espejo completo de archivos planos: añade, actualiza y elimina páginas para que la wiki coincida con `docs/wiki/`; `docs/wiki/` no admite subdirectorios ni enlaces simbólicos y el script falla con un mensaje claro si los encuentra. Cualquier página creada o editada manualmente en GitHub que no esté en `docs/wiki/` se elimina en la siguiente sincronización; si se eliminan entradas, el commit lo indica en el cuerpo del mensaje con rutas relativas de esa pasada, incluidos los archivos dentro de subdirectorios de la wiki. Si la wiki tiene un directorio con el mismo nombre que un archivo de `docs/wiki/`, o un nombre que difiere solo en mayúsculas/minúsculas, el script falla antes de borrar.
6. Si la wiki directa se editó por error, el cambio se revierte al hacer la siguiente sincronización; si el contenido era necesario, se pasa primero a `docs/wiki/` en una PR.

## Procedimiento manual

La publicación normal la hace el workflow al integrar en `main`. Para publicar o revisar desde local:

```bash
export VIE_WIKI_REMOTE="https://github.com/efsierraa/VIE.wiki.git"
export VIE_WIKI_TOKEN="$(gh auth token)"
python scripts/sync_wiki.py --source docs/wiki --branch master
```

- `--dry-run` muestra los cambios detectados (con `git status --porcelain --untracked-files=all`) sin hacer commit ni push; requiere acceso al remoto porque clona la wiki para comparar.
- `--message` cambia el mensaje del commit de la wiki y no puede estar vacío; si se eliminan entradas, el script añade al cuerpo la lista de entradas eliminadas con rutas relativas.
- `--remote` tiene prioridad sobre `VIE_WIKI_REMOTE`. El script no imprime la URL ni el token en sus mensajes de error, incluidos los de `OSError` o `subprocess.SubprocessError`.
- `--branch` tiene prioridad sobre `VIE_WIKI_BRANCH`; si no se indica ninguno, usa `master`. El nombre se valida antes de usarlo en `git ls-remote`, `git clone` o `git push`.
- El script falla si no existe `docs/wiki/Home.md`, si `docs/wiki/` contiene subdirectorios o enlaces simbólicos, si el mensaje está vacío, si la rama no es válida o si el remoto no se puede clonar. Antes de clonar consulta la rama con `git ls-remote --heads` para distinguir «la rama no existe» de «no se pudo acceder al remoto o faltan permisos». La Wiki debe existir y estar habilitada con la primera página creada; si no, el script lo indica al no poder consultar el remoto.
- Si está definida `VIE_WIKI_SHA`, el mensaje de commit por defecto del script la incluye (`docs(wiki): sincroniza docs/wiki (<sha>)`); el workflow la pasa por entorno y ejecuta el script sin `--message`.
- Si el `git push` se rechaza por fast-forward, el script verifica que la rama siga existiendo, hace `git fetch` y compara la base anterior con `FETCH_HEAD`; si hay rutas concurrentes, **aborta** con un error que las lista y el rechazo anterior para no sobrescribir cambios ajenos. Si el árbol remoto coincide y solo cambió la referencia, hace `git reset --hard` de la rama, limpia archivos no rastreados con `git clean -fd`, exige un árbol limpio (`git status --porcelain` vacío), vuelve a aplicar el espejo y reintenta hasta 3 veces; si el reintento no genera cambios o persiste el rechazo, falla en lugar de aparentar éxito, informando del último rechazo y de la lista de eliminaciones de esa pasada. El commit usa `--cleanup=verbatim` para conservar el cuerpo literal y el push usa `--no-verify`. El script conserva la configuración de Git que ya estuviera en variables `GIT_CONFIG_COUNT`/`KEY_*`/`VALUE_*` al añadir `credential.helper=`.
- Para HTTPS con token, `VIE_WIKI_REMOTE` no debe llevar credenciales: usa `VIE_WIKI_TOKEN` (y opcionalmente `VIE_WIKI_USER`, por defecto `x-access-token` para GitHub; en otro proveedor define el usuario que corresponda). Si un remoto antiguo sí trae credenciales en la URL (`usuario:clave@` o `?token=`), el script las separa de la URL antes de pasarla a Git y las usa por `GIT_ASKPASS`; nunca persiste la URL con credenciales en `.git/config`. Una URL con usuario pero sin clave se rechaza para no confundir un usuario legítimo con un token. Si la URL trae una clave y además existe `VIE_WIKI_TOKEN` con otro valor, el script falla indicando que deje una sola fuente de credenciales. El script sale con 0 cuando la wiki queda sincronizada, haya o no cambios, y con 1 ante un error.

## Creación inicial de la wiki

El repositorio Git de la wiki solo lo crea GitHub después de guardar la primera página desde la interfaz web. Esa creación inicial se hizo manualmente con la página `Home`. Después de existir, todo cambio se publica desde `docs/wiki/` con el workflow. Si se borra la wiki completa, el primer paso vuelve a ser crear una página desde GitHub y luego ejecutar el workflow o el script manual.

## Verificación

- La prueba `tests/test_wiki.py` comprueba que las páginas requeridas existan, que los enlaces internos de la wiki resuelvan a páginas existentes, que `README.md` y `AGENTS.md` enlacen la wiki y su regla, que el workflow pase el SHA y la rama por variables de entorno y que el script actualice, elimine páginas (incluidos archivos en subdirectorios de la wiki), rechace subdirectorios y ramas inválidas, reintente un push rechazado por fast-forward y diagnostique rama inexistente o fallo de acceso en un remoto local de prueba.
- Tras una sincronización real, verifica en GitHub que `https://github.com/efsierraa/VIE/wiki/Home` y las páginas enlazadas respondan y muestren el contenido esperado.
