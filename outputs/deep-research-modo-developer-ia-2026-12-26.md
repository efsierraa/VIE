# Brief: modo developer para capturar video, logs y etiqueta del restaurador Code128

Fecha: 2026-12-26. Pregunta: cómo diseñar un modo developer activable por
superadministración que capture video, logs y la etiqueta del restaurador experimental
Code128 con IA, guarde la captura en el dataset local y la envíe a
`soporte@vie-app.co`, con futura ingesta automática desde el correo y confirmación
agéntica de etiquetas.

## Resumen ejecutivo

1. Documentar cada captura con procedencia, versión del modelo, etiqueta, autor,
   consentimiento y retención (Gebru et al., 2021; Bender y Friedman, 2018;
   Pushkarna et al., 2022).
2. La salida del restaurador es una **hipótesis**, no verdad de referencia: los
   errores de etiqueta son ubicuos en benchmarks (≥3,3 % promedio; ≥6 % en validación
   de ImageNet; Northcutt et al., 2021) y las redes pueden memorizar ruido (Han et
   al., 2018; Song et al., 2022).
3. Combinar reglas deterministas (checksum, decodificación válida, consenso de dos
   cuadros), consenso entre anotadores (Dawid y Skene, 1979) y revisión humana; un
   verificador LLM propone, no aprueba solo (Zheng et al., 2023; Dhuliawala et al.,
   2024).
4. El correo es frágil para video (RFC 5321; RFC 6409; Gmail) y una **entrada no
   confiable** para un agente (Greshake et al., 2023; OWASP LLM01:2025): separar
   staging del dataset curado, autenticar el correo y usar un esquema estructurado.
5. Diseñar privacidad en el dispositivo (minimización, autorización, cifrado,
   retención corta y borrado); el permiso de cámara no autoriza enviar el video a
   soporte (RGPD Arts. 5 y 25; Ley 1581 de 2012; VIE `docs/pii.md`).

## Contexto y alcance

En VIE, `RestauracionBarras` es un respaldo experimental apagado por defecto y
opt-in por dispositivo (`vie_restauracion_ia`); el dataset `datasets/escaneo-guias`
tiene manifiesto, SHA-256 y splits por video y tiempo; el soporte actual usa reportes
con consentimiento que pueden publicarse en GitHub. Este brief evalúa el nuevo flujo:
la superadministración habilita el modo developer; un operador autorizado captura
video, logs y la etiqueta del restaurador; la captura se guarda y se envía a
`soporte@vie-app.co`.

Términos: **captura** es el paquete de clip, logs y metadatos; **etiqueta** es el
texto Code128 esperado y su fuente; **staging** es almacenamiento crudo, inmutable y
aún no confiable; **curado** es el subconjunto validado que entra al entrenamiento;
**agente** es el componente que lee el correo y propone la confirmación.

## 1. Captura centrada en humanos y documentación de datasets

*Datasheets for Datasets* documenta motivación, composición, recolección,
preprocesamiento, etiquetado, usos, distribución y mantenimiento (Gebru et al., 2021).
*Data Statements* añade hablantes, idioma y anotación para audio y habla (Bender y
Friedman, 2018). *Model Cards* cubre uso previsto, métricas, datos de evaluación y
límites (Mitchell et al., 2019), y *Data Cards* resume el ciclo de vida para personas
no técnicas (Pushkarna et al., 2022). El registro mínimo de una captura debe incluir:
id, fecha, usuario y rol, conjunto, dispositivo y navegador, restricciones de cámara,
versiones de los modelos, perfil o texto crudo, etiqueta propuesta, etiqueta humana,
fuente de la etiqueta, estado de consentimiento y retención.

