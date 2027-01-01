[Español](pii.md) · [English](pii-en.md) · [Português](pii-pt.md) · [Français](pii-fr.md)

# Política de proteção de PII (#263)

Esta política descreve como o VIE trata os dados pessoais que guarda: quais campos
são cifrados, quais usam índice cego com HMAC, quais ficam fora e por quê, e como a
decisão se encaixa no SOC 2 e na Lei 1581 da Colômbia. A camada comum está em
[`app/pii.py`](../app/pii.py); o inventário e os controles estão neste documento.

## Atores e termos

| Termo | Significado no VIE |
|---|---|
| **Titular** | Pessoa cujos dados são tratados: morador, visitante, entregador, vigilante, administrador ou convidado da piscina. |
| **Responsável** | Quem decide o tratamento. No modelo multiempresa, a empresa de segurança para a operação que administra; a administração e o conselho para os dados que decidem. |
| **Encarregado** | Quem trata dados em nome do responsável. O VIE é a ferramenta; o provedor que o opera é encarregado e a Railway é a subencarregada de computação e banco de dados. |
| **Conjunto** | Unidade operacional e fronteira de dados. Cada conta, visita, pacote, registro de piscina e edição pertence a um `conjunto_id`. |
| **PII** | Dado pessoal identificável ou vinculável a uma pessoa: nomes, sobrenomes, documento, celular, e-mail, usuário, destino, texto livre, fotos e metadados de suporte. |
| **Dado sensível** | Dado cuja divulgação pode afetar a privacidade ou gerar discriminação. No VIE o caso principal é a foto de suporte de documento e, indiretamente, a combinação de documento, nome e destino. |
| **Credencial** | Segredo de autenticação ou integração: senha, código de reserva 2FA, segredo TOTP, token de convite e credenciais SMTP/Twilio/chave de API. |
| **Pseudônimo** | Identificador estável que não revela o valor original sozinho: UUID de visita ou pacote, código curto, número de guia e chaves de contingência. |

## Escopo

A política cobre as tabelas de negócio em SQLite e PostgreSQL, os arquivos de
evidência, as exportações autorizadas, as notificações, a auditoria e os logs da
aplicação. Não cobre a wiki pública nem a documentação do repositório, que não
contêm dados pessoais de titulares.

Os atores responsáveis mantêm as obrigações que o software não resolve: aviso de
privacidade, autorização de visitantes, canal para direitos, contrato de encargo e
registro na SIC quando aplicável.

## Formato de cifra e chaves

- **Cifra reversível.** Campos de texto são guardados como `enc:v1:` seguido de um
  token Fernet (AES-128-CBC + HMAC-SHA-256). Binários (foto de pacote) usam o mesmo
  prefixo sobre bytes. Um valor que já começa com `enc:v1:` não é cifrado novamente;
  a migração detecta texto legado em claro e o cifra no lugar.
- **Chave atual.** `VIE_PII_KEY` é a chave dedicada recomendada. Se não estiver
  definida, a chave é derivada de `VIE_SECRET` com separação de domínio e um aviso é
  registrado uma vez; instalações existentes continuam funcionando, mas a política
  recomenda a chave dedicada.
- **Chave anterior.** `VIE_PII_KEY_PREVIA` permite decifrar tokens da chave anterior
  durante uma rotação e faz com que as comparações por HMAC aceitem tanto o hash
  atual como o anterior enquanto a migração recalcula os hashes. Se a chave anterior
  era derivada de `VIE_SECRET`, coloque o valor de `VIE_SECRET` em
  `VIE_PII_KEY_PREVIA` durante a rotação; se omitir, a app usa `VIE_SECRET` como chave
  anterior implícita enquanto a migração recifra. Não sirva novas requisições até a
  migração terminar; depois retire a chave anterior.
- **Chave errada ou ausente.** Um token que não abre com a chave atual nem com a
  anterior levanta `PiiDescifradoError`; a migração aborta o início com mensagem
  explícita e nunca devolve um valor errado em silêncio. Se faltarem `VIE_PII_KEY` e
  `VIE_SECRET`, a app falha explicitamente; o segredo local de desenvolvimento só é
  aceito com `VIE_DEV=1`.
