**Idioma / Language:** [Español](residente) | [English](residente-en) | Português | [Français](residente-fr)

# Morador

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

A conta de morador entra por `/login` com o código do condomínio e seu usuário. Em `/residente` estão **Minha residência**, **Nova visita**, **Minhas visitas**, **Minhas encomendas** e as encomendas na portaria.

## Visitas

As listas **Minhas visitas** e **Minhas encomendas** paginam de 25 em 25: mostram o total de resultados, «Página X de Y» e um salto direto para a página; ao mudar de página voltam para a seção da lista.

1. Em **Nova visita** escreva nomes e sobrenomes do visitante separados, o assunto, o **papel do visitante**, a identificação (opcional) e o contato: celular móvel com WhatsApp ou **e-mail**. Quando escolher **Entregador ou mensageiro**, a tela marca **Celular (WhatsApp)** e **E-mail do visitante** como **Opcional** e muda a ajuda de cada campo; os dois podem ficar vazios para você baixar a imagem do passe e enviá-la pelo chat do app de entrega (como Rappi). Nos demais papéis continua obrigatório ao menos um celular com WhatsApp ou um e-mail.
2. Escolha a vigência: de 1 a 24 horas (ao escolher **Entregador ou mensageiro** sem alterar a vigência, a tela sugere `2` horas), ou uma visita estendida de 2 a 30 dias para família de visita ou reformas.
3. Ao salvar você recebe o passe com um QR ou código de barras (a imagem PNG inclui código curto, destino e validade local, sem dados pessoais), um código curto de 6 caracteres e as ações de envio. Se informou e-mail e o canal de e-mail do condomínio está ativo, o aplicativo enfileira o envio por SMTP em segundo plano; você verá o estado (`programado`, `desactivado`, `sin_configurar`, `sin_contacto` ou, se o cupo foi atingido ao criar, `limitado`). **Programado** significa enfileirado, não entrega confirmada.
4. Você pode **Baixar imagem** (baixa o PNG do servidor no Android e desktop; no iPhone abre o menu nativo do arquivo para escolher «Salvar imagem» em Fotos e anexar em apps de entrega), **Compartilhar passe** (abre o menu do sistema com imagem e texto para qualquer app; faz o navegador, não o servidor), **Copiar código** ou **Reenviar por e-mail** ao e-mail guardado enquanto estiver `programado`. O envio por e-mail é do servidor e não aceita outro endereço além do guardado.
5. Enquanto a visita estiver `pendiente` você pode cancelá-la. Em **Minhas visitas** (em cartões no celular) você pode usar **Ver código** ou **Baixar imagem** diretamente enquanto continuar `pendiente` ou `dentro`; uma visita `pendiente` cujo passe já venceu aparece como `vencida` e não oferece ações de passe nem cancelar. Com **Corrigir contato** na ficha do passe você altera o e-mail ou o celular de uma visita ativa sem cancelá-la; a ajuda visível e a marca **Opcional** seguem o papel guardado da visita. A correção não envia o passe automaticamente e você deve usar depois **Reenviar por e-mail**.
6. O passe é de uso único para a entrada. Uma segunda leitura marca a saída; se ninguém a marcar, o aplicativo fecha a visita automaticamente quando a vigência vence.

O papel do visitante é escolhido entre Visitante, Amigo ou familiar, Entregador ou mensageiro, Trabalhador ou técnico, Serviço doméstico, Fornecedor, Saúde ou cuidador, Passeador de animais e **Outro** (com um detalhe de até 60 caracteres). O papel só classifica a visita; não muda permissões nem o fluxo do passe. Detalhes em [Visitas](visitas-pt).

O e-mail do visitante é guardado cifrado como PII junto com seu hash. Só você o vê e corrige em suas visitas ativas; o vigilante não vê o endereço das visitas que você cria como morador (vê se existe e-mail e o estado), e o vigilante ou a administração podem editar o e-mail em entradas manuais conforme suas regras. O envio automático e o reenvio por e-mail compartilham um cupo em memória da instância: se o processo reiniciar, não há nova tentativa automática e os cupos reiniciam; você pode reenviar manualmente enquanto a visita continuar ativa.

Na nova visita o número do documento é opcional e, se você o escrever, fica como referência manual: o morador normalmente não tem o documento físico do visitante. Se você tiver câmera, também pode escanear o código do documento. Ver [Documentos de identidade](documentos-de-identidad-pt).

![Tela /residente com o formulário Nova visita e o papel Entregador ou mensageiro selecionado; Celular e E-mail aparecem marcados como Opcional.](residente-pt.webp)

*Exemplo do app: Tela /residente com o formulário Nova visita e o papel Entregador ou mensageiro selecionado; Celular e E-mail aparecem marcados como Opcional.*

![Passe de visita pronto com QR ou código de barras, código curto, vigência e ações para compartilhar ou reenviar.](residente-pase-pt.webp)

*Exemplo do app: Passe de visita pronto com QR ou código de barras, código curto, vigência e ações para compartilhar ou reenviar.*

