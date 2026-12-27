# Documentos de identidade no VIE

[Español](documentos-identidad.md) | [English](documentos-identidad-en.md) | Português | [Français](documentos-identidad-fr.md)

Os campos que pedem identificação —entrada manual e edição de visitas em `/guarda`, nova
visita em `/residente`, edição em `/admin/historial` e retirada de um pacote de não
cadastrado em `/guarda/paquetes`— aceitam os tipos de documento do país do condomínio. Na
Colômbia, as cédulas oferecem como método recomendado **receber o documento pelo seu
código**; no México, nos Estados Unidos, no Canadá e no Brasil, os tipos iniciais são
manuais com foto de comprovação.

A pesquisa de suporte (formatos de documento, códigos legíveis e limites do navegador)
está em
[`outputs/identificacion-documentos-co.md`](../outputs/identificacion-documentos-co.md).

O país do condomínio (`Conjunto.pais`, ver [`docs/paises-pt.md`](paises-pt.md)) decide
quais tipos de documento são oferecidos para registros novos e com quais regras. A lista
inicial habilita Colômbia (`CO`), México (`MX`), Estados Unidos (`US`), Canadá (`CA`) e
Brasil (`BR`). Os rótulos de
tipos históricos são resolvidos pelo registro global de códigos de `app/paises.py`, não
pela lista do país atual; ao editar um registro sem mudar seu documento, o valor salvo é
preservado sem revalidação.

Quando o conteúdo identifica o tipo por si mesmo, esse tipo derivado tem prioridade sobre
o seletor: PDF417 corresponde a `CC` e MRZ TD3 a `PAS`. Para um QR opaco ou uma MRZ
TD1/TD2, o servidor valida o tipo escolhido contra os tipos habilitados do perfil. Um
PDF417 ou um passaporte não habilitado no país é recusado com uma mensagem específica.

## Tipos de documento

| Tipo | Código salvo | Número | O que o VIE faz |
|---|---|---|---|
| Cédula de cidadania (padrão) | `CC` | 3 a 10 dígitos | Recebe por PDF417 da cédula amarela ou pelo QR da cédula digital; se não houver código legível, foto de comprovação |
| Cédula de estrangeiro | `CE` | 3 a 15 letras ou dígitos | Recebe pelo QR da cédula de estrangeiro (é salvo como evidência) e pede o número; se não houver código, foto de comprovação |
| Passaporte | `PAS` | 4 a 20 letras ou dígitos | O número é digitado e tira-se uma foto da página de dados como comprovação; o chip NFC não é lido pelo navegador |

O México (`MX`) oferece `INE` (padrão, 10 a 20 letras ou dígitos), `CURP` (18 caracteres)
e `PAS`; os Estados Unidos (`US`) oferecem `DL` (padrão, 4 a 20 letras ou dígitos), `ID`
(4 a 20 letras ou dígitos) e `PAS`; o Canadá (`CA`) oferece `DL` (padrão, carteira de
motorista, 4 a 20 letras ou dígitos), `PID` (identidade provincial, 4 a 20 letras ou
dígitos, salvo em maiúsculas) e `PAS`; o Brasil (`BR`) oferece `CPF` (padrão, 11 dígitos),
`RG` (Registro Geral, 5 a 14 letras ou dígitos, salvo em maiúsculas), `CNH` (Carteira
Nacional de Habilitação, 11 dígitos) e `PAS`. Esses tipos não têm leitor de código na
interface: pedem número manual e foto de comprovação. Os formatos provinciais canadenses
variam e podem incluir hífens: o app pede omitir hífens e espaços e recusa o número se
forem escritos. No Canadá não se recolhem o número de seguro social (SIN) nem as
carteiras de saúde provinciais.

Sem tipo explícito, a API adota o tipo padrão do país (`CC` na Colômbia, `INE` no
México, `DL` nos Estados Unidos, `DL` no Canadá, `CPF` no Brasil). Os registros
históricos preservam seu tipo e seu
rótulo.

## Como receber a cédula