- **HMAC cego.** Campos comparados por igualdade ou detecção de duplicados têm uma
  coluna auxiliar `*_hash` com HMAC-SHA-256 de uma chave derivada separadamente
  (`vie-pii-hmac-v1`) e o valor normalizado por campo: usuário e e-mail em minúsculas,
  celular só dígitos, documento em maiúsculas sem separadores e textos sem acentos nem
  espaços repetidos. Nunca se guarda hash sem chave. Comparações ORM `campo == valor`
  e `campo.in_(valores)` são traduzidas para o índice cego; buscas parciais rodam em
  memória, limitadas ao conjunto.
- **Token de convite.** Tokens novos são guardados como `hmac:v1:` + HMAC-SHA-256;
  links ativos anteriores a #263 mantêm o SHA-256 legado e continuam sendo verificados
  até serem regenerados.
- **Segredos.** `VIE_PII_KEY`, `VIE_PII_KEY_PREVIA` e `VIE_SECRET` nunca são escritos
  em logs, respostas, repositório ou backups fora do servidor.

### Rotação de `VIE_PII_KEY`

1. Defina `VIE_PII_KEY` com a chave nova e `VIE_PII_KEY_PREVIA` com a anterior.
2. Execute `python scripts/rotar_clave_pii.py` com a mesma `VIE_DATABASE_URL` da
   aplicação, ou inicie a app: `_migrar_pii()` recifra os valores que abrem com a
   chave anterior e recalcula todos os HMAC cegos com a chave nova. Valores que já
   abrem com a chave atual são preservados.
3. Confirme que a app inicia, permite login e mostra um registro com PII; depois
   retire `VIE_PII_KEY_PREVIA`.

O script é idempotente e não imprime PII nem chaves. Em inicializações normais,
`_ensure_schema()` grava em `schema_migration_state` uma marca HMAC-SHA-256 do
esquema PII e da chave vigente para pular a varredura completa quando já está
migrado; definir `VIE_PII_KEY_PREVIA` ou `VIE_FORZAR_MIGRACION_PII=1` sempre força
uma passada completa. Guarde uma cópia da chave fora do banco e dos backups: sem
ela os dados cifrados não são recuperados.

## Inventário de campos

Classificação: **P** pessoal, **S** sensível, **C** credencial, **Se** pseudônimo.
Tratamento: **Cifrado** reversível `enc:v1:`, **HMAC** índice cego, **Hash** hash
existente não reversível, **Exceção** documentada abaixo.

