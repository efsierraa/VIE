**Idioma / Language:** [Español](asistente-de-soporte) | [English](asistente-de-soporte-en) | Português | [Français](asistente-de-soporte-fr)

# Assistente de suporte

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

O botão flutuante do aplicativo inclui **Assistente de suporte**, disponível para qualquer conta com sessão nas telas que mostram o menu flutuante (não aparece no login, convite, `/soporte` nem `/admin/soporte`). Abre um diálogo para resolver dúvidas de uso sem sair do aplicativo. O menu flutuante aparece em toda tela com sessão e acesso vigente (ou superadministração), exceto `/soporte`, os códigos de backup do segundo fator e as telas bloqueadas por assinatura vencida; em `/admin/soporte` o menu continua disponível sem o assistente.

![Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.](asistente-dialogo-pt.webp)

*Exemplo do app: Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.*

## Como usá-lo

1. Toque no botão flutuante e escolha **Assistente de suporte**.
2. Escreva a pergunta no campo do rodapé. Os ícones de microfone, foto e enviar ficam dentro do mesmo compositor. Com teclado, `Enter` envia e `Shift+Enter` faz uma quebra de linha.
3. Enquanto o assistente responde, aparece **Pensando…** com pontos animados. A resposta é formatada com parágrafos, negrito, listas, código e links para a wiki; o HTML que vier na resposta é exibido como texto.
4. A resposta inclui links para as páginas da wiki do VIE que a sustentam. Se a wiki não cobrir a pergunta, o assistente o diz e oferece o link para `/soporte`.
5. No desktop, a alça no canto inferior direito muda o tamanho do diálogo com o ponteiro ou com o teclado (setas de 16 px, `Shift` + seta de 48 px e `Home` para restabelecer); o tamanho é lembrado no navegador. No celular, o diálogo ocupa a tela inteira e o compositor fica fixo no rodapé.
6. Feche o diálogo com **✕**, com **Fechar** ou com `Escape`.

O link para **Suporte** permanece visível dentro do diálogo. O assistente apenas orienta sobre o uso do aplicativo; para relatar um erro ou pedir uma mudança usa-se o formulário de `/soporte`. Se o sistema tiver a redução de movimento ativada, as animações não são reproduzidas.

![Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.](asistente-dialogo-pt.webp)

*Exemplo do app: Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.*

## Voz e fotos

- **Ditar a pergunta:** o ícone de microfone do compositor usa o reconhecimento de voz do navegador (Web Speech API) quando disponível e se ilumina enquanto escuta. O texto ditado é inserido no campo, pode ser editado antes de enviar e não grava nem envia áudio; o microfone exige HTTPS ou `localhost`. Se o navegador não o suportar, o botão fica desabilitado com um aviso visível; se a permissão for negada, o diálogo o indica e permite escrever normalmente.
- **Fotos:** o ícone de foto anexa até **3 fotos JPEG, PNG ou WebP**, de **2 MB cada uma** e **6 MB no total**, com prévia e botão **Remover**. O texto com os limites e tipos aparece ao selecionar fotos ou diante de um erro, não de forma permanente. O servidor verifica o MIME e o conteúdo real com Pillow, recodifica as imagens para remover metadados e não as guarda. O modelo recebe as fotos somente se a plataforma configurou um modelo com visão (`VIE_AGENTE_VISION=1`); se não, mostra um aviso, não analisa as imagens e as conserva para o rascunho de Suporte.
- **Handoff para Suporte:** o link **Continuar em Suporte** do diálogo abre `/soporte` com um rascunho em `sessionStorage` que inclui a pergunta, a última resposta ou aviso, as referências citadas, as fotos anexadas se couberem e o idioma. Nada é publicado automaticamente: a pessoa revisa o formulário e marca o consentimento; o rascunho é limpo ao ser pré-carregado em Suporte ou após um envio bem-sucedido e expira em 30 minutos. Se a cota de `sessionStorage` omitir as fotos, o formulário avisa para anexá-las de novo.

![Assistente de suporte com uma foto anexada, prévia, botão Remover e aviso de que o modelo não analisa fotos.](asistente-fotos-pt.webp)

*Exemplo do app: Assistente de suporte com uma foto anexada, prévia, botão Remover e aviso de que o modelo não analisa fotos.*

## Disponibilidade e limite diário

