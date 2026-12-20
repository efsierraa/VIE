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
2. Todo cambio de flujo, estado, requisito, pantalla o texto visible en la app actualiza en la misma PR la página correspondiente de `docs/wiki/` y, si afecta el uso de la app, el `README.md`.
3. Los cambios de la wiki se hacen por PR en el repositorio. **No se edita la wiki directamente en GitHub**: la siguiente sincronización reemplaza el contenido de la wiki con el de `docs/wiki/` y borra las páginas que ya no estén en la carpeta.
4. Al integrar en `main` un cambio en `docs/wiki/`, `scripts/sync_wiki.py` o `.github/workflows/wiki-sync.yml`, el workflow `wiki-sync` copia el contenido de `docs/wiki/` al repositorio de la wiki y hace un commit con el SHA de `main`. No lleva credenciales adicionales: usa el `GITHUB_TOKEN` del workflow con `contents: write`.
5. Las páginas se publican en la rama `master` del repositorio de la wiki. La sincronización es un espejo completo: añade, actualiza y elimina páginas para que la wiki coincida con `docs/wiki/`.
6. Si la wiki directa se editó por error, el cambio se revierte al hacer la siguiente sincronización; si el contenido era necesario, se pasa primero a `docs/wiki/` en una PR.

## Procedimiento manual

La publicación normal la hace el workflow al integrar en `main`. Para publicar o revisar desde local:

```bash
export VIE_WIKI_REMOTE="https://x-access-token:$(gh auth token)@github.com/efsierraa/VIE.wiki.git"
python scripts/sync_wiki.py --source docs/wiki --branch master
```

- `--dry-run` muestra los cambios detectados sin hacer commit ni push.
- `--message` cambia el mensaje del commit de la wiki.
- `--remote` tiene prioridad sobre `VIE_WIKI_REMOTE`. El script no imprime la URL ni el token en sus mensajes de error.
- El script falla si no existe `docs/wiki/Home.md` o si el remoto no se puede clonar.

## Creación inicial de la wiki

El repositorio Git de la wiki solo lo crea GitHub después de guardar la primera página desde la interfaz web. Esa creación inicial se hizo manualmente con la página `Home`. Después de existir, todo cambio se publica desde `docs/wiki/` con el workflow. Si se borra la wiki completa, el primer paso vuelve a ser crear una página desde GitHub y luego ejecutar el workflow o el script manual.

## Verificación

- La prueba `tests/test_wiki.py` comprueba que las páginas requeridas existan, que los enlaces internos de la wiki resuelvan a páginas existentes, que `README.md` enlace a la wiki y que el script de sincronización actualice y elimine páginas en un remoto local de prueba.
- Tras una sincronización real, verifica en GitHub que `https://github.com/efsierraa/VIE/wiki/Home` y las páginas enlazadas respondan y muestren el contenido esperado.