| Tabela / arquivo | Campo | Clas. | Armazenamento atual | Tratamento | Busca / índice |
|---|---|---|---|---|---|
| `users` | `username` | P | Texto cifrado | Cifrado + HMAC | Único por conjunto em `username_hash`; login e busca |
| `users` | `nombres`, `apellidos` | P | Texto cifrado | Cifrado + HMAC | Busca parcial em memória; igualdade por hash |
| `users` | `celular`, `email` | P | Texto cifrado | Cifrado + HMAC | Igualdade por hash; busca parcial em memória |
| `users` | `tower`, `apartment` | P | Texto cifrado | Cifrado | Filtro/ordem em memória no conjunto |
| `users` | `full_name` | P | Legado cifrado | Cifrado | Não é consultado |
| `users` | `totp_secret` | C | Texto cifrado | Cifrado | Decifrado só para verificar 2FA |
| `users` | `password_hash` | C | bcrypt | Hash existente | Verificação de senha |
| `users` | `totp_backup_hashes` | C | JSON com SHA-256 | Hash existente | Uso único; exceção documentada |
| `invitations` | `token_hash` | C | `hmac:v1:` + HMAC ou SHA-256 legado | HMAC novo / legado verificado | Busca por candidatos; único |
| `visits` | `visitor_name`, `visitor_nombres`, `visitor_apellidos` | P | Texto cifrado | Cifrado + HMAC (`visitor_name`) | Busca parcial em memória |
| `visits` | `visitor_celular` | P | Texto cifrado | Cifrado + HMAC | Igualdade por hash; busca parcial em memória |
| `visits` | `visitor_email` | P | Texto cifrado | Cifrado + HMAC (`visitor_email_hash`) | Igualdade por hash; só morador dono, vigilante na sua entrada manual editável e administração; nunca em logs nem no controle de edições |
| `visits` | `id_number` | S | Texto cifrado | Cifrado + HMAC | Igualdade por hash; visível só a papéis autorizados |
| `visits` | `subject`, `visitor_role_otro` | P | Texto cifrado | Cifrado | Busca parcial em memória (`subject`) |
| `visits` | `tower`, `apartment` | P | Texto cifrado | Cifrado | Filtro/ordem em memória |
| `packages` | `description` | P | Texto cifrado | Cifrado + HMAC | Busca parcial em memória; igualdade por hash |
| `packages` | `nombre_tercero`, `tercero_nombres`, `tercero_apellidos` | P | Texto cifrado | Cifrado + HMAC (`nombre_tercero`) | Busca parcial em memória |
| `packages` | `tercero_celular` | P | Texto cifrado | Cifrado + HMAC | Busca parcial em memória; igualdade por hash |
| `packages` | `tercero_email` | P | Texto cifrado | Cifrado + HMAC (`tercero_email_hash`) | Sem busca atual; HMAC disponível para igualdade |
| `packages` | `cedula_tercero` | S | Texto cifrado | Cifrado + HMAC | Igualdade por hash; oculto ao morador |
| `packages` | `recibido_por` | P | Texto cifrado | Cifrado | Busca em memória; sem índice |
| `packages` | `tower`, `apartment` | P | Texto cifrado | Cifrado | Filtro/ordem em memória |
| `packages` | `photo` | S | Binário `enc:v1:` | Cifra reversível | Decifrado só para vigilante/admin; apagado após 30 dias |
| `packages` | `clave_contingencia` | Se | HMAC da marca ou conteúdo | HMAC | Índice único por conjunto |
| `document_evidence_photos` | `image` | S | Fernet legado | Cifra existente | Só vigilante/admin; retenção de 12 meses |
| `suscripciones` | `payer_email`, `ultimo_error` | P | Texto cifrado | Cifrado | Só painel de plataforma; sem busca parcial |
| `suscripciones` | `checkout_token` | Se | Token aleatório URL-safe | Sem PII; link público de acompanhamento | Único; `/suscripcion/estado/<token>` |
| `solicitudes_prueba` | `email`, `organizacion`, `conjunto`, `extras`, `nombres`, `apellidos`, `username` | P | Texto cifrado | Cifrado + HMAC (`email_hash`) | `email_hash` único de elegibilidade; é apagado ao confirmar ou vencer |
| `solicitudes_prueba` | `token_cifrado` | C | Texto cifrado | Cifrado | `token_hash` HMAC; link de uso único |
| `solicitudes_prueba` | `password_hash` | C | bcrypt | Hash existente | Usado ao confirmar a conta; não reversível |
| `pagos_suscripcion` | `registrado_por`, `detalle` | P | Texto cifrado | Cifrado | Visível só ao papel autorizado no histórico |
| `solicitudes_pago_manual` | `nota`, `atendida_por` | P | Texto cifrado | Cifrado | Só superadministração em `/plataforma` |
| `suscripcion_config` | `actualizado_por` | P | Texto cifrado | Cifrado | Mostrado decifrado no painel de plataforma |
| `prueba_elegibilidad` | `email_hash` e sinais HMAC | Se | Só hashes HMAC | HMAC | Antifraude do teste; sem PII reversível |
| `pool_access` | `menor_nombre`, `invitado_nombre` | P | Texto cifrado | Cifrado + HMAC | Igualdade por hash; índice parcial de criança aberta |
| `pool_access` | `tower`, `apartment` | P | Texto cifrado | Cifrado | Filtro/ordem em memória |
| `notification_logs` | `destinatario`, `error` | P | Texto cifrado | Cifrado | Sem busca; `clave_unica` não é PII |
| `edit_logs` | `cambios` | P | Texto cifrado | Cifrado | Visível só no histórico de administração |
| `edit_logs` | `entity_uuid` | Se/P | Texto plano | Exceção | Referência de auditoria; ver exceções |
| `feedback` | `username`, `title`, `description`, `page_url`, `error` | P | Texto cifrado | Cifrado | Só admin do conjunto/superadmin; publicação com consentimento |
| `feedback_attachments` | `filename` | P | Texto cifrado | Cifrado | `storage_key` aleatório fora do banco |
| `feedback` | `user_agent` | P | Texto plano | Exceção | Metadado técnico de suporte; ver exceções |
| `asistente_config` | `api_key_cifrada` | C | Fernet com `VIE_CREDENTIALS_KEY` | Cifra existente | Nunca é exposto |
| `asistente_config` | `actualizado_por` | P | Texto cifrado | Cifrado | Mostrado decifrado no painel |
| `asistente_config` | `export_token_hash` | C | `hmac:v1:` + HMAC ou SHA-256 legado | HMAC novo / legado verificado | Token aleatório; só hash |
| `asistente_precio` | `actualizado_por` | P | Texto cifrado | Cifrado | Mostrado decifrado no painel |
| `asistente_usuario_politica` | `username`, `actualizado_por` | P | Texto cifrado | Cifrado + HMAC (`username`) | Único em `username_hash`; busca por igualdade |
| `asistente_uso_evento` | `username` | P | Texto cifrado | Cifrado + HMAC | Agregado por `username_hash`; nunca guarda pergunta nem resposta |
| `asistente_auditoria` | `actor`, `entidad`, `detalle` | P | Texto cifrado | Cifrado + HMAC (`actor`) | Auditoria de plataforma; `detalle` pode conter username |
| `integration_settings` | `smtp_cifrado`, `twilio_cifrado` | C | Fernet com `VIE_CREDENTIALS_KEY` | Cifra existente | Nunca são expostos |
| `integration_settings` | `actualizado_por` | P | Texto cifrado | Cifrado | Mostrado decifrado no painel |
| `asistente_uso_diario` | `fecha`, `solicitudes` | — | Sem identidade | Exclusão | Só contagem diária global |
| `visitas_web_hora` | `hora_utc`, `pais`, `ciudad`, `visitas` | — | Sem identidade; agregado | Exclusão | Apenas páginas públicas anônimas; não guarda IP, usuário, rota nem query; retenção de 13 meses; nomes de cidades nunca são publicados na landing |
| `estadisticas_web_config` | `actualizado_por` | P | Texto cifrado | Cifrado | Só `superadmin`; interruptor `mostrar_en_landing` desligado por padrão |
| `marca_logos` | `imagen` | — | Binário PNG | Sem PII; `creado_por_id` é desvinculado ao purgar usuários | Logo servido com sessão ou token de reclamação; retenção paga o conserva; a purga de teste o elimina conforme o escopo |
| `auditoria_marca_organizacion` | `actor_username`, `actor_id` | P | Texto cifrado / inteiro | Nome cifrado; é anonimizado ao eliminar a Organização na purga de teste | Somente BD; `detalle` contém temas e hashes; sem binários |
| `developer_captures` | `username`, `email_error` | P | Texto cifrado | Cifrado | Apenas o dono da captura; `email_error` é um detalhe saneado sem destinatário nem segredos |
| `developer_access_audit` | `actor_username`, `target_username` | P | Texto cifrado | Cifrado | Trilha de auditoria da plataforma; excluída na purga de teste do condomínio ou usuário alvo |
| `developer_captures` | `logs_json`, `metadata_json` | P/Se | Texto cifrado | Cifrado | Apenas o dono da captura e `superadmin` para a ativação; logs e metadados limitados, sem cookies nem tokens. `metadata_json` inclui a referência e as especificações da câmera da captura (`device_id` do navegador, etiqueta do dispositivo e capacidades da faixa). O vídeo e o JSON não são guardados no servidor: ficam no equipamento local, na caixa `soporte@vie-app.co` e, quando o operador ingere o e-mail, no staging local ignorado `ignored/ingesta-correo/<uuid>/<hash-message-id>/` com manifesto de procedência; retenção da caixa e do staging: TBD de política |