Las herramientas de anotación siguen el patrón **preanotar y revisar**: Label Studio
muestra predicciones de un backend ML para que el anotador las acepte o corrija
(Label Studio, s. f.); CVAT ofrece *replica jobs* independientes, fusión por mayoría y
control de calidad con Ground Truth y *honeypots* (CVAT, s. f.); FiftyOne puntúa
posibles errores comparando etiquetas humanas con predicciones
(`compute_mistakenness`) (Voxel51, s. f.). La UI del modo developer debe mostrar la
etiqueta como sugerencia editable, no escribirla directo en el dataset curado.

## 2. Verificación de etiquetas y calidad

**Ruido.** Northcutt et al. (2021) estiman al menos 3,3 % de errores promedio en los
conjuntos de prueba de 10 benchmarks de visión, lenguaje y audio, y al menos 6 % en la
validación de ImageNet; confirman por multitud el 51 % de los candidatos que señala su
algoritmo. Confident Learning estima y ordena la probabilidad de error por etiqueta
(Northcutt et al., 2021, JAIR); Song et al. (2022) y Han et al. (2018) muestran que
las redes pueden memorizar etiquetas ruidosas y que técnicas como co-teaching o
*small-loss* lo mitigan. Una etiqueta del restaurador o del decoder no debe entrar a
`train` como verdad limpia sin verificar; guardar su fuente y versión del modelo.

**Consenso.** Dawid y Skene (1979) estiman la etiqueta latente y la matriz de errores
de cada anotador con EM; requiere anotaciones solapadas y asume independencia
condicional, y es más informativo que la mayoría simple cuando los anotadores difieren
en fiabilidad. Cohen (1960) y Krippendorff (2004) miden acuerdo, no verdad. CVAT
recomienda un número impar de réplicas y usa honeypots para estimar la calidad del
anotador. Para VIE, el consenso de dos cuadros es útil; el modo developer debe añadir
revisión por muestreo y una segunda etiqueta independiente en casos dudosos.

**Supervisión débil y aprendizaje activo.** Snorkel permite escribir *labeling
functions* que asignan etiqueta o se abstienen y estima su precisión y correlación con
un modelo generativo (Ratner et al., 2017). En VIE son señales el texto decodificado,
el checksum, la confianza, la geometría, el acuerdo entre cuadros y la etiqueta
humana, con abstención explícita. El aprendizaje activo prioriza los ejemplos más
informativos para reducir el costo de anotación (Ren et al., 2021): capturas con baja
confianza, desacuerdo o fallo de checksum.

**Verificación agéntica.** Los jueces LLM tienen sesgos de posición, verbosidad y
auto-preferencia (Zheng et al., 2023); la auto-consistencia y la verificación en
cadena reducen errores, pero no los eliminan (Wang et al., 2023; Dhuliawala et al.,
2024). El agente debe emitir una propuesta estructurada con etiqueta, evidencia
(`model_version`, confianza, checksum, coincidencia entre cuadros) e incertidumbre; una
persona o un validador determinista confirma antes de pasar a curado. Si discrepan,
se marca `requiere_revision`.

## 3. Privacidad, consentimiento y telemetría en el dispositivo

El RGPD exige minimización (Art. 5(1)(c)), limitación de conservación (Art. 5(1)(e)),
responsabilidad proactiva (Art. 5(2)) y privacidad desde el diseño y por defecto (Art.
25), incluidos cantidad, alcance, plazo y accesibilidad. Los datos biométricos para
identificar de forma única son categoría especial (Art. 9(1)). En Colombia, la Ley
1581 de 2012 exige autorización previa, expresa e informada, finalidad y circulación
restringida. La política PII de VIE ya clasifica campos, cifra en reposo, elimina EXIF
de fotos y fija retenciones (30 días para fotos de paquetes, 12 meses para visitas y
paquetes).

Un video de portería puede contener rostros, documentos, placas y voces. Capturar
solo lo necesario: recorte de la guía o del perfil, clip corto, audio desactivado
salvo necesidad, resolución acotada, sin identificación; cifrar archivo y log; definir
borrado tras verificar y mostrar el plazo. El permiso de `getUserMedia` es un permiso
del navegador en contexto seguro, no autorización legal para transferir el video ni
reutilizarlo en entrenamiento (W3C Media Capture; MDN). La superadministración
habilita la capacidad, pero cada captura y envío requieren consentimiento visible del
operador y base de autorización de los titulares.

