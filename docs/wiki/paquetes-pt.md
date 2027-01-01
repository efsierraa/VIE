**Idioma / Language:** [Español](paquetes) | [English](paquetes-en) | Português | [Français](paquetes-fr)

# Encomendas

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

Módulo de recebimento, aviso, entrega e confirmação de encomendas. O guarda registra a encomenda com foto, o morador recebe um código de reclamação e confirma a entrega, e a administração supervisiona o histórico e as disputas.

![Tela /guarda/paquetes com o cartão Ler código e a lista de encomendas pendentes na portaria.](guarda-paquetes-pt.webp)

*Exemplo do app: Tela /guarda/paquetes com o cartão Ler código e a lista de encomendas pendentes na portaria.*

## Fluxo

```mermaid
flowchart TD
  A[Chega uma encomenda] --> B[Guarda escaneia a guia ou registra sem guia]
  B --> C[Foto + morador cadastrado]
  B --> D[Destinatário NÃO cadastrado: nome, celular, torre e apto, foto]
  C --> E[Encomenda en_porteria com código de reclamação e código curto]
  D --> E
  E --> F[Aviso por e-mail ou WhatsApp se houver contato e canal ativo]
  F --> G[Guarda entrega: QR, código ou busca com documento]
  G --> H[Encomenda entregue]
  H --> I{Morador confirma ou disputa}
  I -->|Confirma ou passam 30 dias| J[confirmado]
  I -->|Não recebi| K[disputa]
  K -->|Resolvida pela portaria e administração| J
```

![Tela /guarda/paquetes com o cartão Ler código e a lista de encomendas pendentes na portaria.](guarda-paquetes-pt.webp)

*Exemplo do app: Tela /guarda/paquetes com o cartão Ler código e a lista de encomendas pendentes na portaria.*

## Estados

| Estado | Significado | Regras |
|---|---|---|
| `en_porteria` | A encomenda está na portaria e ainda não foi entregue. | Pode ser editada, atribuída ou cancelada. Cancelar um registro errado só se aplica a partir de `en_porteria` e apaga a foto imediatamente. |
| `entregado` | O guarda marcou a entrega. | O morador deve confirmar ou marcar «Não recebi». Se não fizer nenhuma das duas coisas em 30 dias, confirma-se automaticamente. A foto é apagada 30 dias após a entrega. |
| `disputa` | O morador marcou «Não recebi». | Detém o relógio de autoconfirmação. Administração e portaria revisam a evidência e resolvem; ao resolver, volta para `confirmado`. |
| `confirmado` | O morador confirmou o recebimento ou o aplicativo confirmou automaticamente. | Estado final; é purgado aos 12 meses. |
| `cancelado` | Registro errado cancelado na portaria. | É purgado aos 12 meses. |

![Lista Minhas encomendas com status, método de entrega e botões para confirmar o recebimento ou marcar Não recebi.](residente-paquetes-pt.webp)

*Exemplo do app: Lista Minhas encomendas com status, método de entrega e botões para confirmar o recebimento ou marcar Não recebi.*

## Recebimento na portaria

As listas de pendentes, disputas abertas e entregues do dia paginam no servidor: mostram o total de resultados, «Página X de Y» e um salto direto, preservam os filtros e voltam para a seção da lista ao mudar de página.

Em `/guarda/paquetes`, o cartão **Escanear código** permite ler a **Guia da encomenda** com o leitor USB ou a câmera, ou digitar o número da guia. A guia é opcional; se o código ultrapassar 40 caracteres, o cartão avisa e não grava a guia truncada. Com a **Estabilização por rajada** ativa (ativada por padrão em **Configuração de câmera**), cada tentativa da câmera usa uma rajada curta de quadros alinhados para ler códigos e QR. Depois de ler a guia aparecem **Registrar encomenda** e **Entregar encomenda**; **Continuar** fica oculto enquanto essas ações estão visíveis.