```mermaid
flowchart TD
  A[Campo de identificação] --> B{Tipo de documento}
  B -->|Cédula de cidadania| C[Receber com código da cédula]
  B -->|Cédula de estrangeiro| C
  B -->|Passaporte| H[Digitar número: o NFC não é lido no navegador]
  C --> D[Escanear com a câmera ou leitor 2D]
  D --> E{Qual código é?}
  E -->|PDF417 da cédula amarela| F[Lê número, nomes e sobrenomes; confere com rótulo ou formulário; completa nomes vazios]
  E -->|QR da cédula digital ou de estrangeiro| G[Guarda HMAC do código como assinatura; pede o número]
  E -->|Zona MRZ como texto| I[Valida dígitos de verificação; completa número e nomes]
  F --> J[Formulário pronto para salvar]
  G --> J
  I --> J
```

### PDF417 da cédula amarela

O verso da cédula amarela com hologramas traz um PDF417. O VIE tenta lê-lo com a câmera
ou com um leitor USB 2D em modo teclado. A câmera de identificação usa o mesmo processo
dos leitores de QR e códigos de barras: câmera selecionada em **Configuração de câmera**
(o diálogo existe em `/guarda`, `/guarda/paquetes` e `/developer`; a preferência é compartilhada neste
navegador), vídeo em alta resolução (1920×1080 ideal), foco, exposição e balanço de brancos contínuos
quando a trilha os expõe, e a pílula de zoom compartilhada (`1×`–`10×` nativo se a câmera
permitir, ou zoom digital por recorte central). Para decodificar, usa `BarcodeDetector`
com formatos `qr_code` e `pdf417` quando o navegador os suporta; se não, usa `jsQR` para
o QR de alta densidade da cédula digital e o decodificador incluído
(`html5-qrcode`/ZXing) para PDF417, aplicando primeiro o recorte do zoom digital e
tentando novamente a cada quadro. O QR da cédula digital é muito denso: a câmera deve se
aproximar até que ele ocupe o quadro; se mesmo assim não ler, tira-se a foto de
comprovação e digita-se o número. Do código extrai número de documento, nomes, sobrenomes
e data de nascimento; com os nomes:

- Se o formulário de nomes e sobrenomes estiver vazio, preenche-o.
- Se já tiver nomes (ou for a retirada de um pacote com nomes do rótulo), confere-os e
  mostra «coincidem» ou «NÃO coincidem».

O layout de bytes e os offsets de campos vêm de um único repositório aberto (engenharia
reversa, não especificação oficial); a leitura por câmera ou leitor 2D deve ser validada
com cédulas reais de diferentes vintages. O parser aceita o conteúdo com bytes NUL
(câmera ou leitor 2D), com NUL colapsados e sem NUL (leitores HID que descartam os
caracteres de controle; nesse caso só consegue recuperar o número de documento). Um
leitor HID de teclado não preserva o preenchimento necessário para reparar os campos por
posição. O detalhe de campos e offsets está em [`app/documentos.py`](../app/documentos.py).

### QR da cédula digital e da cédula de estrangeiro

A cédula digital em policarbonato substitui o código de barras por um **QR cifrado** com
dados de segurança e biometria, legível somente por dispositivos autorizados; a cédula de
estrangeiro também traz um código bidimensional. O VIE **não descriptografa** esse QR nem
o valida junto à Registraduría ou à Migración Colombia: não há uma API pública para
fazê-lo.

O que ele faz:

1. Captura o conteúdo do QR com a câmera e o envia ao servidor.
2. O servidor devolve um **HMAC-SHA-256** do conteúdo (a «assinatura») e o guarda como
   evidência no registro (`id_firma` em visitas, `firma_doc_tercero` em pacotes). O
   conteúdo bruto não é salvo.
3. Pede para escrever o número que aparece no documento. Esse número é salvo junto com o
   tipo (`CC` ou `CE`), o método `qr` e a assinatura.

