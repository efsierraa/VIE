# Central de disputas da administração

[Español](centro-disputas-admin.md) | [English](centro-disputas-admin-en.md) | Português | [Français](centro-disputas-admin-fr.md)

A **central de disputas** é a tela de trabalho da administração do condomínio para os
pacotes entregues que um morador marcou como «Não recebi». Entre pelo painel **Disputas
abertas** de `/admin` ou pelo link **Disputas** do menu flutuante, que mostra em todas as
telas de administração com menu um contador acessível com as disputas abertas quando
existe ao menos uma.

Somente a conta com papel `admin` do condomínio pode abrir `/admin/disputas` e consultar o
detalhe de um caso. A administração de outro condomínio não vê casos alheios e recebe
`404` ao tentar abrir seu detalhe ou confirmar seu lado. Vigilantes, moradores, piscina e
plataforma não entram na central. A administração do condomínio não resolve uma disputa
pelas duas partes: a resolução é um acordo de duas partes confirmado pela portaria ou
administração e pelo aplicativo do morador.

```mermaid
stateDiagram-v2
  [*] --> Aberta: morador marca «Não recebi»
  Aberta --> PortariaPendente: morador confirma no app
  Aberta --> AguardandoMorador: portaria confirma
  PortariaPendente --> Resolvida: portaria confirma
  AguardandoMorador --> Resolvida: morador confirma no app
  Resolvida --> [*]
```

## Painel de `/admin`

O painel **Disputas abertas** aparece antes dos indicadores operacionais. Mostra o total de
disputas abertas, quantas aguardam confirmação da portaria e quantas aguardam o morador,
um botão **Abrir central de disputas** e os três casos mais antigos pela data de entrega,
com referência, destino, destinatário, estado das partes e antiguidade. Cada linha abre a
central com esse caso selecionado.

Quando não há disputas abertas, o mesmo painel mostra o estado positivo **Tudo em ordem.**,
a ajuda de que uma reclamação do morador aparecerá ali e o botão **Ver resolvidas
recentes**, que abre `/admin/disputas?estado=resuelta&dias=30`.

## Resumo e filtros

Em `/admin/disputas` o resumo oferece quatro acessos: **Abertas**, **Portaria pendente**,
**Aguardando morador** e **Resolvidas · N dias**. Uma disputa é considerada aberta enquanto
o pacote está no estado `disputa`; as resolvidas são as que têm data de resolução
(`resuelta_at`) e não se confundem com qualquer pacote confirmado. O período das resolvidas
é escolhido entre 7, 30 ou 90 dias.

Os filtros são aplicados no servidor e ficam na URL:

- **Buscar:** referência curta, nome do destinatário ou do morador, número de guia ou
  descrição do pacote.
- **Estado:** as quatro pílulas do resumo. Os contadores das pílulas usam os demais filtros
  aplicados e não o estado, para que o número corresponda ao que cada visão mostrará.
- **Mais filtros:** torre (cujo rótulo e campo dependem da configuração do condomínio),
  apartamento, data de entrega de e até, e ordem por antiguidade ou entrega mais recente.
  As datas são interpretadas no fuso horário efetivo do condomínio. Nas resolvidas a ordem
  padrão é a data de resolução, da mais recente para a mais antiga.
- **Limpar filtros** volta à lista de abertas sem busca.

A paginação preserva todos os filtros nos seus links e mostra o total de casos já visível, «Página X de Y», salto direto e âncora para a lista; um número de página fora do intervalo é ajustado para a última página válida.

## Cartões de caso

Cada cartão apresenta a referência do pacote (`short_code`, o nome do destinatário não
cadastrado ou **Sem código**), o destino com os rótulos configurados, o destinatário, quem
entregou, a guia quando existe e a antiguidade. A antiguidade é calculada a partir da data
de entrega (`delivered_at`) e é rotulada **Entregue…**: o modelo não guarda uma data de
abertura da disputa. Se um pacote não tem data de entrega registrada, mostra **Sem data de
entrega** e não recebe urgência baixa. Um trilho lateral e uma barra de 7 dias são sinais
visuais de prioridade; o texto da idade é a fonte de verdade.

O estado das duas partes é mostrado separadamente: portaria e morador, cada um como
**Pendente** ou **Confirmou**, com sua nota. Os cartões abertos indicam se falta portaria,
falta o morador ou faltam ambas as partes. Os resolvidos aparecem esmaecidos, com a data de
resolução e sem ação de confirmação.

A evidência visível no cartão resume o método de entrega (QR, código ou busca) e se isenta
o vigilante, o documento de quem reclamou e sua última conferência se houver, a foto do
pacote e a foto do documento quando disponíveis. As imagens não são carregadas na lista;
ao abrir o detalhe é exibida a miniatura real da foto do pacote, e tanto a miniatura quanto
o link **Ver foto** abrem o visualizador. Se a foto falta, expirou ou falha o carregamento,
o cartão mostra o ícone do pacote com o estado vazio ou apagado em vez de uma imagem
quebrada.