1. **Registrar encomenda:** adiciona a foto (no desktop, **Tirar foto** abre a câmera em um diálogo com pré-visualização; no celular usa a câmera nativa; também é possível escolher um arquivo; é comprimida no navegador). No desktop o diálogo pede a câmera escolhida em **Configuração de câmera** e, se não estiver disponível, usa a automática, avisa e conserva a preferência; no celular o seletor nativo não aceita `deviceId`. Atribui ao morador e envia o formulário. A busca de morador usa pelo menos dois caracteres por termos-chave sobre nome, sobrenome, usuário, **torre**, **apartamento** ou destino (`Bloco 4`, `Bloco 4 1005`, `4-1005`, `4.1005` ou o rótulo configurado; `T4 1005` e `T4.1005` continuam aceitos); o rótulo sozinho ou um fragmento dele não lista todos os moradores. Sem guia você também pode registrar a encomenda.
2. **Destinatário não cadastrado:** marque «O destinatário NÃO está cadastrado» e complete nomes e sobrenomes, celular obrigatório (móvel com WhatsApp), e-mail opcional (guardado cifrado e pode ser corrigido durante a hora de edição), torre e apartamento obrigatórios, e foto. Não se pede documento no registro porque quem traz a encomenda é a transportadora. Se você informar o e-mail, o destinatário recebe por SMTP o aviso com o QR assinado e, se o condomínio usa `barras`, também o Code128 do código curto, junto com seus dados e as instruções; o QR de um não cadastrado continua sendo uma alternativa e a entrega exige documento. A encomenda nasce com QR de retirada, Code128 quando o condomínio usa `barras`, e código curto. Na ficha do passe da encomenda, o vigilante vê o estado do e-mail e pode reenviar o aviso somente ao e-mail guardado enquanto a encomenda continuar `en_porteria`; o vigilante vê o endereço só enquanto a encomenda é editável na sua hora de graça.
3. **Celular:** é obrigatório para registrar e editar uma encomenda enquanto ela ficar na portaria; deve ser um móvel com WhatsApp. As encomendas históricas sem celular continuam reclamáveis e podem ser completadas ao editá-las.

![Formulário Registrar encomenda com busca do morador, foto, descrição e guia.](guarda-paquetes-registrar-pt.webp)

*Exemplo do app: Formulário Registrar encomenda com busca do morador, foto, descrição e guia.*

![Registro de encomenda com «O destinatário NÃO está cadastrado»: nomes, celular, e-mail opcional, torre, apartamento e foto.](guarda-paquetes-tercero-pt.webp)

*Exemplo do app: Registro de encomenda com «O destinatário NÃO está cadastrado»: nomes, celular, e-mail opcional, torre, apartamento e foto.*

![Tela /guarda/paquetes com o cartão Ler código e a lista de encomendas pendentes na portaria.](guarda-paquetes-pt.webp)

*Exemplo do app: Tela /guarda/paquetes com o cartão Ler código e a lista de encomendas pendentes na portaria.*

![Passe de retirada de encomenda reemitido do histórico com código, compartilhar e baixar.](admin-pase-paquete-pt.webp)

*Exemplo do app: Passe de retirada de encomenda reemitido do histórico com código, compartilhar e baixar.*

## Recebimento durante uma queda (CSV)

Se o aplicativo não está disponível, a portaria registra cada encomenda recebida em um modelo CSV. A administração a importa quando o serviço volta:

