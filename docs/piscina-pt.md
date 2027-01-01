# Piscina: entradas e saídas com acompanhante

[Español](piscina.md) | [English](piscina-en.md) | Português | [Français](piscina-fr.md)

Papel `piscina` (guarda de piscina). Registra quem está dentro da área. Uma
regra sustenta o fluxo: **um adulto residente entra sozinho; as crianças nunca
entram nem saem sozinhas**, sempre ligadas a seu acompanhante.

## Regras de negócio

- **Entra um adulto residente.** Só residentes ativos com residência registrada:
  apartamento e, se o condomínio usa torre, torre (ver
  [configuracion-conjunto-pt.md](configuracion-conjunto-pt.md); `_residente_piscina`,
  `app/routers/api.py`). O convidado é uma linha à parte
  ligada a um residente *padrinho*.
- **As crianças entram com um adulto.** Cada criança é registrada com **nomes e
  sobrenomes** (idade opcional, 0-17) e fica ligada à linha do adulto com
  `acompanante_acceso_id`. Até 10 crianças por registro (`MAX_NINOS_PISCINA`).
- **Convidados.** Um convidado adulto fica ligado a um residente **padrinho**
  (`resident_id`). Pode trazer suas próprias crianças e seu destino é a residência
  do padrinho. Esteja o padrinho dentro ou não, o convidado não o representa.
- **Uma entrada por pessoa.** Não entra quem já está dentro: adulto,
  criança (mesmo nome com seu acompanhante) ou convidado (mesmo nome completo).

## Saída

- **A criança não pode sair sozinha**: `POST /piscina/salida/{fila_id}` sobre uma
  linha de criança responde **400** ("usa su salida en grupo").
- A saída de um adulto ou convidado fecha seu grupo: sua linha mais suas **crianças
  abertas** (`acompanante_acceso_id == fila.id`), com a mesma hora e o mesmo
  guarda.
- Convidado e residente são independentes: cada um sai com suas crianças sem tocar
  na linha do outro.
- A saída de um grupo é serializada: se duas requisições tentam fechar o mesmo
  grupo ao mesmo tempo, só uma o fecha e a outra recebe **404** («Registro no
  encontrado o ya fuera de la piscina») sem alterar a hora nem o guarda.
- Uma entrada de crianças simultânea à saída do mesmo morador é serializada com
  a saída: ou as crianças entram antes e são fechadas com o grupo, ou a saída
  termina primeiro e a entrada registra uma linha nova para o adulto. Nenhuma
  criança fica aberta vinculada a uma linha já fechada.

Na página, o botão de saída de um grupo abre um diálogo de confirmação que lista todos os
que saem (adulto ou convidado e suas crianças). **Cancelar** recebe o foco inicial;
**Cancelar** ou **Escape** fecham o diálogo sem enviar e o foco volta ao botão que o
abriu. Se o grupo já saiu enquanto o diálogo estava aberto, a página mostra o aviso e
atualiza a lista.

## Validações

- Nomes e sobrenomes obrigatórios (adulto, convidado e crianças), com tamanho máximo.
  A idade da criança, se digitada, vai entre 0 e 17.
- O acompanhante ou padrinho deve ser um residente ativo com residência registrada
  (apartamento e, se o condomínio usa torre, torre).
- Os ingressos e saídas concorrentes do mesmo morador são serializados com
  bloqueio de linha (`FOR UPDATE`; na saída, sobre o morador e a linha de
  cabeçalho do grupo): um toque duplo não cria linhas duplicadas nem fecha duas
  vezes o mesmo grupo. No SQLite, onde `FOR UPDATE` não bloqueia, a transação
  abre com `BEGIN IMMEDIATE`.

## Páginas e endpoints

| Rota | O que faz |
|---|---|
| `GET /piscina` | Página do papel: **"En la piscina ahora"** em cartões de grupo com busca e paginação de 25 grupos, cartão guiado **Registrar ingreso** e **Ingresos de hoy** em lista compacta com paginação de 50 |
| `POST /piscina/ingreso` | Entrada de um adulto residente (`resident_id`) |
| `POST /piscina/ingreso-nino` | Entrada de uma ou mais crianças com seu acompanhante (`acompanante_id`, `ninos[]`). Se o adulto não estava dentro, cria-o e o vincula |
| `POST /piscina/ingreso-invitado` | Entrada de convidado (`nombres`, `apellidos`, `padrino_id`, `ninos[]` opcional) |
| `POST /piscina/salida/{fila_id}` | Saída individual (adulto/convidado) ou do grupo com suas crianças |
| `GET /api/residentes?q=` | Buscador de residentes para montar o fluxo (nome ou destino com o rótulo configurado, por exemplo `Bloco 4 1005`); disponível para guarda, piscina e admin |

Todos os endpoints de escrita exigem papel `piscina` ou `admin`. A página exige
a permissão `piscina` (`require_page` / `require_api` em `app/auth.py`).

## Cartões de "En la piscina ahora"

A lista mostra um **cartão por grupo**: um para cada adulto morador ou convidado e outro
para cada criança aberta sem acompanhante aberto. Cada cartão mostra o nome e o tipo do
cabeçalho do grupo, o destino guardado ao entrar, a hora de entrada e, no caso de um
convidado, o vínculo com o padrinho. As crianças abertas do grupo aparecem dentro do
cartão com nome e idade (quando registrada).

- **Saída do grupo:** o botão principal do cartão diz **Sair**, **Sair com 1 criança** ou
  **Sair com N crianças** conforme as crianças abertas do grupo. As crianças nunca têm
  botão de saída.
