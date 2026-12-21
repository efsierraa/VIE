# Modo asamblea: perfiles funcionales de decisión

[English](modo-asamblea-en.md)

## Qué es y cuándo se usa

El modo asamblea es un procedimiento para difíciles decisiones de VIE en las que la evidencia disponible no alcanza para decidir con una sola medición. Se usa cuando aparece un juicio de UX con señales contradictorias, un riesgo de seguridad o pérdida de datos, un requisito ambiguo o una decisión de alto impacto en arquitectura, dominio o producto. No se usa para cambios rutinarios, para los que existe una prueba, una captura o una medición que resuelve la duda, ni para sustituir pruebas, OpenCodeReview, revisión humana o la aprobación del mantenedor.

La regla operativa vive en `AGENTS.md`. Este documento explica el procedimiento completo, el acta y cómo evaluar si el cambio mejora las decisiones. El informe de investigación que fundamenta la decisión es el issue #267: revisa la literatura de debate multiagente, diversidad de perfiles y presupuesto de cómputo.

La asamblea no reparte «personalidades» inventadas. Reparte **perfiles funcionales**: tres asientos con mandato, estándar de evidencia y falla que deben vigilar. La diversidad que busca es de criterio y de mandato, no de adjetivos, características protegidas ni arquetipos psicológicos. Tres instancias del mismo modelo con el mismo prompt tienden a compartir sesgos; cambiar el estilo de la respuesta no elimina esa correlación.

## Actores y términos

- **Mantenedor**: decide en última instancia; recibe la escalada cuando la asamblea no alcanza mayoría o hay riesgo alto. Solo el mantenedor aprueba merges o acciones irreversibles.
- **Coordinador**: prepara el paquete común, asigna asientos, oculta los votos iniciales, modera el intercambio y registra el acta. No impone una postura ni vota en lugar de los asientos.
- **Asiento (worker)**: responde de forma independiente con un perfil funcional asignado. No ve el borrador ni el voto de los otros asientos antes de la ronda 0.
- **Paquete común**: misma pregunta, mismas opciones (con orden aleatorio), mismos criterios de éxito, restricciones y evidencia verificable para todos los asientos.
- **Evaluador ciego**: persona o mecanismo que califica el resultado sin conocer el brazo experimental ni la identidad de los asientos. Solo se usa en el piloto de evaluación.

## Diagrama del protocolo

```mermaid
flowchart TD
  A["Coordinador define decisión, opciones, rúbrica y paquete común"] --> B["Asigna tres perfiles funcionales y oculta los votos entre asientos"]
  B --> C1["Asiento 1: persona usuaria o afectada"]
  B --> C2["Asiento 2: riesgo y seguridad"]
  B --> C3["Asiento 3: operación y mantenimiento"]
  C1 --> D["Ronda 0 independiente: voto, confianza, evidencia, contraargumento y falsador"]
  C2 --> D
  C3 --> D
  D --> E["Intercambio anonimizado: 1 o 2 rondas"]
  E --> F["Votación final independiente con confianza y justificación breve"]
  F --> G{"¿Mayoría 2 de 3 sin evidencia material sin responder?"}
  G -- "Sí" --> H["Coordinador integra la decisión y registra el acta"]
  G -- "No: empate, tres alternativas, desacuerdo de fondo o riesgo alto" --> I["Escalar al mantenedor con las tres posturas y evidencias"]
  I --> H
  H --> J["Merge o acción irreversible: sigue requiriendo aprobación del mantenedor"]
```

## Asientos funcionales

| Asiento | Mandato | Evidencia que debe aportar | Falla que vigila |
|---|---|---|---|
| **1. Persona usuaria o afectada** | Representar a quien vive la decisión: residente, guarda, administración o soporte, según el caso | Escenario concreto de uso, pasos, impacto en claridad, accesibilidad y flujo; en VIE, impacto en los roles reales y en los idiomas disponibles | Fricción innecesaria, mensajes confusos, pérdida de acceso o de datos |
| **2. Riesgo y seguridad** | Proteger integridad de datos, permisos, autenticación, acciones irreversibles y abuso | Amenaza concreta, activo afectado, condición de explotación, reversibilidad y control compensatorio | Tratar acciones externas, datos personales o merges como si fueran reversibles |
| **3. Operación y mantenimiento** | Cuidar complejidad, despliegue, migraciones, costo, soporte y capacidad de retirar el cambio | Migración necesaria, pruebas, impacto en `docs/`, wiki, i18n y runbooks; costo de mantenimiento y plan de reversión | Cambios difíciles de desplegar, documentar, operar o mantener |

