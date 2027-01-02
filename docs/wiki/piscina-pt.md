**Idioma / Language:** [Español](piscina) | [English](piscina-en) | Português | [Français](piscina-fr)

# Piscina

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

A conta com papel `piscina` (ou a administração) registra quem está dentro da área da piscina. A regra central: **um adulto morador entra sozinho; as crianças nunca entram nem saem sozinhas**, sempre vinculadas ao seu acompanhante.

**Piscina não usa passe de visita nem avisos por canal:** não gera passes, não pede e-mail ou celular ao visitante e não envia notificações por e-mail nem por WhatsApp. Os registros são consultados na tela e no histórico da administração, sem ficha de passe nem estado de aviso.

## Fluxo

```mermaid
flowchart TD
  A[Pessoa chega à piscina] --> B[Buscar e selecionar morador: acompanhante ou anfitrião]
  B --> C{Tipo de entrada}
  C -->|Entra sozinho| F[Registrar entrada]
  C -->|Com crianças| E[Adicionar crianças: nomes, sobrenomes e idade opcional]
  C -->|Convidado| D[Registrar nomes e sobrenomes do convidado e, se houver, suas crianças]
  E --> F
  D --> F
  F --> G[Na piscina agora: cartão do grupo]
  G --> H[Saída: confirmar o grupo completo, adulto ou convidado com suas crianças]
```

![Cartão Registrar entrada da piscina com morador selecionado e opções Entra só, Com crianças ou Convidado.](piscina-registrar-pt.webp)

*Exemplo do app: Cartão Registrar entrada da piscina com morador selecionado e opções Entra só, Com crianças ou Convidado.*

## Regras de entrada

- **Adulto morador:** apenas um morador ativo com torre e apartamento. É registrado como entrada de adulto.
- **Crianças:** sempre com um adulto. São registradas com nomes e sobrenomes; a idade é opcional e, se digitada, vai entre 0 e 17 anos. Admitem-se até 10 crianças por registro.
- **Convidados:** um convidado adulto fica vinculado a um morador **padrinho** e seu destino é a residência do padrinho. Pode trazer suas próprias crianças. Esteja o padrinho dentro ou não, o convidado não o representa.
- **Uma entrada por pessoa:** não se registra quem já está dentro: mesmo adulto, mesma criança com seu acompanhante ou mesmo convidado com seu nome completo.
- **Nomes e sobrenomes obrigatórios** para adulto, convidado e crianças, com comprimento máximo.
- **Destino:** guarda-se uma foto de torre e apartamento ao entrar; se o morador mudar de unidade, os registros antigos não são alterados.

![Cartão Registrar entrada da piscina com morador selecionado e opções Entra só, Com crianças ou Convidado.](piscina-registrar-pt.webp)

*Exemplo do app: Cartão Registrar entrada da piscina com morador selecionado e opções Entra só, Com crianças ou Convidado.*

## Saída

- A **criança não pode sair sozinha**: tentar uma saída individual de uma criança responde 400 com «usa su salida en grupo».
- A saída de um adulto ou convidado **fecha seu grupo**: sua linha mais suas crianças abertas, com a mesma hora e o mesmo guarda.
- Convidado e morador são independentes: cada um sai com suas crianças sem tocar na linha do outro.
- Na lista, cada grupo de adulto ou convidado tem um botão **Sair**, **Sair com 1 criança** ou **Sair com N crianças** conforme suas crianças abertas; as crianças não têm botão de saída.
- O botão abre um diálogo de confirmação que lista todos os que saem (adulto ou convidado e suas crianças). **Cancelar** recebe o foco inicial; **Cancelar** ou **Escape** fecham sem enviar e o foco volta ao botão de origem. Se o grupo já saiu, a página avisa e atualiza a lista.
- Uma criança aberta sem acompanhante aberto aparece em seu próprio cartão de aviso («Sem acompanhante aberto: não pode sair por conta própria. Avise a administração.») e não tem botão de saída.
- A saída de um grupo é serializada: se duas requisições tentam fechá-lo ao mesmo tempo, só uma o fecha e a outra recebe **404** («Registro no encontrado o ya fuera de la piscina») sem alterar a hora nem o guarda.
- Uma entrada de crianças simultânea à saída do mesmo morador é serializada com ela: ou as crianças entram antes e saem com o grupo, ou a saída termina primeiro e a entrada registra uma linha nova para o adulto. Nenhuma criança fica aberta vinculada a uma linha já fechada.

![Tela /piscina com os grupos atualmente na piscina, busca e o botão Sair com suas crianças.](piscina-ahora-pt.webp)

*Exemplo do app: Tela /piscina com os grupos atualmente na piscina, busca e o botão Sair com suas crianças.*

![Diálogo de confirmação de saída da piscina que lista o adulto ou convidado e suas crianças.](piscina-salida-dialogo-pt.webp)

*Exemplo do app: Diálogo de confirmação de saída da piscina que lista o adulto ou convidado e suas crianças.*

## Tela do papel

Em `/piscina`:

