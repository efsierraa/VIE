**Idioma / Language:** [Español](soporte) | [English](soporte-en) | Português | [Français](soporte-fr)

# Suporte

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

Qualquer conta autenticada pode enviar um relato em `/soporte` para relatar um erro, uma sugestão ou outro problema. O relato é publicado como issue no repositório GitHub do projeto, com o contexto necessário para reproduzi-lo.

![Formulário /soporte para enviar erro, sugestão ou outro relato com anexos e consentimento.](soporte-pt.webp)

*Exemplo do app: Formulário /soporte para enviar erro, sugestão ou outro relato com anexos e consentimento.*

## Enviar um relato

1. Abra `/soporte` e escolha o tipo: **erro**, **sugestão** ou **outro**.
2. Escreva um título e uma descrição; anexe até 4 imagens ou vídeos se necessário. **Tirar foto** abre a câmera com pré-visualização no desktop e usa a câmera nativa no celular; também é possível escolher um arquivo. No desktop o diálogo pede a câmera escolhida em **Configuração de câmera** (o diálogo existe em `/guarda`, `/guarda/paquetes`, `/admin/historial` pelo menu flutuante e `/developer`; em `/soporte` fica em um botão em linha ao lado dos controles de foto, e essa tela não tem menu flutuante nem assistente; `/admin/soporte` não tem configuração de câmera; a preferência é compartilhada neste navegador) e, se não estiver disponível, usa a automática com aviso e conserva a preferência; no celular o seletor nativo não aceita `deviceId`.
3. Marque a caixa de consentimento. Sem ela o aplicativo rejeita o envio.
4. Envie o formulário.

O aplicativo completa o contexto: condomínio, papel e usuário, tela, versão implantada, navegador e data. O relato é guardado antes de tentar publicá-lo, então ele não se perde se o GitHub não estiver configurado ou falhar.

![Formulário /soporte para enviar erro, sugestão ou outro relato com anexos e consentimento.](soporte-pt.webp)

*Exemplo do app: Formulário /soporte para enviar erro, sugestão ou outro relato com anexos e consentimento.*

![Formulário /soporte preenchido pelo assistente com pergunta, resposta, referências e uma foto anexada.](soporte-handoff-pt.webp)

*Exemplo do app: Formulário /soporte preenchido pelo assistente com pergunta, resposta, referências e uma foto anexada.*

![Diálogo de Configuração da câmera para escolher câmera, estabilização por rajada e restauração com IA.](configuracion-camara-pt.webp)

*Exemplo do app: Diálogo de Configuração da câmera para escolher câmera, estabilização por rajada e restauração com IA.*

## Limites

| Dado | Limite |
|---|---|
| Tipo | `error`, `sugerencia` ou `otro`. |
| Título | 5 a 160 caracteres. |
| Descrição | 20 a 6000 caracteres. |
| Anexos por relato | 4. |
| Imagem PNG, JPEG ou WebP | 5 MB cada uma; é verificada com Pillow. |
| Vídeo WebM, MP4 ou MOV | 15 MB cada um. |
| Total de anexos | 25 MB. |
| Relatos por conta | 5 por hora. |

O envio completo do formulário não pode ultrapassar 32 MiB; se ultrapassar, o aplicativo responde `413` sem guardar o relato.

![Formulário /soporte para enviar erro, sugestão ou outro relato com anexos e consentimento.](soporte-pt.webp)

*Exemplo do app: Formulário /soporte para enviar erro, sugestão ou outro relato com anexos e consentimento.*

## Privacidade

- **O issue e seus anexos são públicos.** Não anexe senhas, documentos de identidade nem dados de terceiros; o aplicativo não consegue detectá-los e o aviso e sua revisão antes de enviar são a barreira.
- As menções `@` do título e da descrição são neutralizadas para que o GitHub não notifique ninguém.
- Os arquivos são guardados fora de `app/static`, com nome aleatório, e seu download exige sessão de administração do mesmo condomínio (ou superadministração).
- Se os relatos pertencerem a uma conta em teste gratuito, a varredura de baixa do dia 30 apaga os relatos e anexos locais junto com os dados do condomínio; as issues e assets já publicados no GitHub continuam públicos e não são apagados automaticamente.
- `page_url` e o user-agent são truncados; a rota é guardada relativa, sem domínio.

