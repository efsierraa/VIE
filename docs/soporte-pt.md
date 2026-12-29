# Suporte: relatórios com capturas e vídeos

[Español](soporte.md) | [English](soporte-en.md) | Português | [Français](soporte-fr.md)

Qualquer conta autenticada pode relatar um erro, uma sugestão ou outro problema a partir
de `/soporte`, com até 4 imagens ou vídeos. O app guarda o relatório e seus anexos antes
de tentar publicá-lo; se o GitHub não estiver configurado ou falhar, o relatório não se
perde e a administração o reenvia a partir de `/admin/soporte`.

A issue é criada no repositório configurado com o contexto que permite reproduzir o
problema: tipo, condomínio, função e usuário, tela, versão implantada, navegador e data.

## Fluxo

1. A pessoa preenche tipo, título, descrição e anexos, e autoriza a publicação. Sem essa
   caixa de seleção a API recusa o envio.
2. A API valida o conteúdo e os arquivos, guarda o `Feedback` e seus
   `FeedbackAttachment` no banco e grava os arquivos em `VIE_FEEDBACK_DIR`.
3. Se houver token, o módulo `app/github_issues.py` reutiliza ou cria o release
   `feedback-media`, envia os anexos como assets e cria a issue.
4. Se o relatório foi salvo, a resposta chega com `200`: `estado` vale `enviado`,
   `pendiente` ou `error`, e `issue_url` fica vazio até que a issue exista. Um envio
   inválido responde `4xx` e não guarda nada.

No campo de anexos, **Tirar foto** abre a câmera com pré-visualização no desktop
(**Capturar foto** entrega um JPEG do quadro) ou usa a câmera nativa no celular;
**Escolher arquivo** também está disponível. No desktop o diálogo pede a câmera salva em
**Configuração de câmera** (esse diálogo existe em `/guarda`, `/guarda/paquetes` e `/developer`, mas
a preferência é compartilhada neste navegador); se não estiver disponível, usa a
automática, avisa e conserva a preferência. No celular o seletor nativo não aceita
`deviceId`. A compressão atual não muda: uma imagem de mais de 5 MB é reduzida antes do
envio.

Uma falha ao criar a issue deixa o relatório em `error`. Uma falha do release ou de um
asset **não** o deixa em `error`: a issue é criada da mesma forma e o corpo inclui uma
nota com os anexos que não puderam ser publicados.

## Ativar a publicação

### Token do GitHub

O token precisa de permissões no repositório onde as issues são publicadas:

| Tipo de token | Permissões |
|---|---|
| Fine-grained | Acesso ao repositório `mapacho314/VIE`; **Issues: Read and write** e **Contents: Read and write** (os assets do release usam Contents) |
| Clássico | `repo`; se o repositório for público basta `public_repo` |

Configure `VIE_GITHUB_TOKEN` no ambiente. Na Railway vai como variável do
serviço; localmente, em `.env`. O token é lido em cada chamada e nunca é gravado
nos logs nem no campo `error` do relatório.

`VIE_GITHUB_REPO` define o repositório e por padrão é `mapacho314/VIE`.
`VIE_GITHUB_API_URL` e `VIE_GITHUB_UPLOADS_URL` existem para apontar a um servidor de
teste; em produção ficam com seus valores padrão (`https://api.github.com` e
`https://uploads.github.com`).

### Release de anexos

O módulo procura o release pela etiqueta `feedback-media`. Se não existir, cria-o como
*prerelease* com o nome «Adjuntos de soporte» e o corpo «Capturas y videos de reportes.».
Cada asset é enviado com o MIME do anexo e o nome
`<uuid curto>-<nome original saneado>`, para que dois arquivos com o mesmo nome não
coincidam.

A URL pública do asset é salva em `public_url`. Uma nova tentativa envia somente os
anexos que ainda não a têm, assim não duplica assets já publicados.

## Privacidade

- A issue e os assets são **públicos**. O formulário avisa isso e exige consentimento
  explícito em cada envio.
- A descrição é publicada como está, exceto as menções: cada `@` é substituído por `@`
  mais um espaço de largura zero para que o GitHub não notifique ninguém. O título da
  issue recebe o mesmo tratamento.
- Não se devem anexar senhas, documentos de identidade nem dados de terceiros. O app não
  consegue detectá-los; o aviso e a revisão antes de enviar são a barreira.
- Os arquivos ficam em `VIE_FEEDBACK_DIR`, fora de `app/static`, com um nome aleatório de
  32 caracteres hexadecimais e a extensão derivada do MIME. O download exige sessão de
  administração do mesmo condomínio; o superadministrador pode baixar os de qualquer
  condomínio.
- `page_url` e o user-agent são truncados antes de serem salvos. A rota é salva relativa,
  sem domínio.

