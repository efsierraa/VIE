# Recepção de pacotes por CSV durante uma queda

[Español](contingencia-paquetes-csv.md) | [English](contingencia-paquetes-csv-en.md) | Português | [Français](contingencia-paquetes-csv-fr.md)

Este procedimento permite que a portaria continue registrando pacotes quando o app VIE
não está disponível e que a administração carregue esses registros quando o serviço
voltar. Aplica-se a guardas e administração de um mesmo condomínio; os dados de cada
condomínio ficam isolados e só a conta `admin` do condomínio pode importar.

## Quando se usa

- **Durante a queda:** o app não responde ou não é possível entrar. A portaria anota cada
  pacote recebido na planilha CSV.
- **Quando o serviço volta:** a administração envia o arquivo, revisa a prévia linha a
  linha e confirma a importação. Os pacotes ficam na portaria (`en_porteria`) para serem
  entregues pelo fluxo normal do VIE.

```mermaid
flowchart TD
  A["O app não está disponível"] --> B["Portaria anota recebimentos na planilha CSV"]
  B --> C["O serviço volta"]
  C --> D["Administração envia o CSV em /admin/paquetes/csv"]
  D --> E["Prévia: linhas válidas, duplicadas e erros com motivo"]
  E -->|"Confirma a importação"| F["Pacotes válidos em en_porteria"]
  E -->|"Corrige o arquivo"| D
  F --> G["Histórico e entrega normal na portaria"]
  F --> H["Controle de edições: usuário, contagens e arquivo"]
```

## Antes de uma queda

1. Entre como administração em `/admin/paquetes/csv` e pressione **Baixar planilha CSV**.
   Também está no repositório como
   [`docs/plantilla-paquetes-contingencia.csv`](plantilla-paquetes-contingencia.csv) e em
   `/static/ejemplo_paquetes_contingencia.csv`.
2. Imprima ou compartilhe a planilha com a portaria. Convém tê-la disponível offline:
   durante a queda não é possível baixá-la pelo app.
3. Se o condomínio não usa torre ou usa etiquetas próprias (por exemplo **Bloque** e
   **Departamento**), informe à portaria: no CSV usam-se os mesmos valores e etiquetas
   que o app mostra.

A planilha tem exatamente este cabeçalho:

```csv
fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica
```

## Durante a queda: o que a portaria anota

Uma linha por pacote recebido. Arquivo **UTF-8**, separado por **vírgulas** (`,`), com a
primeira linha de cabeçalho. Linhas vazias são ignoradas. No Excel: «Salvar como →
CSV UTF-8 (delimitado por vírgulas)». Um arquivo em `cp1252` ou `ISO-8859-1` é rejeitado
como não UTF-8.

| Coluna | Obrigatória | Regra |
|---|---|---|
| `fecha_hora` | Sim | Data e hora de recebimento no fuso horário efetivo do condomínio (seu override IANA ou o fuso do perfil do país; por padrão `America/Bogota`), formato `AAAA-MM-DD HH:MM`. Aceitam-se segundos e marcas ISO 8601 com fuso explícito (`AAAA-MM-DDTHH:MM:SS-05:00` ou `Z`); uma marca com `T` sem fuso é rejeitada. Não pode ser futura (tolera-se margem de 5 minutos). É gravada como a data de criação do pacote em UTC. |
| `destinatario` | Sim | `residente` ou `tercero`. |
| `usuario` | Conforme o caso | Para um residente: seu usuário ativo no condomínio. Se for informado, `torre` e `apartamento` devem coincidir com os do residente. |
| `nombres` | Conforme o caso | Obrigatório para um `tercero` e para um residente que se identifica sem `usuario`. Nomes próprios; máximo 80 caracteres. |
| `apellidos` | Conforme o caso | Obrigatório para um `tercero` e para um residente que se identifica sem `usuario`. Sobrenomes; máximo 80 caracteres. |
| `torre` | Se o condomínio usa torre | Valor da torre ou etiqueta configurada (por exemplo `B`, `A1`, `PH`), máximo 10 caracteres; é gravado em maiúsculas. Se o condomínio não usa torre, pode ficar vazio ou ser omitido e seu valor é ignorado. |
| `apartamento` | Sim | Valor do apartamento ou etiqueta configurada (por exemplo `502`, `A1`, `101-A`), máximo 10 caracteres. |
| `descripcion` | Não | Descrição breve do pacote; máximo 200 caracteres. |
| `guia` | Não | Número de guia da etiqueta: letras, dígitos e hífens, máximo 40 caracteres; é gravado em maiúsculas. Não pode se repetir enquanto houver um pacote na portaria com essa guia; uma guia de um pacote já entregue, cancelado ou histórico pode ser reutilizada em outro recebimento. |
| `recibido_por` | Sim | Nome de quem recebeu o pacote na portaria; máximo 120 caracteres. |
| `estado` | Não | Vazio ou `en_porteria`. Qualquer outro valor rejeita a linha (ver a seção de pacotes já entregues ou devolvidos). |
| `celular` | Não | Para um `tercero`: 7 a 15 dígitos; é validado com o perfil do país do condomínio (Colômbia: os 10 dígitos que começam com 3 recebem 57; México: os 10 nacionais recebem 52; Estados Unidos e Canadá: os 10 nacionais recebem 1; Brasil: os 11 nacionais recebem 55). Não é usado para enviar avisos. |
| `marca_unica` | Não | Identificador da linha, máximo 80 caracteres. Serve para reconhecer uma linha já importada; é comparado sem distinguir maiúsculas, acentos nem espaços repetidos. Se faltar, usa-se um hash do conteúdo da linha. |

