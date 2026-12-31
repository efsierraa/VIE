# Códigos gerados: QR ou código de barras

[Español](codigos-generados.md) | [English](codigos-generados-en.md) | Português | [Français](codigos-generados-fr.md)

Os passes de visita e os códigos de retirada de pacotes são gerados em dois formatos
possíveis: **QR** ou **código de barras Code128**. A administração do conjunto escolhe o
formato, e ele vale para todos os papéis do conjunto. O padrão é o código de barras. Os
visores de portaria aceitam sempre os dois formatos.

## Onde se escolhe

Em **Meu perfil** (`/cuenta`), seção **Formato dos códigos do conjunto**, a
administração do conjunto (papel `admin`) tem duas opções mutuamente exclusivas:

- **Código de barras** (valor `barras`, padrão): o código leva o código curto com um
  carimbo de data/hora.
- **QR** (valor `qr`): o código leva o token assinado que o app já usava.

A preferência é gravada no conjunto (`conjuntos.formato_codigo`) e é lida e escrita com
`PATCH /api/perfil` (`{"formato_codigo": "qr"|"barras"}`). Só o papel `admin` pode
enviar esse campo; qualquer outro papel recebe `403` e o formato do conjunto não muda.
Enviar `null` ou `""` como administração restabelece `barras`. A resposta devolve o
formato efetivo em `formato_codigo`. As mudanças ficam registradas no controle de
edições do conjunto.

As demais contas veem a seção **Formato dos códigos do conjunto** com o formato atual e
um aviso: só a administração do conjunto pode mudá-lo. Essas contas não têm radios nem
botão de salvar. A superadministração de plataforma não tem dados operacionais e não
mostra esse controle.

O formato escolhido pela administração vale para os códigos gerados de todo o conjunto,
independentemente do papel que os crie, reemita, compartilhe ou baixe:

| Tela / ação | Papel que gera | Formato efetivo | Ponto de geração |
|---|---|---|---|
| Residente cria, mostra ou baixa um passe de visita | Residente | O do conjunto | `POST /api/visits`, `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Guarda registra uma entrada manual, reenvia ou baixa um passe | Guarda | O do conjunto | `POST /api/visits/manual`, `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Administração reemite ou baixa um passe de visita | Admin | O do conjunto | `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Residente vê o código de um pacote na portaria | Residente | O do conjunto | `GET /api/packages/mine` e `/residente` |
| Residente, guarda ou administração mostra a retirada de um pacote | Residente, guarda ou admin | O do conjunto | `GET /api/packages/{uuid}/pass` |
| Guarda registra um pacote de não registrado | Guarda | O do conjunto | `POST /api/packages/manual` |
| Administração reemite uma visita ou um pacote pelo histórico | Admin | O do conjunto | `GET /api/visits/{uuid}/pass`, `GET /api/packages/{uuid}/pass` |

**Exceção nos avisos de pacote.** Todo aviso por e-mail ou WhatsApp (a um residente
registrado ou a um não registrado) inclui sempre o **QR assinado** de retirada, mesmo que
o condomínio use `barras`; se o condomínio usa `barras`, acrescenta também o Code128 do
código curto. O QR de um não registrado é uma alternativa que não isenta. Os demais
códigos gerados seguem o formato efetivo.

O QR para ativar a verificação em duas etapas (`/api/me/2fa/setup/start`) e os códigos
de documentos de identidade não mudam: não dependem desse formato.

## Conteúdo e unicidade

```mermaid
flowchart TD
  A[Conta que gera o código] --> B{conjuntos.formato_codigo == qr?}
  B -->|sim| T[Token assinado com uuid e timestamp]
  B -->|não| C[Código curto + '-' + timestamp UTC em milissegundos base36]
  T --> I[PNG com legenda: Código e destino configurado]
  C --> I
  I --> S[O guarda escaneia com a câmera: QR ou Code128]
  S --> L{É código curto ou barras?}
  L -->|não| V[Validar token assinado]
  L -->|sim| C2[Buscar código curto em visitas ou pacotes]
  C2 --> U[Validar timestamp dentro da vida do registro]
  U --> R[Processar entrada/saída ou mostrar pacote]
