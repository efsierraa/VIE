**Idioma / Language:** [Español](residente) | [English](residente-en) | Português | [Français](residente-fr)

# Morador

A conta de morador entra por `/login` com o código do condomínio e seu usuário. Em `/residente` estão **Minha residência**, **Nova visita**, **Minhas visitas**, **Minhas encomendas** e as encomendas na portaria.

## Visitas

1. Em **Nova visita** escreva nomes e sobrenomes do visitante separados, o assunto, o celular do visitante (obrigatório, móvel com WhatsApp), o papel do visitante e, se tiver, a identificação.
2. Escolha a vigência: de 1 a 24 horas, ou uma visita estendida de 2 a 30 dias para família de visita ou reformas.
3. Ao salvar você recebe o passe para compartilhar por WhatsApp (imagem e texto) com um QR ou código de barras e um código curto de 6 caracteres.
4. Enquanto a visita estiver `pendiente` você pode cancelá-la. Se o visitante perder o passe, você pode mostrá-lo de novo em **Minhas visitas** se continuar `pendiente` ou `dentro`.
5. O passe é de uso único para a entrada. Uma segunda leitura marca a saída; se ninguém a marcar, o aplicativo fecha a visita automaticamente quando a vigência vence.

O papel do visitante é escolhido entre Visitante, Amigo ou familiar, Entregador ou mensageiro, Trabalhador ou técnico, Serviço doméstico, Fornecedor, Saúde ou cuidador, Passeador de animais e **Outro** (com um detalhe de até 60 caracteres). O papel só classifica a visita; não muda permissões nem o fluxo do passe. Detalhes em [Visitas](visitas-pt).

Na nova visita o número do documento é opcional e, se você o escrever, fica como referência manual: o morador normalmente não tem o documento físico do visitante. Se você tiver câmera, também pode escanear o código do documento. Ver [Documentos de identidade](documentos-de-identidad-pt).

## Encomendas

- Quando chega uma encomenda com sua conta, o aplicativo avisa você e a mostra em **Encomendas na portaria** com foto, descrição, código curto e o QR ou código de barras para reclamá-la.
- **Aviso:** se sua conta tiver e-mail ou celular móvel com WhatsApp e o canal estiver ativo, você recebe o aviso por e-mail e, se o Twilio WhatsApp estiver ativo e sua conta tiver celular, também por WhatsApp. O aviso inclui as instruções e sempre seu QR assinado; se o condomínio usa código de barras, também o Code128 do código curto. Seu QR assinado é enviado apenas aos contatos de sua conta, nunca a um endereço informado pelo guarda.
- **URL pública de reclamação:** `/reclamo/<token>` (e sua imagem) mostra o código e as instruções sem iniciar sessão. É equivalente ao seu QR: só serve enquanto a encomenda estiver na portaria, não mostra nome, documento, e-mail, celular nem foto, e não é indexada nem armazenada em cache.
- Se uma encomenda na portaria não tiver código curto ao carregar a lista, o cartão mostra um aviso traduzido no lugar da imagem do código; as demais encomendas continuam disponíveis.
- Na portaria você apresenta seu QR (entrega segura) ou seu código. Ao entregar, o guarda registra a entrega.
- Após a entrega, em **Minhas encomendas** você pode **confirmar o recebimento** ou marcar **Não recebi**. Se marcar que não recebeu, a encomenda passa para `disputa` para que administração e portaria a revisem.
- Se você não confirmar nem disputar em 30 dias, a encomenda se autoconfirma. Enquanto estiverem pendentes de confirmação, o aplicativo mostra um lembrete com os dias restantes; você pode fechá-lo com o ✕, mas ele volta a aparecer no próximo carregamento enquanto houver encomendas por confirmar.
- Em uma disputa você vê o resultado, mas não o número nem a assinatura do documento de quem reclamou.

O processo completo está em [Encomendas](paquetes-pt).

## Perfil e códigos

Em **Meu perfil** (`/cuenta`) você atualiza seus dados, celular e e-mail, altera sua senha e ativa a verificação em duas etapas (opcional para morador). O celular (móvel com WhatsApp) e o e-mail são opcionais; se você os registrar, recebe os avisos de encomendas nos canais ativos de sua conta.

O formato dos códigos do condomínio é decidido pela administração: aplica-se a todos os passes de visita e reclamações de encomenda do condomínio, incluindo os que você gera, compartilha ou baixa, e é o mesmo para moradores, guardas e administração. Em `/cuenta` você vê o formato atual sem controle para alterá-lo. Os visores da portaria aceitam tanto código de barras quanto QR.

## Suporte

Qualquer conta autenticada pode abrir `/soporte` e enviar um relato com capturas ou um vídeo curto. Ver [Suporte](soporte-pt).

## Torre e rótulos configuráveis

Os rótulos da sua residência, passes e destinos são definidos pela administração em `/admin`. Se o condomínio não usa torre, sua residência exige apenas apartamento e os formulários ocultam a torre; se sua conta conserva uma torre histórica, as telas e passes continuam mostrando-a. O formato do destino nos passes usa os rótulos configurados. Ver [`docs/configuracion-conjunto.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto.md).