### Exportações, notificações e logs

- **Exportações Excel/CSV.** O servidor decifra apenas ao gerar a exportação e só
  para o papel autorizado (`admin` do conjunto para Excel; `admin` para a importação
  CSV de contingência). Papéis não autorizados recebem 403. O arquivo exportado
  contém PII em claro: mantenha-o no dispositivo autorizado, não o compartilhe nem
  o envie ao Git; o responsável define sua exclusão.
- **Notificações.** Destinatário e detalhe de erro são guardados cifrados em
  `notification_logs`. O texto do aviso é montado em memória com os dados do morador
  ou visitante autorizado e não vai para logs. `detalle_error()` remove o destinatário
  antes de persistir o erro. No e-mail do passe de visita, o endereço do visitante
  (`visits.visitor_email`, cifrado com `PiiVisitanteEmail` e seu `visitor_email_hash`)
  serve só para o envio; não entra no assunto, no corpo, no HTML, nos logs, nos erros
  SMTP nem em `edit_logs` (que registra apenas «e-mail atualizado» ou «e-mail excluído»).
- **Logs.** O logger `vie` aplica `redactar_pii()` antes de qualquer handler:
  mascara e-mails, telefones/documentos e valores rotulados (`usuario=`,
  `residente=`, `invitado=`, `nombre=`, `cambios=`, etc.), substituindo-os por um
  pseudônimo HMAC curto para manter a correlação sem expor o valor. Mensagens de erro
  da API e respostas de suporte não devolvem PII a papéis não autorizados. O IP e o
  endereço do peer do cliente também são pseudonimizados nos logs.
