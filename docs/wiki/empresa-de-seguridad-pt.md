**Idioma / Language:** [Español](empresa-de-seguridad) | [English](empresa-de-seguridad-en) | Português | [Français](empresa-de-seguridad-fr)

# Empresa de segurança e plataforma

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

## O que a empresa de segurança faz

- Opera a portaria dos condomínios que tem sob sua responsabilidade e cria suas organizações e condomínios pela plataforma.
- Cria o primeiro administrador de cada condomínio por convite e decide a configuração de mensagens da plataforma.
- A administração e o conselho de cada condomínio supervisionam seus próprios dados; a empresa não vê nem modifica dados operacionais pela plataforma.

## Plataforma

A **superadministração da plataforma** entra por `/login` com o código reservado `plataforma` e seu usuário. O 2FA também é obrigatório. Em `/plataforma`:

- Cria e renomeia organizações, cria condomínios e cria o primeiro administrador de cada condomínio com pelo menos um contato (e-mail ou celular móvel com WhatsApp). A conta nasce pendente e o aplicativo tenta enviar o convite automaticamente; também mostra o link manual uma única vez.
- Escolhe o país do condomínio ao criá-lo ou editá-lo. A lista inicial habilita Colômbia (`CO`), México (`MX`), Estados Unidos (`US`), Canadá (`CA`) e Brasil (`BR`); mudar o país não altera visitas, encomendas, contas, documentos nem histórico já guardados. Detalhes em [`docs/paises-pt.md`](https://github.com/efsierraa/VIE/blob/main/docs/paises-pt.md).
- Configura **Integrações de mensagens**: URL pública HTTPS, e-mail SMTP e WhatsApp/Twilio. As credenciais são guardadas cifradas com `VIE_CREDENTIALS_KEY` e nunca são devolvidas completas; é possível testar cada conexão.
- Ativa os interruptores mestres de e-mail e WhatsApp para toda a plataforma.
- Configura o assistente no cartão **Configuração do assistente**: liga ou desliga para toda a plataforma, guarda ou exclui a chave de API do provedor (é guardada cifrada com `VIE_CREDENTIALS_KEY` e nunca é mostrada; se faltar uma chave guardada, usa `VIE_AGENTE_API_KEY`) e fixa seu limite diário global de solicitações (`0` ou vazio = sem limite). O painel mostra se há chave configurada e quantas solicitações vão no dia UTC. Ver [Assistente de suporte](asistente-de-soporte-pt).
- Não vê visitas, encomendas, moradores nem piscina dos condomínios.

O primeiro superadministrador é criado por console com `seed_platform.py`. Se perder o telefone e os códigos de backup, a recuperação também é por console (`seed_platform.py --reset-2fa`). Os passos de implantação estão no [README](https://github.com/efsierraa/VIE/blob/main/README.pt.md).

## Marca da organização

Em `/plataforma`, cada organização tem um cartão **Marca da organização** onde a superadministração define seu tema de cor e logo base, com **Pré-visualização** antes de salvar. Essa marca se aplica a todos os condomínios da organização — passados, presentes e futuros — enquanto o condomínio não tiver personalização própria; o `admin` do condomínio só edita o override do seu condomínio em `/admin` e pode voltar a herdar. As mudanças da organização ficam em uma auditoria própria e as do condomínio no controle de edições. O logo é validado e convertido para PNG no servidor; são aceitos PNG, JPG ou WebP estáticos de até 2 MB e 4 MP (máximo 512 px e 256 KB de saída), sem SVG, HTML nem animações. `/login` continua com a marca VIE; `/reclamo/<token>` usa a marca do condomínio.

## Isolamento e login

- **Login:** código do condomínio + usuário. O nome de usuário é único por condomínio; o mesmo usuário pode existir em dois condomínios. O navegador lembra o código depois de digitá-lo uma vez.
- **Isolamento:** visitas, encomendas, piscina, contas e histórico são filtrados por condomínio. Um usuário de outro condomínio recebe 404 ou 400, nunca dados alheios.
- **Condomínio inativo:** bloqueia o login e as sessões abertas de seus usuários; os dados ficam intactos.
- **Dados herdados:** ao iniciar, são migrados para «Organização principal / Condomínio principal» com código `principal`. Os códigos de condomínio são únicos sem distinção de maiúsculas.

## Mensagens e convites

Cada administrador de condomínio decide em `/admin` se seu condomínio usa e-mail e WhatsApp. A plataforma configura as credenciais e os mestres:

- Os **convites** tentam primeiro o e-mail e, se faltar ou falhar, o WhatsApp. Nunca enviam ambos se o primeiro tiver sucesso. Se não houver URL pública HTTPS válida, os links automáticos não são enviados e fica o link manual.
- Os **avisos de encomendas** são enviados quando a encomenda fica `en_porteria`, com lembretes para moradores e uma janela de três dias entre avisos reais: aos moradores com conta pelos contatos de sua conta (e-mail e, se o Twilio WhatsApp estiver ativo e houver celular, WhatsApp) e aos destinatários não cadastrados pelo e-mail opcional informado no registro e, se o WhatsApp estiver ativo, pelo celular da encomenda. O aviso inclui o código de reclamação e as instruções; o morador recebe sempre seu QR assinado (e o Code128 do código curto se o condomínio usa código de barras). O WhatsApp é o canal principal; se ambos os canais estiverem ligados e houver contato, tenta-se os dois.
- Se o canal estiver desligado por condomínio ou mestre, o aviso não é enviado nem registrado; ligado sem credenciais ou modelo fica em modo **seco** em `notification_logs` sem abrir rede. Um erro de SMTP ou Twilio fica isolado e não reverte a encomenda.
- Em produção o WhatsApp exige modelos aprovados pela Meta e um remetente aprovado. O sandbox gratuito só entrega a números ligados ao sandbox.
- Os interruptores por condomínio nascem assim: e-mail ligado (se houver SMTP e mestre) e WhatsApp desligado.

O guia operacional de URL pública, SMTP, Twilio, modelos, custos e diagnóstico está apenas no repositório: [`docs/integraciones.md`](https://github.com/efsierraa/VIE/blob/main/docs/integraciones.md) e [`docs/whatsapp-twilio.md`](https://github.com/efsierraa/VIE/blob/main/docs/whatsapp-twilio.md).

## Assinaturas e landing

A landing pública está em `/` e leva ao login atual (`/login`) e à venda (`/suscribirse`). Explica que o código do VIE é livre (MIT), que qualquer pessoa pode copiar, fazer fork, adaptar e auto-hospedar de graça, e que a assinatura do serviço hospedado financia a manutenção e o desenvolvimento contínuo. `/suscripcion` é a gestão do administrador do condomínio e `/condiciones` publica os termos do serviço.

Cada **condomínio** tem sua própria assinatura mensal e sua própria conta de administração. O **plano Organização** permite que uma organização com mais de um condomínio compre condomínios adicionais em `/suscripcion` até o limite configurável (10 por padrão). O preço inicial é de 50.000 COP/mês por condomínio e cada condomínio admite até 10.000 contas. Condomínios pagos vencidos preservam os dados por 6 meses e depois são purgados automaticamente se não forem renovados; os existentes sem assinatura registrada e os criados diretamente pela plataforma ficam isentos.

O **teste gratuito de 30 dias** vem desligado por padrão e é ativado em `/plataforma → Suscripciones`. Com o teste ativo e SMTP configurado, um cadastro público novo cujo e-mail canônico não tenha usado um teste envia um link de confirmação válido por 24 horas; ao confirmá-lo, ficam ativos o primeiro condomínio e sua administração, e os condomínios adicionais do plano Organização ficam pendentes de pagamento e inativos. Sem SMTP ou se o envio falhar, o cadastro não cria conta, organização nem condomínio. O teste admite até 25 contas totais e bloqueia as exportações de dados do condomínio. Ao chegar o dia 30 o acesso é cortado sem carência e a varredura diária apaga os dados operacionais, as contas, o condomínio e a organização do cadastro, as solicitações e os relatórios com anexos locais se não houver pagamento aprovado nem ativação manual antes da limpeza; fica só um registro de elegibilidade com hashes HMAC. Condomínios pagos, em carência, isentos ou legados não são tocados. O pagamento aprovado ou ativado manualmente antes da limpeza converte o condomínio e o mês pago começa em `max(hoy, fin_en)` se restarem dias de teste. Os avisos aparecem no app (`/suscripcion`, `/admin` e estado público) e são enviados por SMTP nos dias de aviso configurados e no último dia. O mesmo e-mail canônico não pode iniciar dois testes, mas pode iniciar um cadastro pago. Backups externos e anexos já publicados em issues do GitHub não são apagados automaticamente; o alcance dessa exceção segue pendente de decisão do mantenedor.

Em **`/plataforma → Assinaturas`**, a superadministração:

- configura o preço mensal em COP, o limite de contas, o máximo de condomínios por organização, os dias de carência e o e-mail de suporte;
- ativa ou desativa o teste gratuito (`prueba_habilitada`) e configura sua duração, limite de contas e dias de aviso;
- consulta o estado e a vigência das assinaturas.

As solicitações de pagamento manual e sua ativação ou descarte ficam em `/plataforma → Pagamentos manuais`; a subseção seguinte descreve esse fluxo.

Desligar o interruptor do teste impede testes novos; os já ativos seguem seu ciclo até `fin_en`. A reversão é aditiva: nenhuma tabela ou dado é apagado ao desativá-lo.

O pagamento automático usa Mercado Pago Assinaturas em COP e um webhook assinado em `/webhooks/mercadopago`. Se o Mercado Pago não estiver configurado ou falhar, a compra mostra `soporte@vie-app.co` e fica registrada para ativação manual. As credenciais do Mercado Pago são carregadas no `.env` local ou nas variáveis da Railway; nunca são salvas no banco nem mostradas no painel. O procedimento técnico e o teste com túnel estão em [`docs/suscripciones.md`](https://github.com/efsierraa/VIE/blob/main/docs/suscripciones.md).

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

Detalhes técnicos e contrato da API em [`docs/suscripciones.md`](https://github.com/efsierraa/VIE/blob/main/docs/suscripciones.md).

## Contas da equipe

A empresa e a administração do condomínio criam contas de `guarda`, `piscina` e `admin` por convite ou CSV. Ver [Contas](cuentas-pt). Para a configuração de 2FA e recuperação, ver [Administração](administracion-pt).
