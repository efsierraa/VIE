**Idioma / Language:** [Español](empresa-de-seguridad) | [English](empresa-de-seguridad-en) | Português | [Français](empresa-de-seguridad-fr)

# Empresa de segurança e plataforma

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

Uma instalação do VIE pode atender a várias organizações. A **organização** é quem opera o aplicativo: uma empresa de segurança, uma imobiliária ou a administração de um condomínio. Cada organização tem um ou vários **condomínios**, e cada condomínio é a fronteira de dados.

```mermaid
flowchart TD
  P[Superadministração da plataforma] --> O[Organização]
  O --> C1[Condomínio A]
  O --> C2[Condomínio B]
  C1 --> U1[Contas: admin, guarda, morador, piscina]
  C1 --> D1[Visitas, encomendas, piscina e histórico]
  C2 --> U2[Contas próprias]
  C2 --> D2[Dados próprios]
```

«Empresa de segurança» não é um papel do aplicativo nem uma entidade no modelo: é um tipo de organização. As contas de guarda pertencem ao condomínio, não à empresa.

![Painel /plataforma do superadministrador com organizações, condomínios e busca.](plataforma-pt.webp)

*Exemplo do app: Painel /plataforma do superadministrador com organizações, condomínios e busca.*

## O que a empresa de segurança faz

- Opera a portaria dos condomínios que tem sob sua responsabilidade e cria suas organizações e condomínios pela plataforma.
- Cria o primeiro administrador de cada condomínio por convite e decide a configuração de mensagens da plataforma.
- A administração e o conselho de cada condomínio supervisionam seus próprios dados; a empresa não vê nem modifica dados operacionais pela plataforma.

![Painel /plataforma do superadministrador com organizações, condomínios e busca.](plataforma-pt.webp)

*Exemplo do app: Painel /plataforma do superadministrador com organizações, condomínios e busca.*

![Organização em /plataforma com marca, condomínios, administradores e convites.](plataforma-organizacion-pt.webp)

*Exemplo do app: Organização em /plataforma com marca, condomínios, administradores e convites.*

## Plataforma

A **superadministração da plataforma** entra por `/login` com o código reservado `plataforma` e seu usuário. O 2FA também é obrigatório. Em `/plataforma`:

