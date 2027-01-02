**Idioma / Language:** [Español](guarda) | [English](guarda-en) | Português | [Français](guarda-fr)

# Guarda

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

A conta de guarda trabalha na portaria de um condomínio. Tem duas telas principais: `/guarda` para visitas e `/guarda/paquetes` para encomendas. A conta do papel `piscina` usa `/piscina` (ver [Piscina](piscina-pt)).

## Portaria: visitas

- **Escanear passe:** em `/guarda` escolha o modo **Entrada** ou **Saída**, escaneie o código com o leitor USB (padrão) ou com a câmera, ou digite o código curto de 6 caracteres. O servidor registra a entrada ou a saída.
- **Leitor USB:** funciona com leitores que emulam teclado. A leitura é processada mesmo quando o foco não está no campo. Se a câmera estiver aberta, ela para ao receber a leitura.
- **Câmera:** lê QR e códigos de barras. Segue a câmera escolhida em **Configuração de câmera**; se a salva não estiver disponível, usa a automática e avisa. Se o servidor rejeitar o código (4xx), a câmera fecha e o erro fica visível; se falhar a rede ou houver um 5xx, você pode tentar de novo com a câmera aberta. Com a **Estabilização por rajada** ativa (ativada por padrão em **Configuração de câmera**), cada tentativa usa uma rajada curta de quadros alinhados para ler QR e códigos de barras.
- **Entrada manual:** registra quem não traz passe. Pede nomes e sobrenomes separados, assunto, **ao menos um contato válido** (celular móvel com WhatsApp ou e-mail), papel do visitante e, se houver, identificação. O e-mail é opcional se houver móvel com WhatsApp; o celular é opcional se houver e-mail. Se o documento não tiver código legível, a foto de suporte é obrigatória e a evidência documental da entrada manual é preservada. Se você informar um e-mail e o canal de e-mail estiver ativo, o passe por e-mail é enfileirado ao registrar a entrada.
- **Visitas ativas:** consulta quem está dentro e vigente, com busca e paginação. A lista mostra o total de resultados, «Página X de Y» e salto direto, preserva o texto buscado e volta para a sua seção ao mudar de página.
- **Passe de visita e reenvio:** a ficha do passe mostra a imagem PNG com código, destino e validade (sem PII), o código curto e o estado do e-mail (`programado`, enfileirado em segundo plano e não entrega confirmada; `desactivado`; `sin_configurar`; `sin_contacto`; ou `limitado` ao criar por cupo). **Baixar imagem** baixa o PNG autenticado; **Compartilhar passe** abre o menu de compartilhamento do navegador; **Copiar código** copia o código curto; **Reenviar por e-mail** envia o passe somente ao e-mail guardado enquanto o estado for `programado`. O vigilante não vê o endereço de uma visita criada por morador: vê se existe e-mail e o estado do aviso, e pode reenviar sem vê-lo. Na sua própria entrada manual editável dentro da hora de graça, sim vê e corrige o e-mail.
- **Editar entrada manual:** você pode corrigir suas próprias entradas manuais enquanto estiverem `pendiente` vigentes ou `dentro`, durante os primeiros 60 minutos, incluindo o celular e o e-mail do visitante. Deve permanecer ao menos um contato válido. Uma visita manual com saída registrada, cancelada ou `pendiente` vencida fica congelada. O controle de edições registra «e-mail atualizado» ou «e-mail excluído» sem o valor.
- **Fechamento automático:** se ninguém marcar a saída, a visita `dentro` passa para `finalizada` quando o passe vence e fica com a observação «salida automática».

Os detalhes do passe, os estados e os papéis do visitante estão em [Visitas](visitas-pt).

![Tela /guarda para ler passes de visita com leitor USB ou câmera, escolher Entrada ou Saída e ver visitas ativas.](guarda-visitas-pt.webp)

*Exemplo do app: Tela /guarda para ler passes de visita com leitor USB ou câmera, escolher Entrada ou Saída e ver visitas ativas.*

![Resultado da leitura de um passe: o app confirma a entrada do visitante e o destino.](guarda-visita-resultado-pt.webp)

*Exemplo do app: Resultado da leitura de um passe: o app confirma a entrada do visitante e o destino.*

![Cartão do passe de visita na portaria com código, status do e-mail e ações para compartilhar, reenviar ou baixar.](guarda-pase-pt.webp)

*Exemplo do app: Cartão do passe de visita na portaria com código, status do e-mail e ações para compartilhar, reenviar ou baixar.*