## Detalhe do caso

**Abrir caso** abre um painel lateral no computador ou uma folha inferior no celular. O
detalhe é carregado sob demanda e mostra, nesta ordem:

1. **Resolução em duas partes:** o estado da portaria e do morador e a regra de que nenhuma
   das duas partes pode resolver sozinha a disputa.
2. **Dados da entrega:** destinatário (com a marca de não cadastrado), destino, guia,
   telefone, descrição, data de entrega e quem entregou.
3. **Evidência de entrega:** método de entrega e se isenta o vigilante; documento de quem
   reclamou com seu método, última conferência, resultado e ações para ver a foto do
   documento ou conferi-lo de novo quando a assinatura permite; foto do pacote com sua
   miniatura visível, o aviso de retenção de 30 dias após a entrega e o link **Ver foto**. A
   miniatura e o link abrem o visualizador de imagens; a miniatura é um botão focável pelo
   teclado.
4. **Histórico de alterações:** os registros de edição do pacote, do mais recente ao mais
   antigo. Toda edição e confirmação de disputa fica no controle de edições.

O rodapé mostra um link ao histórico de pacotes do condomínio, sem filtro de estado, para
que o link também funcione em um caso já resolvido, e as ações. A única ação de resolução é
**Confirmar lado portaria**, visível só quando o pacote segue em `disputa` e a portaria não
confirmou. Se a portaria já confirmou e falta o morador, informa **A portaria já confirmou;
falta o morador.** e não há botão para resolver pelo morador.

Ao confirmar, pede-se confirmação em um diálogo que avisa que a outra parte também deve
confirmar. A requisição usa a API de resolução existente, que registra o aceite no controle
de edições. Se o morador já havia confirmado, o pacote fica confirmado e a disputa
resolvida; o cartão sai das visões abertas, os contadores são atualizados e o foco passa ao
caso seguinte. Se o caso foi aberto por um link direto fora da página visível, a insígnia
global e os contadores da visão são atualizados quando corresponde. Se faltava o
fechamento com ambas as partes já confirmadas, a próxima tentativa autorizada o conclui
sem duplicar o aceite. Se falta o morador, o painel informa que o lado da portaria ficou
confirmado e o cartão continua aberto nas visões correspondentes. Um erro de rede ou do
servidor é mostrado dentro do painel sem fechá-lo.

## Estados da interface

- **Sem disputas abertas:** estado positivo com link às resolvidas recentes.
- **Sem correspondências:** explica que nenhum caso corresponde aos filtros e oferece
  limpar filtros ou ver as abertas.
- **Sem resolvidas no período:** sugere ampliar os dias ou ver as abertas.
- **Carregamento do detalhe:** esqueleto com anúncio para leitor de tela; o diálogo abre
  imediatamente.
- **Erro ao carregar:** mensagem com botão **Tentar novamente** e o botão de fechar
  disponível.
- **Salvando:** o botão de confirmação fica desabilitado e mostra **Salvando…**, sem
  permitir envios duplicados.

O painel devolve o foco ao botão que o abriu ao fechar; se o cartão não existe mais, foca o
próximo **Abrir caso** ou o cabeçalho. Fecha pelo botão de fechar, pelo clique fora do
painel no computador ou por Escape. Com `prefers-reduced-motion`, animações e transições
são desativadas. No celular, cartões, filtros e painel se empilham sem rolagem horizontal e
os controles mantêm alvos de toque de pelo menos 44 px.

## Permissões, escopo e privacidade

- Todas as consultas ficam limitadas ao `conjunto_id` da administração autenticada; um caso
  de outro condomínio responde `404`.
- O detalhe pela API (`GET /api/admin/disputas/{uuid}`) exige o papel `admin`, devolve só
  casos em disputa ou resolvidos do condomínio e não inclui binários de fotos; as fotos são
  servidas pelos endpoints existentes, que verificam papel, condomínio e retenção.
- O registro da confirmação guarda o usuário e o lado que aceitou; nunca registra conteúdo
  de documentos nem dados pessoais em logs.
- A foto do pacote é apagada 30 dias após a entrega; a foto de suporte do documento é
  conservada cifrada por 12 meses e só é vista pelo vigilante e pela administração.

## Verificação e capturas

Os testes focalizados da central de disputas estão em
`tests/test_disputas_admin_281.py` (rotas, API, permissões por papel e condomínio, filtros,
estados, renderização, sintaxe JS). As capturas e medições do Chrome headless estão em
[`docs/qa/disputas-admin-281/`](../qa/disputas-admin-281/README.md); as da miniatura da
foto no celular, no computador e com falha forçada de carregamento estão em
[`docs/qa/disputas-preview-287/`](../qa/disputas-preview-287/README.md).