- Consulta o diretório paginado de organizações no topo de `/plataforma` (25 por página, com `Página X de Y` e salto direto), com busca por nome da organização, nome ou código do condomínio, país ou **usuário exato** de administrador, filtro «Só com pendências», ordenação e atalhos para os painéis globais. Os painéis de **Assinaturas**, **Pagamentos manuais** (solicitações pendentes e históricos) e **Modo developer** também contam com paginação no servidor e busca onde aplicável. Para escolher uma organização ou condomínio em assinaturas CSV ou exportação do assistente, usa um seletor com busca remota limitada que avisa quando há mais correspondências.
- Ao abrir uma organização (`/plataforma/organizaciones/{id}`), renomeia a organização, gerencia sua marca base, cria novos condomínios diretamente nessa organização, consulta seus links de pagamento e administra seus condomínios, administradores locais e **administradores da organização (`org_admin`)** (com código próprio `org-<slug>-<id>`, convite, reenvio e ativação/desativação). Os condomínios têm busca, paginação próprias e formulários recolhíveis para **Editar condomínio** e **Criar administrador**. O primeiro administrador de cada condomínio e cada `org_admin` exigem pelo menos um contato (e-mail ou celular móvel com WhatsApp); a conta nasce pendente, o aplicativo tenta enviar o convite automaticamente e mostra o link manual uma única vez.
- Consulta **Saúde de escala** no cartão recolhível em `/plataforma#salud-escala`, que exibe o backend do limitador de tentativas (Redis ou memória local) e o percentual de uso das sequências `INT4` no PostgreSQL para planejar migrações para `BIGINT`. Detalhes em [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md) e [`docs/runbook-bigint.md`](https://github.com/mapacho314/VIE/blob/main/docs/runbook-bigint.md).
- Escolhe o país do condomínio ao criá-lo ou editá-lo. A lista inicial habilita Colômbia (`CO`), México (`MX`), Estados Unidos (`US`), Canadá (`CA`) e Brasil (`BR`); mudar o país não altera visitas, encomendas, contas, documentos nem histórico já guardados. Detalhes em [`docs/paises-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-pt.md).
- Configura **Integrações de mensagens**: URL pública HTTPS, e-mail SMTP e WhatsApp/Twilio. As credenciais são guardadas cifradas com `VIE_CREDENTIALS_KEY` e nunca são devolvidas completas; é possível testar cada conexão.
- Ativa os interruptores mestres de e-mail e WhatsApp para toda a plataforma.
- Configura o assistente no cartão **Configuração do assistente**: liga ou desliga para toda a plataforma, guarda ou exclui a chave de API do provedor (é guardada cifrada com `VIE_CREDENTIALS_KEY` e nunca é mostrada; se faltar uma chave guardada, usa `VIE_AGENTE_API_KEY`) e fixa seu limite diário global de solicitações (`0` ou vazio = sem limite). O painel mostra se há chave configurada e quantas solicitações vão no dia UTC. Ver [Assistente de suporte](asistente-de-soporte-pt).
- Consulta **Estatísticas web e usuários** no cartão de mesmo nome (`/plataforma#estadisticas-web`): escolhe uma janela móvel em UTC (últimas 24 horas, últimos 7 dias, últimos 30 dias ou últimos 12 meses) e vê páginas vistas públicas por cidade, com o top 10 + «Outras cidades» + linha separada «Sem cidade». Apenas páginas públicas anônimas são contadas, sem guardar IP, rotas com token nem dados pessoais; a cidade é estimada pela base local `VIE_GEOIP_DB` ou cabeçalhos confiáveis de borda. O cartão também mostra um bloco **Estado atual (UTC)** com assinaturas ativas, em carência, vencidas, canceladas, pendentes e isentas; testes ativos, a vencer e vencidos; e usuários registrados, habilitados e inativos, sem nomes nem identificadores; essas métricas de usuários não são publicadas na landing. Os oito blocos de assinaturas e testes com assinatura registrada abrem a tabela de assinaturas filtrada por esse estado efetivo (`?suscripcion_estado=...#suscripciones-config`), com o total real e o filtro ativo; «Isentas» e as contagens de usuários são informativos. No tráfego web, páginas vistas leva à evolução e cidades distintas e com localização à tabela de cidades; média, pico e variação são informativos. No mesmo cartão ativa ou desativa (desligado por padrão) um bloco público na landing que mostra apenas páginas vistas dos últimos 30 dias (UTC) e a quantidade de cidades distintas, sem nomes de cidades. Detalhe técnico em [`docs/estadisticas-web.md`](https://github.com/mapacho314/VIE/blob/main/docs/estadisticas-web.md).
- Habilita **Modo desenvolvedor** somente em contas específicas: ativa ou revoga a permissão nas linhas de administração ou informando usuário e código do condomínio (sem mostrar contatos) e revisa as contas habilitadas. A conta habilitada vê `/developer`, onde escolhe a câmera em **Configurações da câmera** (mesma preferência do navegador que `/guarda`, com retorno automático), captura vídeo, logs e etiqueta do restaurador experimental com IA — `/developer` força o restaurador experimental apenas em memória, sem modificar a preferência compartilhada `vie_restauracion_ia` — e, com sua autorização, salva o vídeo e o JSON no equipamento local e envia a captura para `soporte@vie-app.co`; os metadados da captura guardam a referência e as especificações da câmera usada, o servidor não mantém o vídeo e a captura fica pendente de confirmação sem modificar o dataset curado. A etiqueta da guia pode ser preenchida com o leitor USB ou Bluetooth de códigos de barras em modo teclado e corrigida antes de confirmar; o campo continua editável e a confirmação não é marcada sozinha. A lista de capturas mostra se a ingestão foi marcada manualmente no banco de dados; essa marca não guarda o vídeo no banco nem confirma a etiqueta. No Chrome e Edge, o seletor de pasta não permite escolher diretamente Downloads, Documentos ou Área de Trabalho inteiras (avisa que contêm arquivos do sistema): crie e escolha uma subpasta como Downloads/VIE. Detalhe técnico em [`docs/modo-developer.md`](https://github.com/mapacho314/VIE/blob/main/docs/modo-developer.md).
- Não vê visitas, encomendas, moradores nem piscina dos condomínios.

O primeiro superadministrador é criado por console com `seed_platform.py`. Se perder o telefone e os códigos de backup, a recuperação também é por console (`seed_platform.py --reset-2fa`). Os passos de implantação estão no [README](https://github.com/mapacho314/VIE/blob/main/README.pt.md).

![Organização em /plataforma com marca, condomínios, administradores e convites.](plataforma-organizacion-pt.webp)

*Exemplo do app: Organização em /plataforma com marca, condomínios, administradores e convites.*

![Configuração das integrações da plataforma: URL pública, e-mail SMTP e WhatsApp/Twilio.](plataforma-integraciones-pt.webp)

*Exemplo do app: Configuração das integrações da plataforma: URL pública, e-mail SMTP e WhatsApp/Twilio.*

![Configuração global do assistente: ativo, chave API criptografada e limite diário.](plataforma-asistente-config-pt.webp)

*Exemplo do app: Configuração global do assistente: ativo, chave API criptografada e limite diário.*

![Uso e custos globais do assistente com gasto, restante, projeção, série e orçamento.](plataforma-asistente-uso-pt.webp)

*Exemplo do app: Uso e custos globais do assistente com gasto, restante, projeção, série e orçamento.*

![Estatísticas web e de usuários em /plataforma com estado atual e janela de medição.](plataforma-estadisticas-pt.webp)

*Exemplo do app: Estatísticas web e de usuários em /plataforma com estado atual e janela de medição.*

![Tráfego web do período com visitas de página, cidades de origem e gráfico de evolução.](plataforma-trafico-pt.webp)

*Exemplo do app: Tráfego web do período com visitas de página, cidades de origem e gráfico de evolução.*

![Modo developer em /plataforma para habilitar contas e revisar quem tem a permissão.](plataforma-developer-pt.webp)

*Exemplo do app: Modo developer em /plataforma para habilitar contas e revisar quem tem a permissão.*

![Tela /developer com captura de câmera, leitura da etiqueta, vídeo e envio da captura ao suporte.](developer-pt.webp)

*Exemplo do app: Tela /developer com captura de câmera, leitura da etiqueta, vídeo e envio da captura ao suporte.*

## Marca da organização

Em `/plataforma`, cada organização tem um cartão **Marca da organização** onde a superadministração define seu tema de cor e logo base, com **Pré-visualização** antes de salvar. Essa marca se aplica a todos os condomínios da organização — passados, presentes e futuros — enquanto o condomínio não tiver personalização própria; o `admin` do condomínio só edita o override do seu condomínio em `/admin` e pode voltar a herdar. As mudanças da organização ficam em uma auditoria própria e as do condomínio no controle de edições. O logo é validado e convertido para PNG no servidor; são aceitos PNG, JPG ou WebP estáticos de até 2 MB e 4 MP (máximo 512 px e 256 KB de saída), sem SVG, HTML nem animações. `/login` continua com a marca VIE; `/reclamo/<token>` usa a marca do condomínio.

![Organização em /plataforma com marca, condomínios, administradores e convites.](plataforma-organizacion-pt.webp)

*Exemplo do app: Organização em /plataforma com marca, condomínios, administradores e convites.*

## Isolamento e login

- **Login:** código do condomínio + usuário. O nome de usuário é único por condomínio; o mesmo usuário pode existir em dois condomínios. O navegador lembra o código depois de digitá-lo uma vez.
- **Isolamento:** visitas, encomendas, piscina, contas e histórico são filtrados por condomínio. Um usuário de outro condomínio recebe 404 ou 400, nunca dados alheios.
- **Condomínio inativo:** bloqueia o login e as sessões abertas de seus usuários; os dados ficam intactos.
- **Dados herdados:** ao iniciar, são migrados para «Organização principal / Condomínio principal» com código `principal`. Os códigos de condomínio são únicos sem distinção de maiúsculas.

![Entrada com código do condomínio, usuário, senha e seletor de idioma no cabeçalho.](login-pt.webp)

*Exemplo do app: Entrada com código do condomínio, usuário, senha e seletor de idioma no cabeçalho.*

![Segundo fator: o app pede o código de 6 dígitos do app TOTP.](login-2fa-pt.webp)

*Exemplo do app: Segundo fator: o app pede o código de 6 dígitos do app TOTP.*

![Primeiro acesso da administração: QR e segredo para ativar o segundo fator em um app TOTP.](login-2fa-setup-pt.webp)

*Exemplo do app: Primeiro acesso da administração: QR e segredo para ativar o segundo fator em um app TOTP.*

![Códigos de reserva de uso único exibidos uma única vez ao ativar o segundo fator.](login-2fa-respaldo-pt.webp)

*Exemplo do app: Códigos de reserva de uso único exibidos uma única vez ao ativar o segundo fator.*

## Mensagens e convites

Cada administrador de condomínio decide em `/admin` se seu condomínio usa e-mail e WhatsApp. A plataforma configura as credenciais e os mestres:

- Os **convites** tentam primeiro o e-mail e, se faltar ou falhar, o WhatsApp. Nunca enviam ambos se o primeiro tiver sucesso. Se não houver URL pública HTTPS válida, os links automáticos não são enviados e fica o link manual.
- Os **avisos de encomendas** são enviados quando a encomenda fica `en_porteria`, com lembretes para moradores e uma janela de três dias entre avisos reais: aos moradores com conta pelos contatos de sua conta (e-mail e, se o Twilio WhatsApp estiver ativo e houver celular, WhatsApp) e aos destinatários não cadastrados pelo e-mail opcional informado no registro e, se o WhatsApp estiver ativo, pelo celular da encomenda. O aviso inclui o código de reclamação e as instruções; o morador recebe sempre seu QR assinado (e o Code128 do código curto se o condomínio usa código de barras). O WhatsApp é o canal principal; se ambos os canais estiverem ligados e houver contato, tenta-se os dois.
- Se o canal estiver desligado por condomínio ou mestre, o aviso não é enviado nem registrado; ligado sem credenciais ou modelo fica em modo **seco** em `notification_logs` sem abrir rede. Um erro de SMTP ou Twilio fica isolado e não reverte a encomenda.
- Em produção o WhatsApp exige modelos aprovados pela Meta e um remetente aprovado. O sandbox gratuito só entrega a números ligados ao sandbox.
- Os interruptores por condomínio nascem assim: e-mail ligado (se houver SMTP e mestre) e WhatsApp desligado.

O guia operacional de URL pública, SMTP, Twilio, modelos, custos e diagnóstico está apenas no repositório: [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md) e [`docs/whatsapp-twilio.md`](https://github.com/mapacho314/VIE/blob/main/docs/whatsapp-twilio.md).

![Configuração das integrações da plataforma: URL pública, e-mail SMTP e WhatsApp/Twilio.](plataforma-integraciones-pt.webp)

*Exemplo do app: Configuração das integrações da plataforma: URL pública, e-mail SMTP e WhatsApp/Twilio.*

![Página do convite onde a pessoa convidada define a senha antes do primeiro acesso.](invitacion-pt.webp)

*Exemplo do app: Página do convite onde a pessoa convidada define a senha antes do primeiro acesso.*

## Assinaturas e landing

A landing pública está em `/` e leva ao login atual (`/login`) e à venda (`/suscribirse`). Explica que o código do VIE é livre (MIT), que qualquer pessoa pode copiar, fazer fork, adaptar e auto-hospedar de graça, e que a assinatura do serviço hospedado financia a manutenção e o desenvolvimento contínuo. `/suscripcion` é a gestão do administrador do condomínio e `/condiciones` publica os termos do serviço. Em `/suscribirse`, antes de preencher o formulário, é exibido um aviso direto de dados pessoais com link para `/condiciones#datos`; o mesmo aviso aparece ao confirmar um teste e ao aprovar ou gerenciar uma assinatura com acesso.

As páginas públicas anônimas `/`, `/suscribirse`, `/acerca` e `/condiciones`, e a confirmação de compra `/suscripcion/confirmada`, carregam o Google Tag Manager (`GTM-M8SMKDRH`) para medir visitas e campanhas do Google Ads. A confirmação não mostra dados da conta nem token e só responde com o cookie assinado do retorno de pagamento. O contêiner carrega em modo restrito e não ativa cookies de medição nem de análise até que a pessoa aceite o aviso; ela pode recusar ou mudar a decisão em “Preferências de medição” no rodapé. Não são enviados dados de moradores, visitantes, contas, formulários nem tokens; na confirmação de compra, e só com a medição aceita, é enviada a conversão de compra com o valor pago, a moeda e o número interno da assinatura. O Google recebe o IP, o navegador, a URL e dados técnicos. O app autenticado e as páginas com token não carregam a tag. O detalhe está em `/condiciones#medicion`.

Cada **condomínio** tem sua própria assinatura mensal e seu próprio código para moradores e porteiros. O **plano Organização** permite contratar de 2 até o limite configurável (10 por padrão) em `/suscribirse` —criando uma única conta multi-condomínio `org_admin` com código `org-...`, um só 2FA e seletor rápido— ou comprar condomínios adicionais em `/suscripcion`; se precisar de mais condomínios, escreve para vendas em `mariana.vazquez@vie-app.co` e a superadministração a assina em `/plataforma` com um CSV. O preço inicial é de 50.000 COP/mês por condomínio e cada condomínio admite até 10.000 contas. Condomínios pagos vencidos preservam os dados por 6 meses e depois são purgados automaticamente se não forem renovados (e as contas `org_admin` são purgadas quando 100 % dos condomínios da organização já foram purgados); os existentes sem assinatura registrada e os criados diretamente pela plataforma ficam isentos. Os condomínios novos do CSV da plataforma não são isentos: nascem com uma assinatura pendente.

O **teste gratuito de 30 dias** vem desligado por padrão e é ativado em `/plataforma → Suscripciones`. Com o teste ativo e SMTP configurado, um cadastro público novo cujo e-mail canônico não tenha usado um teste envia um link de confirmação válido por 24 horas; ao confirmá-lo, ficam ativos o primeiro condomínio e sua administração, e os condomínios adicionais do plano Organização ficam pendentes de pagamento e inativos. Sem SMTP ou se o envio falhar, o cadastro não cria conta, organização nem condomínio. O teste admite até 25 contas totais e bloqueia as exportações de dados do condomínio. Ao chegar o dia 30 o acesso é cortado sem carência e a varredura diária apaga os dados operacionais, as contas, o condomínio e a organização do cadastro, as solicitações e os relatórios com anexos locais se não houver pagamento aprovado nem ativação manual antes da limpeza; fica só um registro de elegibilidade com hashes HMAC. Condomínios pagos, em carência, isentos ou legados não são tocados. O pagamento aprovado ou ativado manualmente antes da limpeza converte o condomínio e o mês pago começa em `max(hoy, fin_en)` se restarem dias de teste. Os avisos aparecem no app (`/suscripcion`, `/admin` e estado público) e são enviados por SMTP nos dias de aviso configurados e no último dia. O mesmo e-mail canônico não pode iniciar dois testes, mas pode iniciar um cadastro pago. Backups externos e anexos já publicados em issues do GitHub não são apagados automaticamente; o alcance dessa exceção segue pendente de decisão do mantenedor.

Em **`/plataforma → Assinaturas`**, a superadministração:

- configura o preço mensal em COP, o limite de contas, o máximo de condomínios por organização, os dias de carência e o e-mail de suporte;
- ativa ou desativa o teste gratuito (`prueba_habilitada`) e configura sua duração, limite de contas e dias de aviso;
- consulta o estado e a vigência das assinaturas.

As solicitações de pagamento manual e sua ativação ou descarte ficam em `/plataforma → Pagamentos manuais`; a subseção seguinte descreve esse fluxo.

Desligar o interruptor do teste impede testes novos; os já ativos seguem seu ciclo até `fin_en`. A reversão é aditiva: nenhuma tabela ou dado é apagado ao desativá-lo.

O pagamento automático usa Mercado Pago Assinaturas em COP e um webhook assinado em `/webhooks/mercadopago`. Se o Mercado Pago não estiver configurado ou falhar, a compra mostra `soporte@vie-app.co` e fica registrada para ativação manual. As credenciais do Mercado Pago são carregadas no `.env` local ou nas variáveis da Railway; nunca são salvas no banco nem mostradas no painel. O procedimento técnico e o teste com túnel estão em [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

### Comprar mais condomínios do que o limite

O plano Organização de autoatendimento permite comprar até o limite vigente (10 por padrão), que aparece com seu valor atual na tela. Se uma organização precisar de mais condomínios do que esse limite, deve escrever para vendas em `mariana.vazquez@vie-app.co`. O aviso aparece em `/suscribirse` (plano Organização), em `/suscripcion` (cartão Plano Organização e ao atingir o limite), nos erros de limite, em `/condiciones`, na landing, nesta wiki e nos READMEs. O contato é um link `mailto:` que não depende de SMTP nem do Mercado Pago; o operador pode alterá-lo com `VIE_VENTAS_EMAIL` (padrão `mariana.vazquez@vie-app.co`). A superadministração atende esses casos com o CSV da plataforma; o autoatendimento não muda.

**O que explicar no suporte.** Se uma organização precisar de mais de 10 condomínios, o autoatendimento não basta: a pessoa deve escrever para vendas em `mariana.vazquez@vie-app.co`. Vendas ou superadministração importa o CSV em `/plataforma → Assinaturas por CSV`, envia a cada responsável o link de cobrança do seu condomínio e a pessoa paga com Mercado Pago ou solicita pagamento manual; a superadministração ativa o pagamento em `/plataforma → Pagamentos manuais`. O aviso dentro do app e o limite atingido aparecem assim:

![Aviso de vendas do plano Organização](suscripciones-mas-10-aviso.png)

![Limite de condomínios atingido na gestão da assinatura](suscripciones-tope-alcanzado.png)

### Pagamentos manuais para o suporte

A superadministração entra em `/login` com o código `plataforma` e 2FA. O caminho é `/plataforma → Pagamentos manuais`. O cartão fica sempre visível e reúne o **pagamento manual**, as **solicitações** pendentes e o histórico.

**O que o painel mostra.** O contador de solicitações pendentes; a tabela de solicitações com organização, condomínio e código, administração, preço do plano, data e nota; o histórico de pagamentos manuais com valor, data, quem registrou, vigência e referência ou detalhe; e as solicitações atendidas e descartadas com estado, data, responsável e nota.

**Como ativar um mês.**

1. Abra **Ativar um mês** na solicitação correta e revise organização, condomínio, código, administração e preço.
2. Informe uma referência opcional (`referencia`, máximo de 500 caracteres). Se ficar em branco, usa-se o número da solicitação.
3. Revise o valor recebido em COP. Ele vem preenchido com o preço da assinatura e pode ser diferente do preço global porque a assinatura conserva o preço histórico. Se alterar, o painel avisa e o pagamento fica registrado com o valor informado.
4. Confirme com **Ativar por um mês**. O pagamento manual é registrado, estende-se um mês a partir do fim vigente ou de hoje (no teste gratuito, a partir de `max(hoy, fin_en)`), ativam-se o condomínio e a administração se estavam pendentes, o teste é convertido e a solicitação selecionada é fechada. A lista é recarregada com a nova vigência.

**Como descartar uma solicitação.** Abra **Descartar** na linha correta. **Cancelar** não altera nada. Confirmar o descarte apenas fecha a solicitação: não modifica o acesso, a vigência nem os pagamentos.

**Referência duplicada e erros frequentes.** Uma referência é usada uma vez por pagamento dentro da mesma assinatura. Se já existir, a API não estende outro mês, devolve erro e deixa a solicitação pendente; não diga à pessoa que o pagamento foi aplicado. Outras respostas frequentes: sessão expirada (entre novamente), sem permissão (a conta não é de superadministração), solicitação já atendida ou inexistente (recarregue o painel), valor inválido (deve ser inteiro positivo em COP), referência com mais de 500 caracteres e valor diferente (é aceito e fica registrado). Um condomínio desativado pela plataforma não é reativado por pagamento manual. Uma solicitação pendente não impede a limpeza de um teste gratuito vencido.

Detalhes técnicos e contrato da API em [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Pagamentos manuais em /plataforma com solicitações pendentes, ativação de um mês e histórico.](plataforma-pagos-manuales-pt.webp)

*Exemplo do app: Pagamentos manuais em /plataforma com solicitações pendentes, ativação de um mês e histórico.*

### Assinatura por CSV da plataforma

A superadministração assina vários condomínios de uma **organização existente** em `/plataforma → Assinaturas por CSV` (âncora `#suscripciones-csv`). O cartão fica sempre visível depois de **Pagamentos manuais** e antes da configuração de **Assinaturas**. O CSV não cria a organização nem administrações, não inicia teste gratuito e não altera o limite público de 10 condomínios por padrão, a retenção, o cancelamento nem o Mercado Pago.

**Passos da superadministração.**

1. Entre em `/plataforma` com uma conta `superadmin` e 2FA e escolha a **organização existente**.
2. Baixe o modelo em `GET /plataforma/suscripciones/plantilla.csv`. O cabeçalho exato é `conjunto,codigo,pais,precio,email_pago`.
3. Preencha uma linha por condomínio. O arquivo é UTF-8 (BOM tolerado), separado por vírgulas, de até 1 MB e 1000 linhas.
4. Envie o arquivo e use **Pré-visualização**. Nada é salvo: você vê erros por linha e quais condomínios seriam criados, relatados como duplicados, omitidos ou convertidos.
5. Marque **Converter condomínios isentos em assinatura pendente** (`convertir_exentos`) só se quiser converter em assinatura pendente um condomínio existente que hoje está isento. A tela avisa que ele perde o acesso até o pagamento. Sem a marcação, os isentos são omitidos.
6. Confirme a importação. Se alguma linha tiver erro, nada é criado nem modificado. Reimportar o mesmo CSV é seguro: os condomínios existentes com assinatura são relatados como duplicados sem alterar dados nem girar tokens.
7. Revise a pré-visualização ou o resultado paginado em 25 linhas por página (com filtro rápido de todas, com erro ou prontas) e copie ou baixe a tabela completa `conjunto → enlace`. O botão **Links de cobrança** de cada organização abre um diálogo com busca, filtro por status, paginação no servidor (25 por página) e download do CSV completo em streaming.
8. Se faltar a administração de um condomínio, convide-a depois com o fluxo atual de `/plataforma`; o CSV não cria usuários. Envie a cada responsável o link público do seu condomínio.

![Pré-visualização do CSV de assinaturas](suscripciones-csv-vista-previa.png)

![Resultado com os links de cobrança](suscripciones-csv-resultado.png)

![Diálogo de links de cobrança da organização](suscripciones-csv-enlaces.png)

**Colunas do modelo.**

| Coluna | Obrigatória | O que deve levar |
|---|---|---|
| `conjunto` | sim | Nome do condomínio, de 2 a 120 caracteres; único na organização e no CSV. |
| `codigo` | sim | Código de acesso do condomínio conforme a regra de códigos do VIE; único globalmente e no CSV. |
| `pais` | não | País do condomínio; se faltar, `CO`. |
| `precio` | não | Preço mensal em COP, inteiro positivo; se faltar, o preço global vigente. |
| `email_pago` | não | E-mail do pagador; se faltar, o e-mail de uma administração da organização. Se não houver nenhuma administração com e-mail, a linha é um erro. |

**O que significa cada resultado.**

- **Condomínio novo:** nasce ativo e com uma `Suscripcion` pendente, preço histórico, `payer_email` e seu próprio link de cobrança. O acesso continua bloqueado até o pagamento ou a ativação manual; não é um condomínio isento nem tem teste gratuito.
- **Condomínio duplicado:** é um condomínio existente que já tem `Suscripcion`. Relatado como duplicado, não é modificado e seu token não é girado.
- **Condomínio isento omitido:** é um condomínio existente sem `Suscripcion` (normalmente ativo). É omitido por padrão e não perde acesso.
- **Conversão explícita:** com `convertir_exentos`, esse condomínio isento passa a assinatura pendente e **perde o acesso até pagar ou ativar o pagamento**. O aviso aparece na pré-visualização.
- **Linha com erro:** bloqueia a importação completa até corrigir o arquivo.

**Links, pagamento e ativação.**

Cada condomínio importado recebe um link público `/suscripcion/estado/<checkout_token>` próprio; a página mostra estado, vigência e preço e não mostra dados pessoais sem sessão. O responsável abre o link e paga com Mercado Pago ou solicita pagamento manual; se o condomínio ainda não tiver administração, o link permite solicitar pagamento manual. A superadministração ativa o pagamento em `/plataforma → Pagamentos manuais`: registra o pagamento manual, estende um mês e ativa o condomínio e sua administração se estavam pendentes. Uma solicitação pendente não impede a limpeza de um teste gratuito vencido.

**Erros frequentes.**

- Arquivo com mais de 1 MB ou mais de 1000 linhas, cabeçalho diferente de `conjunto,codigo,pais,precio,email_pago`, codificação diferente de UTF-8 ou linhas sem vírgula.
- Nome de condomínio repetido na organização ou no CSV, código repetido globalmente ou no CSV, código com formato inválido, preço que não é inteiro positivo em COP.
- `email_pago` vazio e organização sem administração com e-mail.
- A importação ultrapassa o limite rígido de 1000 condomínios da organização.
- Sessão expirada ou conta sem permissão de superadministração: entre novamente com a conta correta; a operação não é aplicada.
- Depois de um erro, corrija o arquivo e volte à pré-visualização; a importação não cria nada até que todas as linhas sejam válidas.

A operação é auditada em `EditLog` e está disponível apenas para a superadministração. Remover o cartão ou os endpoints não afeta as assinaturas já criadas; limpar um lote importado é uma operação manual e destrutiva que exige aprovação prévia. O detalhe técnico está em [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Assinatura por CSV em /plataforma: organização, arquivo, prévia e links de cobrança.](plataforma-suscripciones-csv-pt.webp)

*Exemplo do app: Assinatura por CSV em /plataforma: organização, arquivo, prévia e links de cobrança.*

![Página pública de vendas com planos, teste grátis de 30 dias e aviso de dados pessoais.](suscribirse-pt.webp)

*Exemplo do app: Página pública de vendas com planos, teste grátis de 30 dias e aviso de dados pessoais.*

![Gestão da assinatura do condomínio: status, vigência, pagamentos e plano Organização.](suscripcion-pt.webp)

*Exemplo do app: Gestão da assinatura do condomínio: status, vigência, pagamentos e plano Organização.*

![Pagamentos manuais em /plataforma com solicitações pendentes, ativação de um mês e histórico.](plataforma-pagos-manuales-pt.webp)

*Exemplo do app: Pagamentos manuais em /plataforma com solicitações pendentes, ativação de um mês e histórico.*

## Contas da equipe

A empresa e a administração do condomínio criam contas de `guarda`, `piscina` e `admin` por convite ou CSV. Ver [Contas](cuentas-pt). Para a configuração de 2FA e recuperação, ver [Administração](administracion-pt).

![Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.](admin-cuentas-pt.webp)

*Exemplo do app: Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.*