![Formulário de entrada manual na portaria com dados do visitante, contato, papel, destino e documento.](guarda-ingreso-manual-pt.webp)

*Exemplo do app: Formulário de entrada manual na portaria com dados do visitante, contato, papel, destino e documento.*

![Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.](documento-campo-pt.webp)

*Exemplo do app: Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.*

![Diálogo de Configuração da câmera para escolher câmera, estabilização por rajada e restauração com IA.](configuracion-camara-pt.webp)

*Exemplo do app: Diálogo de Configuração da câmera para escolher câmera, estabilização por rajada e restauração com IA.*

![Lista de visitas ativas com total de resultados, Página X de Y e salto direto para a página.](guarda-paginacion-pt.webp)

*Exemplo do app: Lista de visitas ativas com total de resultados, Página X de Y e salto direto para a página.*

## Portaria: encomendas

- **Escanear código:** o cartão inicial tem o seletor **Guia da encomenda** ou **Código de entrega**. Em **Guia da encomenda**, a leitura deixa visíveis **Registrar encomenda** e **Entregar encomenda**; o botão **Continuar** só aparece quando é preciso avançar. Uma guia com mais de 40 caracteres é rejeitada.
- **Registrar encomenda:** adicione a foto e atribua ao morador buscando por nome, sobrenome, usuário, torre, apartamento ou destino (`Bloco 4`, `Bloco 4 1005`, `4-1005` ou `4.1005` com o rótulo configurado; `T4 1005` e `T4.1005` continuam aceitos), com pelo menos dois caracteres. Sem guia você também pode registrar a encomenda.
- **Aviso ao morador:** ao registrar uma encomenda de um morador com conta, o aviso é enviado conforme os contatos de sua conta e o canal ativo. O guarda vê se a conta tem e-mail (sem o endereço) e que o morador pode atualizá-lo em **Meu perfil**. O QR assinado do morador só é emitido para os contatos de sua conta, nunca para um endereço digitado pelo guarda; o aviso inclui esse QR e, se o condomínio usa código de barras, o Code128 do código curto.
- **Destinatário não cadastrado:** marque «O destinatário NÃO está cadastrado», digite nomes e sobrenomes, celular obrigatório (móvel com WhatsApp), e-mail opcional (guardado cifrado e pode ser corrigido durante a hora de edição), torre e apartamento, e tire a foto. Não se pede documento no registro. Se você informar um e-mail, o destinatário recebe por SMTP o aviso com o QR assinado e, se o condomínio usa `barras`, também o Code128 do código curto, junto com seus dados e as instruções. A encomenda nasce com QR de retirada, Code128 quando o condomínio usa `barras`, e código curto. O QR de um não cadastrado continua sendo uma alternativa e a entrega exige documento.
- **Estado do aviso:** após registrar uma encomenda, o guarda vê o estado ou motivo do aviso: **programado**, **desativado**, **não configurado** ou **sem contato**. **Programado** significa enfileirado em segundo plano, não entrega confirmada. Na ficha do passe de uma encomenda de não cadastrado, o guarda vê o estado do e-mail e pode **Reenviar por e-mail** somente durante sua hora de graça e enquanto estiver `programado`; o envio vai somente ao e-mail guardado e não aceita outro endereço. **Compartilhar por WhatsApp** nessa ficha abre o menu do sistema; não é um envio do servidor. As mensagens de encomenda de terceiros não usam o contato do guarda. O guarda vê o endereço do destinatário não cadastrado somente enquanto a encomenda é editável na sua hora de graça; depois vê que existe e-mail sem o endereço.
- **Entregar encomenda:** escaneie o QR ou o código de reclamação em **Código de entrega**, ou busque a encomenda por código curto, nome, torre e apartamento, guia, celular ou descrição. **Ver foto** mostra a imagem antes de entregar; toque em **Marcar como entregue**.
- **Entrega segura:** somente o QR assinado de uma encomenda de morador cadastrado é registrado como `qr` e exoneraria o vigilante em uma disputa. As demais vias abrem o diálogo **Entrega sem QR** e pedem confirmação explícita; «Não aceito» é a opção inicial.
- **Disputas abertas:** aparecem as de qualquer data. Você pode conferir de novo o documento de quem reclamou uma encomenda de não cadastrado com a evidência guardada.
- **Pendentes e entregues:** as listas do dia incluem as encomendas na portaria e as entregues. As listas de pendentes, disputas abertas e entregues do dia paginam com total, «Página X de Y», salto direto e retorno para a sua seção. O índice «Seções desta página» aparece depois do cartão **Escanear código** e leva a **Pendentes de entrega**, **Disputas abertas** e **Entregues hoje**. Aparece na mesma barra branca com botões verde suave que o índice do Histórico da administração.