A interface evita prometer verificação de autenticidade: fala de «assinatura» ou
«evidência» do código escaneado e da conferência de nomes, não de uma verificação
oficial.

### MRZ

A cédula digital e a cédula de estrangeiro trazem uma zona de leitura mecânica TD1 no
verso; o passaporte traz uma TD3. Quando a MRZ chega como texto a
`POST /api/documentos/analizar` (por exemplo, a partir de um OCR ou colada pela pessoa),
o VIE valida os dígitos de verificação de número, nascimento e vigência, extrai nome e
sobrenomes, e na cédula colombiana toma o NUIP de 10 dígitos dos dados opcionais da
linha 2. A interface atual não faz OCR da MRZ: o leitor de câmera aponta para QR e
PDF417.

### Passaporte e NFC

O chip do passaporte eletrônico segue a ICAO Doc 9303: usa ISO-DEP e comandos ISO 7816
com BAC ou PACE. **Um navegador web não consegue lê-lo**: Web NFC só troca mensagens
NDEF; WebUSB bloqueia a classe Smart Card (0x0B) dos leitores CCID; WebHID não se
aplica; e a Web Smart Card API só existe no ChromeOS para Isolated Web Apps. Por isso,
ao escolher **Passaporte**, o VIE oculta o botão de escanear, explica que o chip NFC não
pode ser lido pelo navegador e pede para digitar o número tal como aparece no documento.

## Foto de comprovação do documento

Quando o documento não tem um código legível (passaporte, cédula danificada ou documento
sem código) ou quando o operador quer um respaldo adicional, o campo **Identificação**
permite **Tirar foto do documento**:

- A foto é tirada com a câmera do desktop em um diálogo com pré-visualização
  (**Capturar foto** entrega um JPEG do quadro) ou com a câmera nativa do celular
  (`capture="environment"`); também é possível escolher um arquivo JPEG/PNG/WEBP.
  No desktop o diálogo pede a câmera salva em **Configuração de câmera** (esse diálogo
  existe em `/guarda`, `/guarda/paquetes` e `/developer`; a preferência é compartilhada neste navegador);
  se não estiver disponível, usa a automática, avisa e conserva a preferência. No celular
  o seletor nativo não aceita `deviceId`. É comprimida no navegador e o servidor a valida
  novamente com Pillow:
  limite de tamanho e pixels, recodificação para JPEG e remoção de EXIF/GPS. Não se
  guarda formato HEIC nem o original.
- **Obrigatória** quando não há código legível; **opcional** quando já foi escaneado um
  PDF417, QR ou MRZ. Sem código, o método fica como `foto` e o servidor calcula um
  HMAC-SHA-256 de integridade sobre o JPEG normalizado (`firma_foto_documento`). Com
  código, o método e a assinatura são os do código e a foto fica como backup.
- A imagem é guardada **cifrada** (Fernet com chave derivada de `VIE_SECRET`) na tabela
  `document_evidence_photos`, separada da foto do pacote e de sua exclusão em 30 dias. É
  associada a uma visita ou pacote por `entity_type` e `entity_uuid`, e vence aos **12
  meses** (`expires_at`), sendo limpa com a varredura de inicialização, a retenção manual
  ou a limpeza do registro dono.
- A foto só pode ser vista pela **portaria ou administração do mesmo condomínio** em
  `GET /api/visits/{uuid}/documento-foto` e
  `GET /api/packages/{uuid}/documento-foto`, com `Cache-Control: private,
  no-store` e registro da consulta no log. Não é incorporada em HTML/JSON nem exposta ao
  morador; a lista mostra um link «Ver foto do documento».
- A foto é suporte para revisão humana: nenhum QR é descriptografado, não se faz
  reconhecimento biométrico nem se valida a autenticidade do documento. A conferência
  posterior de código continua valendo somente para métodos `pdf417`, `qr` e `mrz`; para
  `foto` a conferência responde `verificable: false`.
- A chave de cifra é derivada de `VIE_SECRET`: trocar o segredo impede descriptografar
  fotos existentes (elas são preservadas até seu vencimento ou limpeza).