O cabeçalho admite os nomes canônicos da tabela anterior e também as etiquetas
configuradas do condomínio para torre e apartamento (por exemplo `bloque` e
`departamento`) em vez de `torre` e `apartamento`. Se uma etiqueta configurada coincidir
com uma coluna reservada (`usuario`, `estado`, `guia` etc.), use o nome canônico `torre`
ou `apartamento`: a etiqueta não substitui colunas reservadas. A ordem das colunas é
livre; a planilha já traz a ordem completa. Os valores de torre e apartamento são
alfanuméricos e aceitam os formatos que o app já usa (`A1`, `PH`, `101-A`).

Exemplo com as etiquetas padrão:

```csv
fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica
2026-01-15 10:30,residente,residente1,Residenta,Uno,1,101,Caixa média,ABC-12345,Guarda Turno,en_porteria,,
2026-01-15 10:35,tercero,,Ana,Martínez,1,101,Envelope branco,,Guarda Turno,,3001234567,C-002
```

### Como o residente é identificado

- **Com `usuario`:** usa-se esse usuário ativo do mesmo condomínio. Se além disso forem
  informados `torre` e `apartamento`, eles devem coincidir com os do residente; se não
  coincidirem, a linha é erro.
- **Sem `usuario`:** procuram-se coincidências exatas entre residentes ativos do
  condomínio por `nombres`, `apellidos`, `torre` (quando o condomínio usa torre) e
  `apartamento`, sem distinguir maiúsculas nem acentos. Se não houver nenhum residente ou
  houver mais de um, a linha é erro e o motivo é informado; é preciso escrever o
  `usuario` para desambiguar.
- Um residente inativo, de outro condomínio ou com papel diferente de `residente` não
  conta.

### Terceiros

Com `destinatario=tercero`, cria-se um pacote de não registrado (`tercero=True`) com os
dados disponíveis: nomes, sobrenomes, destino, descrição, guia e celular opcional. O
pacote fica vinculado provisoriamente à conta que importa até que a administração o
atribua a um residente, assim como um pacote de terceiro registrado na portaria. A torre
e o apartamento são gravados tal como vêm na etiqueta, igual ao registro manual; não são
validados contra o cadastro de residentes.

### Pacotes já entregues ou devolvidos durante a queda

O CSV é um registro de **recebimentos**. Só são importadas linhas com `estado` vazio ou
`en_porteria`. Se uma linha trouxer `entregado`, `devuelto`, `cancelado` ou qualquer
outro estado, ela é rejeitada com um motivo claro e o pacote não é criado: o VIE não
inventa uma entrega ou cancelamento sem a evidência e o fluxo normal da portaria.

Se um pacote já foi entregue ou devolvido durante a queda, anote-o como recebimento no
CSV (estado vazio ou `en_porteria`) e, depois de importá-lo, conclua a entrega ou o
cancelamento na portaria como com qualquer pacote. A entrega registra o método e os
dados do documento quando corresponde; o cancelamento só se aplica a partir de
`en_porteria`.

## Quando o serviço volta: importação pela administração

1. Entre em `/admin/paquetes/csv` pelo cartão **Pacotes recebidos durante uma queda
   (CSV)** de `/admin` ou pelo menu. O link da planilha também está em `/admin`.