- **Auditoria.** `edit_logs.cambios` é cifrado; `entity_uuid` mantém a referência de
  auditoria (UUID, id do conjunto ou username) para o histórico enlaçar a linha com
  sua entidade, com a exceção documentada abaixo.

## Busca, ordenação e desempenho

- **Igualdade e unicidade.** Resolvidas com a coluna `*_hash`: login por usuário,
  unicidade de usuário por conjunto, igualdade exata de documento/celular/descrição,
  duplicados de convidado na piscina e duplicados de CSV. O índice único de usuário
  agora é `(conjunto_id, username_hash)` e o parcial de superadmin usa
  `username_hash`; o índice parcial de criança aberta usa `menor_nombre_hash`.
- **Busca parcial.** Telas que usavam `ILIKE` em nomes, sobrenomes, descrição,
  assunto, destino ou celular agora filtram em memória sobre as linhas do conjunto
  que já cumprem filtros não cifrados (data, estado, papel, tipo). Ordem e paginação
  são preservadas; as respostas mantêm o mesmo formato e limites (por exemplo 10
  resultados em moradores e pacotes de terceiros). O custo cresce com o tamanho do
  conjunto; para conjuntos grandes, avalie um índice de prefixos com HMAC ou um
  motor de busca cifrado.
- **Ordenação.** Listas ordenadas por `username`, `tower` ou `apartment` agora ordenam
  em memória com a mesma normalização de maiúsculas e acentos da busca. Texto cifrado
  não é ordenado porque Fernet é aleatório.
- **Filtros exatos de destino.** As telas de histórico, moradores, piscina e pacotes
  de terceiros comparam o destino decifrado em memória quando há filtro ou busca; sem
  filtro mantêm a consulta paginada original.

## Migração e chaves

- No início, `_ensure_schema()` executa `_migrar_pii()` antes de criar os índices
  únicos dependentes de hash. A migração é idempotente em SQLite e PostgreSQL: cria
  colunas `*_hash` faltantes, cifra texto legado em claro, recifra tokens da chave
  anterior, recalcula HMACs e cria índices `IF NOT EXISTS`. No PostgreSQL amplia
  colunas de texto cifrado para `TEXT` e `invitations.token_hash` para `VARCHAR(128)`.
- Um banco novo nasce com as colunas cifradas e os índices cegos definidos nos
  modelos. Um banco existente de qualquer versão anterior é migrado no início; um
  valor que já tem prefixo `enc:v1:` não é cifrado novamente.
