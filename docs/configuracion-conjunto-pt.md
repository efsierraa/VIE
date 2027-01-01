# Configuração de torre e rótulos por condomínio

[Español](configuracion-conjunto.md) | [English](configuracion-conjunto-en.md) | Português | [Français](configuracion-conjunto-fr.md)

Cada condomínio decide se suas residências usam torre e como se chamam os campos de torre e
apartamento. A configuração fica guardada no registro do condomínio e se aplica a todas as
telas desse condomínio: residência, portaria, piscina, encomendas, contas, histórico,
passes e exportação.

## Quem muda e onde

A administração do condomínio (papel `admin`) edita em **Administração → Configuração
do condomínio**, em `/admin`. A superadministração da plataforma não tem dados operacionais
e não pode mudar esses valores; vigilante, piscina e moradores também não.

O formulário tem quatro controles:

- **O condomínio usa torre**: ativa ou desativa o campo de torre.
- **Rótulo para torre**: nome visível do campo (máximo 40 caracteres, apenas letras e espaços).
- **Rótulo para apartamento**: nome visível do campo (máximo 40 caracteres, apenas letras e espaços).
- **Fuso horário**: fuso IANA do condomínio; vazio herda a do país (veja mais abaixo).

Os dois campos de rótulo ficam empilhados em largura total no celular (até 560 px) e, a
partir de 561 px, compartilham duas colunas de igual largura com os controles alinhados na
mesma linha visual. Em telas de até 700 px os campos mantêm 44 px de altura e o foco
mostra o contorno e a borda verdes; a disposição não gera transbordamento horizontal. As
capturas e medições estão em
[`docs/qa/campos-configuracion-245/`](qa/campos-configuracion-245/README.md).

Ao salvar, chama-se `PATCH /api/admin/configuracion` com
`{"usa_torre": bool, "etiqueta_torre": str, "etiqueta_apartamento": str, "zona_horaria": str}`.
A resposta devolve os valores guardados, `zona_horaria` e `zona_horaria_efectiva`, e a
edição fica no controle de edições do condomínio com o resto das mudanças auditadas. Se
`zona_horaria` não vier no JSON, conserva-se o valor atual; `""` ou `null` limpa o override.

## Fuso horário do condomínio

O seletor `#config-zona-horaria` (`name="zona_horaria"`) fica em largura total abaixo dos
rótulos de torre e apartamento, fora da grade de duas colunas. A opção vazia
**Conforme o país** mostra o fuso do perfil do país; as demais opções são os fusos curados
do país com seu rótulo localizado e ID IANA visível. Um fuso histórico fora da lista
aparece selecionado como opção personalizada. Abaixo, `#config-zona-efectiva`
(`role="status"`) indica o fuso efetivo e sua origem e se atualiza ao mudar o seletor. Os
controles medem pelo menos 44 px de altura e 16 px de texto, com foco visível, e se
empilham sem transbordamento horizontal no celular.

O fuso efetivo é usado em todas as datas e horas dependentes da hora local; as marcas
guardadas continuam em UTC e os vencimentos, QR e tokens não mudam. O limite diário do
assistente de suporte continua global em UTC. Detalhe do catálogo e dos fallbacks em
[docs/paises-pt.md](paises-pt.md).

## Comportamento com torre desativada

```mermaid
flowchart TD
  A[Salvar configuração] --> B{usa_torre}
  B -->|true| C[Formulários, tabelas, filtros e CSV mostram torre e apartamento]
  B -->|false| D[A torre desaparece de formulários, filtros e validações]
  D --> E[Um morador é guardado apenas com apartamento]
  D --> F[O CSV mantém sua estrutura: a coluna torre deve existir; pode ir vazia e é ignorada]
  D --> G[Os registros existentes conservam sua torre]
  G --> H[O histórico e a exportação continuam mostrando a torre guardada quando existe]
```

- Com a torre desativada, o campo de torre não é renderizado nos formulários de contas,
  portaria, encomendas nem piscina, nem nos filtros do histórico; os registros que
  conservam torre a continuam mostrando em tabelas, passes e resultados.
- Um morador exige o campo de apartamento; no cadastro e edição de contas a torre é
  ignorada se chegar na requisição.
- Os registros históricos não são modificados: usuários, visitas, encomendas e acessos à
  piscina conservam sua torre. As telas, o histórico e a exportação mostram a torre quando
  o registro a tem. Se a administração editar um registro existente com a torre
  desativada, a torre anterior é conservada.
- As visitas, encomendas e acessos à piscina novos derivados de um morador com torre
  histórica conservam essa torre para rastreabilidade e são mostrados quando existe. Um
  cliente legado que envie torre ao registrar uma visita ou uma encomenda de terceiro
  também a conserva; o formulário atual não a envia porque o campo está oculto.