## Limites

| Dado | Limite |
|---|---|
| Tipo | `error`, `sugerencia` ou `otro` |
| Título | 5 a 160 caracteres |
| Descrição | 20 a 6000 caracteres |
| Anexos por relatório | 4 |
| Imagem PNG, JPEG ou WebP | 5 MB cada uma; é verificada com Pillow |
| Vídeo WebM, MP4 ou MOV | 15 MB cada um |
| Total de anexos | 25 MB |
| Relatórios por conta | 5 a cada hora |

A extensão do arquivo salvo vem do MIME declarado e permitido, nunca do nome original. Os
arquivos são lidos em blocos de 64 KiB e o envio é cortado com `413` assim que um arquivo
ou o total supera seu limite.

## Estados e nova tentativa

| Estado | O que significa |
|---|---|
| `pendiente` | O relatório está salvo; falta o token ou a configuração. |
| `error` | Não foi possível criar a issue. O detalhe fica em `error`, truncado a 2000 caracteres. |
| `enviado` | A issue existe; `issue_number` e `issue_url` apontam para ela. |

A administração reenvia a partir de `/admin/soporte` ou com
`POST /api/admin/feedback/{uuid}/reintentar`. Se o relatório já está `enviado`, a chamada
devolve seu estado atual sem criar outra issue. Os assets que já têm `public_url` não são
enviados de novo.

## Endpoints

| Método e rota | Função | O que faz |
|---|---|---|
| `POST /api/feedback` | Qualquer conta autenticada | Recebe o multipart, guarda o relatório e seus anexos, e tenta publicá-lo |
| `GET /api/admin/feedback` | Admin ou superadministrador | Lista até 200 relatórios, o mais recente primeiro; o admin vê somente seu condomínio |
| `POST /api/admin/feedback/{uuid}/reintentar` | Admin ou superadministrador | Tenta publicar novamente um relatório do escopo |
| `GET /api/feedback/{uuid}/adjunto/{adjunto_uuid}` | Admin ou superadministrador | Baixa o anexo se o relatório estiver em seu escopo |

## Diagnóstico

1. Revise `status` e `error` no relatório. A mensagem salva é a última falha do GitHub,
   sem token e truncada.
2. **401**: o token não é válido ou expirou. Gere outro e atualize a variável.
3. **403**: faltam permissões ao token ou ele não tem acesso ao repositório.
4. **404**: revise `VIE_GITHUB_REPO` e se o token consegue ver o repositório. Um 404 ao
   buscar o release é normal: o módulo o cria depois.
5. **Timeout ou erro de conexão**: o limite é de 20 segundos por requisição.
   Verifique a saída para `api.github.com` e `uploads.github.com`.
6. **Os anexos não são salvos**: verifique se `VIE_FEEDBACK_DIR` existe ou pode ser
   criado e se o processo tem permissão de escrita.
7. **Implantação na Railway**: o disco do serviço é efêmero. Um anexo salvo e ainda não
   publicado se perde ao reimplantar; a issue é criada da mesma forma, com a nota de que
   não pôde ser enviado. Não use esta pasta como arquivo permanente.

Para testar sem tocar no GitHub, aponte `VIE_GITHUB_API_URL` e
`VIE_GITHUB_UPLOADS_URL` para um servidor local que responda aos mesmos endpoints. A
suíte `tests/test_soporte.py` faz isso com `ThreadingHTTPServer`.

## Variáveis

| Variável | Descrição | Padrão |
|---|---|---|
| `VIE_GITHUB_TOKEN` | Token que publica issues e assets | vazio: os relatórios ficam pendentes |
| `VIE_GITHUB_REPO` | Repositório de destino | `mapacho314/VIE` |
| `VIE_GITHUB_API_URL` | API do GitHub; somente para testes | `https://api.github.com` |
| `VIE_GITHUB_UPLOADS_URL` | Servidor de uploads; somente para testes | `https://uploads.github.com` |
| `VIE_FEEDBACK_DIR` | Pasta local de anexos | `data/feedback` |
| `VIE_APP_VERSION` | Versão exibida na issue; se faltar, usa-se `RAILWAY_GIT_COMMIT_SHA` | vazio |

## Retenção

Os relatórios e seus anexos são conservados para acompanhamento. Para contas pagas
não há limpeza automática hoje: se o relatório foi publicado, a issue e os assets
continuam no GitHub mesmo que a cópia local seja apagada. A exceção é a baixa de um
teste gratuito vencido: `purgar_pruebas_vencidas` apaga os relatórios e anexos locais
do condomínio (incluindo os arquivos em `VIE_FEEDBACK_DIR`) junto com seus dados; as
issues e assets já publicados no GitHub não são apagados automaticamente. O
responsável deve definir um prazo e apagar ambos os lados.