- Se a chave não abre um token existente, a migração falha com erro explícito e a
  app não inicia. A recuperação é restaurar a chave correta em `VIE_PII_KEY` ou
  `VIE_PII_KEY_PREVIA`; o dado nunca é descartado em silêncio.
- **Backups.** Backups do banco herdam a cifra das colunas: um dump não contém PII
  reversível em claro, mas contém tokens e HMACs. Se o backup sair do servidor,
  cifre-o antes de sair (por exemplo com `age` ou `gpg`) e guarde a chave separada.
  Veja [`docs/runbook-respaldos.md`](runbook-respaldos.md) e
  [`docs/soc2/06-retencion-privacidad.md`](soc2/06-retencion-privacidad.md). Ao
  restaurar é preciso a mesma `VIE_PII_KEY` (ou a anterior com `VIE_PII_KEY_PREVIA`).

## Retenção

Mantém-se o documentado em [`docs/soc2/06-retencion-privacidad.md`](soc2/06-retencion-privacidad.md):
fotos de pacotes 30 dias após a entrega, visitas terminais e visitas `pendiente`
vencidas 12 meses, pacotes terminais 12 meses, fotos de suporte de documento 12 meses, e `edit_logs`/contagens como evidência de auditoria
enquanto o condomínio opera. Para um condomínio com assinatura vencida ou cancelada, os
dados operacionais e a PII (incluindo `edit_logs`) são purgados automaticamente 6 meses
calendário após o fim efetivo do acesso; contagens e uso/auditoria do assistente são
conservados. O e-mail opcional de um não registrado (`packages.tercero_email`) é apagado
com o pacote aos 12 meses. O e-mail do visitante (`visits.visitor_email`) é apagado com a
visita quando a limpeza aos 12 meses remove a linha (também em visitas `pendiente` vencidas
que nunca entraram); as visitas ativas e os dados da visita conservam a retenção existente. A cifra não altera prazos nem exclusão; ao apagar uma linha
apagam-se seus tokens e hashes.

Os agregados `visitas_web_hora` são purgados aos 13 meses na limpeza diária e na
inicialização; não contêm IP nem identificadores. A linha única `estadisticas_web_config`
guarda a última mudança do interruptor público e o ator cifrado; a landing recebe apenas
totais agregados, nunca nomes de cidades nem dados pessoais.

## Encaixe com SOC 2 e Lei 1581

O SOC 2 não exige literalmente "cifrar toda a PII" nem impõe uma técnica específica.
Os critérios de Segurança (CC6.1 acesso lógico, CC6.7 transmissão e confidencialidade)
e de Confidencialidade (C1.1, C1.2) esperam que a organização defina quais dados são
sensíveis, restrinja o acesso a contas autorizadas, proteja os dados em repouso e em
trânsito e conserve evidência de que o controle opera.

A decisão do VIE é proporcional:

- campos que a app precisa mostrar, exportar ou enviar são cifrados com chave
  gerenciada fora do banco e rotação documentada;
- campos só comparados ou buscados por igualdade usam HMAC com chave, não hash plano;
- segredos de autenticação mantêm bcrypt/SHA-256/HMAC conforme o caso e não se tornam
  reversíveis;
- logs, erros e auditoria redigem ou cifram texto livre;
- buscas parciais e ordenação rodam no servidor para não degradar a UX, com o custo
  de desempenho documentado;
- toda exclusão ou exceção tem risco e controle compensatório.

Para a Lei 1581, o responsável mantém aviso de privacidade, autorização, atendimento
de direitos, retenção e contrato de encargo. Esta política fornece evidência técnica
das medidas de segurança do tratamento; não substitui revisão jurídica nem registro
na SIC quando aplicável.

## Exceções e controles compensatórios