- No armazenamento, `tower` é `NULL` em usuários, encomendas e acessos à piscina quando
  não há torre. `visits.tower` é `NOT NULL` por desenho histórico, então uma visita sem
  torre guarda a string vazia; `normalizar_destino_visita()` centraliza essa conversão.
- A importação CSV mantém exatamente seu cabeçalho
  `nombres,apellidos,usuario,clave,rol,torre,apartamento` (com as colunas opcionais
  `celular` e `email`). Com a torre desativada, a coluna `torre` deve existir mas pode
  ir vazia (seu valor é ignorado); o apartamento continua obrigatório para moradores.

## Rótulos configuráveis

Os rótulos substituem os textos fixos «Torre» e «Apartamento» em títulos,
placeholders, ajudas, cabeçalhos de tabelas e exportação, mensagens de erro visíveis,
legendas de passes e mensagens de JavaScript. O backend expõe a configuração efetiva aos
templates e a `app/static/app.js` mediante os atributos
`data-usa-torre`, `data-etiqueta-torre`, `data-etiqueta-apartamento`, `data-formato-compacto`
e `data-max-largo-etiqueta` do `<body>`.

Os rótulos admitem apenas letras (incluindo acentos e ñ) e espaços simples entre palavras.
O formulário o indica com `pattern` e `PATCH /api/admin/configuracion` o valida no
servidor; assim não injetam marcação em HTML, atributos `data-*` nem mensagens.

O registro manual de visitas e a atribuição de encomendas de terceiros conservam uma torre
herdada ainda que o condomínio tenha a torre apagada; o formulário oculta o campo, mas a
API a guarda para migrações e integrações e as telas a mostram quando existe.

Renomear um campo não reescreve dados guardados: muda apenas a apresentação. Por exemplo,
um registro com `tower = "4"` e `apartment = "1005"` continua sendo mostrado como
`T4 · 1005` com o rótulo exato «Torre»; se a torre for renomeada para «Bloco» é mostrado
como `Bloco 4 · 1005`. Com rótulos compostos («Torre Central») o formato é
`Torre Central 4 · 1005`.

As buscas de moradores, piscina, encomendas de terceiros, contas, histórico e disputas usam
termos-chave: cada palavra deve coincidir em algum campo, incluindo torre, apartamento e o
destino composto com o rótulo efetivo. O rótulo configurado é aceito junto à torre ou ao
apartamento (por exemplo `Bloco 4`, `Bloco 4 1005`, `1005`, `101-A`, `4-1005` ou `4.1005`),
exige pelo menos 2 caracteres e não lista todos os moradores quando digitado sozinho. O
rótulo ou um fragmento dele usados sozinhos (por exemplo `Blo` ou `Tor`) também não listam
moradores; se o fragmento for combinado com outros termos (por exemplo `Blo 4`), a busca
continua funcionando e os campos reais (nome, usuário, torre, apartamento) mantêm sua
correspondência. Os formatos legados `T4 1005` e `T4.1005` continuam aceitos. Os textos
visíveis (ajuda de busca, placeholders, CSV e
documentação) usam o rótulo configurado e não anunciam `T4` quando o rótulo não é «Torre».
Os rótulos podem ser qualquer palavra válida, por exemplo `A`, `B`, `Torre` ou `Bloco`; não
há lista fechada. Os filtros separados de torre e apartamento são mantidos onde existem.

## Valores alfanuméricos

`tower` e `apartment` são cadeias (`String(10)` em `app/models.py`), não números. Os
formulários, a API, a busca e o CSV aceitam valores como `B`, `A1`, `PH` ou `101-A`.
Não há validação numérica; conserva-se o limite de 10 caracteres das colunas.

## Migração e valores padrão

A migração vive em `app/main.py::_agregar_configuracion_ubicacion()` e a executa
`_ensure_schema()` em cada inicialização. Adiciona de forma idempotente a `conjuntos`:

| Coluna | Tipo | Valor padrão |
|---|---|---|
| `usa_torre` | `BOOLEAN NOT NULL` | `TRUE` |
| `etiqueta_torre` | `VARCHAR(40) NOT NULL` | `Torre` |
| `etiqueta_apartamento` | `VARCHAR(40) NOT NULL` | `Apartamento` |

Os condomínios existentes conservam o comportamento anterior (usam torre e rótulos
«Torre»/«Apartamento»); os dados de usuários, visitas, encomendas e piscina não são
tocados. Funciona igual em SQLite e PostgreSQL.