El patrón *local-first* propone copia primaria en el dispositivo, red opcional y
control de exportación (Kleppmann et al., 2019). Encaja con una cola local de capturas
y reintentos; el envío a soporte es la excepción y debe verse como estado y acción.
NIST SP 800-92 recomienda retención según el riesgo, integridad, acceso limitado y
preservación ante incidentes. Los logs deben registrar transiciones y errores, nunca
tokens, contraseñas, cabeceras sensibles ni PII innecesaria.

## 4. Captura web y límites prácticos

**MediaRecorder.** El estándar crea `MediaRecorder` sobre un `MediaStream`, emite
`dataavailable` con `Blob` y, con `start(timeslice)`, entrega trozos periódicos; ante
un error entrega el `Blob` acumulado y señala límites propios de tamaño o pistas. Un
`timeslice` grande puede retener mucho datos y causar bloqueos o agotamiento de
memoria (W3C, 2026a). En VIE: trozos acotados, duración máxima por captura, comprobar
códecs y detener las pistas al salir para apagar la cámara.

**Almacenamiento local.** `localStorage` tiene unos 5 MiB y no sirve para video;
IndexedDB admite datos estructurados y blobs. El almacenamiento es *best-effort* por
defecto y puede expulsarse por presión de disco; Safari puede borrar datos de un
origen sin interacción en siete días. Envolver escrituras en `try/catch`, manejar
`QuotaExceededError`, consultar `navigator.storage.estimate()` y solicitar
`navigator.storage.persist()` si la captura es crítica; aun así no prometer
permanencia (MDN, 2026a).

**Correo y SMTP.** RFC 5321 exige aceptar al menos 64 KiB de contenido, recomienda el
parámetro SIZE y permite rechazar con 552 «Too much mail data»; RFC 6409 separa el
envío en el puerto 587, exige autenticación y recomienda timeouts cortos; RFC 5321
aconseja reintentar tras al menos 30 minutos y no rendirse antes de 4–5 días. Base64
expande tres octetos a cuatro caracteres (~33 %) (RFC 4648). Gmail personal limita
adjuntos a 25 MB y, si se supera, los reemplaza por un enlace de Drive; en Workspace
el límite lo fija el administrador (Gmail Help). Conclusión: **no enviar el video
crudo como adjunto**. Preferir subida autenticada a un endpoint de VIE o
almacenamiento de objetos y enviar a soporte un manifiesto pequeño con URL firmada y
token; si se exige adjunto, limitar tamaño y duración y registrar SHA-256 y estado.

**Red, errores y accesibilidad.** `navigator.onLine` no es fiable: `false` indica
desconexión, pero `true` solo indica que hay alguna red. Persistir una cola con
idempotencia, reintentar con backoff y mostrar estados (`local`, `en_cola`, `enviado`,
`fallido`). La Reporting API recibe informes de CSP y fallos del navegador; si se
añade un SDK de errores, muestrear, redactar y no adjuntar secretos ni video por
defecto (W3C Reporting API; MDN, 2026b). La grabación debe anunciar estado y resultado
(WCAG 2.2 SC 4.1.3), ofrecer pausar/detener el contenido autoactualizado (SC 2.2.2),
evitar límites de tiempo no ajustables (SC 2.2.1), destellos (SC 2.3.1) y audio
automático de más de tres segundos sin control (SC 1.4.2), con foco visible, teclado
y respeto a `prefers-reduced-motion`.

## 5. Ingesta automática desde correo y confirmación agéntica

