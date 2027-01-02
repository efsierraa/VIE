**Idioma / Language:** [Español](administracion) | [English](administracion-en) | Português | [Français](administracion-fr)

# Administração

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

A conta de administração pertence a um condomínio e entra por `/login` com o código do condomínio e seu usuário. Se sua organização gerencia vários condomínios, também existe o papel **administrador da organização (`org_admin`)**: entra por `/login` com o código da organização (`org-<slug>-<id>`), usa um único segundo fator TOTP e alterna entre os condomínios ativos da organização pelo seletor no cabeçalho sem sair da sessão nem acessar `/plataforma`. Se você trocar de condomínio em outra aba, o aplicativo avisa antes de salvar alterações em uma aba desatualizada; se a organização não tiver condomínios ativos, você ainda pode acessar `/cuenta` e `/soporte`. Detalhes técnicos em [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md). A explicação completa do modo multi-condomínio está em [Modo multi-condomínio](multi-conjunto-pt). O segundo fator TOTP é obrigatório: sem o código de 6 dígitos não se entra em `/admin`.

![Painel /admin com disputas abertas, métricas do dia, acesso ao assistente e cartão de encomendas por CSV.](admin-inicio-pt.webp)

*Exemplo do app: Painel /admin com disputas abertas, métricas do dia, acesso ao assistente e cartão de encomendas por CSV.*

## Primeiro acesso e 2FA

1. Digite usuário e senha.
2. Se for sua primeira vez, o aplicativo mostra **Ative seu segundo fator** com um QR e um segredo manual.
3. Adicione a conta no Google Authenticator, Authy, 1Password, Bitwarden ou outro aplicativo TOTP e digite o código de 6 dígitos.
4. Guarde os 8 códigos de backup; eles são mostrados uma única vez e cada um serve uma única vez.

No uso diário você digita o código atual (ou um backup). São 5 tentativas a cada 5 minutos; na sexta o aplicativo responde `429`. Administração e plataforma não podem desativar o 2FA; guarda e morador o usam de forma opcional. O guia completo e a recuperação estão em [`docs/2fa-admin-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/2fa-admin-pt.md).

![Entrada com código do condomínio, usuário, senha e seletor de idioma no cabeçalho.](login-pt.webp)

*Exemplo do app: Entrada com código do condomínio, usuário, senha e seletor de idioma no cabeçalho.*

![Segundo fator: o app pede o código de 6 dígitos do app TOTP.](login-2fa-pt.webp)

*Exemplo do app: Segundo fator: o app pede o código de 6 dígitos do app TOTP.*

![Primeiro acesso da administração: QR e segredo para ativar o segundo fator em um app TOTP.](login-2fa-setup-pt.webp)

*Exemplo do app: Primeiro acesso da administração: QR e segredo para ativar o segundo fator em um app TOTP.*

![Códigos de reserva de uso único exibidos uma única vez ao ativar o segundo fator.](login-2fa-respaldo-pt.webp)

*Exemplo do app: Códigos de reserva de uso único exibidos uma única vez ao ativar o segundo fator.*

## Início

`/admin` mostra as métricas do dia, os avisos de **encomendas sem morador** e **entregues sem confirmar**, e os interruptores de canais do condomínio:

- **Avisos e convites por e-mail**: ligado por padrão quando o mestre e o SMTP estão configurados. Também habilita o envio automático do passe de visita por e-mail e os reenvios manuais de passes de visita e de encomenda ao contato guardado.
- **Lembretes por WhatsApp (Twilio)**: desligado por padrão. O passe de visita não usa modelo Twilio: **Compartilhar por WhatsApp** abre o menu do sistema e não depende deste interruptor.
- **Configuração do condomínio:** define se o condomínio usa torre e como se chamam os campos de torre e apartamento, e o fuso horário do condomínio; ver as seções seguintes.

Os interruptores ficam desabilitados se faltar a configuração ou o mestre global da plataforma estiver desligado. Cada mudança fica no controle de edições.

![Painel /admin com disputas abertas, métricas do dia, acesso ao assistente e cartão de encomendas por CSV.](admin-inicio-pt.webp)

*Exemplo do app: Painel /admin com disputas abertas, métricas do dia, acesso ao assistente e cartão de encomendas por CSV.*

## Configuração de torre e rótulos

Em `/admin` → **Configuração do condomínio** a administração decide se o condomínio usa torre e como se chamam os campos de torre e apartamento (por exemplo **Bloco** e **Departamento**; máximo de 40 caracteres, apenas letras e espaços). A mudança se aplica a formulários, tabelas, filtros, passes, alertas, mensagens e exportação, e fica no controle de edições. Não muda os valores guardados de registros históricos. Os campos «Rótulo para torre» e «Rótulo para apartamento» ficam empilhados em largura total no celular (até 560 px) e compartilham duas colunas alinhadas a partir de 561 px, com controles de 44 px até 700 px e foco visível.

Se o condomínio não usa torre, o campo desaparece de formulários, filtros e validações; um morador é guardado apenas com apartamento. Os registros existentes conservam sua torre e as telas continuam mostrando-a quando existe. A importação CSV mantém as colunas `torre` e `apartamento`: com a torre desativada, `torre` deve existir mas pode ir vazia. O guia completo está em [`docs/configuracion-conjunto-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-pt.md) e sua versão em inglês em [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md).