- Em `/guarda`, a entrada manual de um visitante não cadastrado exige evidência: código
  legível se existir ou foto se não houver; não se fecha apenas com o número digitado. Na
  retirada de um pacote de não cadastrado ocorre o mesmo. Na nova visita do morador, a
  identificação é opcional e o número é salvo como referência manual sem exigir código
  nem foto, porque normalmente só se dispõe do número; ao editar ou mudar o documento a
  partir da portaria, aplicam-se as regras de evidência da edição.

## Evidência guardada

| Campo em visitas | Campo em pacotes | Valores |
|---|---|---|
| `id_tipo` | `tipo_doc_tercero` | Código do registro global (`CC`, `CE`, `DL`, `PID`, `ID`, `INE`, `CURP`, `CPF`, `RG`, `CNH`, `PAS`) |
| `id_metodo` | `metodo_doc_tercero` | `manual` (legado), `pdf417`, `qr`, `mrz`, `foto` |
| `id_firma` | `firma_doc_tercero` | HMAC-SHA-256 (64 hex) do código escaneado ou da foto normalizada; vazio em registros manuais históricos |
| `document_evidence_photos` | `document_evidence_photos` | Foto cifrada, MIME, quem a tirou, data da captura e vencimento em 12 meses |

Método e assinatura devem ser coerentes: um método de código exige a assinatura que
devolveu `/api/documentos/analizar`; um método `foto` exige a foto normalizada e sua
assinatura de integridade calculada pelo servidor; um número sem assinatura é `manual`
(somente legado); `pdf417` só se aplica a `CC` e `qr` não se aplica a `PAS`. O servidor
analisa o conteúdo recebido para calcular a assinatura: em PDF417 sobre
`pdf417\n{número}`, em MRZ sobre `mrz\n{formato}\n{número}` e em QR sobre
`qr\n{contenido}`; não se aceita uma assinatura enviada pelo cliente sem o conteúdo. A
chave do HMAC é derivada de `VIE_SECRET`. O HMAC é determinista: o mesmo código produz a
mesma assinatura em leituras repetidas e em duas implantações que compartilhem o mesmo
segredo; a assinatura não pode ser invertida sem a chave, mas não promete resistência a
correlação. Trocar `VIE_SECRET` faz com que as assinaturas novas difiram das antigas (o
valor salvo é preservado).

Ao editar uma visita, se o número e o tipo não mudarem e a interface não enviar um
método novo, a evidência anterior é preservada. Mudar o número ou o tipo deixa o
documento como `manual` sem assinatura.

## Privacidade

O QR cifrado da cédula digital pode conter dados biométricos, que a Lei 1581 de 2012
classifica como dados sensíveis. O VIE não guarda o conteúdo bruto do QR nem o conteúdo
do código escaneado: guarda um HMAC com a chave do servidor e somente os campos
necessários para conferir a entrega (tipo, número, nomes do visitante ou destinatário). A
foto de comprovação, quando é capturada, é salva cifrada em uma tabela à parte, é
restrita a portaria/administração e é limpa aos 12 meses ou com o registro; nunca é
exposta nas respostas do morador. O HMAC é determinista (mesma entrada e mesmo segredo
dão a mesma assinatura), assim não se promete que impeça correlacionar leituras; sua
vantagem é não armazenar biometria nem o conteúdo bruto. O número e os nomes já eram
guardados antes desta função em visitas e na entrega de pacotes de não cadastrados. No
Canadá não se recolhem o número de seguro social (SIN) nem as carteiras de saúde
provinciais.

## Conferência posterior e disputas