| Exceção | Motivo | Risco | Controle compensatório |
|---|---|---|---|
| `edit_logs.entity_uuid` em texto plano quando é username | É a referência que liga a edição à entidade e a interface a mostra como etiqueta; cifrá-la quebraria consultas de histórico e resolução de etiquetas | Um acesso de leitura ao banco vê o username no histórico de edições | Só a administração do conjunto/superadmin vê; `cambios` é cifrado; senha e o resto do perfil são cifrados; revisar numa iteração futura com hash de referência |
| `feedback.user_agent` em texto plano | Usado para reproduzir problemas de suporte; é dado técnico | Pode identificar um dispositivo ou navegador | Só a administração do conjunto/superadmin vê; o relatório exige consentimento e os textos livres são cifrados; retenção pendente de definição pelo responsável |
| `invitations.token_hash` SHA-256 legado em links antigos | O token original não é guardado; não se pode recalcular o HMAC sem ele | Um link ativo conserva o hash legado até ser regenerado | Token aleatório de 32 bytes, validade de 72 h, uso único, regeneração invalida o anterior; tokens novos usam `hmac:v1:` |
| `asistente_config.export_token_hash` SHA-256 legado | Tokens de exportação criados antes de #263 guardam SHA-256; ambos os formatos são verificados até serem regenerados | Um token ativo conserva o hash legado | Token aleatório de 32 bytes, exibido uma vez, revogado ou regenerado no painel; tokens novos usam `hmac:v1:` |
| `packages.clave_contingencia` com marcas `marca:`/`auto:` antigas | O CSV de contingência precisa reconhecer linhas importadas antes de #263 sem reconstruir seu HMAC a partir do SHA-256 guardado | Um pacote antigo conserva o marcador legado e duplicados antigos são reconhecidos pelo candidato legado | A importação compara o HMAC novo e o marcador legado; linhas novas usam HMAC e o índice único por conjunto continua ativo |
| `users.totp_backup_hashes` SHA-256 sem chave | O issue mantém o algoritmo atual dos códigos de reserva e não os torna reversíveis | Hash plano de códigos de uso único | Códigos aleatórios de uso único, limite de tentativas de login 2FA, removidos ao usar ou regenerar |
| `document_evidence_photos.image` Fernet derivado de `VIE_SECRET` | Formato anterior a #263; mudar sem camada de compatibilidade quebraria fotos existentes | A chave depende de `VIE_SECRET`, não de `VIE_PII_KEY` | Mantém-se `VIE_SECRET` estável; a foto continua cifrada, com retenção de 12 meses e acesso só vigilante/admin; uma migração futura pode adicionar prefixo e rotação |
| Busca parcial e ordenação em memória | A cifra impede `ILIKE` e `ORDER BY` sobre o texto | Custo de CPU/memória em conjuntos grandes | A consulta é limitada ao conjunto e aos filtros não cifrados; limites de resultados e paginação são preservados; avaliar índice de prefixos se o volume crescer |
| Logs com redação por padrão | Texto livre de terceiros pode não corresponder a um padrão conhecido | Um valor atípico poderia ficar num log | O código evita registrar campos PII e `cambios`; o logger redige rótulos e valores conhecidos; a Railway conserva logs por 3 dias no Free, 7 no Trial/Hobby e 30 no Pro ([retenção](https://docs.railway.com/observability/logs#log-retention)) |
| Exportações Excel/CSV baixadas contêm PII em claro | A cifra de coluna não cobre o arquivo exportado, baixado para uso autorizado | Cópia fora do dispositivo autorizado sem controle | Só admin autorizado baixa; o responsável define exclusão e acesso |
| Cópia externa de backup com chave perdida | O backup herda a cifra das colunas, mas a chave é guardada à parte (`VIE_PII_KEY` ou `VIE_PII_KEY_PREVIA`) | Um backup cifrado pode ficar inutilizável ou exposto se a chave vazar | Backup cifrado antes de sair do servidor; chave fora do backup; restauração só com a chave correta; o responsável define acesso e retenção |

## Verificação

Os testes da política estão em [`tests/test_pii.py`](../tests/test_pii.py): ida e
volta de cifra/HMAC, sem dupla cifra, chave ausente/errada, migração idempotente em
banco legado e vazio, inspeção direta do banco, busca e ordem da interface,
exportações por papel, logs redigidos, convites e 2FA, e foto de pacote cifrada.