![Configuração do condomínio em /admin: uso de torre, rótulos de torre e apartamento, fuso horário e canais.](admin-configuracion-pt.webp)

*Exemplo do app: Configuração do condomínio em /admin: uso de torre, rótulos de torre e apartamento, fuso horário e canais.*

## Marca visual do condomínio

Em `/admin` → **Marca do condomínio**, a administração personaliza o tema de cor e o logo do condomínio. O cartão mostra uma **Pré-visualização** do cabeçalho com o tema e o logo escolhidos antes de salvar; o arquivo é validado no navegador e novamente no servidor. São aceitos PNG, JPG ou WebP estáticos de até 2 MB e 4 MP; o aplicativo os converte para PNG de no máximo 512 px por lado e 256 KB, remove metadados e recusa SVG, HTML e animações.

Os temas disponíveis são predefinições curadas (Verde VIE, Azul corporativo, Petróleo e Vinho) e respeitam a CSP sem estilos inline. Se o condomínio não definir tema nem logo, herda a marca base da organização; ao remover o logo ou escolher a opção de herdar, volta à base. Um `admin` só pode alterar a marca do próprio condomínio; `guarda`, `residente` e `piscina` não têm acesso, e a superadministração edita a base da Organização em `/plataforma`. Cada mudança fica no controle de edições do condomínio. O logo é servido versionado e com `nosniff`; `/reclamo/<token>` aplica a marca do condomínio resolvido pelo token. `/login`, o manifest e os ícones PWA mantêm a marca VIE.

![Marca do condomínio com tema de cor, logo, prévia e opção de herdar a marca da organização.](admin-marca-pt.webp)

*Exemplo do app: Marca do condomínio com tema de cor, logo, prévia e opção de herdar a marca da organização.*

## Fuso horário do condomínio

Em `/admin` → **Configuração do condomínio**, a administração do condomínio escolhe o fuso horário IANA com que o edifício opera. A opção **Conforme o país** (valor vazio) herda o fuso do perfil do país: `America/Bogota` na Colômbia, `America/Mexico_City` no México, `America/New_York` nos Estados Unidos, `America/Toronto` no Canadá e `America/Sao_Paulo` no Brasil. Também é possível escolher outro fuso curado do país (por exemplo `America/Cancun` no México, `America/Los_Angeles` nos Estados Unidos, `America/Vancouver` no Canadá ou `America/Manaus` e `America/Cuiaba` no Brasil). Cada opção mostra o rótulo localizado e o identificador IANA visível; se o registro conservar um fuso histórico fora da lista, ele aparece como opção personalizada selecionada. Abaixo do seletor indica-se o fuso efetivo e sua origem («conforme o país» ou «personalizado») e atualiza-se ao mudar a opção.