- **Grupo órfão:** uma criança aberta sem acompanhante aberto aparece em seu próprio
  cartão de aviso com o texto «Sem acompanhante aberto: não pode sair por conta própria.
  Avise a administração.» e sem botão de saída.
- **Resumo:** acima da lista, a página mostra a quantidade de grupos e de pessoas dentro
  do resultado filtrado.
- **Paginação:** 25 grupos por página, com a página e o filtro nos links. Um grupo não é
  dividido entre páginas.

Um morador e seus convidados são grupos independentes: se o morador e um convidado estão
dentro ao mesmo tempo, aparecem em cartões separados e cada um sai com suas crianças.

## Buscador de "En la piscina ahora"

A busca trabalha por **grupo**: se qualquer integrante do grupo corresponde, mostra-se o
grupo completo (o cabeçalho e todas as suas crianças abertas) com seu botão de saída.
Buscar o nome de uma criança devolve o cartão de seu acompanhante e permite sair com ela.
Uma criança órfã também é encontrada pelo nome e aparece em seu cartão de aviso.

- **Termos-chave:** cada palavra deve coincidir no nome (adulto morador, criança, convidado
  ou padrinho), usuário, torre, apartamento ou destino composto com o rótulo configurado.
  Aceita o rótulo com a torre (`Bloco 4`), a torre ou o apartamento (`1005`, `101-A`) e os
  destinos `Bloco 4 1005`, `4-1005` ou `4.1005`; são exigidos pelo menos 2 caracteres. Os
  formatos legados `T4 1005` e `T4.1005` continuam aceitos. O rótulo sozinho ou um fragmento
  dele não lista todos os moradores; se o condomínio não usa torre, busca-se por
  apartamento (por exemplo `101` ou `101-A`) ou por nome.
- **Nome:** cada palavra com letras deve aparecer no nome do adulto morador, da criança,
  do convidado ou do padrinho.
- A paginação preserva o texto buscado (`q`), numera grupos, mostra o total, «Página X de Y» e salto direto, e volta para a seção ao mudar de página.

## "Registrar ingreso" guiado

O registro acontece em um único cartão guiado:

1. **Morador:** busca-se e seleciona-se um morador ativo no campo **Morador (acompanhante
   ou anfitrião)**, que aceita nome ou destino. O botão **Alterar** limpa a seleção e
   volta ao buscador. O botão principal fica desabilitado até haver um morador
   selecionado.
2. **Tipo de entrada:** escolhe-se **Entra sozinho**, **Com crianças** ou **Convidado**.
   O cartão mostra apenas os campos do tipo escolhido e conserva o que foi digitado nos
   blocos ocultos ao trocar de tipo.
3. **Campos do tipo:** **Entra sozinho** não pede mais dados. **Com crianças** adiciona
   linhas de crianças com nomes, sobrenomes e idade opcional (inteiro de 0 a 17), até 10,
   com botão para adicionar e remover. **Convidado** pede nomes e sobrenomes do convidado,
   mostra o padrinho derivado do morador selecionado como «Convidado de …» (sem campo
   separado) e permite adicionar crianças do convidado com as mesmas regras.
4. **Botão principal:** o texto indica a ação: **Registrar entrada**, **Registrar com 1
   criança**, **Registrar com N crianças** ou **Registrar convidado**. Fica desabilitado
   enquanto envia.

As validações do navegador e os erros da API aparecem no cartão e junto ao campo
correspondente, com `aria-invalid` e aviso `role="alert"`, sem mover a vista nem o foco e
sem apagar o que foi digitado. A página não usa `alert()`.

## "Ingresos de hoy"

A lista é compacta e não precisa de rolagem horizontal no celular. Cada registro mostra a
pessoa e seu tipo, o destino, a hora de entrada, a saída ou **Ainda dentro**, a duração
quando já saiu e quem registrou a entrada como dado secundário. A paginação é de 50
registros por página.

## Supervisão admin

Em **Admin → Historial → Piscina** (`tipo=piscina`), a administração vê todas as
linhas com filtros de **fecha**, **texto** e **torre/apto**:

| Coluna | Conteúdo |
|---|---|
| Persona | Residente, criança ou convidado |
| Tipo | Adulto / Criança / Convidado (chip) |
| Vínculo | "con {acompañante}" ou "invitado de {padrino}" |
| Destino | Torre e apartamento guardados ao entrar; mostrados com as etiquetas configuradas do condomínio |
| Entrada / Salida | Hora local do condomínio (seu fuso horário efetivo) |
| Duración | Calculada quando já saiu |

A **exportação para Excel** (`/admin/exportar?piscina=1`) adiciona uma planilha
**Piscina** com as mesmas colunas mais "Registró" (quem registrou a entrada).
O dashboard admin mostra o contador de pessoas atualmente na piscina.

## Criação de contas do papel

O papel `piscina` é criado em **Administración → Cuentas** ou importando CSV.
Não habita uma unidade, então é criado **sem apartamento** (nem torre se o condomínio a
usa; só os residentes as exigem; ver `_crear_usuario`). O CSV de exemplo já inclui um
usuário piscina (`app/static/ejemplo_usuarios.csv`) e o formato está no README.

## Relação com outras regras

- O destino que se guarda é uma **foto** de torre/apartamento ao entrar: se o
  residente mudar de unidade, os registros antigos não são alterados.
- Para o escopo de autorização do papel e o mapeamento SOC 2 / Lei 1581, ver
  `auditoria_seguridad.md`.
- Testes: `tests/test_piscina.py`.