Os detalhes do passe, os estados e os papéis do visitante estão em [Visitas](visitas-pt). Os limites de reenvio por e-mail e o alcance dos canais estão em [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

O fluxo completo, os estados e os métodos de entrega estão em [Encomendas](paquetes-pt). A captura de documentos está em [Documentos de identidade](documentos-de-identidad-pt).

![Tela /guarda/paquetes com o cartão Ler código, o índice de seções e a lista de encomendas pendentes na portaria.](guarda-paquetes-pt.webp)

*Exemplo do app: Tela /guarda/paquetes com o cartão Ler código, o índice de seções e a lista de encomendas pendentes na portaria.*

![Formulário Registrar encomenda com busca do morador, foto, descrição e guia.](guarda-paquetes-registrar-pt.webp)

*Exemplo do app: Formulário Registrar encomenda com busca do morador, foto, descrição e guia.*

![Registro de encomenda com «O destinatário NÃO está cadastrado»: nomes, celular, e-mail opcional, torre, apartamento e foto.](guarda-paquetes-tercero-pt.webp)

*Exemplo do app: Registro de encomenda com «O destinatário NÃO está cadastrado»: nomes, celular, e-mail opcional, torre, apartamento e foto.*

![Resultado da busca de uma encomenda para entrega: foto, destinatário, destino e botão Marcar entregue.](guarda-paquetes-entrega-pt.webp)

*Exemplo do app: Resultado da busca de uma encomenda para entrega: foto, destinatário, destino e botão Marcar entregue.*

![Diálogo Entrega sem QR que pede confirmação explícita quando a entrega não usa o QR assinado do morador.](guarda-entrega-dialogo-pt.webp)

*Exemplo do app: Diálogo Entrega sem QR que pede confirmação explícita quando a entrega não usa o QR assinado do morador.*

![Lista de disputas abertas na portaria com a evidência da encomenda e a ação para resolver.](guarda-disputas-pt.webp)

*Exemplo do app: Lista de disputas abertas na portaria com a evidência da encomenda e a ação para resolver.*

## Perfil e apoio

- Em **Meu perfil** (`/cuenta`) estão seus dados, contatos, alteração de senha e verificação em duas etapas (opcional para guarda).
- O formato dos códigos do condomínio é escolhido apenas pela administração e se aplica a todos os papéis; o guarda vê sempre o formato efetivo e pode escanear qualquer um dos dois.
- Para relatar um erro do aplicativo, use [Suporte](soporte-pt). Se o aplicativo falhar, registre cada encomenda recebida no modelo CSV de contingência e entregue-o à administração quando o serviço voltar. O modelo e as instruções estão em [`docs/contingencia-paquetes-csv-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv-pt.md) e o resumo do fluxo em [Encomendas](paquetes-pt#recebimento-durante-uma-queda-csv). Não marque encomendas como entregues ou devolvidas no CSV: anote o recebimento e complete a entrega ou o cancelamento na portaria quando o aplicativo voltar.

![Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.](cuenta-pt.webp)

*Exemplo do app: Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.*

## Configuração de torre e rótulos

Os formulários e tabelas da portaria usam os rótulos configurados pela administração para torre e apartamento. Se o condomínio não usa torre, o campo de torre não aparece nos formulários nem nos filtros; os registros históricos que conservam torre continuam mostrando-a em tabelas, passes e resultados. Ao digitar um destino ou buscar um morador, você pode usar o rótulo configurado, a torre, o apartamento ou seus termos-chave (por exemplo `Bloco 4`, `Bloco 4 1005`, `4-1005` ou `1005`); o rótulo sozinho ou um fragmento dele não lista todos os moradores e os formatos legados `T4 1005` e `T4.1005` continuam aceitos. Ver [`docs/configuracion-conjunto-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-pt.md).

![Configuração do condomínio em /admin: uso de torre, rótulos de torre e apartamento, fuso horário e canais.](admin-configuracion-pt.webp)

*Exemplo do app: Configuração do condomínio em /admin: uso de torre, rótulos de torre e apartamento, fuso horário e canais.*
