**Idioma / Language:** [Español](piscina) | [English](piscina-en) | Português | [Français](piscina-fr)

# Piscina

A conta com papel `piscina` (ou a administração) registra quem está dentro da área da piscina. A regra central: **um adulto morador entra sozinho; as crianças nunca entram nem saem sozinhas**, sempre vinculadas ao seu acompanhante.

**Piscina não usa passe de visita nem avisos por canal:** não gera passes, não pede e-mail ou celular ao visitante e não envia notificações por e-mail nem por WhatsApp. Os registros são consultados na tela e no histórico da administração, sem ficha de passe nem estado de aviso.

## Fluxo

```mermaid
flowchart TD
  A[Pessoa chega à piscina] --> B{É morador, convidado ou criança com adulto?}
  B -->|Adulto morador| C[Buscar morador ativo com torre e apartamento]
  B -->|Convidado adulto| D[Escolher morador padrinho e registrar nomes e sobrenomes]
  B -->|Criança| E[Registrar com seu acompanhante: nomes, sobrenomes e idade opcional]
  C --> F[Entrada registrada]
  D --> F
  E --> F
  F --> G[Na piscina agora]
  G --> H[Saída: adulto ou convidado sai com suas crianças]
```

## Regras de entrada

- **Adulto morador:** apenas um morador ativo com torre e apartamento. É registrado como entrada de adulto.
- **Crianças:** sempre com um adulto. São registradas com nomes e sobrenomes; a idade é opcional e, se digitada, vai entre 0 e 17 anos. Admitem-se até 10 crianças por registro.
- **Convidados:** um convidado adulto fica vinculado a um morador **padrinho** e seu destino é a residência do padrinho. Pode trazer suas próprias crianças. Esteja o padrinho dentro ou não, o convidado não o representa.
- **Uma entrada por pessoa:** não se registra quem já está dentro: mesmo adulto, mesma criança com seu acompanhante ou mesmo convidado com seu nome completo.
- **Nomes e sobrenomes obrigatórios** para adulto, convidado e crianças, com comprimento máximo.
- **Destino:** guarda-se uma foto de torre e apartamento ao entrar; se o morador mudar de unidade, os registros antigos não são alterados.

## Saída

- A **criança não pode sair sozinha**: tentar uma saída individual de uma criança responde 400 com «usa su salida en grupo».
- A saída de um adulto ou convidado **fecha seu grupo**: sua linha mais suas crianças abertas, com a mesma hora e o mesmo guarda.
- Convidado e morador são independentes: cada um sai com suas crianças sem tocar na linha do outro.
- Na lista, cada adulto ou convidado com crianças mostra **Sair com N**; as crianças não têm botão de saída.

## Tela do papel

Em `/piscina`:

- **Na piscina agora:** lista com busca e paginação.
- **Entradas de hoje:** registros do dia.
- **Registrar entrada:** adulto morador, convidado ou criança com acompanhante. Os botões de registro consecutivos, como **＋ Adicionar criança do convidado** e **Entrada convidado**, ficam separados entre si e quebram linha sem se tocarem no celular e no desktop.

A busca de **Na piscina agora** aceita:

- **Destino exato:** torre e apartamento juntos (`T4 1005`, `4-1005`, `T4.1005`). Torre sozinha ou apartamento sozinho não busca.
- **Nome:** cada palavra com letras deve aparecer no nome do morador, da criança ou do convidado; números soltos não buscam.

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

## Conta do papel

O papel `piscina` é criado em **Administração → Contas** ou por CSV. Não habita uma unidade, então é criado **sem torre nem apartamento**; apenas os moradores exigem esses campos. Se administrativamente também atende a portaria, sua conta de guarda é um papel à parte. Ver [Contas](cuentas-pt).

## Torre e rótulos configuráveis

A administração decide em `/admin` se o condomínio usa torre e como se chamam os campos. Com a torre ativa, um morador exige torre e apartamento e a busca de destino os combina (`T4 1005`, `4-1005`, `T4.1005` ou o rótulo configurado). Com a torre desativada, o morador exige apenas apartamento, o buscador aceita apartamento (`101`, `101-A`) ou nome, e o campo de torre desaparece de formulários e filtros. Os destinos históricos conservam sua torre e são mostrados com os rótulos configurados. Ver [`docs/configuracion-conjunto-pt.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto-pt.md).

Detalhe técnico: [`docs/piscina-pt.md`](https://github.com/efsierraa/VIE/blob/main/docs/piscina-pt.md).
