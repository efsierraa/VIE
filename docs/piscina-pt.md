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

## Validações

- Nomes e sobrenomes obrigatórios (adulto, convidado e crianças), com tamanho máximo.
  A idade da criança, se digitada, vai entre 0 e 17.
- O acompanhante ou padrinho deve ser um residente ativo com residência registrada
  (apartamento e, se o condomínio usa torre, torre).
- Os ingressos concorrentes do mesmo residente são serializados com `FOR UPDATE`:
  um toque duplo não cria linhas duplicadas.

## Páginas e endpoints

| Rota | O que faz |
|---|---|
| `GET /piscina` | Página do papel: **"En la piscina ahora"** (com buscador e paginação) mais **Ingresos de hoy** |
| `POST /piscina/ingreso` | Entrada de um adulto residente (`resident_id`) |
| `POST /piscina/ingreso-nino` | Entrada de uma ou mais crianças com seu acompanhante (`acompanante_id`, `ninos[]`). Se o adulto não estava dentro, cria-o e o vincula |
| `POST /piscina/ingreso-invitado` | Entrada de convidado (`nombres`, `apellidos`, `padrino_id`, `ninos[]` opcional) |
| `POST /piscina/salida/{fila_id}` | Saída individual (adulto/convidado) ou do grupo com suas crianças |
| `GET /api/residentes?q=` | Buscador de residentes para montar o fluxo (nome ou destino `T4 1005`); disponível para guarda, piscina e admin |

Todos os endpoints de escrita exigem papel `piscina` ou `admin`. A página exige
a permissão `piscina` (`require_page` / `require_api` em `app/auth.py`).

## Buscador de "En la piscina ahora"

- **Destino exato** (com torre): torre e apartamento juntos (`T4 1005`, `4-1005`,
  `T4.1005`). Torre sozinha ou apto sozinho não busca (dariam resultados demais). Se o
  condomínio não usa torre, busca-se por apartamento (por exemplo `101` ou `101-A`) ou por
  nome.
- **Nome**: cada palavra com letras deve aparecer no nome do residente,
  o da criança ou o do convidado. Números soltos não buscam.
- Na lista, cada adulto/convidado com crianças mostra **"Salir con N"**; as
  crianças não mostram botão de saída.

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