```

- **QR**: o conteúdo é o mesmo token assinado de sempre
  (`uuid.timestamp.firma`), que o servidor valida com sua assinatura, vigência e estado.
- **Código de barras**: é codificado em Code128B o texto
  `CODIGO-TIMESTAMP`, por exemplo `K7M2PA-1A2B3C`. `CODIGO` é o código curto de seis
  caracteres do passe ou do pacote; `TIMESTAMP` são os milissegundos UTC da emissão
  em base36 maiúscula. O timestamp torna única cada emissão e permite limitar seu uso à
  vida do registro.
- **Validação ao escanear**: quando o leitor recebe um texto sem pontos (código curto ou
  `CODIGO-TIMESTAMP`), o servidor separa o código do timestamp, procura a visita ou o
  pacote no conjunto do guarda e exige que o timestamp caia entre a criação do
  registro (com `5` minutos de margem) e o momento do escaneamento (com a mesma margem).
  Um código curto digitado à mão sem timestamp continua funcionando como antes. A leitura
  de ambos os formatos não depende do valor atual de `conjuntos.formato_codigo`: um QR já
  emitido continua sendo validado mesmo que o conjunto tenha mudado para barras, e
  vice-versa.
- **Imagem e download PNG**: o código de barras usa módulo de `3` px e `120` px de altura
  (`606`–`672` px de largura aprox.), e o QR usa `box_size=8` com zona de silêncio de `4`
  módulos para manter a leitura após a recompressão JPEG de apps de entrega e mensagens.
  A legenda de visitas traz apenas código curto, destino com as etiquetas configuradas e
  vigência local (`Válido até`), sem PII (nome, documento, contato, assunto ou papel
  livre); em pacotes mantém código e destino. A legenda usa `DejaVuSans-Bold.ttf`
  empacotada em `app/static/fonts/` (cobertura latina completa, licença em
  `LICENSE-DejaVu.txt`). `GET /api/visits/{uuid}/pass/imagen` devolve o PNG autenticado com
  `Content-Disposition: attachment` (nome sanitizado), `Cache-Control: private, no-store`,
  `X-Content-Type-Options: nosniff`, `Cross-Origin-Resource-Policy: same-origin`, rejeição
  de requisições `cross-site` e limite de `40` downloads por minuto por IP.
- **Sem código curto**: se o formato for `barras` e um registro não tiver código curto, o
  gerador não recorre ao QR: levanta um erro. Os pacotes históricos recebem seu código
  curto na limpeza de inicialização (`asignar_codigos_faltantes`).

## Segurança e efeito na entrega

O código de barras usa o **código curto**, não o token assinado. Em visitas, ele serve
como digitar o código curto para entrada ou saída. Em pacotes, escanear um código de
barras é processado como a entrega por código: é uma **alternativa válida** para retirar
com uma webcam comum, mas **não é tão seguro quanto o QR**, porque não leva a assinatura
do residente e não isenta o porteiro numa disputa. A tela de perfil avisa isso
antes de mudar o formato. O código de barras é o formato padrão; o QR é o único que
produz a entrega verificada (`metodo_entrega = "qr"`) do residente registrado. O QR ou
código de barras de um pacote de não registrado sempre fica como `busqueda` e exige
documento.

## Migração e fonte da verdade

A fonte da verdade é `conjuntos.formato_codigo` (`VARCHAR(10) NOT NULL`, valor padrão
`barras`). `users.formato_codigo` era a fonte anterior; em bases existentes, sua coluna
pode continuar presente, mas o aplicativo não a lê nem a escreve mais. Nenhuma coluna é
removida e nenhum registro operacional é tocado.

A migração fica em `app/main.py::_agregar_formato_codigo_conjunto()` e é executada por
`_ensure_schema()` a cada inicialização. Em SQLite e PostgreSQL:

1. Se `conjuntos.formato_codigo` já existe, não faz nada: uma mudança posterior da
   administração não é sobrescrita pelo valor antigo de `users.formato_codigo`.
2. Se falta, adiciona a coluna com valor padrão `barras` e, na mesma transação,
   herda a escolha da administração por conjunto.
3. Para herdar, toma o administrador com um valor válido (`qr` ou `barras`) de maior
   `users.id`, preferindo administradores ativos a inativos, e grava explicitamente o
   formato de cada conjunto (inclusive `barras`). Se não houver administrador com valor
   válido, o conjunto fica em `barras`.
4. A herança é lida dentro da transação. No PostgreSQL, um advisory lock serializa a
   inicialização de workers concorrentes, e `ADD COLUMN IF NOT EXISTS` evita duplicar a
   coluna; o segundo worker espera, vê a coluna criada e não reaplica a herança. No
   SQLite, as escritas são serializadas no banco; se duas inicializações colidirem com a
   coluna já criada após o commit do vencedor, o perdedor tolera o erro de coluna
   existente porque o `ALTER` e a herança do vencedor foram confirmados juntos. Um
   bloqueio ou falha de conexão não é ocultado: a inicialização falha com o erro
   original. O `ALTER` e a atualização da herança são confirmados juntos; se não houve
   administrador válido, a coluna mantém o valor padrão `barras`.

`_ensure_schema()` executa `_migrar_multiconjunto()` antes desta migração: em uma base
anterior a multi-conjunto, o conjunto padrão já existe e `users.conjunto_id` está
preenchido quando a escolha da administração é herdada, assim não se perde.

Se um pacote na portaria não tiver código curto ao ser listado, a API adiciona
`codigo_error: "error.api.registro_sin_codigo"` e `/residente` mostra o aviso traduzido
sem ocultar os demais pacotes.

## Onde fica o código

- `app/codigos.py`: gerador QR e Code128, `formato_efectivo`, `codigo_barras_unico`,
  separação e validação do timestamp.
- `app/static/fonts/DejaVuSans-Bold.ttf` e `LICENSE-DejaVu.txt`: fonte empacotada com a
  legenda; `app/codigos.py` a carrega antes das fontes do sistema e
  `scripts/make_icons.py` a usa ao regenerar os ícones.
- `app/models.py` e `app/main.py`: coluna `conjuntos.formato_codigo`, migração com valor
  padrão `barras` e herança da escolha da administração.
- `app/routers/api.py`: `PATCH /api/perfil` (só `admin` muda `formato_codigo` do
  conjunto), geração nos endpoints de visitas e pacotes, e leitura de códigos
  curtos ou com timestamp em `/api/scan`, `/api/scan/qr` e `/api/packages/scan`.
- `app/templates/cuenta.html` e `app/static/js/cuenta.js`: seletor **Formato dos
  códigos do conjunto** só para administração; formato atual e aviso para as demais
  contas.
- Templates e JS de residente, guarda, pacotes, administração e `porteria.js`: formato
  da imagem, etiquetas "Ver código" / "Descargar código" e detecção de código curto ou
  barras ao escanear.
- `app/static/js/escaneo_barras.js`: leitor Code128 próprio que decodifica o código de
  barras no navegador, além do QR.

## Verificação

```powershell
.venv\Scripts\python -m pytest tests/test_codigos_generados.py tests/test_configuracion_camara.py tests/test_escaneo_barras.py
```

`tests/test_codigos_generados.py` verifica que só a administração vê e salva o
formato, que residentes e guardas recebem `403` e veem o formato atual sem controles,
que o valor padrão é `barras`, que o formato do conjunto se aplica a residente,
guarda, pacotes e histórico e que, ao mudá-lo, é gerado o formato contrário, que a
migração conserva a escolha da administração com uma regra determinística, que ambos
os formatos são escaneados mesmo que a configuração mude e que um passe de visita e um
 pedido de retirada de pacote são decodificados com o leitor Code128 próprio. Também
 testa que o timestamp torna único cada código, que um timestamp antigo ou futuro é
 rejeitado e que os códigos curtos sem timestamp continuam funcionando, que a legenda
 carrega a fonte empacotada quando faltam fontes do sistema e que a etiqueta é traduzida
 em inglês. A QA visual do formato está em
 [`docs/qa/qr-barras-248/README.md`](qa/qr-barras-248/README.md) e a da legenda em
 [`docs/qa/qr-leyenda-acentos/README.md`](qa/qr-leyenda-acentos/README.md).