- **Na piscina agora:** um cartão por grupo (adulto morador ou convidado com suas crianças abertas) com nome e tipo, destino guardado, hora de entrada, vínculo do convidado com seu padrinho e botão de saída do grupo; uma criança aberta sem acompanhante aberto aparece em um cartão de aviso sem botão de saída. Acima da lista, um resumo mostra a quantidade de grupos e pessoas dentro. A paginação é de 25 grupos por página e um grupo não é dividido entre páginas.
- **Entradas de hoje:** lista compacta sem rolagem horizontal no celular com pessoa e tipo, destino, entrada, saída ou **Ainda dentro**, duração quando já saiu e quem registrou a entrada. A paginação é de 50 registros por página.
- **Registrar entrada:** um único cartão guiado. Busca-se e seleciona-se o morador em **Morador (acompanhante ou anfitrião)** (botão **Alterar** para substituí-lo), escolhe-se o tipo visível **Entra sozinho**, **Com crianças** ou **Convidado** e preenchem-se apenas os campos desse tipo. Em **Convidado**, o padrinho aparece como texto derivado do morador selecionado («Convidado de …»); as crianças são registradas com nomes, sobrenomes e idade opcional (0 a 17), até 10, e podem ser adicionadas ou removidas. O botão principal indica a ação (**Registrar entrada**, **Registrar com 1 criança**, **Registrar com N crianças** ou **Registrar convidado**). Os erros aparecem no cartão e junto ao campo, sem mover a vista nem o foco.

A busca de **Na piscina agora** trabalha por grupo: se qualquer integrante corresponde, o grupo completo aparece com seu botão de saída, e buscar o nome de uma criança devolve o cartão de seu acompanhante. Aceita:

- **Termos-chave:** cada palavra deve coincidir no nome (adulto morador, criança, convidado ou padrinho), usuário, torre, apartamento ou destino composto com o rótulo configurado. Aceita o rótulo com a torre (`Bloco 4`), a torre ou o apartamento (`1005`, `101-A`) e os destinos `Bloco 4 1005`, `4-1005` ou `4.1005`; são exigidos pelo menos 2 caracteres. Os formatos legados `T4 1005` e `T4.1005` continuam aceitos. O rótulo sozinho (`Bloco`) ou um fragmento dele não lista todos os moradores; combine-o com a torre ou o apartamento. Se o condomínio não usa torre, busca por apartamento (`101`, `101-A`) ou por nome.
- **Nome:** cada palavra com letras deve aparecer no nome do adulto morador, da criança, do convidado ou do padrinho.
- A paginação preserva o texto buscado e volta para a seção **Na piscina agora** ao mudar de página.
- **Entradas de hoje** mostra o total de resultados, «Página X de Y» e salto direto para a página; ao mudar de página volta para a sua seção.

![Tela /piscina com os grupos atualmente na piscina, busca e o botão Sair com suas crianças.](piscina-ahora-pt.webp)

*Exemplo do app: Tela /piscina com os grupos atualmente na piscina, busca e o botão Sair com suas crianças.*

![Cartão Registrar entrada da piscina com morador selecionado e opções Entra só, Com crianças ou Convidado.](piscina-registrar-pt.webp)

*Exemplo do app: Cartão Registrar entrada da piscina com morador selecionado e opções Entra só, Com crianças ou Convidado.*

## Supervisão da administração

Em **Admin → Histórico → Piscina** a administração vê todas as linhas com filtros de data, texto e torre/apto:

| Coluna | Conteúdo |
|---|---|
| Pessoa | Morador, criança ou convidado. |
| Tipo | Adulto, Criança ou Convidado. |
| Vínculo | «com {acompanhante}» ou «convidado de {padrinho}». |
| Destino | Torre e apartamento. |
| Entrada / Saída | Hora local do condomínio (seu fuso horário efetivo). |
| Duração | Calculada quando já saiu. |

A exportação para Excel adiciona uma planilha **Piscina** com as mesmas colunas e «Registrou» (quem registrou a entrada). O dashboard da administração mostra o contador de pessoas atualmente na piscina.

![Seção Piscina do histórico com pessoa, tipo, vínculo, destino, entrada, saída e duração.](admin-historial-piscina-pt.webp)

*Exemplo do app: Seção Piscina do histórico com pessoa, tipo, vínculo, destino, entrada, saída e duração.*

## Conta do papel

O papel `piscina` é criado em **Administração → Contas** ou por CSV. Não habita uma unidade, então é criado **sem torre nem apartamento**; apenas os moradores exigem esses campos. Se administrativamente também atende a portaria, sua conta de guarda é um papel à parte. Ver [Contas](cuentas-pt).

![Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.](admin-cuentas-pt.webp)

*Exemplo do app: Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.*

## Torre e rótulos configuráveis

A administração decide em `/admin` se o condomínio usa torre e como se chamam os campos. Com a torre ativa, um morador exige torre e apartamento e a busca por termos-chave aceita o rótulo configurado, a torre, o apartamento e os destinos combinados (`Bloco 4`, `Bloco 4 1005`, `4-1005`, `4.1005` ou o rótulo configurado; `T4 1005` e `T4.1005` continuam aceitos). Com a torre desativada, o morador exige apenas apartamento, o buscador aceita apartamento (`101`, `101-A`) ou nome, e o campo de torre desaparece de formulários e filtros. Os destinos históricos conservam sua torre e são mostrados com os rótulos configurados. Ver [`docs/configuracion-conjunto-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-pt.md).

Detalhe técnico: [`docs/piscina-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/piscina-pt.md).

![Configuração do condomínio em /admin: uso de torre, rótulos de torre e apartamento, fuso horário e canais.](admin-configuracion-pt.webp)

*Exemplo do app: Configuração do condomínio em /admin: uso de torre, rótulos de torre e apartamento, fuso horário e canais.*
