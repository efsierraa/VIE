# Entrega de pacotes verificada por QR

[Español](entrega-qr.md) | [English](entrega-qr-en.md) | Português | [Français](entrega-qr-fr.md)

## A ideia

O QR de retirada de um pacote de **residente registrado** leva o **uuid assinado com
HMAC** (`sign_package` em `app/security.py`): só o servidor pode gerá-lo e ninguém pode
alterá-lo. Se a entrega for marcada após escanear esse código de retirada assinado na
portaria, fica a evidência de que **o residente apresentou seu código de retirada**. Diante
de uma disputa "não recebi", essa evidência **isenta o porteiro**: a responsabilidade de
guardar e apresentar seu QR é do residente.

O QR de um pacote **registrado manualmente** também leva o uuid assinado e pode ser
escaneado, mas só valida o pacote: a entrega é registrada como `busqueda`, a carteira de
identidade continua obrigatória e **não isenta** o porteiro.

O QR não prova quem segurava o telefone; prova que o código de retirada assinado foi usado
na portaria — a mesma lógica do passe de visita de uso único.

## Método de entrega registrado (`packages.metodo_entrega`)

| Método | Quando | Evidência |
|---|---|---|
| `qr` | Foi escaneado o código de retirada assinado de um residente registrado | Verificação criptográfica no servidor: `decode_package_token(token)` coincide com o uuid e a emissão cai dentro da vida do pacote; isenta |
| `codigo` | Digitou-se o código curto ou localizou-se o pacote pelo número de guia (residente) | O código/guia aparece na tabela de pendentes: não prova que o residente estava lá |
| `busqueda` | Não registrado encontrado por código, nome, destino, guia, celular ou descrição, ou com seu QR de retirada | Compensa-se com o **documento de identidade** de quem retira; não isenta |
| `NULL` | Entregas anteriores ao registro de métodos | Sem isenção documentada |

Um token alterado ou de outro pacote → **400 e não entrega**. Um token válido de um
pacote com `tercero = true` é aceito, mas a entrega fica como `busqueda` e exige carteira
de identidade: o QR de um não registrado não é uma entrega segura.

O QR inclui a marca de tempo de emissão assinada. Ao escanear, ele é rejeitado se essa
marca estiver mais de 5 minutos no futuro ou mais de 5 minutos antes da criação do
pacote; um pacote entregue ou cancelado é rejeitado pelo seu estado. Não há vencimento por
idade: enquanto o pacote estiver na portaria, seu QR — e uma captura compartilhada — continua
servindo até a entrega. O modelo completo está em [SECURITY.md](../SECURITY.md).

Na portaria, um código de retirada válido fecha a câmera e deixa o foco em **Marcar
entregue** (ou no campo do documento de identidade se o destinatário não está registrado).
Um token inválido ou vencido mostra o erro e também fecha o visor; só uma falha de rede
ou do servidor (5xx) mantém a câmera aberta para tentar de novo.

Se a entrega não for o QR de um residente registrado (código curto, busca de um não
registrado, seu QR de retirada ou documento de identidade), **Marcar entregue** abre o
diálogo **Entrega sem QR**; para o QR de um não registrado o título é **Entrega com QR de
não registrado** e o texto avisa que é uma alternativa. «Não aceito» tem o foco inicial;
Escape e o clique fora também cancelam, sem enviar a entrega. Só **Aceito a entrega**
registra o método alternativo. O QR de um residente registrado mantém a confirmação
simples.

## Regra de isenção

Quando uma disputa é resolvida e o pacote tem `metodo_entrega = "qr"` e
`tercero = false`:

- O **controle de edições** registra "entrega verificada por QR (responsabilidad del
  residente)" — permanente e visível no histórico admin.
- O alerta de resolução o menciona ao porteiro.

Um pacote com `tercero = true` nunca isenta, ainda que uma linha antiga tenha ficado como
`qr`; a inicialização a corrige para `busqueda`.

## Conferência do documento em uma disputa

