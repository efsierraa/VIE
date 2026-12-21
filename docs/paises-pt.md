# Países e regras locais

[Español](paises.md) | [English](paises-en.md) | Português | [Français](paises-fr.md)

O VIE guarda o país no **condomínio** (`Conjunto.pais`) como código ISO 3166-1 alfa-2 de
duas letras. O país não é guardado na organização, na conta, na visita nem no pacote:
todas as regras dependentes do território são resolvidas com o condomínio dono do
registro ou, quando atua a superadministração, com o condomínio que está sendo criado ou
administrado.

## Escopo atual

A lista inicial de países habilitados inclui **Colômbia (`CO`)**, **México (`MX`)**,
**Estados Unidos (`US`)** e **Brasil (`BR`)**. Um código fora do catálogo é recusado com
`400` na API e não aparece nos seletores. Não há perfis parciais nem países “em
preparação”.

| Regra | Colômbia (`CO`) | México (`MX`) | Estados Unidos (`US`) | Brasil (`BR`) |
|---|---|---|---|---|
| Código ISO | `CO` | `MX` | `US` | `BR` |
| Nome visível | Colômbia | México | Estados Unidos | Brasil |
| Prefixo de celular | `57` | `52` | `1` | `55` |
| Celular nacional | 10 dígitos; para WhatsApp deve começar por `3` | 10 dígitos | 10 dígitos | 11 dígitos (DDD + 9 dígitos de celular) |
| Contato salvo | 7 a 15 dígitos; os 10 nacionais recebem `57` | 7 a 15 dígitos; os 10 nacionais recebem `52` | 7 a 15 dígitos; os 10 nacionais recebem `1` | 10 a 15 dígitos; os 11 nacionais recebem `55` |
| WhatsApp | 10 a 15 dígitos; são descartados fixos com `57` sem `3`, ambíguos e de 7–9 dígitos; internacionais explícitos de 11–15 são preservados | 10 a 15 dígitos; o nacional de 10 recebe `52`; internacionais explícitos de 11–15 são preservados | 10 a 15 dígitos; o nacional de 10 recebe `1`; internacionais explícitos de 11–15 são preservados | 12 a 15 dígitos; o nacional de 11 recebe `55`; internacionais explícitos de 12–15 são preservados |
| Documentos | `CC` (cédula de cidadania), `CE` (cédula de estrangeiro), `PAS` | `INE` (credencial para votar), `CURP`, `PAS` | `DL` (carteira de motorista), `ID` (identificação estadual), `PAS` | `CPF` (padrão), `RG` (Registro Geral), `CNH` (Carteira Nacional de Habilitação), `PAS` |
| Tipo padrão | `CC` | `INE` | `DL` | `CPF` |
| Fuso horário | `America/Bogota` | `America/Mexico_City` | `America/New_York` | `America/Sao_Paulo` |
| Placeholder de celular | `Ex: 300 123 4567` | `Ex: 55 1234 5678` | `Ex: 212 555 1234` | `Ex: 11 91234 5678` |

No Brasil, um número com prefixo `55` só serve para WhatsApp se a parte nacional tiver
`DDD + 9 + 8 dígitos` (celular); os fixos com `55` são descartados como na Colômbia.

Os tipos novos `INE`, `CURP`, `DL`, `ID`, `CPF`, `RG` e `CNH` não têm leitor de código
específico: a interface oculta a leitura de código, pede o número manualmente e uma foto
de comprovação. `PAS` também não oferece leitor na interface; seu chip NFC não é lido pelo
navegador. `CC` e `CE` mantêm os leitores PDF417/QR/MRZ da Colômbia. Os códigos de
documento são globais e estáveis: um registro salvo com um tipo que o país atual já não
oferece preserva seu rótulo e sua validação histórica.

**Limite de fuso horário:** cada perfil usa um único fuso IANA para todo o país. O México
é representado por `America/Mexico_City`, os Estados Unidos por `America/New_York` e o
Brasil por `America/Sao_Paulo`; não se distingue por estado, região ou cidade. Se no
futuro essa precisão for necessária, ela deve ser adicionada ao perfil ou ao condomínio
antes de ser prometida. As datas, «hoje», a chave diária de avisos e as exportações usam
esse fuso único.