2. Pressione **Revisar CSV** e escolha o arquivo. O app valida o cabeçalho e cada linha e
   mostra uma **prévia** sem criar pacotes: total, linhas a criar, duplicadas e rejeitadas,
   com o motivo por linha.
3. Corrija o arquivo se houver erros e revise-o de novo. Os duplicados não são erros:
   indicam que essa linha já foi importada ou que já há um pacote na portaria com essa
   guia.
4. Pressione **Confirmar importação**. Só são criadas as linhas válidas; as linhas com
   erro ou duplicadas não são importadas e o resultado final mostra criados, duplicados e
   rejeitados com o motivo de cada linha.
5. Verifique em `/admin/historial?tipo=paquetes&estado=en_porteria` que os pacotes novos
   aparecem. Na portaria eles são entregues normalmente com QR, código ou busca; têm
   código curto e não têm foto porque foram registrados no papel. O fluxo de entrega,
   confirmação, disputa e retenção é o mesmo de qualquer pacote.
6. Revise o **Controle de edições** em `/admin/historial`: a importação fica com quem a
   fez, a data, quantas linhas foram criadas, duplicadas ou rejeitadas e a referência do
   arquivo (nome e hash). O conteúdo das linhas não é guardado nesse registro.

### Limites, erros e arquivo vazio

- Tamanho máximo do arquivo: **1 MB**; máximo **1000 linhas** de dados (sem contar o
  cabeçalho). O arquivo é lido com um teto e um arquivo maior é rejeitado com um erro
  controlado sem importar nada.
- Um arquivo vazio, sem linhas de dados, com cabeçalho inválido ou que não seja UTF-8 é
  rejeitado por inteiro com uma mensagem clara; nenhum pacote é criado.
- Cada linha inválida é informada com seu número de linha e motivo; as demais linhas
  válidas são importadas. Nenhuma linha é importada em silêncio.
- Os erros da API respondem `400` com o detalhe traduzido para o idioma ativo.

### Idempotência: enviar o mesmo arquivo de novo

Cada linha válida recebe uma chave persistida no pacote:

- Se a linha trouxer `marca_unica`, a chave é essa marca.
- Se não, é um hash determinístico da data, do destinatário, do destino, da descrição,
  da guia, de quem recebeu, do celular e dos dados do destinatário.

Antes de criar, verifica-se a chave e que não haja outro pacote na portaria com a mesma
guia. Enviar o mesmo arquivo de novo não cria pacotes: todas as linhas aparecem como
duplicadas. Uma linha repetida dentro do mesmo arquivo também é marcada como duplicada, e
uma guia de um pacote que continua na portaria (por exemplo, um pacote registrado on-line
antes da queda) impede duplicar. Uma guia de um pacote já entregue, cancelado ou
histórico pode ser reutilizada em outro recebimento; se a linha não tiver `marca_unica`,
a chave da linha continua evitando duplicar exatamente o mesmo recebimento. Uma linha
cujo conteúdo mudou sem `marca_unica` nem guia é considerada outro pacote; para corrigir
uma linha já importada, edite-a no histórico ou registre-a de novo só se de fato for outro
pacote.

### Sem notificações automáticas

Os pacotes importados de uma contingência não disparam avisos imediatos nem lembretes
periódicos ao residente por WhatsApp nem por e-mail. O residente os vê no app e a portaria
os entrega pelo fluxo normal. Essa regra é deliberada para não sobrecarregar os residentes
com avisos atrasados de pacotes que já chegaram durante a queda.

## Referência técnica

- Tela: `GET /admin/paquetes/csv` (só papel `admin`). Planilha:
  `GET /admin/paquetes/plantilla.csv` (só papel `admin`).
- API: `POST /api/admin/paquetes/csv/preview` e `POST
  /api/admin/paquetes/csv/importar`, com `multipart/form-data` e campo `file`; ambas exigem
  sessão `admin` do condomínio.
- Implementação: [`app/paquetes_csv.py`](../app/paquetes_csv.py). Campos novos em
  `packages`: `recibido_por`, `clave_contingencia` (índice único por `conjunto_id`) e
  `importado_contingencia`; a migração é idempotente em SQLite e PostgreSQL.
- O aviso imediato e a varredura de lembretes excluem `importado_contingencia=True`.
- Testes: [`tests/test_paquetes_csv_244.py`](../tests/test_paquetes_csv_244.py).