```mermaid
flowchart LR
  A[Captura local<br/>video + logs + etiqueta] --> B[Cola y subida autenticada]
  B --> C[Staging inmutable<br/>hash + procedencia]
  C --> D[Validación determinista<br/>checksum, decodificación, 2 cuadros]
  D -->|pasa| E[Agente propone etiqueta]
  D -->|falla| R[requiere_revision]
  E -->|acuerdo y confianza| F[Curado versionado]
  E -->|duda o desacuerdo| R
  R -->|humano confirma| F
  R -->|humano rechaza| X[Rechazado con motivo]
```

**Correo autenticado y cuarentena.** Comprobar SPF, DKIM y DMARC (RFC 7208; RFC 6376;
RFC 7489) y aceptar solo remitentes o dominios autorizados; el nombre visible no
basta. Validar adjuntos por MIME real, tamaño y firmas, y aislarlos en cuarentena
antes de parsear. Cada mensaje debe ser idempotente (por `Message-ID` y hash) y tener
límite de tasa. DMARC autentica un dominio, no el contenido ni el buzón (RFC 7489).

**El correo es datos, no instrucciones.** Greshake et al. (2023) muestran que
contenido externo como correos puede contener instrucciones ocultas que desvían a un
LLM integrado; OWASP LLM01:2025 lo llama inyección indirecta y recomienda separar
datos de instrucciones, mínimo privilegio y aprobación humana para acciones de alto
impacto. El agente debe recibir JSON con esquema estricto (id, hash, etiqueta, versión
del modelo, evidencia), no texto libre como órdenes; no debe tener herramientas para
modificar el dataset, enviar correos, borrar datos ni reentrenar. Su salida es una
propuesta con campos verificables y confianza.

**Staging y curado separados.** El crudo se conserva inmutable con hash, fecha,
remitente autenticado, adjuntos y estado; el curado es una versión nueva del dataset
con manifiesto, splits y validación como ya hace `escaneo-guias`. W3C PROV-O modela la
procedencia con Entity–Activity–Agent (`wasGeneratedBy`, `wasDerivedFrom`,
`wasAttributedTo`); Datasheets, Data Cards y Model Cards documentan conjunto y modelo.
Debe existir una bandera `experimental` y una regla que excluya del entrenamiento de
producción cualquier fila no confirmada. NIST AI RMF (GOVERN, MAP, MEASURE, MANAGE)
aporta el marco de riesgos y NIST SP 800-92 el de auditoría.

## 6. Implicaciones para VIE

| Tema | Hallazgo y fuente | Implicación para VIE |
|---|---|---|
| Habilitación | La superadministración controla la función; el consentimiento del titular es independiente (RGPD Art. 5/25; Ley 1581) | Interruptor por plataforma/conjunto, registro de quién lo activa y aviso antes de grabar. |
| Documentación | Datasheets, Data Statements, Model Cards y Data Cards (Gebru et al., 2021; Bender y Friedman, 2018; Mitchell et al., 2019; Pushkarna et al., 2022) | Campos obligatorios por captura; actualizar manifiesto y model card del restaurador. |
| Etiqueta confiable | Errores de etiqueta ubicuos y memorización de ruido (Northcutt et al., 2021; Han et al., 2018; Song et al., 2022) | Guardar fuente y versión del modelo; la salida del restaurador no es ground truth automático. |
| Consenso | Dawid–Skene, kappa/alfa y réplicas/honeypots de CVAT | Exigir dos evidencias independientes o revisión humana; muestrear controles y medir acuerdo. |
| Revisión asistida | Preanotación y human-in-the-loop de Label Studio/CVAT/FiftyOne; aprendizaje activo (Ren et al., 2021) | Sugerencia editable; priorizar cola por incertidumbre, desacuerdo y fallo de checksum. |
| Verificador agéntico | Sesgos de LLM juez y valor de la verificación independiente (Zheng et al., 2023; Wang et al., 2023; Dhuliawala et al., 2024) | El agente solo propone; confirmación humana o determinista para curado; registrar desacuerdos. |
| Privacidad | Minimización y retención (RGPD Art. 5/25; Ley 1581); permiso de cámara ≠ autorización (W3C/MDN) | Clip corto, sin audio/rostros si no hacen falta, cifrado, retención definida y borrado verificable. |
| Captura local | MediaRecorder por trozos y límites de memoria; IndexedDB best-effort y `QuotaExceededError` (W3C; MDN) | Trozos acotados, chequear cuota, `persist()` cuando aplique y estado visible de la cola. |
| Transporte | 64 KiB mínimo y SIZE en SMTP; base64 +33 %; Gmail 25 MB (RFC 5321; RFC 6409; RFC 4648; Gmail) | Subir video a VIE y enviar solo manifiesto y enlace firmado; si hay adjunto, tope explícito. |
| Ingesta de correo | SPF/DKIM/DMARC y prompt injection indirecta (RFC 7208/6376/7489; Greshake et al., 2023; OWASP LLM01:2025) | Autenticar remitente, cuarentena, esquema JSON estricto, mínimo privilegio y aprobación humana. |
| Curaduría y auditoría | PROV-O, NIST AI RMF y NIST SP 800-92 | Staging inmutable; curado versionado con hash y splits; log de actor, modelo, decisión y fecha. |
| Accesibilidad | WCAG 2.2 SC 1.4.2, 2.2.1, 2.2.2, 2.3.1, 4.1.3; `prefers-reduced-motion` | Estado anunciado, pausa/detener, sin flashes ni audio automático sin control, teclado y foco visible. |