- **Desativado:** se a superadministração da plataforma desligou o assistente, o diálogo mostra um aviso persistente e oculta o campo de pergunta.
- **Sem cota:** o limite diário é **global para toda a plataforma** e é reiniciado à meia-noite UTC. Ao esgotar-se, o diálogo avisa que a cota do dia se esgotou, conserva o texto escrito para copiá-lo e oferece `/soporte`. A pergunta não é enviada ao modelo.
- **Sem configuração:** se não houver chave de API guardada no painel nem `VIE_AGENTE_API_KEY` no ambiente, o assistente responde indisponível e remete a `/soporte`.
- **Wiki indisponível:** se não for possível ler a wiki nem houver cópia em cache, o aplicativo mostra um erro controlado com link para `/soporte` em vez de inventar uma resposta.

O estado é consultado ao abrir o diálogo, de modo que uma mudança de configuração ou o reinício da cota se refletem ao reabri-lo. O contador de solicitações é guardado no banco de dados e sobrevive a reinícios e encerramentos de sessão.

![Configuração global do assistente: ativo, chave API criptografada e limite diário.](plataforma-asistente-config-pt.webp)

*Exemplo do app: Configuração global do assistente: ativo, chave API criptografada e limite diário.*

## Privacidade

O assistente não consulta nem devolve dados privados de moradores, visitas, encomendas, documentos nem contas. Ao provedor do modelo são enviados apenas a pergunta escrita pela pessoa, as fotos que ela anexar quando o modelo tiver visão e trechos de páginas públicas da wiki do VIE. O ditado não envia nem armazena áudio; as fotos não são guardadas no servidor e o rascunho de Suporte vive apenas na sessão do navegador até enviar o formulário com consentimento. O assistente não executa ações no aplicativo.

![Assistente de suporte com uma foto anexada, prévia, botão Remover e aviso de que o modelo não analisa fotos.](asistente-fotos-pt.webp)

*Exemplo do app: Assistente de suporte com uma foto anexada, prévia, botão Remover e aviso de que o modelo não analisa fotos.*

## Fonte das respostas