![Formulário /soporte preenchido pelo assistente com pergunta, resposta, referências e uma foto anexada.](soporte-handoff-pt.webp)

*Exemplo do app: Formulário /soporte preenchido pelo assistente com pergunta, resposta, referências e uma foto anexada.*

## Estados e nova tentativa

```mermaid
stateDiagram-v2
  [*] --> enviado: O issue é criado no GitHub
  [*] --> pendiente: Não há token ou configuração
  [*] --> error: Falha a criação do issue
  pendiente --> enviado: A administração tenta novamente
  error --> enviado: A administração tenta novamente
```

| Estado | O que significa |
|---|---|
| `pendiente` | O relato está guardado; falta o token ou a configuração do GitHub. |
| `error` | Não foi possível criar o issue; o detalhe fica guardado, truncado e sem token. |
| `enviado` | O issue existe; `issue_number` e `issue_url` apontam para ele. |

Uma falha da publicação de anexos não impede criar o issue: o issue é criado igualmente com uma nota no corpo sobre os anexos que não puderam ser publicados. Um envio inválido responde 4xx e não guarda nada.

A administração revisa os relatos do condomínio em `/admin/soporte` e tenta novamente os que estão `pendiente` ou `error`. Se um relato já está `enviado`, a nova tentativa devolve seu estado atual sem criar outro issue; os anexos já publicados não são enviados de novo. A lista de relatos mostra o total, «Página X de Y» e um salto direto para a página.

![Tela /admin/soporte com os relatos do condomínio e a ação para tentar publicá-los novamente.](admin-soporte-pt.webp)

*Exemplo do app: Tela /admin/soporte com os relatos do condomínio e a ação para tentar publicá-los novamente.*

## Assistente de suporte

O botão flutuante do aplicativo inclui **Assistente de suporte**, um diálogo para perguntas de uso que responde com a wiki do VIE como única fonte e cita as páginas usadas. Se a wiki não cobrir a pergunta, se o assistente estiver desativado ou sem cota, ou se falhar o modelo ou a wiki, o link **Continuar em Suporte** abre este formulário com um rascunho da pergunta, a última resposta ou aviso, as referências, as fotos anexadas se couberem e o idioma. Nada é publicado automaticamente: revise o texto, anexe o que faltar e marque o consentimento antes de enviar; o rascunho é limpo após um envio bem-sucedido. O assistente apenas orienta: não relata erros nem consulta dados de moradores, visitas ou encomendas. Detalhes em [Assistente de suporte](asistente-de-soporte-pt).

![Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.](asistente-dialogo-pt.webp)

*Exemplo do app: Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.*

![Formulário /soporte preenchido pelo assistente com pergunta, resposta, referências e uma foto anexada.](soporte-handoff-pt.webp)

*Exemplo do app: Formulário /soporte preenchido pelo assistente com pergunta, resposta, referências e uma foto anexada.*

## Configuração de publicação

A publicação exige `VIE_GITHUB_TOKEN` no ambiente do aplicativo, com permissões de **Issues: Read and write** e **Contents: Read and write** sobre `mapacho314/VIE` (ou `repo` em um token clássico). O repositório é configurado com `VIE_GITHUB_REPO` (por padrão `mapacho314/VIE`). O token é lido em cada chamada e nunca é escrito em logs nem no campo de erro.

Sem token, os relatos ficam `pendiente` e a administração tenta novamente quando a publicação estiver configurada. O guia completo de permissões, release `feedback-media` e diagnóstico está apenas no repositório: [`docs/soporte-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/soporte-pt.md).

![Tela /admin/soporte com os relatos do condomínio e a ação para tentar publicá-los novamente.](admin-soporte-pt.webp)

*Exemplo do app: Tela /admin/soporte com os relatos do condomínio e a ação para tentar publicá-los novamente.*