En decisiones de arquitectura, investigación o dominio se puede sustituir un asiento por un perfil experto en ese dominio, siempre que los tres perfiles sigan siendo funcionalmente distintos y no tres copias del mismo rol.

### Abogado del diablo en decisiones de alto riesgo

Para decisiones de alto riesgo, el coordinador puede asignar al asiento 3 o a un cuarto asiento rotatorio el mandato de **abogado del diablo**: formular el mejor argumento posible contra la opción que lidera y el escenario que la haría fallar. No es una personalidad «negativa», no es un voto de bloqueo y no sustituye a los tres asientos funcionales. Su challenge debe quedar respondido con evidencia antes de cerrar la decisión; si queda una evidencia material sin responder, se escala al mantenedor.

## Protocolo paso a paso

1. **Preparar el paquete común.** El coordinador escribe la decisión en una frase, las opciones en orden aleatorio, los criterios de éxito y la rúbrica de evaluación, las restricciones y la evidencia disponible con enlaces o rutas verificables (archivos, pruebas, capturas, mediciones, documentación). No incluye secretos, credenciales ni datos personales innecesarios. Los tres asientos reciben exactamente el mismo paquete.
2. **Asignar asientos y aislar contextos.** Cada asiento trabaja en su propio contexto y no ve el borrador, las notas ni el voto de los otros. El coordinador no filtra una postura antes de la ronda 0.
3. **Ronda 0 independiente.** Cada asiento entrega:
   - voto: **confirmo**, **rechazo** o **alternativa**;
   - confianza informativa de 0 a 100;
   - razones y evidencia verificable que las sostiene;
   - el contraargumento más fuerte contra su propia postura;
   - qué información o resultado cambiaría su voto (falsador).
4. **Intercambio estructurado.** El coordinador comparte las posturas anonimizadas (sin atribuir nombres) y abre como máximo una o dos rondas. Cada asiento debe responder al argumento más fuerte que contradiga su postura, corregir errores factuales y decir si mantiene, cambia o matiza su voto. No hay jerarquía ni líder que cierre la discusión. No se permiten afirmaciones nuevas sin evidencia o sin marcar la incertidumbre.
5. **Votación final independiente.** Cada asiento vota de nuevo, con confianza y justificación breve, después de leer el intercambio. La confianza es informativa: no sustituye a la mayoría salvo que un piloto demuestre que está calibrada.
6. **Decidir y registrar.** El coordinador aplica la regla de decisión, integra el resultado y registra el acta en el issue o PR (o en un documento enlazado). La evidencia —archivos, pruebas, mediciones, documentación— pesa más que la retórica. Una intuición puede registrarse como intuición, pero no cuenta como prueba favorable.

## Regla de decisión y escalada

- **Mayoría 2 de 3** asientos, sin evidencia material sin responder, permite que el coordinador integre la decisión.
- **Se escala al mantenedor** si hay empate 1-1-1, tres alternativas distintas, desacuerdo de fondo, una disidencia con evidencia material que no fue respondida, o una decisión de riesgo alto.
- También se escala si el cambio es irreversible, afecta seguridad, permisos o datos personales, o es un merge. En esos casos el panel es **asesor**: la aprobación del mantenedor no se delega y no se mergea por votos.
- Si el mantenedor ya decidió o pidió una acción concreta, la asamblea no puede sustituir esa instrucción; puede aportar evidencia para ejecutarla mejor o para volver a plantear un riesgo nuevo.

## Plantilla de paquete común

```markdown
## Decisión
<Una frase con la pregunta que deben responder los asientos.>

## Opciones (orden aleatorio)
1. <Opción A>
2. <Opción B>
3. <Opción C si existe>

## Criterios de éxito y rúbrica
- <Criterio observable 1>
- <Criterio observable 2>

## Restricciones y alcance
- <Lo que no se puede cambiar, plazos, compatibilidad, idiomas, roles.>

## Evidencia común
- <Ruta o enlace a archivo/prueba/captura/medición, con qué demuestra.>
- <Datos faltantes o incertidumbres conocidas.>

## Falsador
- <Qué observación o prueba haría cambiar la decisión.>
```

## Plantilla de acta