A única fonte permitida é a wiki do GitHub do VIE (`https://github.com/mapacho314/VIE/wiki`). O aplicativo lê diretamente as páginas publicadas da wiki, sem um índice fixo: uma página nova ou editada fica disponível assim que a sincronização a publica no branch da wiki (o cache de leitura dura no máximo 60 segundos). As páginas-fonte vivem em `docs/wiki/` e são publicadas com o workflow do repositório; a regra está em [`docs/wiki-publicacion.md`](https://github.com/mapacho314/VIE/blob/main/docs/wiki-publicacion.md).

O assistente prefere as páginas da wiki no idioma ativo da interface (`*-en.md`, `*-pt.md`, `*-fr.md` ou as páginas-base em espanhol); se o idioma ativo não tiver páginas correspondentes, recorre às páginas em espanhol e, se elas também não existirem, às disponíveis como reserva. O modelo recebe a instrução de responder no idioma ativo. As referências devolvidas são validadas no servidor contra as páginas reais da wiki; qualquer página inexistente é descartada e, se a resposta não ficar sustentada por nenhuma página real, mostra-se o aviso de não cobertura com link para `/soporte`.

![Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.](asistente-dialogo-pt.webp)

*Exemplo do app: Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.*

## Imagens do app

Quando a página da wiki que sustenta a resposta inclui capturas reais, o assistente pode mostrar até três imagens do app no diálogo, além dos links das páginas. As imagens são servidas pela mesma instância (`/api/asistente/imagen/<archivo>`) após validar que o arquivo existe em uma página citada; não se inventam imagens nem se usam caminhos externos. Ao clicar em uma imagem, ela abre em tamanho real no visualizador ampliado do app; o botão «+»/«−» ou um clique na imagem alterna o zoom, é possível rolar ou usar as setas para percorrê-la e fecha com o botão de fechar, o fundo ou Escape. Por exemplo, para mais de 10 condomínios a wiki mostra o aviso de vendas, a pré-visualização do CSV, o resultado com links e o diálogo de links de cobrança.

![Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.](asistente-dialogo-pt.webp)

*Exemplo do app: Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.*

![Assistente de suporte com uma foto anexada, prévia, botão Remover e aviso de que o modelo não analisa fotos.](asistente-fotos-pt.webp)

*Exemplo do app: Assistente de suporte com uma foto anexada, prévia, botão Remover e aviso de que o modelo não analisa fotos.*

## Chave própria do conjunto (administração)

A administração de cada conjunto pode abrir `/admin/asistente` pelo menu de administração ou pelo cartão **Uso e custos do assistente** em `/admin`. Enquanto não guardar uma chave própria, o conjunto herda a chave, o orçamento e os limites da plataforma, e a página mostra o estado de herança.

Ao guardar ou substituir uma **chave API do OpenCode Go**, ela fica cifrada com `VIE_CREDENTIALS_KEY`, nunca é mostrada nem preenchida automaticamente, e as perguntas do conjunto passam a usar essa chave e seu próprio orçamento mensal (tokens e USD), preços por modelo com herança dos globais, allowance dinâmica, demoras/limite e orçamento rígido. O campo da chave API tem um botão em forma de olho dentro do campo, à direita, que mostra ou oculta o que se digita no celular e no computador; nunca preenche a chave guardada. O painel Uso e custos do assistente mostra apenas o uso desse conjunto: gasto, restante, projeção, série diária, uso por usuário, eventos recentes e exportação JSON/CSV com token revogável limitado ao conjunto. Na série diária, o eixo X escolhe os rótulos de data para evitar sobreposições e mantém visíveis o início e o fim do período.

O interruptor global da plataforma continua sendo o mestre: se a superadministração desativar o assistente, a chave própria não o reativa. Se a chave própria não puder ser decifrada, o assistente do conjunto fica indisponível e a chave da plataforma não é usada em seu lugar; é preciso substituí-la ou removê-la. Remover a chave devolve o conjunto à herança da plataforma e revoga seu token de exportação. O limite diário por pessoa e os ajustes individuais continuam sendo política global do superadministrador e não são editados nessa página. O guia técnico está em [`docs/asistente-soporte.md`](https://github.com/mapacho314/VIE/blob/main/docs/asistente-soporte.md).

![Painel Uso e custos do assistente do condomínio com resumo, série diária, usuários e chave própria.](admin-asistente-pt.webp)

*Exemplo do app: Painel Uso e custos do assistente do condomínio com resumo, série diária, usuários e chave própria.*

![Configuração de custos do assistente do condomínio: orçamento, preços, franquia dinâmica e orçamento rígido.](admin-asistente-config-pt.webp)

*Exemplo do app: Configuração de custos do assistente do condomínio: orçamento, preços, franquia dinâmica e orçamento rígido.*

## Configuração da plataforma

A superadministração da plataforma controla o assistente em `/plataforma → Configuração do assistente`:

- **Assistente ativo:** interruptor para habilitá-lo ou desabilitá-lo em toda a plataforma.
- **Chave API do OpenCode Go:** campo de senha para guardar ou substituir a chave do provedor. É guardada cifrada com `VIE_CREDENTIALS_KEY`, nunca é mostrada e tem prioridade sobre `VIE_AGENTE_API_KEY`. Se já houver uma chave guardada, deixar o campo vazio conserva a atual; **Excluir chave guardada** a apaga após confirmar. Se faltar `VIE_CREDENTIALS_KEY` ou a chave guardada não puder ser decifrada, o painel avisa e pede para digitá-la de novo ou excluí-la; a reserva do ambiente continua funcionando.
- **Limite diário de solicitações:** inteiro entre 0 e 1.000.000. `0` ou vazio significa sem limite. O painel mostra quantas solicitações vão no dia UTC atual e os chips **Configurado**, **Configurado (ambiente)** ou **Sem API key** conforme o caso.

A mudança fica registrada no log da aplicação com autor e valores anterior/novo. O guia técnico, as variáveis de ambiente e o procedimento de avaliação estão em [`docs/asistente-soporte.md`](https://github.com/mapacho314/VIE/blob/main/docs/asistente-soporte.md).

![Configuração global do assistente: ativo, chave API criptografada e limite diário.](plataforma-asistente-config-pt.webp)

*Exemplo do app: Configuração global do assistente: ativo, chave API criptografada e limite diário.*

![Uso e custos globais do assistente com gasto, restante, projeção, série e orçamento.](plataforma-asistente-uso-pt.webp)

*Exemplo do app: Uso e custos globais do assistente com gasto, restante, projeção, série e orçamento.*
