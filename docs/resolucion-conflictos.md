# Resolución automática de conflictos

Cuando una rama acumula commits sobre una base vieja de `main`, el agente u orquestador
que trabaja en ella integra la base vigente sin esperar a que el mantenedor intervenga.
La regla para agentes vive en `AGENTS.md`; este documento describe cómo se aplica en la
práctica.

## Procedimiento

1. Obtener `main` vigente y rebasar o integrar la rama de trabajo. Un stack conserva el
   orden: primero se actualiza la base y luego se rebasa la PR superior, según la regla
   de stacks de `AGENTS.md`.
2. Resolver cada conflicto conservando la intención de los dos cambios. No se descarta un
   cambio ajeno para dejar la rama limpia. Cuando un archivo de reglas creció por ambos
   lados, se combinan las secciones sin borrar las que aporta `main` ni las que aporta la
   rama.
3. Si el conflicto es semánticamente ambiguo y no hay una resolución que preserve ambos
   comportamientos, se elige la solución más segura, se explica en la PR y se escala al
   mantenedor solo si esa resolución no existe.
4. Verificar la integración: pruebas del código afectado, `node --check` sobre los
   archivos JavaScript modificados y el ciclo de OpenCodeReview hasta no dejar hilos
   abiertos. El agente responde y resuelve cada hilo.
5. Actualizar la documentación afectada y el cuerpo de la PR con la base usada, el motivo
   de la resolución y las verificaciones ejecutadas. No se aprueba ni se mergea la PR sin
   la autorización del mantenedor.