1. **Antes da queda:** baixe o modelo em `/admin/paquetes/csv` (**Baixar modelo CSV**) ou use [`docs/plantilla-paquetes-contingencia.csv`](https://github.com/mapacho314/VIE/blob/main/docs/plantilla-paquetes-contingencia.csv). Imprima-o ou compartilhe-o com a portaria.
2. **Durante a queda:** uma linha por encomenda recebida, em UTF-8 separado por vírgulas, com data e hora de recebimento no fuso horário efetivo do condomínio (`AAAA-MM-DD HH:MM`), destinatário (`residente` ou `tercero`), usuário ou nomes e sobrenomes, torre (se o condomínio a usa) e apartamento, descrição, guia opcional, `recibido_por` e `marca_unica` opcional.
3. **Quando o serviço voltar:** a administração envia o CSV em `/admin/paquetes/csv`, revisa a prévia linha por linha e confirma. Só são criadas as linhas válidas; cada erro é informado com sua linha e motivo.

Regras da importação:

- Os moradores são identificados por `usuario` ou por coincidência exata de nomes, sobrenomes e localização; se não existir ou for ambíguo, a linha é erro. Os terceiros são criados com `tercero=True` e os dados disponíveis.
- As encomendas importadas ficam em `en_porteria`, aparecem no histórico e são entregues com o fluxo normal.
- Enviar de novo o mesmo arquivo não duplica encomendas: a linha é reconhecida por `marca_unica` ou por um hash de seu conteúdo, e uma guia de uma encomenda que continua na portaria também é reconhecida como duplicada; uma guia de uma encomenda entregue, cancelada ou histórica pode ser reutilizada.
- O CSV só importa recebimentos (`estado` vazio ou `en_porteria`). As linhas com `entregado`, `devuelto` ou `cancelado` são rejeitadas: a entrega ou o cancelamento é completado na portaria com o fluxo normal.
- A data e hora de recebimento não pode ser futura; toleram-se 5 minutos de margem para relógios desajustados.
- As encomendas importadas **não enviam avisos nem lembretes** automáticos.
- O arquivo admite até 1 MB e 1000 linhas; um arquivo maior ou vazio é rejeitado por completo. A importação fica no controle de edições com usuário, contagens e referência do arquivo.

Guia completo em [`docs/contingencia-paquetes-csv-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv-pt.md).

![Tela de importação de encomendas recebidas durante uma queda com download da planilha e envio do CSV.](admin-paquetes-csv-pt.webp)

*Exemplo do app: Tela de importação de encomendas recebidas durante uma queda com download da planilha e envio do CSV.*

![Prévia do CSV de encomendas com linhas para criar, duplicadas e rejeitadas antes de confirmar.](admin-paquetes-csv-vista-pt.webp)

*Exemplo do app: Prévia do CSV de encomendas com linhas para criar, duplicadas e rejeitadas antes de confirmar.*

## Avisos e lembretes

- O texto do aviso, o HTML, as instruções e o resumo de WhatsApp são redigidos no idioma salvo na conta do morador; se a conta não tiver preferência, usam o idioma ativo da requisição e, em varreduras sem navegador ou para terceiros sem conta, o espanhol.
- Quando uma encomenda fica `en_porteria`, o aplicativo envia um aviso imediato; a um morador com conta também envia lembretes enquanto continuar pendente, com uma janela de três dias entre avisos reais.
- Um **morador com conta** recebe o aviso se sua conta tiver e-mail ou celular móvel com WhatsApp e o canal estiver ativo; o aviso inclui as instruções e sempre seu QR assinado (e também o Code128 do código curto se o condomínio usa código de barras). O QR assinado do morador é enviado apenas aos contatos de sua conta, nunca a um endereço informado pelo guarda.
- Um **destinatário não cadastrado** recebe o aviso no e-mail opcional informado no registro se o canal de e-mail estiver ativo e, se o Twilio WhatsApp estiver ativo, no celular da encomenda. As mensagens de encomenda de terceiros não usam o contato do guarda.
- Se e-mail e WhatsApp estiverem ligados e houver ambos os contatos, tentam-se os dois canais; o WhatsApp é o principal e uma falha não bloqueia o outro. Sem o Twilio WhatsApp ativo não há envio automático por WhatsApp; o botão manual de WhatsApp continua disponível como alternativa.
- Com o Twilio ativo aplica-se a mesma lógica de destinatário e conteúdo. Em produção, o modelo aprovado leva a URL pública assinada de reclamação na variável de resumo quando há URL pública configurada; no sandbox pode incluir a imagem.
- O aviso inclui total de encomendas, códigos curtos, guias e descrições; nunca a foto. O guarda vê o estado ou motivo do aviso: **programado**, **desativado**, **não configurado** ou **sem contato**. **Programado** significa enfileirado em segundo plano, não entrega confirmada.
- Se o canal estiver desligado por condomínio ou mestre, nada é enviado nem registrado. Se estiver ligado sem credenciais ou modelo, fica em modo **seco** em `notification_logs` sem abrir rede. Um erro de SMTP ou Twilio fica isolado e não reverte a encomenda.
- Não se envia aviso por entrega, confirmação ou disputa.
- As tentativas automáticas ficam em `notification_logs` com estado `enviado`, `error` ou `seco` e uma chave única por encomenda, canal e data local do condomínio (seu fuso horário efetivo) para evitar avisos repetidos no mesmo dia.
- **Reenviar por e-mail:** a ficha do passe da encomenda (portaria para não cadastrados, administração no histórico) mostra o estado do e-mail e permite reenviá-lo enquanto a encomenda estiver `en_porteria` e o estado for `programado`. O servidor envia somente ao contato guardado — o e-mail do destinatário não cadastrado ou o e-mail da conta do morador — e não aceita um endereço livre na solicitação. O morador dono também pode reenviar para seu e-mail de conta; o vigilante não gera nem reenvia o QR de uma encomenda de morador e só pode reenviar por e-mail uma encomenda de não cadastrado durante sua hora de edição. O reenvio manual não cria um `notification_logs` novo e não tem nova tentativa automática. **Compartilhar por WhatsApp** na ficha abre o menu do sistema; não é um envio do servidor.
- Os reenvios compartilham limites em memória do processo: 10 envios a cada 10 minutos por rota e IP, 20 a cada 10 minutos por conta, 120 a cada 10 minutos por condomínio, no máximo 3 reenvios por hora por encomenda e espera de 60 segundos entre reenvios da mesma encomenda. Se um limite é excedido, responde `429` com `Retry-After`. Os cupos não são compartilhados entre instâncias e reiniciam ao reiniciar o processo; escalar para várias instâncias exige um armazenamento compartilhado.

![Página pública de retirada com o código da encomenda e as instruções para buscar sem entrar.](reclamo-paquete-pt.webp)

*Exemplo do app: Página pública de retirada com o código da encomenda e as instruções para buscar sem entrar.*

## Entrega

Na portaria o morador mostra seu QR ou código de barras, ou o guarda busca a encomenda.

- **URL pública de reclamação:** `/reclamo/<token>` (e sua imagem) mostra o código e as instruções sem iniciar sessão. É equivalente ao QR: só serve enquanto a encomenda estiver na portaria, não mostra nome, documento, e-mail, celular nem foto, e não é indexada nem armazenada em cache.
- Em **Código de entrega**, o leitor USB lê códigos de barras e a câmera lê QR e códigos de barras. **Ver foto** mostra a foto da encomenda antes de entregar.
- **Buscar encomenda:** por código curto (busca principal), nome do destinatário, torre e apartamento, número de guia, celular ou descrição. Cada resultado mostra código, nome, destino e demais dados.
- **Marcar como entregue:** registra a entrega e o método. Se a encomenda não aparecer, já foi entregue ou o código não for válido, o visor fecha e o erro fica visível; apenas um 5xx mantém a câmera aberta para tentar de novo.
- **Entregar encomenda pela guia:** busca a encomenda e deixa o foco em **Marcar como entregue** ou no documento se o destinatário não estiver cadastrado. Se a guia não existe ou a encomenda já foi entregue, mostra o erro no mesmo cartão e oferece **Registrar esta encomenda** com a guia carregada.

### Métodos de entrega e responsabilidade

| Método | Quando | Efeito em uma disputa |
|---|---|---|
| `qr` | Foi escaneado o QR assinado de uma encomenda de **morador cadastrado**. | **Entrega segura**: exonera o vigilante e fica registro permanente no controle de edições. |
| `codigo` | O código curto foi digitado ou a encomenda foi localizada pelo número de guia. | Alternativa: não prova que o morador apresentou seu QR; não exonera. |
| `busqueda` | Não cadastrado localizado por código, nome, destino, guia, celular ou descrição, ou com seu QR ou código de barras de reclamação. | Alternativa: exige documento do destinatário; não exonera. |
| `NULL` | Entregas anteriores ao registro do método. | Sem método registrado; sem exoneração documentada. |

- O QR assinado de um morador cadastrado **conserva a confirmação simples**. Qualquer outra via abre o diálogo **Entrega sem QR** (ou **Entrega com QR de não cadastrado**): **Não aceito** recebe o foco inicial, Escape ou clique fora cancela sem enviar, e somente **Aceito a entrega** registra o método alternativo.
- Um token alterado ou de outra encomenda responde 400 e não entrega. Uma encomenda entregue ou cancelada é rejeitada pelo seu estado. O QR leva marca de tempo de emissão assinada com margem de 5 minutos; não vence por antiguidade enquanto a encomenda continuar na portaria.
- O QR de um não cadastrado é aceito, mas a entrega fica como `busqueda` e exige documento.
- O código de barras de reclamação é uma alternativa válida, mas não leva a assinatura do morador e não exonera o vigilante.

![Diálogo Entrega sem QR que pede confirmação explícita quando a entrega não usa o QR assinado do morador.](guarda-entrega-dialogo-pt.webp)

*Exemplo do app: Diálogo Entrega sem QR que pede confirmação explícita quando a entrega não usa o QR assinado do morador.*

![Resultado da busca de uma encomenda para entrega: foto, destinatário, destino e botão Marcar entregue.](guarda-paquetes-entrega-pt.webp)

*Exemplo do app: Resultado da busca de uma encomenda para entrega: foto, destinatário, destino e botão Marcar entregue.*

![Diálogo Entrega sem QR que pede confirmação explícita quando a entrega não usa o QR assinado do morador.](guarda-entrega-dialogo-pt.webp)

*Exemplo do app: Diálogo Entrega sem QR que pede confirmação explícita quando a entrega não usa o QR assinado do morador.*

## Destinatário não cadastrado e disputas

Ao reclamar uma encomenda de não cadastrado, a pessoa apresenta seu QR e seu documento de identidade. O guarda confere o nome com o documento, recebe-a por seu código se o tipo tiver leitor (PDF417 da cédula colombiana ou QR da cédula digital ou de estrangeiro como assinatura) ou digita o número como alternativa; sem código legível a foto de suporte é obrigatória. A entrega é registrada como `busqueda` e não exonera.

- **Atribuição:** a administração recebe o alerta de encomendas sem morador no dashboard, registra o morador em **Nova conta** e toca em **Atribuir a morador**. A encomenda ganha dono e o morador a vê em seu aplicativo. Também se pode atribuir uma encomenda depois de entregue.
- **Disputas abertas:** as de qualquer data aparecem em **Disputas abertas** de `/guarda/paquetes` e na central **Disputas** da administração (`/admin/disputas`), com o painel resumo em `/admin`. A resolução é em duas partes: portaria (vigilante ou administração) e morador confirmam separadamente e só se fecha quando ambos aceitam; cada confirmação fica no controle de edições. Vigilante e administração podem **conferir de novo** o documento com a evidência guardada; cada tentativa fica em `package_document_checks` com quem, quando, formato e se coincidiu. Guia em [`docs/centro-disputas-admin-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/centro-disputas-admin-pt.md).
- A foto de suporte do documento não tem conferência automática por código: ela é revisada por uma pessoa de guarda ou administração. O morador vê o resultado da disputa sem número nem assinatura do documento.

![Registro de encomenda com «O destinatário NÃO está cadastrado»: nomes, celular, e-mail opcional, torre, apartamento e foto.](guarda-paquetes-tercero-pt.webp)

*Exemplo do app: Registro de encomenda com «O destinatário NÃO está cadastrado»: nomes, celular, e-mail opcional, torre, apartamento e foto.*

![Lista de disputas abertas na portaria com a evidência da encomenda e a ação para resolver.](guarda-disputas-pt.webp)

*Exemplo do app: Lista de disputas abertas na portaria com a evidência da encomenda e a ação para resolver.*

![Central de disputas /admin/disputas com filtros e cartões de casos abertos e resolvidos.](admin-disputas-pt.webp)

*Exemplo do app: Central de disputas /admin/disputas com filtros e cartões de casos abertos e resolvidos.*

![Detalhe de uma disputa com dados da entrega, evidência do documento, foto, histórico e confirmação da portaria.](admin-disputa-caso-pt.webp)

*Exemplo do app: Detalhe de uma disputa com dados da entrega, evidência do documento, foto, histórico e confirmação da portaria.*

## Confirmação e retenção

- Em `/residente`, **Minhas encomendas** permite confirmar o recebimento ou marcar **Não recebi**. Enquanto houver entregues sem confirmar, um lembrete mostra os dias restantes; o ✕ o fecha apenas no carregamento atual.
- A administração vê os **entregues sem confirmar** no dashboard e em `/admin/historial?tipo=paquetes&estado=entregado`, com «há N dias sem confirmar (auto aos 30)», e exporta esse filtro para Excel.
- As fotos de encomendas entregues são apagadas 30 dias após a entrega; as de encomendas pendentes são conservadas até serem entregues. Os registros `entregado`, `confirmado` ou `cancelado` são purgados aos 12 meses.

Os formulários, buscas, passes e exportação usam os rótulos configurados para torre e apartamento. Se o condomínio não usa torre, os formulários de encomendas ocultam o campo de torre e o destino é capturado apenas com apartamento; as encomendas históricas conservam e mostram sua torre quando existe. Ver [`docs/configuracion-conjunto-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-pt.md).

Detalhes técnicos: [`docs/paquetes-confirmacion-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/paquetes-confirmacion-pt.md), [`docs/entrega-qr-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/entrega-qr-pt.md), [`docs/documentos-identidad-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/documentos-identidad-pt.md) e [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Lista Minhas encomendas com status, método de entrega e botões para confirmar o recebimento ou marcar Não recebi.](residente-paquetes-pt.webp)

*Exemplo do app: Lista Minhas encomendas com status, método de entrega e botões para confirmar o recebimento ou marcar Não recebi.*