```markdown
## Acta de asamblea: <decisión breve>

- Fecha (UTC):
- Issue/PR:
- Coordinador:
- Decisión y opciones presentadas (con orden aleatorio):
- Paquete común (enlaces/rutas y fecha de congelación):
- Asientos y perfiles asignados (sin datos personales innecesarios):
  - Asiento 1 — persona usuaria o afectada:
  - Asiento 2 — riesgo y seguridad:
  - Asiento 3 — operación y mantenimiento:
  - Abogado del diablo (si aplica):

### Ronda 0
- Asiento 1: voto / confianza / evidencia / contraargumento / falsador
- Asiento 2: voto / confianza / evidencia / contraargumento / falsador
- Asiento 3: voto / confianza / evidencia / contraargumento / falsador

### Intercambio
- Rondas realizadas: <0, 1 o 2>
- Argumentos clave y correcciones factuales:
- Evidencia material sin responder:

### Votación final
- Asiento 1: voto / confianza / justificación breve
- Asiento 2: voto / confianza / justificación breve
- Asiento 3: voto / confianza / justificación breve
- Resultado: <mayoría 2 de 3 / escalada al mantenedor>
- Decisión del mantenedor (si hubo escalada):
- Disenso no resuelto:
- Tiempo y costo aproximados (turnos o tokens si se midieron):
```

## Privacidad, evidencia y costo

- La asamblea no reemplaza pruebas, OpenCodeReview ni revisión humana; el panel se usa solo cuando la decisión no se resuelve con una sola medición.
- No se comparten secretos, credenciales, datos de producción ni datos personales innecesarios en el paquete común. Si una captura contiene datos personales, se redacta o se describe de forma verificable.
- Los asientos deben citar archivos, líneas, pruebas o mediciones cuando existan. La ausencia de evidencia se declara.
- El coordinador registra el costo aproximado (turnos, tiempo o tokens) para que la evaluación pueda comparar a igual presupuesto y detectar cuándo la asamblea no vale lo que cuesta.
- Este protocolo no afirma que la diversidad de perfiles mejore la exactitud. La literatura muestra que la diversidad de hipótesis, criterios y métodos puede ayudar, pero también que el mismo modelo con distintos encuadres comparte errores y que el debate no supera por sí solo a la votación a igual cómputo. El informe completo y sus referencias están en el issue #267.

## Cómo evaluar si mejora las decisiones

El piloto empieza cuando exista un banco pequeño de decisiones evaluables. No se expone ni se usa producción: se usan decisiones pasadas o casos sintéticos representativos de UX, permisos, migraciones, idiomas, manejo de datos o entrega de paquetes. El estado actual es **protocolo adoptado y piloto pendiente**; no se declara una mejora empírica hasta medirla.

- **Pregunta:** en decisiones de VIE con evidencia incompleta o contradictoria, ¿el panel con perfiles funcionales y protocolo completo produce mejores decisiones que el panel homogéneo actual o que tres muestras independientes, a igual presupuesto?
- **Banco:** entre 20 y 40 casos con criterio de éxito predefinido o evaluación ciega por al menos dos revisores; rúbrica y desacuerdo inter-evaluador documentados; los casos de prueba no se usan para ajustar los prompts.
- **Brazos comparados:**
  - A: un solo agente con la misma evidencia.
  - B: panel actual de tres workers homogéneos con el mismo prompt.
  - C: tres perfiles funcionales sin intercambio, solo votación.
  - D: tres perfiles funcionales con protocolo completo (ronda 0 + intercambio + votación final).
  - E: tres muestras independientes del mismo modelo con votación mayoritaria (control de muestreo).
  - F (opcional): perfiles con modelos o proveedores distintos cuando el costo y la disponibilidad lo permitan.
- **Métricas:** exactitud frente al criterio de éxito; tasa de errores peligrosos (aprobar algo que debía rechazarse); calibración cuando se use confianza; tasa de empates y escaladas; tiempo, tokens y costo por decisión; estabilidad entre corridas. Reportar variabilidad, no solo promedios; con pocos casos presentar el resultado como piloto.
- **Anti-sesgo:** asignar aleatoriamente el orden de las opciones; ocultar al evaluador el brazo y la identidad de los asientos; mismo paquete de evidencia y presupuesto de tokens (o declarar la diferencia); no evaluar con el mismo modelo que generó la respuesta cuando se pueda evitar; predefinir métrica principal y criterio de adopción; registrar también los fracasos.
- **Criterio de adopción:** solo se modifica el protocolo de `AGENTS.md` si el modo diversificado muestra una ventaja consistente frente al panel actual y al control de muestreo a igual costo, o si reduce errores peligrosos sin empeorar el costo de forma desproporcionada. Si el único beneficio es más variedad de opiniones o mejor exploración, puede usarse como modo de exploración, pero no presentarse como mejora de exactitud.

Este es el primer paso de implementación de #267: el protocolo y las plantillas quedan disponibles para las próximas asambleas, y el piloto se ejecutará cuando exista el banco etiquetado.