O fuso efetivo é usado nas datas e horas mostradas, no «hoje» das telas, nos limites de dia do histórico e das métricas, nas exportações, nos lembretes de encomendas e na validação, vista prévia e formato de datas do CSV de contingência. As marcas salvas continuam em UTC: mudar o fuso não altera os instantes existentes nem vencimentos, códigos QR ou tokens. O limite diário do assistente de suporte (#212) continua global em UTC e não é reiniciado pelo fuso do condomínio.

A mudança é salva com o mesmo botão **Salvar configuração** e fica no controle de edições. Apenas o papel `admin` do condomínio pode alterá-la; a superadministração, os porteiros, os moradores e a piscina não. Um fuso fora do catálogo do país é recusado com `400`. Detalhes técnicos, catálogo e migração em [`docs/paises-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-pt.md).

![Configuração do condomínio em /admin: uso de torre, rótulos de torre e apartamento, fuso horário e canais.](admin-configuracion-pt.webp)

*Exemplo do app: Configuração do condomínio em /admin: uso de torre, rótulos de torre e apartamento, fuso horário e canais.*

## Contas

Em `/admin/cuentas` você cria e administra as contas do seu condomínio: `admin`, `guarda`, `residente` e `piscina`.

- **Nova conta:** é criada inativa com pelo menos um contato (e-mail ou celular móvel com WhatsApp). O aplicativo tenta enviar o convite por e-mail e, se não conseguir, por WhatsApp; sempre mostra o link manual com **Copiar link**, **Abrir WhatsApp** e **Abrir e-mail**.
- **Convite:** dura 72 horas, serve uma única vez e é invalidado ao reenviá-lo ou gerar um novo. Enquanto está pendente não se pode atribuir senha nem ativar manualmente. O convidado define sua senha (8 a 72 caracteres; acentos e emojis contam como vários) em `/invitacion/<token>` e depois entra com o código do condomínio.
- **Idioma dos avisos e convites:** um aviso ou convite é redigido no idioma salvo na conta do destinatário; sem preferência, usa o idioma ativo da requisição e, por padrão, o espanhol. O seletor do cabeçalho salva a preferência na conta com sessão iniciada.
- **Reenviar convite / Novo convite:** gera um link novo e invalida o anterior. Desativar a conta revoga o link pendente.
- **Importar usuários a partir de CSV:** cria contas ativas com a coluna `clave`; revise o formato no [README](https://github.com/mapacho314/VIE/blob/main/README.pt.md#importar-usuários-por-csv).
- **Ativar, desativar, atribuir senha e reiniciar 2FA:** é feito na mesma lista de contas. O reinício do 2FA exige um motivo e fica registrado.

Detalhes em [Contas](cuentas-pt).

![Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.](admin-cuentas-pt.webp)

*Exemplo do app: Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.*

![Lista de contas do condomínio com papel, status, convite e ações de administração.](admin-cuentas-lista-pt.webp)

*Exemplo do app: Lista de contas do condomínio com papel, status, convite e ações de administração.*

## Encomendas recebidas durante uma queda (CSV)

Se o aplicativo não estava disponível, a portaria registra as encomendas em um modelo CSV e a administração as importa quando o serviço voltar:

1. Em `/admin/paquetes/csv` baixe o modelo (**Baixar modelo CSV**), ou use [`docs/plantilla-paquetes-contingencia.csv`](https://github.com/mapacho314/VIE/blob/main/docs/plantilla-paquetes-contingencia.csv). O link também está no cartão **Encomendas recebidas durante uma queda (CSV)** de `/admin`.
2. Quando o serviço voltar, envie o CSV, toque em **Revisar CSV** e revise a prévia: linhas a criar, duplicadas e rejeitadas com motivo por linha. Nada é criado até **Confirmar importação**.
3. As encomendas importadas ficam em `en_porteria`, aparecem no histórico e são entregues com o fluxo normal. Não enviam avisos nem lembretes automáticos.
4. A importação fica no **Controle de edições** com seu usuário, a data, as contagens de criadas, duplicadas e rejeitadas, e o nome e hash do arquivo; não guarda o conteúdo das linhas.

Limites: 1 MB, 1000 linhas, UTF-8 separado por vírgulas. Enviar de novo o mesmo arquivo não duplica encomendas (marca única, hash de linha ou guia de uma encomenda que continua na portaria; uma guia de uma encomenda entregue ou histórica pode ser reutilizada). As linhas com estado `entregado`, `devuelto` ou `cancelado` são rejeitadas: a entrega ou o cancelamento é completado na portaria com o fluxo normal. Guia completo em [`docs/contingencia-paquetes-csv-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv-pt.md).

![Tela de importação de encomendas recebidas durante uma queda com download da planilha e envio do CSV.](admin-paquetes-csv-pt.webp)

*Exemplo do app: Tela de importação de encomendas recebidas durante uma queda com download da planilha e envio do CSV.*

![Prévia do CSV de encomendas com linhas para criar, duplicadas e rejeitadas antes de confirmar.](admin-paquetes-csv-vista-pt.webp)

*Exemplo do app: Prévia do CSV de encomendas com linhas para criar, duplicadas e rejeitadas antes de confirmar.*

## Histórico e supervisão

**Listas longas e paginação:** as listas de **Histórico** (Entradas, Encomendas, Piscina e Controle de edições), **Contas**, **Disputas**, **Uso e custos do assistente** e **Relatos de suporte** mostram o total de resultados (em Contas, Disputas e Relatos de suporte, o contador próprio da tela, sem duplicá-lo), «Página X de Y» e um salto direto para a página; ao mudar de página os filtros são preservados e a visualização volta para a seção dessa lista, não para o início. Um número de página fora do intervalo é ajustado para a última página válida. Em `/admin/historial` e `/guarda/paquetes`, um índice superior («Seções desta página») leva às seções visíveis da página; no Histórico aparecem apenas as seções que o filtro mantém visíveis, e o link de Controle de edições desce direto para essa seção. O índice e os links para as seções de **Uso e custos do assistente** usam a mesma barra branca com botões verde suave das seções da Plataforma.

- Em `/admin/historial` você pode ativar uma, duas ou as três seções —**Entradas**, **Encomendas** e **Piscina**— com as pastilhas do filtro; por padrão, Entradas e Encomendas ficam ativas, e a seleção é preservada ao filtrar, paginar e exportar. Também pode filtrar por tipo, data, estado, texto ou torre (quando o condomínio usa torre) e exportar as linhas visíveis para Excel com **Exportar para Excel**. O estado se aplica somente ao seu domínio (visitas ou encomendas): quando oculta uma seção ativa, um aviso explica e permite removê-lo sem perder a seleção; **Piscina** não tem estado. O filtro de estados de visitas inclui o estado efetivo `vencida` para uma visita `pendiente` cujo passe venceu; a exportação conserva a torre histórica de cada registro quando existe.
- **Foto de suporte do documento:** em `/admin/historial`, o campo de identificação usa a mesma captura de câmera da portaria (diálogo com pré-visualização no desktop, câmera nativa no celular e escolha de arquivo). No desktop o diálogo pede a câmera escolhida em **Configuração de câmera** (o diálogo existe em `/guarda`, `/guarda/paquetes`, `/admin/historial` pelo menu flutuante e `/developer`; em `/soporte` fica em um botão em linha ao lado dos controles de foto, e essa tela não tem menu flutuante nem assistente; `/admin/soporte` não tem configuração de câmera; a preferência é compartilhada neste navegador) e, se não estiver disponível, usa a automática com aviso e conserva a preferência; no celular o seletor nativo não aceita `deviceId`.

- **Reemitir passes:** para visitas em estado `pendiente` ou `dentro` e encomendas em `en_porteria`, o cartão permite reemitir ou mostrar o código (QR ou código de barras conforme o formato do condomínio), compartilhá-lo por WhatsApp, baixá-lo e reenviá-lo por e-mail ao contato guardado. O reenvio por e-mail não aceita um endereço diferente do guardado e mostra o estado do aviso (`programado`, `desactivado`, `sin_configurar`, `sin_contacto` ou, ao criar uma visita, `limitado`); **programado** é enfileirado em segundo plano, não entrega confirmada.
- **E-mail do visitante:** a administração o vê em tabelas e fichas e pode reenviar o passe ao e-mail guardado, mas não altera o e-mail de uma visita criada por morador: só o dono o faz. Em entradas manuais valem as regras de edição da administração. O controle de edições registra «e-mail atualizado» ou «e-mail excluído» sem guardar o endereço. O vigilante não vê o endereço de visitas criadas por moradores.
- **Atribuir encomendas:** você pode atribuir uma encomenda a um morador mesmo depois de entregue. As encomendas de não cadastrados aparecem como alerta até serem atribuídas.
- **Controle de edições:** mostra o que mudou, quem e quando, incluindo as edições da portaria, as mudanças de formato de código, os reinícios de 2FA e as resoluções de disputa.
- **Editar entrada manual e encomenda de não cadastrado:** do histórico você pode corrigir dados com as mesmas conferências de identidade, incluindo o celular e o e-mail do visitante da entrada manual; uma visita que já saiu, foi cancelada ou está `pendiente` vencida não é editada.
- **Reenvio de passes e limites:** os reenvios de visita e encomenda compartilham limites em memória da instância (10 envios a cada 10 minutos por rota e IP, 20 a cada 10 minutos por conta, 120 a cada 10 minutos por condomínio, 3 envios por hora por visita contando o automático e 3 reenvios por hora por encomenda, com espera de 60 segundos). Ao superar o limite de um reenvio responde `429` com `Retry-After`; os cupos não são compartilhados entre instâncias e reiniciam ao reiniciar o processo.
- **Conferência de documentos em disputas:** administração e portaria podem analisar de novo o documento com a evidência guardada; cada tentativa fica no histórico append-only.
- **Piscina:** a administração vê as linhas da piscina com pessoa, tipo, vínculo, destino, entrada, saída e duração, e as exporta para Excel.

Os estados e regras de cada módulo estão em [Visitas](visitas-pt), [Encomendas](paquetes-pt) e [Piscina](piscina-pt).

![Histórico da administração com índice de seções, seletor de Entradas, Encomendas e Piscina com as três seções ativas, filtros e exportação para Excel.](admin-historial-pt.webp)

*Exemplo do app: Histórico da administração com índice de seções, seletor de Entradas, Encomendas e Piscina com as três seções ativas, filtros e exportação para Excel.*

![Passe reemitido do histórico de administração com código, link de WhatsApp, download e reenvio por e-mail.](admin-pase-pt.webp)

*Exemplo do app: Passe reemitido do histórico de administração com código, link de WhatsApp, download e reenvio por e-mail.*

![Passe de retirada de encomenda reemitido do histórico com código, compartilhar e baixar.](admin-pase-paquete-pt.webp)

*Exemplo do app: Passe de retirada de encomenda reemitido do histórico com código, compartilhar e baixar.*

![Seção Piscina do histórico com pessoa, tipo, vínculo, destino, entrada, saída e duração.](admin-historial-piscina-pt.webp)

*Exemplo do app: Seção Piscina do histórico com pessoa, tipo, vínculo, destino, entrada, saída e duração.*

![Rodapé da lista de entradas com total de resultados, Página X de Y e salto direto para a página.](admin-historial-paginacion-pt.webp)

*Exemplo do app: Rodapé da lista de entradas com total de resultados, Página X de Y e salto direto para a página.*

## Central de disputas

O painel **Disputas abertas** de `/admin` mostra o total de disputas abertas, quantas aguardam a portaria e quantas aguardam o morador, os três casos mais antigos e o acesso a `/admin/disputas`. Quando não há disputas abertas mostra o estado positivo com um link às resolvidas recentes. O menu flutuante inclui **Disputas** com um contador acessível enquanto houver casos abertos.

Em `/admin/disputas` a administração do condomínio filtra por estado (abertas, portaria pendente, aguardando morador e resolvidas de 7, 30 ou 90 dias), texto (referência, destinatário, morador, guia ou descrição), torre, apartamento, data de entrega e ordem. Cada cartão mostra a referência, o destino, o destinatário, o estado das duas partes, a antiguidade desde a entrega (rotulada **Entregue…**), o método de entrega com a isenção e a evidência disponível. **Abrir caso** mostra o detalhe com os dados da entrega, o documento de quem reclamou e sua conferência, a miniatura da foto do pacote (ampliável no visualizador e substituída pelo estado vazio ou apagado se a foto falhar), o histórico de alterações e a ação **Confirmar lado portaria**.

A disputa continua em duas partes: a administração só confirma o lado da portaria e o morador confirma pelo app; se a portaria já confirmou não há botão para resolver pelo morador. Cada confirmação fica no controle de edições. Só entra o papel `admin` do condomínio e casos de outro condomínio respondem `404`. Guia completo em [`docs/centro-disputas-admin-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/centro-disputas-admin-pt.md) e capturas em [`docs/qa/disputas-admin-281/`](https://github.com/mapacho314/VIE/blob/main/docs/qa/disputas-admin-281/README.md), e da miniatura da foto em [`docs/qa/disputas-preview-287/`](https://github.com/mapacho314/VIE/blob/main/docs/qa/disputas-preview-287/README.md).

![Central de disputas /admin/disputas com filtros e cartões de casos abertos e resolvidos.](admin-disputas-pt.webp)

*Exemplo do app: Central de disputas /admin/disputas com filtros e cartões de casos abertos e resolvidos.*

![Detalhe de uma disputa com dados da entrega, evidência do documento, foto, histórico e confirmação da portaria.](admin-disputa-caso-pt.webp)

*Exemplo do app: Detalhe de uma disputa com dados da entrega, evidência do documento, foto, histórico e confirmação da portaria.*

## Assinatura do serviço hospedado

O código do VIE é livre (MIT) e pode ser copiado, forkado, adaptado e auto-hospedado de graça. A instância oficial em `vie-app.co` é sustentada por uma assinatura mensal **paga** por condomínio: preço inicial de 50.000 COP/mês, até 10.000 contas e 5 dias de carência após o fim do período pago. O **plano Organização** permite contratar de 2 até o limite configurável (10 por padrão) em `/suscribirse` —com código de acesso `org-...`, uma única conta `org_admin`, um só 2FA e seletor rápido para operar todos os condomínios ativos— ou comprar condomínios adicionais em `/suscripcion`; se precisar de mais condomínios, escreve para vendas em `mariana.vazquez@vie-app.co` e a superadministração a assina em `/plataforma` com um CSV. A assinatura paga o serviço hospedado, a manutenção e o desenvolvimento contínuo; não compra o código.

O **teste gratuito de 30 dias** vem desligado por padrão e é ativado pela superadministração em `/plataforma → Suscripciones`. Com o teste ativo e SMTP configurado, um cadastro público novo cujo e-mail canônico não tenha usado um teste guarda uma solicitação cifrada por 24 horas e envia um link de confirmação; ao confirmá-lo, ficam ativos o primeiro condomínio e sua conta de administração, e os condomínios adicionais do plano Organização ficam pendentes de pagamento e inativos. Sem SMTP ou se o envio falhar, o cadastro mostra um erro e não cria conta, organização nem condomínio. O teste admite até **25 contas totais** no condomínio e não permite exportar dados do condomínio. Os avisos de vencimento aparecem no app e são enviados por SMTP nos dias de aviso configurados (5 por padrão) e no último dia.

A administração do condomínio entra em **`/suscripcion`** pelo menu ou pelo link **Assinatura** do cabeçalho. Ali vê:

- o estado do plano (incluindo o teste), o preço e a data de vigência;
- durante o teste, os dias restantes e o aviso de vencimento;
- quantas contas o condomínio usa frente ao limite;
- o histórico de pagamentos aprovados, com provedor e referência;
- os botões para pagar ou tentar novamente com Mercado Pago, solicitar pagamento manual e cancelar a renovação automática;
- o formulário do **plano Organização** (com campo numérico de quantidade, até 50 linhas interativas por vez) para comprar um ou mais condomínios adicionais enquanto o limite não for atingido; ao atingi-lo, mostra o aviso de vendas com link `mailto:` para `mariana.vazquez@vie-app.co` e o limite aparece com seu valor vigente. Quando a organização tem mais de um condomínio, a lista inclui busca, filtro por status e paginação no servidor;
- um aviso de dados pessoais com link para `/condiciones#datos` quando a assinatura tem acesso (ativa, cancelada no fim, em carência ou em teste).

Estados visíveis: **pagamento pendente** (a conta ainda não é ativada), **em teste gratuito**, **teste vencido**, **ativa**, **em carência**, **vencida**, **cancelada** e **cancelada até o fim do período**. No teste, o acesso é cortado exatamente ao chegar `fin_en`, sem carência; a varredura diária (ao iniciar e a cada 24 h) apaga até ~24 h depois os dados operacionais, as contas, o condomínio e a organização do cadastro, as solicitações e os relatórios com anexos locais se não houver pagamento aprovado nem ativação manual antes da limpeza; fica só um registro de elegibilidade com hashes HMAC. Condomínios pagos, em carência, isentos ou legados não são tocados; os pagos vencidos preservam os dados por 6 meses e são reativados ao confirmar o pagamento antes disso. Se o pagamento for aprovado ou ativado manualmente antes da limpeza, o condomínio converte e o mês pago começa em `max(hoy, fin_en)` se ainda restarem dias de teste. Pagamento recusado não abre carência durante o teste e solicitação manual pendente não impede a baixa; se houver um preapproval pendente no dia 30, ele é cancelado antes de apagar e, se não for possível cancelar, a baixa é adiada para a próxima varredura. O app avisa em `/suscripcion`, `/admin` e no estado público; não há e-mails automáticos de teste nem verificação de e-mail nesta entrega. Se a conta já foi apagada, não há dados para reativar: a pessoa deve iniciar um cadastro pago. O mesmo e-mail canônico pode pagar, mas não iniciar um segundo teste. Backups externos e anexos já publicados em issues do GitHub não são apagados automaticamente; o alcance dessa exceção segue pendente de decisão do mantenedor. Cancelar interrompe a próxima renovação e mantém o acesso até o fim do período já pago, sem reembolsos automáticos.

Se o Mercado Pago não estiver disponível ou falhar, o e-mail de suporte (`soporte@vie-app.co` por padrão) é mostrado e o pagamento manual pode ser solicitado. A superadministração ativa ou estende o plano em `/plataforma`, ativa ou desativa o teste e ajusta sua duração, cupo e dias de aviso, e pode desativar os pagamentos online em `/plataforma → Suscripciones`; o pagamento manual continua disponível. A página pública de acompanhamento sem sessão mostra apenas o estado, a vigência e a referência manual; organização, condomínio, conta e preço aparecem ao entrar como administração. O detalhe técnico, as variáveis e o teste com túnel estão em [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Gestão da assinatura do condomínio: status, vigência, pagamentos e plano Organização.](suscripcion-pt.webp)

*Exemplo do app: Gestão da assinatura do condomínio: status, vigência, pagamentos e plano Organização.*

![Página pública de vendas com planos, teste grátis de 30 dias e aviso de dados pessoais.](suscribirse-pt.webp)

*Exemplo do app: Página pública de vendas com planos, teste grátis de 30 dias e aviso de dados pessoais.*

![Pagamentos manuais em /plataforma com solicitações pendentes, ativação de um mês e histórico.](plataforma-pagos-manuales-pt.webp)

*Exemplo do app: Pagamentos manuais em /plataforma com solicitações pendentes, ativação de um mês e histórico.*

![Assinatura por CSV em /plataforma: organização, arquivo, prévia e links de cobrança.](plataforma-suscripciones-csv-pt.webp)

*Exemplo do app: Assinatura por CSV em /plataforma: organização, arquivo, prévia e links de cobrança.*

## Suporte e perfil

- Em `/admin/soporte` você vê os relatos do condomínio e pode tentar de novo os que ficaram `pendiente` ou `error`.
- O botão flutuante inclui **Assistente de suporte**, que responde dúvidas de uso com a wiki do VIE e leva a `/soporte` quando não cobre a pergunta. A chave do provedor é configurada em `/plataforma` ou, para o seu conjunto, em `/admin/asistente`; fica salva cifrada e nunca é mostrada. Ver [Assistente de suporte](asistente-de-soporte-pt).
- Em `/cuenta` (**Meu perfil**) você atualiza seus dados e contatos, altera sua senha, gerencia seu 2FA e, apenas como administração, escolhe o formato dos códigos gerados do condomínio: **código de barras** (padrão) ou **QR**. A escolha fica salva no condomínio e afeta todos os passes e reclamações do condomínio, incluindo os que moradores, guardas e administração criam, reemitem, compartilham ou baixam; os demais papéis veem o formato atual sem controle. Ver [Visitas](visitas-pt) e [Encomendas](paquetes-pt).

![Tela /admin/soporte com os relatos do condomínio e a ação para tentar publicá-los novamente.](admin-soporte-pt.webp)

*Exemplo do app: Tela /admin/soporte com os relatos do condomínio e a ação para tentar publicá-los novamente.*

![Painel Uso e custos do assistente do condomínio com resumo, série diária, usuários e chave própria.](admin-asistente-pt.webp)

*Exemplo do app: Painel Uso e custos do assistente do condomínio com resumo, série diária, usuários e chave própria.*

![Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.](cuenta-pt.webp)

*Exemplo do app: Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.*

![Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.](asistente-dialogo-pt.webp)

*Exemplo do app: Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.*