Quando o morador contesta a entrega de um pacote de não cadastrado, a portaria ou a
administração podem **conferir novamente** o documento com a evidência guardada na
entrega. A conferência usa a mesma análise do servidor: envia-se o conteúdo escaneado
(por câmera, leitor 2D ou colado, até 4096 caracteres) e o servidor calcula a assinatura
canônica e a compara em tempo constante com `firma_doc_tercero`; também exige que o
formato reanalisado seja o mesmo método registrado na entrega (`pdf417`, `qr` ou `mrz`)
e, se o documento trouxer número, que coincida com `cedula_tercero`. Em PDF417 e MRZ o
número sai do código; em QR o código não traz o número em claro, então a interface pede
para escrevê-lo e o servidor o normaliza e compara com `cedula_tercero` antes de
declarar coincidência (`requiere_numero` enquanto faltar). Para registros criados com a
assinatura anterior do conteúdo bruto (PR #206), a conferência aceita ainda essa
assinatura legada somente se o texto apresentado coincidir exatamente; as assinaturas
novas são canônicas. Nenhum QR é descriptografado nem se consulta a Registraduría ou a
Migración.

```mermaid
sequenceDiagram
  actor G as Portaria ou admin
  participant UI as Diálogo Conferir documento
  participant API as POST /api/packages/{uuid}/verificar-documento
  participant DB as package_document_checks
  G->>UI: Escaneia ou cola o documento apresentado
  UI->>API: tipo, conteúdo
  API->>API: analisa no servidor e calcula assinatura canônica
  API->>DB: adiciona linha (verificador, formato, coincide, data)
  API-->>UI: coincide / NÃO coincide, número e nome apresentados
  UI-->>G: resultado; ao fechar recarrega a linha
```

- **Quem pode conferir:** portaria e administração do condomínio. O morador recebe
  `403` no endpoint; nas telas vê o resultado da conferência, sem o número nem a
  assinatura do documento.
- **Histórico append-only:** cada tentativa adiciona uma linha em
  `package_document_checks` (`conjunto_id`, `package_id`, `package_uuid`, `verifier_id`,
  `formato`, `coincide`, `created_at`). Não se sobrescreve a anterior; a ficha do pacote
  mostra a última conferência e o total de vezes, e cada conferência também é adicionada
  ao controle de edições. O Excel adiciona as colunas «Verificada em», «Verificada por»,
  «Formato verificado» e «N.º de verificações».
- **Manual:** um documento digitado à mão não tem assinatura de código; o endpoint
  responde `verificable: false` sem adicionar linha e a interface não mostra o botão de
  conferência.
- **Portaria:** `/guarda/paquetes` separa **Disputas abertas** (qualquer data) de
  **Entregues hoje**; as disputas abertas não são duplicadas na lista de hoje. Cada linha
  de disputa mostra a evidência, a última conferência, **Conferir documento** e
  **Resolver disputa**.
- **Móvel:** as tabelas de pacotes da portaria, da administração e do morador passam a
  cartões abaixo de 700 px; as ações ficam visíveis e os botões táteis têm pelo menos
  44 px de altura. No desktop, a coluna de ações da administração fica fixa na borda
  direita.
- **Diálogo:** identifica o pacote e o destinatário, abre com o foco no campo **Número
  lido do documento** e aceita câmera, colagem ou a rajada de um leitor USB 2D em modo
  teclado. Esse campo é somente leitura exceto depois de ler o QR, quando é habilitado
  para digitar o número que aparece no documento e conferi-lo; está marcado para o leitor
  USB dentro de `dialog[open]`. O capturador da portaria ou o da administração entrega a
  leitura mesmo que o diálogo esteja aberto. Nos formulários normais o leitor USB
  continua consumindo somente PDF417/MRZ fortes para não confundir teclas com um código.
- **Privacidade na resposta:** `POST /api/packages/{uuid}/confirmar`, `/disputar` e
  `/resolver` devolvem o pacote com `para_residente=True` quando quem chama é morador;
  não incluem `cedula_tercero` nem `firma_doc_tercero`.
- **Limites:** a conferência confirma que o código apresentado corresponde à evidência
  guardada, não a identidade de quem o apresenta. O sistema supõe que quem opera o banco
  ou o servidor não altera o histórico.

## Onde aparece

| Tela | Campo | Comportamento |
|---|---|---|
| `/guarda` · entrada manual | `id_number`, `id_tipo`, `id_metodo`, `id_firma` | Por código ou digitado; completa nomes vazios |
| `/guarda` · editar ingresso manual | igual | Pré-carrega tipo e número; preserva evidência se o documento não mudar |
| `/guarda/paquetes` · retirada de não cadastrado | `cedula`, `tipo_documento`, `metodo_documento`, `firma_documento` | Confere os nomes do PDF417 com os do rótulo |
| `/residente` · nova visita | `id_number`, `id_tipo`, `id_metodo`, `id_firma` | Somente número: o morador geralmente não tem o documento físico; é salvo como `manual` sem exigir código nem foto |
| `/admin/historial` · editar ingresso manual | igual | Igual à edição da portaria |

Um leitor USB 2D em modo teclado pode enviar o PDF417 ou a MRZ como rajada: se o foco
estiver no campo **Número** de uma identificação, `identificacion.js` consome a leitura
antes do leitor de passes. Só consome códigos que se identificam sem ambiguidade como
documento (`PubDSK_` ou `<<` na MRZ); um token opaco de passe ou pacote, ou o QR cifrado
de uma cédula, não são consumidos automaticamente e seguem seu fluxo normal (o QR de
cédula é lido com a câmera). A exceção é o diálogo **Conferir documento**, onde o foco
está em um campo dedicado de somente leitura: ali se aceita qualquer leitura não vazia,
incluindo o QR de uma cédula digital, porque o único propósito do campo é receber o
documento a comparar.

## Testes

- `tests/test_documentos_identidad.py`: parser PDF417 (fixo, colapsado, sem NUL), MRZ
  TD1/TD3, normalização de tipos e métodos, API e persistência em visitas e pacotes.
- `ignored/autoresearch-identificacion/bench.py` (local): banco de 16 casos usado no
  ciclo de autoresearch; resultado 16/16 após duas melhorias (janela de MRZ com ruído e
  número de PDF417 sem NUL).
- QA de navegador e capturas antes/depois:
  [`docs/qa/identificacion-documentos-204/README.md`](qa/identificacion-documentos-204/README.md),
  [`docs/qa/verificacion-documento-208/README.md`](qa/verificacion-documento-208/README.md)
  e, para a câmera com zoom e PDF417, [`docs/qa/escaner-cedula/README.md`](qa/escaner-cedula/README.md).
  A leitura de PDF417 foi testada com payloads construídos segundo o layout documentado
  e um PDF417 sintético em vídeo Y4M, não com uma cédula física. A fidelidade de bytes do
  `rawValue` de `BarcodeDetector` sobre um PDF417 real fica como prova pendente.
- Bitácora do experimento: [`docs/experimentos-restauracion.md`](experimentos-restauracion.md).

## Referências

- Registraduría Nacional del Estado Civil — Cédula de ciudadanía:
  <https://www.registraduria.gov.co/-Cedula-de-Ciudadania-.html>
- Registraduría — Seguridad de la cédula digital:
  <https://wapp.registraduria.gov.co/identificacion/cedula-digital/seguridad.html>
- Migración Colombia — Resolución 1395 de 2025 (cédula de estrangeiro, ICAO 9303):
  <https://cancilleria.gov.co/normograma/compilacion/docs/resolucion_uaemc_1395_2025.htm>
- ICAO Doc 9303, Partes 4, 5, 10 e 11:
  <https://www.icao.int/publications/doc-series/doc-9303>
- W3C Web NFC: <https://w3c.github.io/web-nfc/> · MDN:
  <https://developer.mozilla.org/en-US/docs/Web/API/Web_NFC_API>
- `Eitol/colombian-cedula-reader` (PDF417) e `Eitol/colombian_cedula_mrz_reader`
  (MRZ TD1): <https://github.com/Eitol/colombian-cedula-reader>,
  <https://github.com/Eitol/colombian_cedula_mrz_reader>
- Proposta `NFCIsoDepReader`: <https://github.com/johan-sellstrom/web-nfc-iso-dep>