## Migração e registros existentes

`_ensure_schema()` adiciona a coluna `pais VARCHAR(2) NOT NULL DEFAULT 'CO'` no SQLite e
no PostgreSQL de forma idempotente, antes de qualquer leitura do ORM. O `ALTER` e a
normalização de linhas nulas ocorrem uma única vez, dentro da mesma transação; se a
coluna já existe, a inicialização não abre uma transação de escrita. Os condomínios que
já existiam ficam em `CO` e não são reescritos nem revalidados seus registros de visitas,
pacotes, contas, documentos, assinaturas, fotos nem históricos.

O padrão é obtido de `PAIS_DEFECTO` em `app/paises.py`; o modelo `Conjunto` e a
migração usam a mesma constante. Ao importar o módulo, valida-se que todo código de
`PAISES_HABILITADOS` tenha perfil em `PERFILES`, que o país padrão esteja habilitado e
que seus tipos de documento existam em `REGISTRO_DOCUMENTOS`. Um código histórico ou
desabilitado em um condomínio existente não quebra a renderização: `perfil_seguro` e
`perfil_json` degradam explicitamente para a Colômbia. `zona_horaria_de` devolve uma
instância de `ZoneInfo` em cache por nome de fuso; os filtros de data dos templates
resolvem o perfil a partir de `perfil`, `user` ou do `conjunto` do contexto antes de
recorrer ao valor padrão documentado.

Ao editar um registro histórico:

- Se o celular ou o documento não mudarem, o valor salvo é preservado sem revalidação,
  mesmo que não atenda à regra atual.
- Se o campo mudar, é validado com o país atual do condomínio.
- Os rótulos dos tipos de documento vêm do registro global (`REGISTRO_DOCUMENTOS`), não
  da lista do país atual: um registro com um tipo que o país já não oferece continua
  sendo exibido com seu nome e seu rótulo.
- Mudar o país de um condomínio não bloqueia a operação por visitas ou pacotes ativos e
  não modifica os dados já salvos.

## Permissões

Somente a superadministração da plataforma cria condomínios e muda `pais` em
`/plataforma`. A administração do condomínio vê o país em modo somente leitura em
`/admin/cuentas`; qualquer tentativa de administração, portaria, morador ou piscina de
mudar o país responde `403`.

## Interface

### Recomendação das consultas de UI/UX e decisão final

As três consultas de UI/UX de #226 concordaram com o mesmo esquema e o coordenador o
adotou como decisão final:

- **Nível:** um único campo `pais` no condomínio. A organização pode ter condomínios em
  países diferentes; o país não é duplicado em contas, visitas nem pacotes.
- **Edição:** somente a superadministração o muda em `/plataforma`, com um seletor
  `<select name="pais" required>` em «Novo condomínio» e na edição do condomínio. As
  opções vêm do catálogo do servidor e mostram país e indicativo (`Colômbia (+57)`,
  `México (+52)`, `Estados Unidos (+1)`). O cadastro preseleciona `CO`; a interface
  sempre envia o país explícito.
- **Mudança:** ao mudar o país de um condomínio existente, pede-se confirmação explícita
  e avisa-se que os dados já salvos não são modificados. A mudança fica no controle de
  edições e a página recarrega levando a visualização ao condomínio.
- **Leitura:** o cartão do condomínio mostra o país como chip e a busca da plataforma o
  encontra. `/admin/cuentas` mostra `País: Colômbia` na linha de contexto do condomínio e
  usa o placeholder e a ajuda do perfil, sem seletor.
  `/cuenta` mostra `País: Colômbia` em «Meus dados» quando a conta tem condomínio; a
  superadministração sem condomínio não mostra país.
- **Formulários operacionais:** `/guarda`, `/guarda/paquetes`, `/residente`, `/piscina` e
  `/login` não têm campo de país. Somente adaptam placeholders, rótulos de documento,
  ajudas e textos a partir do perfil. `/admin` não muda.