Numa entrega a um não registrado, a evidência de identidade é o documento recebido:
o número, o código com sua assinatura HMAC (PDF417, QR ou MRZ) ou, se não houver código
legível, uma **foto de suporte** cifrada (12 meses, visível só para guarda e administração)
com sua assinatura de integridade calculada pelo servidor. O número digitado sozinho não
basta na retirada de um não registrado. Diante de uma disputa, a portaria ou a
administração podem escanear de novo ou colar o documento com código de quem retirou e o
app o analisa no servidor e o compara com a assinatura guardada; o resultado fica em
`package_document_checks` (append-only) com quem, quando, formato e se coincidiu. Como o
QR não traz o número em claro, ao conferi-lo a interface pede para escrever o número do
documento e o servidor o compara com o registrado antes de declarar coincidência; o QR
não vincula esse número ao documento. A foto de suporte não tem conferência automática
por código: é revisada por uma pessoa de guarda ou administração. O residente vê o
resultado sem o número nem a assinatura e não pode abrir a foto. A conferência não valida
a identidade nem consulta a Registraduría ou a Migração. Se o documento foi digitado à
mão não há assinatura a comparar; a interface explica isso e não oferece o botão. Detalhe
em [docs/documentos-identidad.md](documentos-identidad.md#cotejo-posterior-y-disputas).

## Quem pode ver o QR de retirada

- **Residente**: só o de seus pacotes.
- **Guarda**: só o de **não registrados** (precisa dele para reenviar o código de retirada
  por WhatsApp). Esse QR não isenta: ao escaneá-lo, a entrega fica como `busqueda`. O QR
  de um pacote de residente não pode ser gerado por quem o entrega — se não, a evidência
  não valeria nada.
- **Administração**: todos (suporte quando o residente perde o WhatsApp).
- Endpoint: `/api/packages/{uuid}/pass` (`paquete_pass` em `app/routers/api.py`).

## Envio do QR e URL pública

O aviso de um pacote `en_porteria` sai por e-mail SMTP e/ou WhatsApp conforme os contatos e
os interruptores do condomínio. Enviá-lo por esses canais não muda a evidência: a entrega
só fica como `qr` quando se escaneia o código de retirada assinado de um residente
registrado.

- **Residente registrado.** O aviso inclui sempre o **QR assinado**; se o condomínio usa
  `barras`, inclui também o Code128 do código curto. O QR assinado só vai para os contatos
  de sua conta e o vigilante não pode emiti-lo nem redirecioná-lo para outro e-mail; o
  vigilante vê se a conta tem e-mail (sem o endereço) e o estado do aviso.
- **URL pública.** Se houver URL pública HTTPS configurada (salva ou
  `RAILWAY_PUBLIC_DOMAIN`), o aviso inclui o link assinado `/reclamo/<token>`, a imagem do
  QR `/reclamo/<token>/codigo.png` e, se o condomínio usa `barras`, a do Code128
  `/reclamo/<token>/barras.png`. Usam o mesmo token do QR, só servem enquanto o pacote
  estiver `en_porteria`, não mostram nome, documento, e-mail, celular nem foto, e são
  servidos sem cache e sem indexação. Possuir o link equivale a possuir o QR.
- **Não registrado.** Se o vigilante indicou o e-mail opcional, o aviso sai por SMTP; com
  WhatsApp ativo e celular salvo, também por WhatsApp. O aviso inclui sempre o QR assinado
  e, se o condomínio usa `barras`, também o Code128 do código curto; na retirada exige-se
  documento de identidade: esse QR é uma alternativa e não isenta.
- **Reenvio manual.** A ficha do passe da encomenda permite reenviar por e-mail somente ao
  contato guardado (o e-mail do não cadastrado ou o da conta do morador); não aceita um
  endereço livre na solicitação. O reenvio não altera a evidência: a entrega continua sendo
  registrada só ao escanear na portaria e não transforma uma entrega alternativa em `qr`.

## Onde o método é visto

- Chip ao lado do estado em "Entregados hoy" (portaria), histórico admin e "Mis
  paquetes" do residente: **Entrega segura · QR** (verde),
  **Alternativa · código** e **Alternativa · búsqueda** (âmbar).
- Planilha **Paquetes** do exportador de Excel, coluna "Método": `QR (segura)`,
  `código (alternativa)`, `búsqueda (alternativa)`.
- Log JSON ao entregar e ao resolver disputa; as conferências de documento são vistas na
  ficha do pacote (último resultado, quem, data e número de vezes), no histórico de
  administração e nas colunas «Verificada el», «Verificada por», «Formato
  verificado» e «N.º de verificaciones» do Excel.

## Entregas antigas

As entregas anteriores a esta funcionalidade têm `metodo_entrega = NULL` e são
mostradas com o chip cinza **Sin método registrado**: não têm isenção documentada. Além
disso, ao iniciar, as linhas antigas com `tercero = true` e
`metodo_entrega = "qr"` são convertidas para `busqueda`; o `UPDATE` é idempotente. A
regra de autoconfirmação (`docs/paquetes-confirmacion.md`) continua valendo igual.