![Lista Minhas visitas com uma visita pendente vigente e uma visita vencida; a vencida não oferece ações.](residente-visitas-pt.webp)

*Exemplo do app: Lista Minhas visitas com uma visita pendente vigente e uma visita vencida; a vencida não oferece ações.*

## Encomendas

- Quando chega uma encomenda com sua conta, o aplicativo avisa você e a mostra em **Encomendas na portaria** com foto, descrição, código curto e o QR ou código de barras para reclamá-la.
- **Aviso:** se sua conta tiver e-mail ou celular móvel com WhatsApp e o canal estiver ativo, você recebe o aviso por e-mail e, se o Twilio WhatsApp estiver ativo e sua conta tiver celular, também por WhatsApp. O aviso inclui as instruções e sempre seu QR assinado; se o condomínio usa código de barras, também o Code128 do código curto. Seu QR assinado é enviado apenas aos contatos de sua conta, nunca a um endereço informado pelo guarda.
- **URL pública de reclamação:** `/reclamo/<token>` (e sua imagem) mostra o código e as instruções sem iniciar sessão. É equivalente ao seu QR: só serve enquanto a encomenda estiver na portaria, não mostra nome, documento, e-mail, celular nem foto, e não é indexada nem armazenada em cache.
- Se uma encomenda na portaria não tiver código curto ao carregar a lista, o cartão mostra um aviso traduzido no lugar da imagem do código; as demais encomendas continuam disponíveis.
- Na portaria você apresenta seu QR (entrega segura) ou seu código. Ao entregar, o guarda registra a entrega.
- Após a entrega, em **Minhas encomendas** você pode **confirmar o recebimento** ou marcar **Não recebi**. Se marcar que não recebeu, a encomenda passa para `disputa` para que administração e portaria a revisem.
- Se você não confirmar nem disputar em 30 dias, a encomenda se autoconfirma. Enquanto estiverem pendentes de confirmação, o aplicativo mostra um lembrete com os dias restantes; você pode fechá-lo com o ✕, mas ele volta a aparecer no próximo carregamento enquanto houver encomendas por confirmar.
- Em uma disputa você vê o resultado, mas não o número nem a assinatura do documento de quem reclamou.

Em **Minhas encomendas** você vê os estados da encomenda e confirma ou disputa a entrega. O registro e os avisos de encomendas continuam usando os canais ativos de sua conta; o reenvio manual do passe de uma encomenda por e-mail vai ao contato guardado, nunca a um endereço livre. O processo completo está em [Encomendas](paquetes-pt).

![Lista Minhas encomendas com status, método de entrega e botões para confirmar o recebimento ou marcar Não recebi.](residente-paquetes-pt.webp)

*Exemplo do app: Lista Minhas encomendas com status, método de entrega e botões para confirmar o recebimento ou marcar Não recebi.*

![Página pública de retirada com o código da encomenda e as instruções para buscar sem entrar.](reclamo-paquete-pt.webp)

*Exemplo do app: Página pública de retirada com o código da encomenda e as instruções para buscar sem entrar.*

## Perfil e códigos

Em **Meu perfil** (`/cuenta`) você atualiza seus dados, celular e e-mail, altera sua senha e ativa a verificação em duas etapas (opcional para morador). O celular (móvel com WhatsApp) e o e-mail são opcionais; se você os registrar, recebe os avisos de encomendas nos canais ativos de sua conta. O e-mail da sua conta não é usado como e-mail do visitante: o do visitante é indicado em cada visita e fica na visita.

O formato dos códigos do condomínio é decidido pela administração: aplica-se a todos os passes de visita e reclamações de encomenda do condomínio, incluindo os que você gera, compartilha ou baixa, e é o mesmo para moradores, guardas e administração. Em `/cuenta` você vê o formato atual sem controle para alterá-lo. Os visores da portaria aceitam tanto código de barras quanto QR.

![Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.](cuenta-pt.webp)

*Exemplo do app: Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.*

## Suporte

Qualquer conta autenticada pode abrir `/soporte` e enviar um relato com capturas ou um vídeo curto. Ver [Suporte](soporte-pt).

![Formulário /soporte para enviar erro, sugestão ou outro relato com anexos e consentimento.](soporte-pt.webp)

*Exemplo do app: Formulário /soporte para enviar erro, sugestão ou outro relato com anexos e consentimento.*

## Torre e rótulos configuráveis

Os rótulos da sua residência, passes e destinos são definidos pela administração em `/admin`. Se o condomínio não usa torre, sua residência exige apenas apartamento e os formulários ocultam a torre; se sua conta conserva uma torre histórica, as telas e passes continuam mostrando-a. O formato do destino nos passes usa os rótulos configurados. Ver [`docs/configuracion-conjunto-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-pt.md).

![Configuração do condomínio em /admin: uso de torre, rótulos de torre e apartamento, fuso horário e canais.](admin-configuracion-pt.webp)

*Exemplo do app: Configuração do condomínio em /admin: uso de torre, rótulos de torre e apartamento, fuso horário e canais.*