- **JavaScript:** o perfil do país chega por `data-perfil-pais` e alimenta o seletor de
  tipos, as ajudas, os rótulos e o comportamento de leitura. Um tipo sem leitor não
  oferece leitura de código e mantém número manual e foto. Se a página não trouxer o
  atributo ou o perfil não trouxer `tipos`, o cliente usa um fallback explícito: deriva
  opções manuais de `etiquetas_tipo` ou mostra um único tipo genérico; nunca um seletor
  vazio. Os tipos históricos ausentes do perfil são exibidos em modo manual, sem métodos
  de código nem leitura de código.
- **Templates:** as macros de entrega e o diálogo de conferência recebem o `perfil`
  resolvido explicitamente pelo template que os usa; não resolvem `user` por conta
  própria. `/admin/cuentas` avalia o canal de cada conta com o perfil do próprio
  condomínio e a consulta carrega `User.conjunto` com `joinedload`.
- **Móvel e desktop:** os formulários novos reutilizam as classes existentes
  (`form inline form-conjunto`): a 390 px empilham em largura total com alvos táteis de
  44 px, e a 610/1100 px as linhas quebram sem rolagem horizontal.

### Verificação de renderização

As provas de `tests/test_paises.py` verificam o seletor, o chip e a busca de
`/plataforma`; o país em modo somente leitura em `/admin/cuentas` e `/cuenta`; a ausência
de seletor nas páginas operacionais e em `/login`; que as páginas operacionais servem o
perfil ao JavaScript; que um país histórico inválido não quebra a renderização; e o
fallback do cliente sem perfil ou com `tipos` vazio. A verificação visual no navegador
não foi executada neste ambiente: não há capturas novas em `docs/qa/`.

## Como adicionar um país novo

1. **Tipos de documento:** se o país precisar de tipos que não existem, adicione seu
   `TipoDocumento` em `REGISTRO_DOCUMENTOS` de `app/paises.py` com nome, rótulo curto,
   expressão regular do número, mensagem de erro, métodos de código admitidos, leitores,
   modo de teclado, dicas e ajudas. Não remova os tipos históricos do registro.
2. **Perfil:** crie seu `PerfilPais` em `PERFILES` com prefixo (um a três dígitos),
   comprimentos de celular, `movil_nacional_empieza` (vazio se o país não separa um
   prefixo móvel), `ambiguo_nacional` (verdadeiro somente se um nacional que começa pelo
   indicativo deve ser preservado como ambíguo), fuso horário, placeholder e textos de
   ajuda nos dois catálogos de idioma.
3. **Catálogo:** adicione o código a `PAISES_HABILITADOS` na ordem em que deve aparecer
   no seletor.
4. **Leitor:** se o país precisar de um formato de código que o VIE ainda não lê, adicione
   o método em `app/documentos.py` e em `app/static/js/identificacion.js`. O perfil indica
   quais tipos têm leitor; os que não têm mantêm número manual e foto.
5. **Testes:** adicione casos de normalização de celular, documentos, rótulos, fuso
   horário e renderização do seletor. Mantenha `python -m pytest -q` e `node --check` em
   verde.
6. **Documentação:** atualize este arquivo, `docs/documentos-identidad.md`,
   `docs/whatsapp-twilio.md`, `README.md` e `/acerca`.

Não adicione um país ao catálogo sem perfil, validações, testes e documentação: o app
não mostra países incompletos.

## Testes

- `tests/test_paises.py`: catálogo inicial CO/MX/US, perfis e configuração JS dos três
  países, celular nacional e internacional, documentos e rótulos globais, migração de um
  banco existente, compatibilidade histórica, permissões de API, criação/edição com
  auditoria, renderização de `/plataforma`, `/admin/cuentas`, `/cuenta` e páginas
  operacionais, fallback seguro diante de um país histórico inválido, validação de
  celular ao editar contas, fallback JS sem perfil e fuso horário.
- `tests/test_sintaxis_js.py`: `node --check` de todos os JS.
- `tests/test_paises.py::test_identificacion_js_tiene_fallback_explicito_sin_perfil`:
  executa `identificacion.js` no Node com um DOM mínimo e verifica as opções e o tipo
  padrão quando falta o perfil ou `tipos`.