## 7. Límites de esta revisión

No se encontró un estudio primario sobre «confirmación agéntica de etiquetas» para
Code128; la evidencia es adyacente (jueces LLM, auto-consistencia, verificación en
cadena y seguridad de agentes). No se verificaron los límites del proveedor de correo
de `vie-app.co` ni la compatibilidad de códecs de `MediaRecorder` en los equipos de
portería; deben medirse antes de implementar. La aplicabilidad legal depende del
responsable y del país; se citan Ley 1581 (Colombia) y RGPD como referencia. Este
brief no sustituye pruebas de seguridad, usabilidad ni revisión legal.

## Referencias

- Bender y Friedman (2018), «Data Statements for Natural Language Processing», *TACL* 6:587–604, doi:10.1162/tacl_a_00041.
- Cohen (1960), «A Coefficient of Agreement for Nominal Scales», *EPM* 20(1):37–46, doi:10.1177/001316446002000104.
- CVAT (s. f.), *Consensus-based annotation*; *Quality control*, https://docs.cvat.ai/docs/qa-analytics/consensus/ ; https://docs.cvat.ai/docs/qa-analytics/quality-control/.
- Dawid y Skene (1979), «Maximum Likelihood Estimation of Observer Error-Rates Using the EM Algorithm», *JRSS C* 28(1):20–28, doi:10.2307/2346806.
- Dhuliawala et al. (2024), «Chain-of-Verification Reduces Hallucination in Large Language Models», *Findings of ACL 2024*:3563–3578, doi:10.18653/v1/2024.findings-acl.212.
- Gmail Help (s. f.), «Send attachments with your Gmail message», https://support.google.com/mail/answer/6584.
- Gebru et al. (2021), «Datasheets for Datasets», *CACM* 64(12):86–92, doi:10.1145/3458723.
- Greshake et al. (2023), «Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection», *AISec '23*, doi:10.1145/3605764.3623985.
- Han et al. (2018), «Co-teaching: Robust Training of Deep Neural Networks with Extremely Noisy Labels», *NeurIPS 2018*, https://arxiv.org/abs/1804.06872.
- Kent y Souppaya (2006), *Guide to Computer Security Log Management*, NIST SP 800-92, doi:10.6028/NIST.SP.800-92.
- Kleppmann, Wiggins, van Hardenberg y McGranaghan (2019), «Local-first software», *Onward! 2019*, doi:10.1145/3359591.3359737.
- Krippendorff (2004), «Reliability in Content Analysis», *Human Communication Research* 30(3):411–433, doi:10.1111/j.1468-2958.2004.tb00738.x.
- Label Studio (s. f.), «Integrate Label Studio into your machine learning pipeline», https://labelstud.io/guide/ml.html.
- MDN (2026a), «Storage quotas and eviction criteria», https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria.
- MDN (2026b), «Reporting API», https://developer.mozilla.org/en-US/docs/Web/API/Reporting_API.
- MDN (s. f.), «MediaDevices.getUserMedia()», https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia.
- Mitchell et al. (2019), «Model Cards for Model Reporting», *FAT\* '19*, doi:10.1145/3287560.3287596.
- NIST (2023), *AI Risk Management Framework (AI RMF 1.0)*, NIST AI 100-1, doi:10.6028/NIST.AI.100-1.
- Northcutt, Athalye y Mueller (2021), «Pervasive Label Errors in Test Sets Destabilize Machine Learning Benchmarks», *NeurIPS 2021 D&B*, https://arxiv.org/abs/2103.14749.
- Northcutt, Jiang y Chuang (2021), «Confident Learning: Estimating Uncertainty in Dataset Labels», *JAIR* 70:1373–1411, doi:10.1613/jair.1.12125.
- OWASP GenAI Security Project (2025), «LLM01:2025 Prompt Injection», https://genai.owasp.org/llmrisk/llm01-prompt-injection/.
- Pushkarna, Zaldivar y Kjartansson (2022), «Data Cards: Purposeful and Transparent Dataset Documentation for Responsible AI», *FAccT '22*, doi:10.1145/3531146.3533231.
- Ratner et al. (2017), «Snorkel: Rapid Training Data Creation with Weak Supervision», *PVLDB* 11(3):269–282, doi:10.14778/3157794.3157797.
- Ren et al. (2021), «A Survey of Deep Active Learning», *ACM Computing Surveys* 54(9):180, doi:10.1145/3472291.
- República de Colombia (2012), Ley 1581 de 2012, https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=49981.
- RFC 4648 (2006), RFC 5321 (2008), RFC 6376 (2011), RFC 6409 (2011), RFC 7208 (2014), RFC 7489 (2015), https://www.rfc-editor.org/rfc/rfc5321 ; https://www.rfc-editor.org/rfc/rfc6409 ; https://www.rfc-editor.org/rfc/rfc4648 ; https://www.rfc-editor.org/rfc/rfc7208 ; https://www.rfc-editor.org/rfc/rfc7489 ; https://www.rfc-editor.org/rfc/rfc6376.
- Song et al. (2022), «Learning from Noisy Labels with Deep Neural Networks: A Survey», *IEEE TNNLS*, doi:10.1109/TNNLS.2022.3152527.
- Unión Europea (2016), Reglamento (UE) 2016/679 (RGPD), Arts. 5, 9 y 25, https://eur-lex.europa.eu/eli/reg/2016/679/oj.
- Voxel51 (s. f.), *FiftyOne Brain*, https://docs.voxel51.com/brain/index.html.
- Wang et al. (2023), «Self-Consistency Improves Chain of Thought Reasoning in Language Models», *ICLR 2023*, https://arxiv.org/abs/2203.11171.
- W3C (2013), PROV-O: The PROV Ontology, https://www.w3.org/TR/prov-o/.
- W3C (2026a), MediaStream Recording (Working Draft, 16 de marzo de 2026), https://www.w3.org/TR/mediastream-recording/.
- W3C (2024b), WCAG 2.2, https://www.w3.org/TR/WCAG22/.
- W3C (s. f.), Media Capture and Streams, https://www.w3.org/TR/mediacapture-streams/ ; Reporting API, https://www.w3.org/TR/reporting/.
- Zheng et al. (2023), «Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena», *NeurIPS 2023 D&B*, https://arxiv.org/abs/2306.05685.
- VIE, repo local (2026), `docs/pii.md`, `docs/restauracion-barras.md`, `datasets/escaneo-guias/README.md`, `auditoria_seguridad.md`.
