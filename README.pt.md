# VIE — Vigilância de Entradas e Saídas

[Español](README.md) | [English](README.en.md) | Português | [Français](README.fr.md)

[![CI](https://github.com/mapacho314/VIE/actions/workflows/ci.yml/badge.svg)](https://github.com/mapacho314/VIE/actions/workflows/ci.yml)
[![Licença MIT](https://img.shields.io/badge/licencia-MIT-2ea44f.svg)](LICENSE)
[![Python 3.15](https://img.shields.io/badge/python-3.15-3776AB.svg)](https://www.python.org/)

**O controle de acesso do seu condomínio, em um escaneamento.**

VIE é um app gratuito e open source para a portaria de condomínios residenciais. O
morador gera um passe QR de uso único, o vigilante o valida em segundos e a
administração mantém o histórico. Também registra pacotes com foto, aviso e QR de
retirada, controla a piscina e recebe relatórios de suporte.

Foi pensado para **empresas de segurança** que operam a portaria de vários condomínios:
a empresa administra a operação e as contas de sua equipe, e a administração e o
conselho de cada condomínio supervisionam seus dados.

A ideia completa, os objetivos e o impacto estão em [pitch.md](pitch.md).

## Índice

- [O que é VIE](#o-que-é-vie)
- [Assinaturas e landing](#assinaturas-e-landing)
- [Documentação para usuários](#documentação-para-usuários)
- [Idiomas](#idiomas)
- [Como funciona](#como-funciona)
- [Organizações e condomínios](#organizações-e-condomínios)
- [Convites e lembretes automáticos](#convites-e-lembretes-automáticos)
- [Stack](#stack)
- [Começar localmente](#começar-localmente)
- [Demo pelo celular](#demo-pelo-celular)
- [Implantação gratuita](#implantação-gratuita)
- [Importar usuários por CSV](#importar-usuários-por-csv)
- [Importar pacotes por CSV durante uma queda](#importar-pacotes-por-csv-durante-uma-queda)
- [Segurança](#segurança)
- [Testes e CI](#testes-e-ci)
- [Contribuir](#contribuir)
- [Licença](#licença)

## O que é VIE

O app cobre dois fluxos principais —**pessoas** (visitas QR e piscina) e **pacotes**— e
acrescenta suporte e administração multi-condomínio. Cada tela resolve uma tarefa de portaria:

| Módulo | O que resolve |
|---|---|
| **Vigilante · Entradas** | Escanear entrada e saída, registrar entradas manuais, consultar entradas do dia e visitas ativas, e editar suas próprias entradas enquanto continuarem pendentes ou dentro, por 1 hora |
| **Vigilante · Pacotes** | Registrar pacotes com foto, escanear rastreios e entregar com QR, código ou documento de identidade (os tipos dependem do país do condomínio); pendentes e entregues do dia |
| **Admin · Início** | Métricas do dia, a configuração de torre e etiquetas do condomínio, os interruptores de e-mail e WhatsApp e o acesso à importação CSV de pacotes recebidos durante uma queda |
| **Admin · Contas** | Criar contas com convite por e-mail/WhatsApp ou por CSV, reenviar convites, atribuir senhas e ativar ou desativar |
| **Admin · Histórico** | Filtrar entradas, pacotes e piscina por tipo, data, status, texto ou destino; exportar para Excel; atribuir pacotes mesmo depois de entregues; controlar edições (o que mudou, quem e quando); e reemitir o QR de visitas `pendiente` ou `dentro` e de pacotes `en_porteria`, com envio por WhatsApp e download em um único cartão |
| **Piscina** | Registrar entradas e saídas de adultos, crianças e convidados |
| **Suporte** | Enviar relatórios com anexos que viram issues do GitHub |
| **Assistente de suporte** | Responder dúvidas de uso apenas com a wiki, com voz, fotos opcionais, referências, limite diário e rascunho para o Suporte |

As listas longas do app (administração, assistente, portaria, morador, piscina e plataforma) mostram o total de resultados, «Página X de Y» e um salto direto para a página; ao mudar de página os filtros são preservados e, quando a visualização recarrega, volta para a seção da lista. Em `/admin/historial` e `/guarda/paquetes`, um índice superior com as seções visíveis permite saltar diretamente para cada uma.

No celular, as páginas são organizadas com uma barra de navegação inferior.

## Assinaturas e landing

O código do VIE é livre (MIT) e pode ser copiado, forkado, adaptado e auto-hospedado de
graça. A instância oficial em `vie-app.co` é sustentada por uma assinatura mensal **paga**
por condomínio: preço inicial de **50.000 COP/mês**, até 10.000 contas por condomínio, 5
dias de carência após o fim do período pago e pagamento com Mercado Pago Assinaturas em
COP. O **plano Organização** permite que uma organização com mais de um condomínio compre
vários condomínios em `/suscribirse` (criando uma única conta multi-condomínio `org_admin`
com um só 2FA, código da organização `org-...` escolhido no cadastro e seletor rápido para
operar todos os condomínios ativos sem sair da sessão) ou adicione condomínios em
`/suscripcion`, até 10 por padrão (configurável em `/plataforma`). Organizações que precisam
de mais condomínios que esse limite são atendidas por vendas em `mariana.vazquez@vie-app.co`;
a superadministração as assina em `/plataforma` com um CSV (detalhes em
[docs/suscripciones.md](docs/suscripciones.md) e [docs/org-admin.md](docs/org-admin.md)). Se o Mercado Pago falhar ou não estiver
configurado, a compra é tratada por e-mail em `soporte@vie-app.co`, e a superadministração
a ativa em `/plataforma → Pagamentos manuais`. A superadministração também pode desativar os pagamentos online
em `/plataforma → Suscripciones`; o pagamento manual continua disponível. Condomínios pagos
vencidos preservam os dados por 6 meses; condomínios existentes sem assinatura registrada
ficam isentos.

O **teste gratuito de 30 dias** vem desligado por padrão (`VIE_PRUEBA_HABILITADA=0`) e é
ativado em `/plataforma → Suscripciones`. Com o teste ativo e SMTP configurado, o cadastro
público novo com e-mail canônico elegível guarda uma solicitação cifrada por 24 horas
(`VIE_PRUEBA_VERIFICACION_HORAS`) e envia um link de confirmação; ao confirmá-lo, o primeiro
condomínio e sua administração são ativados e os condomínios adicionais do plano
Organização ficam pendentes de pagamento e inativos. Sem SMTP ou se o envio falhar, o
cadastro responde com erro e não cria conta, organização nem condomínio. Durante o teste o
condomínio admite até 25 contas totais e não permite exportar seus dados. Ao chegar o dia
30 o acesso é cortado exatamente em `fin_en`, sem carência, e a varredura diária apaga os
dados operacionais, contas, solicitações e relatórios de suporte com anexos locais do
cadastro se não houver pagamento aprovado nem ativação manual antes da limpeza; fica só um
registro de elegibilidade com hashes HMAC. Condomínios pagos, em carência, isentos ou
legados não são tocados, e a retenção de 6 meses de assinaturas pagas vencidas ou canceladas
continua sendo um caminho separado. Durante o teste é possível pagar com Mercado Pago ou
pedir pagamento manual; se aprovado ou ativado antes da limpeza, o mês pago começa ao
terminar o teste quando ainda restam dias (`max(hoy, fin_en)`). Pagamento recusado não abre
carência durante o teste e solicitação manual pendente não impede a baixa. Os avisos
aparecem no app (`/suscripcion`, `/admin` e estado público) e por e-mail SMTP: confirmação
do cadastro, recordatório aos dias de aviso (5 por padrão) e no último dia; cada marco é
enviado uma vez. O mesmo e-mail canônico não pode iniciar dois testes, mas pode fazer um
cadastro pago. Backups externos e anexos já publicados em issues do GitHub não são apagados
automaticamente; o alcance dessa exceção segue pendente de decisão do mantenedor.

- `/` é a landing pública; `/login` continua sendo o acesso atual e `/suscribirse` é a
  venda. `/suscribirse` mostra o aviso direto de dados pessoais antes de preencher o
  formulário e leva a `/condiciones#datos`; o mesmo aviso aparece ao confirmar um teste e
  ao aprovar ou gerenciar uma assinatura com acesso. `/suscripcion` é a gestão do
  administrador e `/condiciones` publica os termos do serviço. O fluxo técnico, as variáveis
  do Mercado Pago e do teste e o teste com túnel estão em
  [docs/suscripciones.md](docs/suscripciones.md).

As páginas públicas anônimas `/`, `/suscribirse`, `/acerca` e `/condiciones` carregam o
Google Tag Manager (`GTM-M8SMKDRH`) com Consent Mode v2 negado por padrão para medir
visitas e campanhas do Google Ads; o aviso no rodapé permite aceitar ou recusar cookies de
medição. A confirmação de compra `/suscripcion/confirmada`, sem token nem dados da conta,
mede a conversão de compra com o valor pago, a moeda e o número interno da assinatura só
se a medição for aceita. Não são enviados dados de moradores, visitantes, contas,
formulários nem tokens, e o app autenticado e as páginas com token não carregam a tag. O
aviso está em `/condiciones#medicion` e o detalhe técnico em
[docs/medicion-publica.md](docs/medicion-publica.md).

### Dispositivos e requisitos

A landing pública (`/`) explica em `#dispositivos` em que o VIE funciona e mostra uma demonstração animada do fluxo com capturas novas em `app/static/img/landing/landing-demo-*.webp`, geradas a partir do app local com dados sintéticos. A demonstração pode ser pausada, respeita `prefers-reduced-motion` e deixa a primeira cena e os passos legíveis sem JavaScript.

- **Celular:** navegador atualizado; no Android com Chrome, Edge ou Firefox, e no iPhone ou iPad com Safari. A câmera exige HTTPS e permissão do navegador. No Android pode ser instalado como PWA; o visitante não instala nada.
- **Computador:** portaria e administração funcionam no navegador (Chrome, Edge, Firefox ou Safari atualizado).
- **Melhor desempenho na portaria:** câmera web 1080p e leitor USB ou Bluetooth de códigos de barras em modo teclado (envia o código como teclado e termina com Enter ou Tab). A câmera lê QR e códigos de barras, e o código curto pode ser digitado como alternativa.
- Leitores só USB-COM/serial ou HID POS não podem ser lidos: precisam de modo teclado ou da câmera.

A QA visual desta landing foi executada em Chromium headless a 1280, 390 e 320 px; não foi testada em dispositivos iOS/Android reais nem em Safari/Firefox/Edge reais. A receita de captura e os limites estão em [docs/qa/landing-349/README.md](docs/qa/landing-349/README.md).

## Documentação para usuários

O guia de uso e operação para vigilante, administração, morador e empresa de segurança
está na [wiki do VIE](https://github.com/mapacho314/VIE/wiki/Home-pt). Suas páginas-fonte ficam
em [`docs/wiki/`](docs/wiki/) e são publicadas ao integrar mudanças em `main`; cada página
de usuário tem suas versões em inglês (`*-en.md`), português (`*-pt.md`) e francês (`*-fr.md`)
com links de idioma no topo e capturas reais do app como exemplo de cada funcionalidade nos quatro idiomas.
A regra de o que é publicado na wiki e como é atualizado está em
[docs/wiki-publicacion.md](docs/wiki-publicacion.md). As versões deste README estão em
[README.en.md](README.en.md), [README.pt.md](README.pt.md) e [README.fr.md](README.fr.md).
O desenvolvimento, a implantação, os backups, a segurança e as bitácoras técnicas continuam
neste README e em [`docs/`](docs/). O percurso da primeira versão estável está em
[docs/mvp.html](docs/mvp.html): um relatório visual autocontido, em espanhol, com os
commits, pull requests e issues do MVP.

## Idiomas

A interface está disponível em espanhol neutro da América Latina (LATAM), inglês dos Estados
Unidos, português do Brasil e francês do Canadá. O cabeçalho mostra um seletor com bandeiras
(uma bandeira híbrida da Colômbia e do México para espanhol, não a da Espanha, a dos Estados
Unidos para inglês, a do Brasil para português e a do Canadá para francês) e as siglas ES,
EN, PT e FR que mudam o idioma sem sair da tela atual e funcionam sem JavaScript; a
preferência fica salva no cookie `vie_idioma` por um ano e, com a sessão iniciada, o
idioma escolhido também fica salvo na conta para os avisos de pacotes e os convites; o
espanhol continua como idioma padrão. O app declara o idioma ativo em `<html lang="...">`
(`es`, `en-US`, `pt-BR` ou `fr-CA`), traduz templates,
mensagens de JavaScript, erros visíveis da API e rótulos de exportação, e lê os textos de
`app/i18n/es.json`, `app/i18n/en.json`, `app/i18n/pt.json` e `app/i18n/fr.json`.

Toda mudança de interface atualiza os quatro catálogos na mesma PR; `tests/test_idiomas.py`
falha se uma chave faltar em um idioma. A documentação de usuário também é mantida nos
quatro idiomas: [README.md](README.md), [README.en.md](README.en.md), [README.fr.md](README.fr.md),
as páginas `*-en.md`, `*-pt.md` e `*-fr.md` de `docs/wiki/` e os guias de usuário de `docs/`
com suas contrapartes e links de idioma. A arquitetura, o escopo e os passos para adicionar
textos ou idiomas estão em [docs/idiomas.md](docs/idiomas.md).

## Como funciona

### Visitas

1. **Morador**: cria uma visita com nomes e sobrenomes separados, assunto, identificação
   opcional (documento de identidade do país do condomínio), **papel** e, exceto com papel
   **Entregador ou mensageiro**, **ao menos um contato válido: celular móvel com WhatsApp
   ou e-mail**. O e-mail é opcional se houver celular e o celular é opcional se houver
   e-mail; com **Entregador ou mensageiro** os dois são opcionais e a tela os marca como
   **Opcional** e muda as ajudas. O papel é
   escolhido entre Visitante, Amigo ou familiar, Entregador ou mensageiro, Trabalhador ou
   técnico, Serviço doméstico, Fornecedor, Saúde ou cuidador, Passeador de animais ou
   **Outro** (com um campo de texto editável); detalhes em
   [docs/roles-visitante-pt.md](docs/roles-visitante-pt.md). Recebe um **QR de uso único**
   com um **código curto de 6 caracteres**, o papel e a vigência. Compartilha-se por
   WhatsApp manualmente desde o navegador (imagem e texto) e, se informou e-mail e o canal
   de e-mail está ativo, o app envia o passe por SMTP em segundo plano. **Reenviar por
   e-mail** usa somente o e-mail guardado. A validade vai de 1 a 24 horas; para família em
   visita ou reformas há **visitas estendidas** de 2 a 30 dias.
2. **Vigilante**: escaneia o passe com o **leitor USB** (padrão) ou com a câmera, ou
   digita o código curto, e registra a **entrada**. O leitor lê tanto o código de
   barras do passe quando a administração escolheu esse formato como o QR com a câmera.
   Um segundo escaneamento opcional marca a **saída** e calcula a duração. Se ninguém marcar
   a saída, o app a **marca automaticamente ao vencer o QR** e acrescenta a nota "saída
   automática".
3. **Visitas ativas**: o vigilante consulta a qualquer momento quais visitas estão
   **dentro do condomínio e vigentes**, com busca por nome e paginação.
4. **Administração**: supervisiona tudo pelo histórico com rastreabilidade completa.

**E-mail do visitante e estado.** O e-mail do visitante é opcional, guardado cifrado como PII com seu hash, e só o morador dono o vê e corrige em suas visitas ativas (o vigilante ou a administração em entradas manuais pelas regras de edição). O vigilante não vê o endereço de visitas criadas por moradores: vê se existe e-mail e o estado do aviso, e pode reenviar somente ao valor guardado. O estado visível é `programado` (enfileirado em segundo plano, não entrega confirmada), `desactivado`, `sin_configurar`, `sin_contacto` ou `limitado` ao criar porque o cupo foi atingido. O envio e o reenvio compartilham limites em memória por rota, conta, condomínio e visita (3 envios por hora por visita contando o automático e espera de 60 segundos); reiniciam ao reiniciar o processo, não são compartilhados entre instâncias e não há nova tentativa automática após reiniciar. **Compartilhar por WhatsApp** abre o menu do sistema: o WhatsApp continua manual nas visitas, sem modelo Twilio; o e-mail é enviado pelo servidor. Uma visita cancelada, vencida ou encerrada não é reenviada.

Ao ler um QR válido, a câmera é fechada e o resultado fica à vista. Se o servidor
rejeitar o código com um 4xx (QR inválido, visita já registrada), a câmera também é
fechada e o erro fica à vista; só uma falha de rede ou do servidor (5xx) a mantém
aberta para tentar de novo.

**Zoom da câmera**: em `/guarda`, `/guarda/paquetes` e na câmera dos campos de
identificação (portaria, pacotes de não cadastrados, nova visita do morador e
edição da administração), uma pílula discreta **− 1× +** aparece sobre a faixa
inferior do vídeo enquanto a câmera está ativa. Se a trilha expõe zoom nativo, os
botões aplicam esse zoom até `10×` em relação ao nível base; se não —como em webcams de
desktop—, ativa-se o **zoom digital** com níveis `1×`, `1,5×`, `2×`, `3×`, `4×`,
`5×`, `6×`, `7×`, `8×`, `9×` e `10×`. Ao aproximar, aplica-se um realce visível de contraste
e brilho na visualização e, no leitor de câmera e na leitura de documentos, o mesmo
recorte central chega ao decodificador. O zoom digital recorta e amplia o mesmo
enquadramento que o decodificador recebe; no backup QR com `html5-qrcode`, apenas amplia a
visualização. O toque duplo no vídeo —ou clique duplo com mouse— alterna entre o nível base e
o seguinte. Se um código de barras ou um QR não ficar bem focado ou não for lido na primeira
tentativa, teste níveis diferentes de zoom e aproxime ou afaste o celular ou a etiqueta; o
zoom digital não adiciona resolução, então um nível alto pode exigir baixar o zoom ou
aproximar o código. O limite de leitura depende dos pixels que a câmera entrega ao
recorte; detalhes e bitácora em [docs/zoom-camara.md](docs/zoom-camara.md) e
[docs/experimentos-zoom.md](docs/experimentos-zoom.md).

**Configurações da câmera**: em `/guarda`, `/guarda/paquetes`, `/developer` e `/admin/historial`, o menu flutuante inclui
**Configurações da câmera** para escolher qual câmera de vídeo os três visores de portaria
e pacotes, a câmera de documentos e o diálogo de foto no desktop (encomenda, documento e
suporte) usam neste dispositivo, e para ativar ou desativar a **estabilização por rajada** e a **restauração experimental
com IA** (em `/developer` a restauração é forçada ativa e não mostra caixa; fica isolada em memória e não altera a preferência compartilhada de `/guarda`). O diálogo é compartilhado (mesma interface) e existe em `/guarda`, `/guarda/paquetes`, `/developer`, `/admin/historial` e `/soporte`; em `/soporte` abre-se com um botão em linha junto aos controles de foto e não há menu flutuante nem assistente, e `/admin/soporte` não tem configurações da câmera. A preferência de câmera é
compartilhada neste navegador com a câmera de documentos e o diálogo de foto. As três
preferências ficam salvas no navegador. A estabilização está ativada por padrão: o
leitor de cada visor e a câmera de documentos capturam uma rajada curta, alinham os
quadros e usam o mais nítido ou a fusão se melhorar; funciona com ou sem
restauração. A restauração está desativada por padrão; ao
ativá-la, o leitor baixa e executa os modelos quando a captura continua borrada. Enquanto
está desativada, lê apenas com o leitor Code128 e o processamento de imagens, e a página
mostra o aviso. Se a câmera salva desaparecer, o app usa a automática, avisa e conserva a
preferência. No celular a câmera salva também se aplica aos visores e à câmera de
documentos; o diálogo de foto no celular usa a câmera nativa (`input capture`), que não
aceita `deviceId`. A lista de capturas indica com **Banco de dados** se a ingestão foi
marcada manualmente; a marca não guarda o vídeo no banco.
Detalhes em [docs/configuracion-camara-pt.md](docs/configuracion-camara-pt.md).

**Documentos de identidade**: os campos de identificação aceitam os tipos do país do
condomínio. A lista inicial habilita Colômbia (`CO`: cédula de cidadania, cédula de
estrangeiro e passaporte), México (`MX`: credencial INE, CURP e passaporte), Estados Unidos
(`US`: carteira de motorista, identificação estadual e passaporte), Canadá (`CA`: carteira
de motorista, identidade provincial `PID` e passaporte) e Brasil (`BR`: CPF, RG, CNH e
passaporte). O país fica salvo em cada condomínio e define regras, rótulos, fuso horário e
textos; veja [docs/paises-pt.md](docs/paises-pt.md). Os tipos sem leitor (INE, CURP,
carteira/ID estadual, `PID`, CPF, RG, CNH e passaporte) pedem número manual e foto de
suporte e ocultam o escaneamento. Para as cédulas
colombianas, a opção recomendada e padrão é **receber o documento pelo seu
código**:

- **Cédula amarela com hologramas**: VIE lê o **PDF417** do verso com a câmera ou um
  leitor 2D, extrai número, nomes e sobrenomes e os confere com a etiqueta do pacote ou
  com os nomes do formulário. Se os campos de nomes estiverem vazios, os preenche.
  A câmera de identificação usa o mesmo visualizador de alta resolução, foco contínuo e
  zoom nativo ou digital (`1×` a `10×`) que os leitores de QR e de código de barras; se o
  navegador oferece `BarcodeDetector`, decodifica QR e PDF417 com ele e, se não, analisa o
  quadro completo com o decodificador incluído (ZXing), aplicando o recorte do zoom.
  O parser tolera NUL presentes, colapsados ou ausentes (neste último caso recupera apenas
  o número). O layout dos campos vem de documentação técnica aberta (engenharia
  reversa, não especificação oficial) e a leitura por câmera de um PDF417 real ainda falta
  validar com documentos físicos.
- **Cédula digital (policarbonato) e cédula de estrangeiro**: o QR é um código cifrado
  que o VIE não decifra nem valida contra a Registraduría ou a Migración Colombia. Captura-se
  e salva-se um **HMAC-SHA-256** como assinatura (evidência) sem salvar o conteúdo bruto;
  depois se escreve o número que aparece no documento. A **zona MRZ** TD1/TD3 é validada
  se chegar como texto (dígitos de controle), não por OCR da câmera.
- **Passaporte**: o número é digitado e tira-se uma **foto de suporte** da página de
  dados. O chip **NFC** do passaporte eletrônico (ICAO 9303) não pode ser lido a partir
  de um navegador web: Web NFC só lida com NDEF e o acesso ISO-DEP não está disponível; a
  interface diz isso ao escolher Passaporte.
- **Foto de suporte**: se o documento não tem código legível, a foto é obrigatória;
  com código escaneado é opcional. No desktop é tirada em um diálogo com
  pré-visualização da câmera (`Capturar foto` entrega um JPEG do quadro); no celular usa
  a câmera nativa ou escolhe-se um arquivo. O servidor valida e recodifica o JPEG sem
  EXIF/GPS, guarda-o cifrado na tabela separada `document_evidence_photos` por 12
  meses e o mostra apenas ao vigilante e à administração; o morador não a vê. A entrada
  manual de um convidado não cadastrado e a retirada de um pacote de não cadastrado
  exigem código ou foto, não apenas o número digitado.

A opção **Digitar número** continua disponível como alternativa, mas sem código exige
a foto de suporte e não se pode fechar um registro manual apenas com o número na
portaria ou na retirada de um pacote de não cadastrado. Na **nova visita do
morador** o número é opcional e fica salvo como referência manual (`id_metodo=manual`)
sem pedir código nem foto, porque o morador normalmente não tem o documento físico
do visitante; a conferência posterior com assinatura aplica-se às evidências capturadas na
portaria, na administração ou na retirada de pacotes. O tipo de documento, o
método (`manual`, `pdf417`, `qr`, `mrz`) e a assinatura do código ficam salvos como evidência
em visitas e na entrega de pacotes de não cadastrados; as tabelas e o Excel mostram
tipo e método. Em uma disputa, a portaria ou a administração podem **conferir de novo** o
documento com a evidência salva: o servidor analisa o conteúdo recebido (câmera,
leitor USB 2D ou texto colado), compara a assinatura e registra cada tentativa em um histórico
append-only (`package_document_checks`) com quem, quando, formato e se coincidiu. O
morador vê o resultado sem o número nem a assinatura do documento. As disputas abertas
de qualquer data aparecem separadas em `/guarda/paquetes` e na central de administração
`/admin/disputas`; os documentos digitados à mão não têm assinatura e não podem ser
conferidos. Detalhes em
[docs/documentos-identidad-pt.md](docs/documentos-identidad-pt.md) e verificação em
[docs/qa/identificacion-documentos-204/README.md](docs/qa/identificacion-documentos-204/README.md)
e [docs/qa/verificacion-documento-208/README.md](docs/qa/verificacion-documento-208/README.md).

**Formato dos códigos gerados**: em **Meu perfil** (`/cuenta`), só a administração do
condomínio escolhe se os passes de visita e códigos de retirada de pacote gerados do condomínio saem
como **código de barras** Code128 (padrão) ou como **QR**. A escolha fica salva no
condomínio e vale para todos os papéis, incluindo moradores e vigilantes, e para os códigos que
são criados, reemitidos, compartilhados ou baixados de `/residente`, `/guarda`, `/guarda/paquetes`
e `/admin/historial`; a superadministração da plataforma não opera visitas nem pacotes.
O código de barras leva o código curto com uma marca de tempo única; os visualizadores
aceitam os dois formatos independentemente da configuração atual. O leitor USB lê todos os
códigos de barras e a câmera continua disponível para QR e como backup. Em pacotes, o
código de barras é uma alternativa válida para retirar, embora não seja tão seguro quanto o
QR assinado e não isenta o vigilante em uma disputa. Detalhes em
[docs/codigos-generados-pt.md](docs/codigos-generados-pt.md).

**Leitor USB de código de barras**: em `/guarda` e `/guarda/paquetes`, um leitor USB em
modo teclado (USB-KB) é o método padrão para ler códigos de barras. O leitor
de referência é o **SAT LD101R PLUS 1D laser USB**, que de fábrica envia o código como
teclado e termina com Enter; o leitor do app reconhece essa rajada (com sufixo Enter,
Tab ou sem sufixo após `120 ms` de silêncio) e processa a leitura mesmo que o foco não esteja no
campo de código. Funciona com leitores USB ou Bluetooth que emulam teclado; os que só
usam USB-COM/serial ou HID POS precisam ser configurados em modo teclado. Em `/guarda` lê
passes de visita (entrada e saída, incluindo os passes gerados como código de barras em
vez de QR) e códigos de retirada de pacotes. Em `/guarda/paquetes`, o seletor **Rastreio
do pacote / Código de entrega** indica para onde vai a próxima leitura. Se a câmera está
aberta, ela para ao receber a leitura do leitor. O navegador não consegue enumerar um
leitor HID de teclado: o app o trata como método padrão e não mostra um status
de «conectado»; a câmera continua disponível como botão de backup. Detalhes e verificação
em [docs/escaneo-barras.md](docs/escaneo-barras.md) e
[docs/qa/lector-usb-202/README.md](docs/qa/lector-usb-202/README.md).

**Celular e e-mail**: em uma visita ativa exige-se ao menos um contato válido, celular
móvel com WhatsApp ou e-mail, exceto no cadastro do morador com papel **Entregador ou
mensageiro**, onde os dois são opcionais e a tela os marca como **Opcional**; **Corrigir
contato** respeita o papel guardado da visita. O celular é opcional se houver e-mail e o
e-mail é opcional
se houver móvel com WhatsApp; um celular legado que não mude é mantido ao editar. As
visitas históricas sem celular continuam consultáveis e uma visita legada ativa pode ser
completada ao editá-la. Uma visita
manual com saída registrada ou cancelada fica congelada: nem a portaria nem a administração
podem editar seus dados, para não alterar o histórico depois que a pessoa saiu.
Em pacotes
de não cadastrados o celular também é obrigatório para enviar o QR ao destinatário; o
e-mail é opcional e, quando indicado, o aviso sai por SMTP. Em perfis é opcional. Os
pacotes históricos sem número continuam retiráveis e são completados ao editá-los. O
celular aparece em tabelas, históricos e Excel, e fica como contato para lembretes.
**Compartilhar por WhatsApp** está sempre disponível e usa o menu de compartilhamento do
sistema: o número salvo não decide se aparece; nas visitas não é um envio do servidor.

### Pacotes

É provavelmente o recurso de maior utilidade no dia a dia: recepção com foto, aviso
ao morador com QR de retirada, entrega verificada e confirmação. Sem cadernos nem
ligações.

O rastreio é lido com o leitor USB (padrão); se for usada a câmera, o scanner usa
`BarcodeDetector` quando o navegador o oferece e, se não houver leitura, um leitor Code128
próprio. O leitor de câmera faz média de quadros estáveis, busca primeiro na
moldura de guia e depois no quadro completo, aplica foco suave, ampliação `2×` ou
`4×` e limiar adaptativo com bordas subpixel, considera etiquetas giradas e exige
consenso de linhas antes de entregar o rastreio. Quando a captura continua borrada e a
restauração experimental com IA está ativada, um restaurador 1D no navegador
recupera perfis de barras alinhados, os passa por uma rede treinada com perfis
Code128 sintéticos e reais e só entrega um texto quando ele se repete em dois quadros
diferentes. A rede usa WebGPU quando o navegador o oferece e, caso contrário, reparte as
bandas entre workers da CPU; os modelos são baixados uma vez e a inferência não sai do
dispositivo. Se essa restauração for desativada em **Configurações da câmera**, os
modelos não são baixados nem a rede é executada; o leitor continua usando Code128 e as
passadas de imagem. Com a **estabilização por rajada** ativa, cada tentativa dos visores e
da câmera de documentos pega 3 quadros, alinha-os e usa o mais nítido ou a fusão se
melhorar; aplica-se também a QR, PDF417 de cédula e ao respaldo QR com `html5-qrcode`. Nos três visualizadores de câmera (`/guarda` e `/guarda/paquetes`), um semáforo
acima da moldura indica o foco da imagem antes que o leitor entregue o código:
vermelho com «Aponte para o código» quando não reconhece um código na moldura, amarelo com
«Segure, aproxime ou afaste» quando o código está à vista mas ainda parece borrado ou movido,
e verde com «Mantenha parado» quando as barras estão em foco; o quadro também muda
para amarelo tracejado ou verde. O semáforo mede a imagem da moldura (transições
horizontais das barras e coerência vertical), não depende de uma leitura prévia e exige
duas voltas consecutivas para mudar de estado, exceto ficar sem código ou sem contraste,
que volta a vermelho na mesma volta. Os três visualizadores compartilham o mesmo leitor,
processamento de imagem, zoom e câmera direta quando o navegador suporta QR com
`BarcodeDetector`; os visualizadores de passes e entregas (`#reader` e `#reader-pkg`) usam
`html5-qrcode` como backup de QR. Todos leem QR e códigos de barras.
Detalhes em
[docs/escaneo-barras.md](docs/escaneo-barras.md) e
[docs/restauracion-barras.md](docs/restauracion-barras.md). O dataset versionado de
perfis reais, sintéticos e amostra pública de contraste, com manifesto e validador,
está em [`datasets/escaneo-guias/`](datasets/escaneo-guias/README.md).

A superadministração pode habilitar o **modo desenvolvedor** em contas específicas em
`/plataforma → Modo desenvolvedor`. A conta habilitada vê um link **Modo desenvolvedor**
que abre `/developer`: um laboratório que reutiliza o leitor e o restaurador experimentais,
grava a câmera sem áudio com `MediaRecorder`, permite reproduzir e inspecionar o vídeo,
recortá-lo, corrigir a etiqueta da guia e salvar ou enviar a captura para
`soporte@vie-app.co` (vídeo + JSON com logs e metadados). A etiqueta da guia pode ser
preenchida com o leitor USB ou Bluetooth de códigos de barras em modo teclado e corrigida
antes de confirmar; o campo continua editável e a confirmação não é marcada sozinha. O vídeo e o JSON são salvos na
pasta local que a pessoa escolhe no navegador (por exemplo, `ignored/test_material` da
sua cópia do repositório); o servidor não os mantém e só recebe o vídeo ao enviá-lo por
e-mail. No Chrome e Edge não é possível escolher diretamente Downloads, Documentos ou
Área de Trabalho inteiras: a interface pede para criar e escolher uma subpasta como
Downloads/VIE. A captura fica pendente de confirmação e não modifica `datasets/escaneo-guias/`.
Em `/developer`, a câmera é escolhida em **Configurações da câmera** no menu flutuante (mesma
preferência do navegador que `/guarda`), com retorno automático se a salva não
estiver disponível; a restauração experimental fica ativa, isolada em memória e sem alterar a preferência compartilhada de `/guarda`, e a referência e as
especificações da câmera gravada são salvas nos metadados da captura. Detalhes em
[docs/modo-developer.md](docs/modo-developer.md).

1. Chega um pacote. O **vigilante** começa em **Escanear código**, o primeiro cartão de
   `/guarda/paquetes`, com o destino **Rastreio do pacote**. Dispara o **leitor USB** sobre
   o **código de barras** da etiqueta (Code128, EAN-13 ou QR) ou digita o **número de
   rastreio** e pressiona **Continuar**; é opcional. O cartão mostra **Cadastrar pacote** e
   **Entregar pacote**, sem avançar sozinho. Enquanto essas ações estão à vista,
   **Continuar** fica oculto; volta ao editar o rastreio, ao limpá-lo ou se o envio avisar um
   erro. Ao descer para **Cadastrar pacote**, o cartão repete o rastreio capturado com um
   link **Alterar**; sem rastreio, lembra que você pode cadastrá-lo sem número ou capturá-lo
   acima com **Capturar rastreio**.
   Se o código passar de 40 caracteres, o cartão avisa e não escreve o rastreio cortado.
   Para cadastrar, adicione a **foto** (no desktop, **Tirar foto** abre a câmera em um
   diálogo com pré-visualização; no celular usa a câmera nativa; também é possível
   escolher um arquivo; é comprimida no navegador), atribua ao morador e
   envie o formulário; o rastreio fica no registro. Sem rastreio, o vigilante vai direto para
   **Cadastrar pacote**.
   Para encontrar o morador digite pelo menos dois caracteres do nome, sobrenome, usuário,
   **torre**, **apartamento** ou termos do destino (por exemplo `Bloco 4`, `Bloco 4 1005`,
   `4-1005` ou `4.1005` com o rótulo configurado); os formatos legados `T4 1005` e `T4.1005`
   continuam aceitos. O rótulo configurado de torre é aceito junto ao destino. O rótulo
   sozinho não lista todos os moradores, nem um fragmento dele.
2. O morador vê o aviso no app: foto, descrição, código curto e **QR ou código de
   barras para retirá-lo**, conforme o formato configurado. Se sua conta tiver e-mail,
   também recebe o aviso por SMTP, e se o WhatsApp estiver ativo e tiver celular, por
   WhatsApp; a mensagem inclui sempre o QR assinado e, se o condomínio usa `barras`,
   também o Code128 do código curto. Quando houver URL pública HTTPS configurada, o aviso
   inclui o link assinado `/reclamo/<token>`.
3. Na portaria o morador mostra o QR ou seu código de barras. O vigilante escolhe o
   destino **Código de entrega** e **vê a foto**, busca o pacote e pressiona **Marcar
   entregue**. O leitor USB lê o código de barras direto; a câmera lê QR e códigos
   de barras. Ao ler, a câmera é fechada e o foco passa para **Marcar entregue** —ou para
   o campo do documento se o destinatário não estiver cadastrado—. Se o pacote não aparecer, já foi
   entregue ou o código não é válido, o visualizador é fechado e o erro fica à vista;
   só uma falha de rede ou do servidor (5xx) mantém a câmera aberta para tentar de novo.
   Se escolher **Entregar pacote** no cartão do rastreio, o app busca o pacote e deixa
   o foco em **Marcar entregue** —ou no documento do não cadastrado—. Se o rastreio não
   existir ou o pacote já tiver sido entregue, mostra o erro no mesmo cartão e oferece
   **Cadastrar este pacote** com o rastreio carregado. Se a entrega foi feita **escaneando o
   comprovante assinado**, fica registrada como **verificada por QR** (`metodo_entrega`): em
   uma disputa isenta o vigilante, e o vigilante não pode gerar esse QR; só o morador e
   a administração o emitem. Veja [docs/entrega-qr-pt.md](docs/entrega-qr-pt.md).
4. O morador **confirma o recebimento** ou marca "Não recebi"; nesse caso o pacote
   fica em disputa para a administração. O painel **Disputas abertas** de `/admin` resume
   os casos e abre a central **Disputas** (`/admin/disputas`), onde a administração filtra
   por estado, busca, torre, apartamento, data de entrega e ordem, revisa a evidência e
   confirma o lado da portaria. As disputas abertas, sejam do dia ou de dias anteriores,
   também são listadas em **Disputas abertas** em `/guarda/paquetes`. A resolução é em
   duas partes: portaria (vigilante ou administração) e morador confirmam separadamente e
   só se fecha quando ambos aceitam; cada confirmação fica no controle de edições. Guia em
   [docs/centro-disputas-admin-pt.md](docs/centro-disputas-admin-pt.md).
5. Se não confirmar em **30 dias**, o pacote é **autoconfirmado**. Seu app mostra um
   **lembrete em tempo real** com os dias que faltam, que pode ser fechado. A regra completa
   está em [docs/paquetes-confirmacion-pt.md](docs/paquetes-confirmacion-pt.md). A administração
   inspeciona os pendentes pelo dashboard e pelo histórico.
6. As fotos de pacotes entregues são **apagadas sozinhas 30 dias depois** da entrega; as
   de pacotes pendentes são conservadas até serem entregues. Os **registros de pacotes
   entregues, confirmados ou cancelados são purgados aos 12 meses**, assim como as visitas terminais e as visitas `pendiente` vencidas que nunca entraram. Uma visita `pendiente` com o passe vencido aparece como `vencida` e não oferece ações de passe nem cancelar.

**Fotos dentro do app.** A miniatura de Minha residência, «Ver imagem» na portaria e no
histórico, a foto da retirada e a pré-visualização antes de cadastrar são ampliadas no mesmo
visualizador. Fecha com ✕, Escape ou um clique no fundo; o foco volta ao link ou botão
que a abriu e não se abre uma nova aba.

**Método de entrega.** O QR assinado de um pacote **de um morador cadastrado** é a
**entrega segura**: fica como `qr` e, em uma disputa, isenta o vigilante. Os demais
métodos permitem entregar, mas são alternativas e não isentam da mesma forma:

| Método | Como é registrado | O que implica |
|---|---|---|
| QR assinado de morador cadastrado | `qr` | Entrega segura; isenta o vigilante |
| Código curto | Alternativa · código | Não prova que o morador apresentou seu QR |
| Busca de não cadastrado por código, nome, destino, rastreio, celular ou descrição, e documento | `busqueda` | O documento (CC, CE ou passaporte) é obrigatório; o QR só identifica o pacote |
| QR de um pacote cadastrado manualmente | Alternativa | Não isenta da mesma forma |

Portaria, histórico e a visão do morador mostram o método junto ao status com os
chips **Entrega segura · QR**, **Alternativa · código**, **Alternativa · busca** e **Sem
método registrado** (entregas anteriores ao registro do método). A exportação para Excel usa
os mesmos termos na coluna **Método**.

Quando a entrega não é o QR de um morador cadastrado, o app pede confirmação
explícita no diálogo **Entrega sem QR**: «Não aceito» recebe o foco inicial, cancelar com
Escape ou um clique fora não envia nada, e só **Aceito a entrega** registra o método
alternativo. O QR de um não cadastrado abre o mesmo diálogo com o aviso de que é uma
alternativa e não isenta. O QR de um morador cadastrado mantém a confirmação simples.

#### Pacotes para alguém não cadastrado

Quando um pacote chega por transportadora para uma pessoa sem conta —o mais provável, um
morador novo—, o vigilante marca **"O destinatário NÃO está cadastrado"**:

1. Digita o **nome do destinatário** (nomes e sobrenomes separados), seu **celular**
   (obrigatório, celular com WhatsApp), um **e-mail opcional** —salvo cifrado como PII e
   corrigível durante a edição de uma hora—, a **torre e o apartamento** —obrigatórios,
   vêm na etiqueta— e tira a **foto**. Não se pede cédula ao cadastrar: quem trouxe o
   pacote é a transportadora.
2. O pacote **nasce com QR de retirada e código curto**. Se indicou e-mail, o VIE envia
   por SMTP o aviso com o QR assinado e, se o condomínio usa `barras`, também o Code128
   do código curto; inclui código curto, rastreio, descrição, destino e instruções; se o
   pacote for retirado, exige-se documento de identidade. Com WhatsApp ativo e celular, também é
   enviado por WhatsApp. Em qualquer caso pode reenviá-lo com **Ver QR** na lista de
   pendentes; a imagem leva o código impresso.
3. Na retirada, a pessoa apresenta **seu QR e seu documento de identidade**. O vigilante
   escaneia o QR ou o código do pacote, ou o busca em **Entregar pacote** por **código
   curto** (busca principal), nome do destinatário, torre e apartamento, número de
   rastreio, celular ou descrição; cada resultado mostra o código, o nome, o destino e
   os demais dados do pacote. Depois confere o nome com o documento, **recebe o
   documento pelo seu código** (PDF417 da cédula amarela, ou QR da cédula digital ou
   de estrangeiro como assinatura) ou **digita o número** como alternativa, e confirma em
   **Entrega sem QR**. Esse QR é uma alternativa: não isenta o vigilante.
4. A administração recebe o **alerta** de "pacotes sem morador" no dashboard, cadastra
   o morador em "Nova conta" e pressiona **Atribuir ao morador**. O pacote ganha dono e
   o morador o vê no app.
5. Se nunca for atribuído, o pacote é entregue com o documento e fica no histórico.
6. A foto é apagada 30 dias depois da entrega; o número do documento e a assinatura do
   código escaneado ficam no registro como evidência.

O QR de um não cadastrado é uma alternativa e não isenta. O formulário do vigilante e a
ficha do passe mostram o estado ou motivo do aviso (`programado`, `desactivado`,
`sin_configurar`, `sin_contacto`) e não afirmam «enviado» em segundo plano: `programado` é
enfileirado, não entrega confirmada. A ficha do passe de uma encomenda permite **Reenviar
por e-mail** somente ao contato guardado, enquanto a encomenda estiver `en_porteria` e o
estado for `programado`; não aceita um endereço livre. O vigilante vê se uma conta de
morador tem e-mail, sem o endereço, e o estado do aviso; não existe campo para redirecionar
o QR assinado do morador para outro e-mail. Na ficha de um não cadastrado, o vigilante vê o
endereço do destinatário somente enquanto a encomenda é editável na sua hora de graça. O
reenvio manual não cria um `notification_logs` novo e compartilha limites em memória por
rota, conta, condomínio e encomenda (3 reenvios por hora e espera de 60 segundos): ao
superá-los responde `429` com `Retry-After`, reiniciam ao reiniciar e não são compartilhados
entre instâncias. **Compartilhar por WhatsApp** na ficha abre o menu do sistema e não é um
envio do servidor.

O **celular do destinatário** é obrigatório para cadastrar e editar o pacote enquanto
continuar na portaria; deve ser um celular com WhatsApp (a API rejeita fixos, números sem
DDD e formatos inválidos). Os pacotes históricos sem celular **continuam retiráveis**
e ao editá-los pode-se completar o número.

Se o app falhar, o vigilante registra cada pacote recebido na planilha CSV de contingência e a administração a importa quando o serviço voltar. Veja [Importar pacotes por CSV durante uma queda](#importar-pacotes-por-csv-durante-uma-queda) e o guia completo em [docs/contingencia-paquetes-csv-pt.md](docs/contingencia-paquetes-csv-pt.md).

### Piscina

O papel de piscina registra entradas e saídas de **adultos moradores**, **crianças** —sempre
com seu acompanhante; não entram nem saem sozinhas— e várias crianças por adulto, com nomes e
sobrenomes. Os **convidados** ficam vinculados a um morador anfitrião e também podem levar
crianças. A página mostra "Na piscina agora" com um cartão por grupo (adulto ou convidado com
suas crianças abertas) e a saída em conjunto com confirmação, um registro guiado por tipo de
entrada (sozinho, com crianças ou convidado) e "Entradas de hoje" em lista compacta; a busca
e a paginação trabalham por grupo, e a administração supervisiona tudo no Histórico. Regra
completa em [docs/piscina-pt.md](docs/piscina-pt.md).

### Suporte

Qualquer conta autenticada abre `/soporte` e envia um relatório do tipo **erro**,
**sugestão** ou **outro**, com título, descrição e até 4 imagens ou vídeos. O app
completa o contexto —condomínio, papel, usuário, tela, navegador, versão implantada e
data— e cria uma issue `[Soporte] <título>` em `mapacho314/VIE`. Os anexos são enviados como
assets do release `feedback-media`.

A issue e seus anexos são **públicos**: o formulário exige uma caixa de consentimento
e a descrição é publicada com as menções `@` neutralizadas. Os anexos são salvos
fora de `app/static`, com nome aleatório, e seu download exige sessão de administração
do mesmo condomínio.

Sem `VIE_GITHUB_TOKEN` o relatório fica **pendente**; se falhar a criação da issue, fica
**erro**. Nos dois casos ele é conservado, a administração o vê em `/admin/soporte` e pode
tentar novamente. Uma falha do release ou de um asset não impede a issue: ela é criada
mesmo assim com uma nota no corpo. Guia completo, permissões do token e diagnóstico em
[docs/soporte-pt.md](docs/soporte-pt.md).

### Assistente de suporte

O botão flutuante inclui **Assistente de suporte**, um diálogo que responde dúvidas de uso com a
wiki do VIE como única fonte e vincula as páginas que respaldam cada resposta. Se a
wiki não cobre a pergunta, encaminha para `/soporte`. Responde no idioma ativo da
interface e prefere as páginas da wiki nesse idioma (`*-en.md`, `*-pt.md` ou `*-fr.md`, e
as páginas-base em espanhol); se não houver páginas correspondentes, recorre às
disponíveis como reserva. Não consulta
dados privados de moradores, visitas, pacotes nem contas, e não executa ações no app.

Inclui um compositor único com microfone (**Ditar pergunta**, Web Speech API quando o navegador permite; o texto fica editável, não se envia nem guarda áudio), anexar até **3 fotos JPEG/PNG/WebP de 2 MB cada uma** (6 MB no total) com pré-visualização e remover, e enviar. As respostas são exibidas com Markdown seguro (parágrafos, negrito, listas, código e links apenas para a wiki), com estado **Pensando…** enquanto se aguarda; no desktop o diálogo é redimensionado com uma alça e lembra o tamanho, e no celular ocupa a tela. Inclui o link **Continuar no Suporte** que abre `/soporte` com um rascunho em `sessionStorage` da pergunta, última resposta ou aviso, referências, fotos se couberem e idioma. Nada é publicado automaticamente: o formulário exige consentimento e o rascunho é limpo ao enviar. As fotos só são enviadas ao modelo com `VIE_AGENTE_VISION=1`; se o modelo não tiver visão, um aviso é mostrado e elas são conservadas para o repasse.

Usa OpenCode Go (`deepseek-v4.1-flash` por padrão). A superadministração configura a
chave de API em `/plataforma → Configuração do assistente`; ela é salva cifrada com
`VIE_CREDENTIALS_KEY` e nunca é mostrada. Se não houver chave salva, o app usa
`VIE_AGENTE_API_KEY` como backup; sem nenhuma das duas responde indisponível e o
painel indica isso. O mesmo cartão liga ou desliga o assistente e fixa um limite diário
**global** de solicitações (data UTC; `0` ou vazio = sem limite). O contador é persistente
e, ao se esgotar, o app responde 429 sem chamar o modelo. A arquitetura, as variáveis,
a fonte da wiki e como avaliar respostas estão em
[docs/asistente-soporte.md](docs/asistente-soporte.md). A página de usuário está na
wiki: [Assistente de suporte](https://github.com/mapacho314/VIE/wiki/asistente-de-soporte-pt).

Desde #265 o assistente registra telemetria por solicitação (usuário, papel, conjunto, modelo,
tokens, custo estimado, latência e estado; nunca o texto da pergunta), aplica orçamento mensal
em tokens ou USD com preços por modelo e limites por usuário (allowance, delay, penalização e
allowance dinâmica), e expõe à superadministração o resumo, a tabela de usuários e a exportação
JSON/CSV com um token de somente leitura revogável. As fórmulas, endpoints e o exemplo de
`curl` estão em
[docs/asistente-soporte.md](docs/asistente-soporte.md#presupuesto-costos-y-límites-por-usuario-265).

Desde #282 a administração de cada conjunto pode salvar sua própria chave de API em
`/admin/asistente`, a página **Uso e custos do assistente**, com entrada pelo cartão
**Uso e custos do assistente** de `/admin` e pela aba **Custos do assistente** do menu de
administração. O campo da chave tem um olho dentro do campo, à direita, para
mostrar ou ocultar o que se digita no celular e no computador. Com chave própria legível,
as perguntas do conjunto usam essa
chave, seu orçamento mensal em tokens e USD, preços por modelo com herança dos globais,
allowance dinâmica, delays/limite e orçamento rígido; o painel Uso e custos do assistente
mostra apenas o uso desse conjunto (resumo, série, usuários, eventos, exportação JSON/CSV e
token
revogável). Sem chave própria herda a plataforma. O interruptor global do superadmin
continua sendo o mestre e uma chave ilegível bloqueia o conjunto sem cair na chave da
plataforma. Os agregados globais de `/plataforma` medem apenas `clave_origen='plataforma'`;
os limites por pessoa continuam sendo política global do superadministrador. O guia técnico
e os endpoints estão em
[docs/asistente-soporte.md](docs/asistente-soporte.md#configuración-propia-por-conjunto-282).

### Convites e lembretes automáticos

Os avisos de pacotes e os convites são redigidos no idioma salvo na conta do destinatário;
sem preferência salva, usam o idioma ativo da requisição e, por padrão, o espanhol. Um
terceiro sem conta usa o idioma da requisição ou o espanhol.

Os cadastros individuais —qualquer papel a partir de `/admin/cuentas` e administradores a partir de
`/plataforma`— criam uma conta **inativa** com pelo menos um contato (e-mail ou celular
com WhatsApp) e enviam um convite para definir a senha. O convite dura
**72 horas**, serve uma única vez e é regenerado a partir da mesma conta; enquanto estiver
pendente não se pode atribuir senha nem ativar manualmente. O CSV da administração mantém
sua coluna `clave` e cria contas ativas.

O convite tenta primeiro **e-mail**; se faltar, estiver desligado ou falhar, tenta
**WhatsApp**. Nunca envia ambos se o primeiro tiver sucesso. Sempre se mostra o link
manual uma vez com **Copiar link**, **Abrir WhatsApp** e **Abrir e-mail**; se a API não
estiver configurada ou falhar, a conta não é revertida e o link fica disponível.

Um pacote `en_porteria` avisa imediatamente e lembra enquanto continuar pendente, com
janela de três dias entre avisos reais. Um **morador com conta** recebe e-mail se a conta
tiver `email` e, quando o WhatsApp estiver ativo e a conta tiver celular, também WhatsApp;
o aviso inclui **sempre o QR assinado** e, se o condomínio usa `barras`, também o Code128
do código curto. Um **terceiro sem conta** recebe aviso se o vigilante indicou o e-mail
opcional ou se tiver celular; a mensagem leva sempre o QR assinado e, se o condomínio usa
`barras`, também o Code128 do código curto, junto com código curto, rastreio, descrição,
destino e instruções; seu QR é uma alternativa que não isenta. Se os dois canais estiverem ligados e houver contatos, enviam-se WhatsApp e
e-mail; o WhatsApp é o canal principal e uma falha não bloqueia o outro. Não se avisa por
entrega, confirmação ou disputa. A mensagem nunca inclui a foto. O QR assinado do morador
só vai para os contatos de sua conta: o vigilante não pode redirecioná-lo.

**Configuração.** O superadministrador configura em `/plataforma → Integrações de
mensagens` a URL pública HTTPS, SMTP e Twilio, salva as credenciais cifradas com
`VIE_CREDENTIALS_KEY`, e pode testar cada conexão. Em `/admin`, cada administrador de
condomínio liga ou desliga **e-mail** e **WhatsApp** para seu condomínio: o e-mail nasce
ligado e o WhatsApp nasce desligado. O interruptor mestre de e-mail fica ligado quando o SMTP está
configurado; o interruptor mestre de WhatsApp nasce desligado. Para os links de convite, a URL
efetiva segue esta prioridade: a URL salva no painel, `RAILWAY_PUBLIC_DOMAIN` do
Railway, convertido em `https://`, se estiver definido e for válido, e a origem HTTPS da
requisição atual. Se não houver nenhuma URL pública HTTPS, não se enviam links automáticos
e o link manual fica disponível; em HTTP local esse link manual usa a origem do navegador.
Os avisos de pacote usam essa mesma URL para o link assinado `/reclamo/<token>`, a imagem
do QR `/reclamo/<token>/codigo.png` e, se o condomínio usa `barras`, a do Code128
`/reclamo/<token>/barras.png`: o token é o mesmo do QR, só vale enquanto o pacote estiver
`en_porteria`, não mostra nome, documento, e-mail, celular nem foto, não é armazenado em
cache nem indexado, e possuir o link equivale a possuir o QR.

Cada mensagem de WhatsApp é cobrada na conta da Twilio e a Meta pode cobrar por
conversa ou modelo. Em produção o app envia sempre modelos aprovados pela Meta
para convites e avisos de pacote; se faltar o modelo, não abre a conexão com a
Twilio e usa o backup. O sandbox permite texto livre apenas a números vinculados ao sandbox.
A Twilio exige ainda consentimento do destinatário. O passe de visita não tem modelo
Twilio: seu WhatsApp é manual pelo navegador; seu e-mail usa SMTP e o reenvio manual
compartilha os limites em memória descritos acima. Os convites mantêm seu próprio contrato
de estados e tentativas; piscina, suporte, disputas e a verificação do teste gratuito (só
SMTP) não mudam neste escopo.

**E-mail do passe de visita.** Se a visita tiver e-mail e o canal de e-mail estiver ativo,
ao criar a visita do morador ou a entrada manual o app enfileira o passe por SMTP em
segundo plano, depois de guardar a visita e sem bloqueá-la nem revertê-la se o SMTP falhar.
O e-mail é `multipart/alternative` com texto e HTML e imagem PNG inline do QR ou código de
barras; inclui visitante, destino, papel, código curto, vigência no fuso horário do
condomínio e instruções, nunca documento nem foto. É reenviado somente ao e-mail guardado
e não aceita outro endereço. Os estados são `programado`, `desactivado`, `sin_configurar`,
`sin_contacto` ou `limitado` ao criar por cupo; não há nova tentativa automática se o
processo reiniciar. Os limites em memória são 10 envios a cada 10 minutos por rota, 20 por
conta, 120 por condomínio, 3 por hora por visita (contando o automático) e 60 s de espera
entre envios da mesma visita. **Compartilhar por WhatsApp** para visitas abre o menu do
sistema e não usa Twilio.

Um interruptor desligado no condomínio ou no mestre não envia nem registra; ligado sem
credenciais ou modelo deixa a tentativa em `seco` sem abrir rede; um erro SMTP ou Twilio
fica como `error` sanitizado e não reverte o pacote. As tentativas de pacote ficam em
`notification_logs` com status `enviado`, `error` ou `seco`, e uma chave única por pacote,
canal e data local do condomínio evita avisos repetidos no mesmo dia. O e-mail é salvo em
minúsculas; para WhatsApp aplica-se o perfil do país do condomínio: na Colômbia (`CO`) os
10 dígitos que começam com 3 recebem 57; no México (`MX`) os 10 nacionais recebem 52; nos
Estados Unidos (`US`) e no
Canadá (`CA`) os 10 nacionais recebem 1 e compartilham o indicativo `+1` sem se
distinguirem pelos dígitos; no Brasil (`BR`) os 11 nacionais recebem 55. Os fixos ou
números sem DDD são omitidos quando o perfil não os aceita como WhatsApp.

O guia passo a passo —URL pública, SMTP, Twilio, variáveis de modelo, ativação por
condomínio, credenciais legadas e diagnóstico— está em
[docs/integraciones.md](docs/integraciones.md). Os custos, sandbox, produção e
verificação da Twilio estão em [docs/whatsapp-twilio.md](docs/whatsapp-twilio.md).

Os planos Free, Trial e Hobby da Railway bloqueiam a saída SMTP: com eles o e-mail não
consegue conectar com o Gmail nem com outro servidor, e os convites usam o link manual. O
plano Pro ou superior habilita SMTP após reimplantar o serviço. O Gmail serve como SMTP com
verificação em duas etapas, senha de aplicativo e um limite de cerca de 500 destinatários
por dia. Requisitos e alternativas
em [docs/integraciones.md](docs/integraciones.md#requisitos-del-proveedor-y-de-red).

## Organizações e condomínios

Uma instalação —uma implantação do VIE que roda em um servidor— pode atender várias
organizações, e cada organização tem um ou vários **condomínios**. A fronteira de dados
é o condomínio.

```mermaid
flowchart TD
  P[Superadministração] --> O[Organização]
  O --> C1[Condomínio]
  O --> C2[Condomínio]
  C1 --> U[Contas: admin, vigilante, morador, piscina]
  C1 --> D[Visitas, pacotes, piscina e histórico]
```

### Glossário

| Termo | Definição |
|---|---|
| **Organização** | Quem opera o VIE. Pode ser uma empresa de segurança, uma imobiliária ou a administração de um condomínio; agrupa um ou vários condomínios. |
| **Condomínio** | O local administrado no VIE e sua fronteira de dados: agrupa suas torres ou edifícios e sua portaria. Cada condomínio tem seu próprio código de acesso. |
| **Torre / Bloco / Edifício** | O nome visível do campo `tower` dentro do condomínio. Cada condomínio decide se usa torre e como ela se chama; fica salvo em `conjuntos.usa_torre`, `etiqueta_torre` e `etiqueta_apartamento`. Não é o local nem uma fronteira de dados. |
| **Portaria** | A operação de acesso de um condomínio: o vigilante valida entradas, entrega pacotes e atende moradores. Cada condomínio tem a sua e suas próprias contas. |
| **Empresa de segurança** | Um tipo de organização: a que fornece o pessoal de vigilância. Não é uma entidade nem um papel do modelo; as contas de vigilante pertencem ao condomínio, não à empresa. |
| **Administrador da organização (`org_admin`)** | Conta de escopo de organização criada por convite em `/plataforma/organizaciones/{id}`. Entra com o código da sua organização (`org-<slug>-<id>`), usa um único 2FA obrigatório e alterna entre os condomínios ativos da organização pelo seletor no cabeçalho, sem acesso a `/plataforma` nem a outras organizações. Ver [`docs/org-admin.md`](docs/org-admin.md). |
| **Instalação** | A implantação do VIE que roda em um servidor e atende uma ou várias organizações. Os interruptores mestres «para toda a plataforma» valem para a instalação inteira. |
| **Plataforma** | A superadministração da instalação: cria organizações, condomínios e administradores, e não vê os dados operacionais. Entra-se com o código reservado `plataforma`. |

Uma organização não precisa ser uma empresa de segurança: também pode ser uma
imobiliária ou a administração do condomínio. No modelo, "empresa de segurança" não é
uma entidade nem um papel; é só um exemplo de quem pode operar uma organização.

- **Login**: código do condomínio + usuário. O mesmo nome de usuário pode existir em dois
  condomínios, porque é único **por condomínio**. O código é digitado uma vez e o navegador o
  lembra.
- **Isolamento**: visitas, pacotes, piscina, contas e histórico são filtrados por condomínio.
  Um vigilante, admin ou sistema de outro condomínio recebe 404 ou 400, nunca dados alheios.
- **Condomínio inativo**: bloqueia o login e as sessões abertas de seus usuários; os dados
  ficam intactos.
- **Superadministração**: código reservado `plataforma`. Cria organizações, condomínios e
  administradores, e não vê visitas, pacotes, moradores nem piscina.
- **Várias organizações**: uma instalação atende várias organizações —uma empresa de
  segurança, uma imobiliária ou uma administração— e o superadministrador as cria e
  renomeia em `/plataforma`; cada uma conserva seus condomínios e seus dados.
- **País do condomínio**: cada condomínio guarda um código ISO 3166-1 alfa-2 em `pais`
  (padrão `CO`). O país define o formato de celular e WhatsApp, os tipos e regras
  de documentos, o fuso horário e os textos de ajuda. A lista inicial habilita
  Colômbia (`CO`), México (`MX`), Estados Unidos (`US`), Canadá (`CA`) e Brasil (`BR`);
  só a superadministração
  muda o país em `/plataforma`, a administração do condomínio o vê em modo leitura
  em `/admin/cuentas` e `/cuenta`, e as páginas operacionais não têm seletor. Os dados
  existentes são conservados e as edições posteriores só validam os campos modificados.
  Detalhes, decisão de UI/UX e passos para adicionar um país em [docs/paises-pt.md](docs/paises-pt.md).

### Configuração de torre e etiquetas

A administração do condomínio configura em **Administração → Configuração do condomínio**
(`/admin`) se o condomínio usa torre e como se chamam os campos de torre e apartamento
(por exemplo **Bloco** e **Departamento**). O rótulo é usado em formulários, tabelas,
filtros, passes, alertas, mensagens e exportação; não modifica os valores já salvos.

Quando o condomínio não usa torre, o campo desaparece de formulários, filtros e
validações, e um morador é salvo só com apartamento. Os registros existentes
conservam sua torre e as visões a continuam mostrando quando existe. A importação CSV
mantém sua estrutura: a coluna `torre` deve existir mas pode ir vazia (seu valor é
ignorado). Torre e apartamento são strings e aceitam valores alfanuméricos como `B`, `A1`,
`PH` ou `101-A`.

Detalhes, migração e valores padrão em
[docs/configuracion-conjunto-pt.md](docs/configuracion-conjunto-pt.md).

### Marca visual da organização e do condomínio

A superadministração define em `/plataforma` o cartão **Marca da organização** (tema base e logo) e a administração do condomínio edita apenas seu override em `/admin` → **Marca do condomínio**; ambos têm **Pré-visualização** antes de salvar. A marca base da Organização se aplica a todos os seus condomínios, passados, presentes e futuros, enquanto não tiverem personalização própria. Os temas são predefinições curadas (VIE, azul corporativo, petróleo e vinho) sem estilos inline; os logos aceitam PNG/JPG/WebP estáticos até 2 MB e 4 MP, são convertidos para PNG de até 512 px e 256 KB e são servidos versionados. `/login` mantém a marca VIE e `/reclamo/<token>` usa a marca do condomínio.

### Fuso horário do condomínio

Cada condomínio pode escolher um fuso horário IANA em **Administração → Configuração do
condomínio** (`/admin`). Sem override, herda o fuso do perfil do país (`America/Bogota`,
`America/Mexico_City`, `America/New_York`, `America/Toronto` ou `America/Sao_Paulo`); as
opções curadas incluem vários fusos do México, dos Estados Unidos, do Canadá e do Brasil.
O fuso efetivo é usado nas datas e
horas visíveis, no «hoje», nos filtros por dia, nas métricas diárias, nas exportações, nos
lembretes e nas datas do CSV de contingência. As marcas salvas continuam em UTC e
vencimentos, códigos QR e tokens não mudam. O limite diário do assistente continua global
em UTC e não é reiniciado pelo fuso do condomínio. Detalhes em [docs/paises-pt.md](docs/paises-pt.md).

O primeiro superadministrador é criado por console; todo o resto é feito em `/plataforma`:

```powershell
.venv\Scripts\python seed_platform.py --usuario jefe --clave una-clave-segura --nombres "María" --apellidos "Pérez"
```

Ingressa com código `plataforma` e esse usuário. Se o superadministrador perder o telefone e
os códigos de backup, a recuperação também é por console:
`seed_platform.py --reset-2fa --usuario jefe`.

### Estatísticas web e usuários

Em `/plataforma → Estatísticas web`, a superadministração consulta páginas vistas públicas
agrupadas por cidade, com janela móvel em UTC: últimas 24 horas (por hora), últimos 7 dias,
últimos 30 dias ou últimos 12 meses. Apenas páginas públicas anônimas são contadas (landing,
login, sobre, assinatura e condições); páginas internas, rotas com token, bots, prefetch e
sessões são excluídos. Não se guarda IP, usuário, rota, query string nem identificador:
apenas agregados por hora UTC, país e cidade. A cidade é estimada por uma base local
configurável em `VIE_GEOIP_DB` (MaxMind GeoLite2 City ou DB-IP City Lite) ou por cabeçalhos
confiáveis de uma borda como a Cloudflare; sem fonte, as visitas são agrupadas como «Sem
cidade». O cartão mostra páginas vistas totais, cidades distintas, média por hora/dia/mês,
pico do período, variação frente ao período anterior e porcentagem com localização
conhecida, além do top 10 de cidades + «Outras cidades» + «Sem cidade», com porcentagens
sobre o total; retenção de 13 meses com limpeza diária e na inicialização. Acima do tráfego
web mostra um bloco «Estado atual (UTC)» com assinaturas ativas, em carência, vencidas,
canceladas, pendentes e isentas; testes ativos, a vencer e vencidos; e usuários
registrados, habilitados e inativos. São contagens agregadas sem nomes nem identificadores
e não são publicadas na landing.

No bloco **Estado atual (UTC)**, os oito blocos de assinaturas e testes com assinatura
registrada abrem a tabela de assinaturas filtrada por esse estado efetivo
(`?suscripcion_estado=...#suscripciones-config`), aplicado no servidor antes do corte de
100; a tabela mostra o total de correspondências, o filtro ativo e o link para removê-lo, e
nas linhas de teste inclui a data de fim. «Ativas» inclui as canceladas que mantêm o
período pago, e «Testes a vencer» usa o mesmo corte UTC e os mesmos dias de aviso do
resumo. «Isentas» e as contagens de usuários ficam como texto informativo porque não têm
uma tela própria sem expor identificadores. No tráfego web, «Páginas vistas» leva à
evolução e «Cidades distintas» e «Com localização» à tabela de cidades; média, pico e
variação ficam informativos, e os links de tráfego ficam desativados quando não há dados.
Os links preservam a janela, a busca e os parâmetros de organização e condomínio.

O mesmo cartão ativa ou desativa, desligado por padrão, um bloco público opcional na landing
(`/`). Ligado, a landing mostra apenas o total de páginas vistas dos últimos 30 dias (UTC) e
a quantidade de cidades distintas, sem nomes de cidades, sem JavaScript e sem endpoint
público. Se não houver dados, faltar a fonte de cidade ou a consulta falhar, a seção fica
oculta ou mostra apenas o total. Detalhe técnico em
[docs/estadisticas-web.md](docs/estadisticas-web.md).

### Convites de contas

A partir de `/plataforma`, o superadministrador cria a organização, o condomínio e seu primeiro
administrador com pelo menos um contato (e-mail ou celular com WhatsApp). A conta
nasce pendente e o app tenta enviar o convite automaticamente; também mostra o
link uma única vez para copiá-lo ou abri-lo no WhatsApp ou no e-mail.

A administração do condomínio cria o resto das contas em **Contas** com o mesmo
fluxo de convite: morador, vigilante, piscina ou admin. O convidado abre o link, define
sua senha (8 a 72 caracteres; acentos e emojis contam como vários), fica ativo e entra pelo login normal com o código do
condomínio. O link vale **72 horas** e é de uso único; **Reenviar convite** ou **Novo
convite** gera um novo e invalida o anterior. Desativar a conta revoga o link
pendente. Enquanto a conta estiver pendente não se pode usar «Senha» nem ativá-la.

O CSV da administração continua criando contas ativas com sua coluna `clave`.

Os dados que já existiam migram sozinhos ao iniciar para “Organização principal / Conjunto
principal”, com código `principal`. Os nomes e o código são ajustados com as variáveis
`VIE_DEFAULT_*`. Os condomínios anteriores à #226 ficam na Colômbia (`CO`); a migração
adiciona `pais` sem revalidar suas visitas, pacotes, contas nem documentos. A inicialização
também exige que os códigos de condomínio sejam únicos sem diferenciar maiúsculas: se um
banco antigo guarda `Norte` e `norte`, a aplicação não inicia e o erro nomeia os códigos
que devem ser corrigidos.

## Stack

| Camada | Tecnologia |
|---|---|
| **Backend** | Python + FastAPI, SQLAlchemy, SQLite (desenvolvimento) / Postgres (produção) |
| **Frontend** | Jinja2 + CSS próprio, sem frameworks. PWA instalável no Android. Estáticos com hash de conteúdo, gzip e service worker com cache primeiro para URLs versionadas. O estilo segue o Zen de Python: regras em [AGENTS.md](AGENTS.md) |
| **QR** | Assinado com HMAC (itsdangerous), uso único validado no servidor |
| **Testes** | pytest (backend) e Bun (`bun test`, `bun lint`, `bun check`, `bun fmt`) |

## Começar localmente

> Versões de ferramentas: o repositório fixa Python 3.15.3 (`.python-version`), Bun 1.5.0 (`.mise.toml` e `package.json`) e uv 0.14.0 (`.mise.toml`). Se você usa [mise](https://mise.jdx.dev), `mise install` deixa os três prontos; caso contrário, instale Python, [Bun](https://bun.sh) e [uv](https://docs.astral.sh/uv/) manualmente (pyenv é equivalente para Python).

```powershell
uv sync

# segredo local (não reutilizar este valor em produção)
$env:VIE_SECRET = "dev-secret-local-cambia-esto"

# criar o superadministrador da plataforma (a senha é lida do ambiente)
$env:VIE_SEED_CLAVE = "una-clave-segura"
uv run python seed_platform.py --usuario jefe --nombres "María" --apellidos "Pérez"

# subir o servidor (sem proxy headers do uvicorn: o IP vem do socket)
uv run python -m uvicorn app.main:app --reload --no-proxy-headers
```

Abre `http://127.0.0.1:8000`.

> A câmera do scanner só funciona em `https://` ou em `localhost`. Para testar pelo
> celular, siga [Demo pelo celular](#demo-pelo-celular).

### Variáveis de ambiente

| Variável | Descrição | Padrão |
|---|---|---|
| `VIE_DATABASE_URL` | URL SQLAlchemy; obrigatória em produção (Railway ou `VIE_ENV=production`) | `sqlite:///./vie.db` só local |
| `VIE_ENV` | `production` marca produção em outro provedor ou se o ambiente da Railway não se chamar `production` | vazio |
| `VIE_SECRET` | Segredo para assinar QR e sessões | `dev-secret-change-me` (mude-o!) |
| `VIE_CREDENTIALS_KEY` | Chave para cifrar as credenciais SMTP/Twilio e a chave de API do assistente salvas pelo painel | vazio |
| `VIE_PII_KEY` | Chave dedicada para cifrar em repouso a PII ([política](docs/pii-pt.md)); se faltar é derivada de `VIE_SECRET` com aviso | vazio |
| `VIE_PII_KEY_PREVIA` | Chave anterior apenas durante uma rotação de `VIE_PII_KEY`; remova ao terminar | vazio |
| `VIE_COOKIE_SECURE` | `1` para cookies só por HTTPS (produção) | `0` |
| `VIE_RETENTION_MONTHS` | Meses antes de purgar visitas terminais ou `pendiente` vencidas e pacotes terminais | `12` |
| `VIE_RETENCION_VENCIDA_MESES` | Meses antes de purgar dados operacionais de um condomínio com assinatura paga vencida ou cancelada (não se aplica à baixa do teste) | `6` |
| `VIE_SUSCRIPCION_PRECIO_COP` | Preço inicial do plano mensal por condomínio (COP) | `50000` |
| `VIE_SUSCRIPCION_LIMITE_USUARIOS` | Limite inicial de contas por condomínio | `10000` |
| `VIE_SUSCRIPCION_MAX_CONJUNTOS_ORGANIZACION` | Limite inicial de condomínios por organização para o plano Organização (2 a 1000) | `10` |
| `VIE_SUSCRIPCION_DIAS_GRACIA` | Dias de carência após o fim do período pago | `5` |
| `VIE_PRUEBA_HABILITADA` | `1` ativa o teste gratuito de 30 dias para o primeiro condomínio de um cadastro público novo; também é editado em `/plataforma → Suscripciones` | `0` |
| `VIE_PRUEBA_DIAS` | Duração inicial do teste gratuito em dias | `30` |
| `VIE_PRUEBA_LIMITE_USUARIOS` | Cupo inicial de contas totais de um condomínio em teste | `25` |
| `VIE_PRUEBA_DIAS_AVISO` | Dias antes de `fin_en` para mostrar o aviso de vencimento no app e enviar o primeiro recordatório por e-mail | `5` |
| `VIE_PRUEBA_VERIFICACION_HORAS` | Horas de validade do link de confirmação do cadastro no teste | `24` |
| `VIE_PRUEBA_HMAC_KEY` | Chave HMAC opcional dedicada aos hashes de elegibilidade do teste; se faltar, usa-se a chave HMAC de PII (`VIE_PII_KEY` ou `VIE_SECRET`); girá-la impede detectar a reutilização de testes já usados | vazio |
| `VIE_SOPORTE_EMAIL` | E-mail visível de suporte no fallback manual e nos termos | `soporte@vie-app.co` |
| `VIE_VENTAS_EMAIL` | E-mail visível de vendas para organizações acima do limite de condomínios; o aviso é um link `mailto:` | `mariana.vazquez@vie-app.co` |
| `VIE_MERCADOPAGO_ACCESS_TOKEN_TEST` | Access Token de Mercado Pago Assinaturas para testes; usado fora de produção | vazio |
| `VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST` | Assinatura secreta de Webhooks para testes; valida `x-signature` | vazio |
| `VIE_MERCADOPAGO_ACCESS_TOKEN_PROD` | Access Token de Mercado Pago Assinaturas para produção | vazio |
| `VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD` | Assinatura secreta de Webhooks para produção; valida `x-signature` | vazio |
| `VIE_ENFORCE_ADMIN_2FA` | `1` exige TOTP de admin e superadmin; `0` só testes | `1` |
| `VIE_RATE_LIMIT` | `1` ativa limites de taxa (global e por rota); `0` para testes | `1` |
| `VIE_RATE_LIMIT_GLOBAL` | Rajada máxima por IP; `0` desativa só o limite global | `600` |
| `VIE_RATE_LIMIT_GLOBAL_VENTANA` | Segundos de recarga da rajada | `60` |
| `VIE_RATE_LIMIT_MAX_CLAVES` | Máximo de IPs em cada mapa de contadores | `10000` |
| `VIE_MAX_REQUEST_BYTES` | Tamanho máximo da requisição em bytes; `0` o desativa | `33554432` (32 MiB) |
| `VIE_CLIENT_IP_HEADER` | Cabeçalho de IP do proxy: vazio (socket), `x-real-ip`, `cf-connecting-ip`, `x-forwarded-for` | vazio |
| `VIE_PROXY_CONFIABLE` | `1` aceita o cabeçalho mesmo sem `VIE_TRUSTED_PROXIES` (só atrás de um edge) | vazio |
| `VIE_PROXY_HOPS` | Saltos confiáveis a partir da direita com `x-forwarded-for` | `1` |
| `VIE_TRUSTED_PROXIES` | IPs/CIDR de proxies cujo cabeçalho é aceito | vazio |
| `VIE_GEOIP_DB` | Caminho para a base MMDB local (GeoLite2-City ou DB-IP City Lite) usada para estimar cidade e país das páginas vistas; vazio = apenas cabeçalhos confiáveis ou «Sem cidade» | vazio |
| `VIE_DEFAULT_ORG_NAME` | Organização dos dados migrados | `Organización principal` |
| `VIE_DEFAULT_CONJUNTO_NAME` | Condomínio dos dados migrados | `Conjunto principal` |
| `VIE_DEFAULT_CONJUNTO_CODE` | Código de login desse condomínio | `principal` |
| `VIE_GITHUB_TOKEN` | Token para publicar os relatórios de suporte; sem ele ficam pendentes | vazio |
| `VIE_GITHUB_REPO` | Repositório onde são criadas as issues de suporte | `mapacho314/VIE` |
| `VIE_FEEDBACK_DIR` | Pasta local de anexos, fora de `app/static` | `data/feedback` |
| `VIE_DEVELOPER_EMAIL` | E-mail que recebe as capturas enviadas ao suporte por `/developer` | `soporte@vie-app.co` |
| `VIE_AGENTE_API_KEY` | Chave do modelo do assistente como backup se não houver uma salva no painel; sem nenhuma das duas responde indisponível | vazio |
| `VIE_AGENTE_MODELO` | Modelo do assistente | `deepseek-v4.1-flash` |
| `VIE_AGENTE_URL` | Base compatível com OpenAI do provedor | `https://opencode.ai/inference/go/openai/v1` |
| `VIE_AGENTE_VISION` | `1` só se o modelo configurado aceita imagens; as fotos são enviadas ao modelo com visão e, se não, ficam para o rascunho do Suporte | `0` |
| `VIE_WIKI_DIR` | Diretório local de wiki injetável (testes/operação local) | vazio |
| `VIE_WIKI_REMOTE` | Repositório Git da wiki que o assistente lê | `https://github.com/mapacho314/VIE.wiki.git` |
| `VIE_WIKI_BRANCH` | Branch da wiki | `master` |
| `VIE_WIKI_ALLOW_LOCAL` | Só testes/desenvolvimento: `1` permite remotos `file://`/`http://` e caminhos locais fora de produção | `0` |
| `VIE_WIKI_CACHE_DIR` | Cache do clone da wiki | temporário do sistema |

O serviço de mensagens é configurado em `/plataforma → Integrações de mensagens`. As variáveis
`VIE_SMTP_*` e `VIE_WHATSAPP_*` só são importadas uma vez ao iniciar se o banco ainda não tiver
credenciais; o guia completo está em [docs/integraciones.md](docs/integraciones.md). Na
Railway, os planos Free, Trial e Hobby bloqueiam a saída SMTP; o plano Pro ou superior a
habilita após reimplantar o serviço.

## Demo pelo celular

Para testar o scanner no celular, o app deve ser servido por HTTPS: a câmera só
funciona em um contexto seguro. Localmente, o uvicorn usa um certificado autoassinado emitido para
o IP da LAN (`192.168.x.x`). O navegador mostra um aviso de conexão não privada
("Connection is not secure", "La conexión no es privada") porque o certificado foi assinado pelo seu
PC, não por uma autoridade certificadora que o navegador reconheça. **É esperado e não é uma
falha do app.**

Em produção (Railway), o certificado é emitido por uma CA pública e o navegador o valida sem
aviso. O aviso só existe na demo local.

### Remover o aviso com mkcert

[mkcert](https://github.com/FiloSottile/mkcert) cria uma CA própria, a instala no PC e
emite um certificado para o IP. O celular deve confiar nessa mesma CA.

Com o celular e o PC na **mesma rede Wi-Fi**:

1. Instale o mkcert no PC (`choco install mkcert` ou o binário de
   [releases](https://github.com/FiloSottile/mkcert/releases)) e crie a CA local:

   ```powershell
   mkcert -install
   ```

2. Emita o certificado para o IP do PC. Troque `192.168.1.50` pelo que aparecer no
   `ipconfig` (Endereço IPv4). Os arquivos ficam fora do repo, no seu perfil:

   ```powershell
   mkdir $env:USERPROFILE\certs -Force
   mkcert -key-file $env:USERPROFILE\certs\192.168.1.50-key.pem `
     -cert-file $env:USERPROFILE\certs\192.168.1.50.pem `
     192.168.1.50
   ```

3. Copie a CA para o celular e instale-a como certificado de confiança. `mkcert -CAROOT` mostra
   a pasta; o arquivo é `rootCA.pem`.
   - **Android**: Configurações → Segurança → Criptografia e credenciais → Instalar um certificado →
     Certificado de CA → escolha `rootCA.pem`. O caminho muda conforme o fabricante.
   - **iOS**: envie `rootCA.pem` por AirDrop ou e-mail, instale-o em Ajustes → Perfil
     baixado e depois ative-o em Ajustes → Geral → Informações → Configurações de confiança de
     certificados.

4. Reinicie o uvicorn com esses arquivos, escutando na rede:

   ```powershell
   .venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers `
     --ssl-keyfile $env:USERPROFILE\certs\192.168.1.50-key.pem `
     --ssl-certfile $env:USERPROFILE\certs\192.168.1.50.pem
   ```

5. Abra `https://192.168.1.50:8000` no celular. O aviso desaparece e a câmera funciona.

Se o celular não carregar a página, verifique se está na mesma rede (uma rede de convidados ou
uma VLAN pode isolá-lo) e se o firewall do PC permite a porta 8000. O certificado
vale para esse IP: se o roteador o mudar no PC, emita-o novamente.

### O que não se faz

Não desative a verificação TLS para remover o aviso: nem `verify=False` no código, nem
`curl -k`, nem flags do navegador como `--ignore-certificate-errors`, nem marcar a
exceção permanente do Chrome ("You have chosen to turn off security warnings for this
site"). Isso enfraquece a conexão e esconde um problema real; a CA do mkcert é a solução.

`VIE_COOKIE_SECURE=1` é mantido na demo por HTTPS: com essa variável os cookies de
sessão só trafegam por HTTPS. Não a baixe para `0` para contornar o aviso (o aviso é do
certificado, não do cookie): o certificado do mkcert permite usar HTTPS sem aviso. No
fluxo HTTP de [Começar localmente](#começar-localmente), por outro lado, a variável fica em `0`: o
navegador não envia cookies `Secure` por HTTP e o login falha.

## Implantação gratuita

A Railway executa o serviço e o Postgres do projeto. O repo inclui
[`railpack.json`](railpack.json), que fixa a inicialização do uvicorn com
`--no-proxy-headers`, e [`.python-version`](.python-version), que fixa Python 3.15.3. O
Railpack detecta `pyproject.toml` e `uv.lock` e constrói a imagem com uv sem `Dockerfile` próprio. O plano
Free da Railway custa 0 USD por mês, inclui 5 USD de uso mensal e suspende os serviços após
5 a 10 minutos sem tráfego de saída; a requisição seguinte os desperta.

> **E-mail SMTP no plano gratuito.** Na Railway, os planos Free, Trial e Hobby bloqueiam a
> saída SMTP; o plano Pro ou superior a habilita e exige reimplantar o serviço.
> `Probar conexión` e os envios SMTP falham mesmo com o Gmail bem configurado, e os convites
> ficam disponíveis como link manual. Para e-mail automático, suba para o plano Pro ou
> integre um provedor por API HTTPS, que hoje não está implementado. Requisitos do Gmail e
> alternativas em
> [docs/integraciones.md](docs/integraciones.md#requisitos-del-proveedor-y-de-red).

### Passo 1 — Projeto e banco de dados na Railway

1. Crie uma conta em [railway.com](https://railway.com) com sua conta GitHub e um projeto
   novo.
2. No projeto, **New → Database → PostgreSQL**. A Railway cria o serviço Postgres com
   `DATABASE_URL` na rede privada e `DATABASE_PUBLIC_URL` no proxy TCP público.
3. Anote o nome do serviço Postgres (por padrão `Postgres`). Você o usará na referência do
   serviço web `${{Postgres.DATABASE_URL}}`.

### Passo 2 — Criar o serviço web a partir do repo

1. No projeto, **New → GitHub Repo** → selecione `mapacho314/VIE`. A Railway constrói com
   Railpack usando `railpack.json`.
2. Em **Settings → Networking → Public Networking**, clique em **Generate Domain**. A
   Railway atribui uma URL como `https://vie-production-xxxx.up.railway.app` e expõe
   `RAILWAY_PUBLIC_DOMAIN` sem esquema: o app acrescenta `https://` e a usa como reserva
   para os links de convite mesmo que você não salve uma URL. Para confirmar uma URL ou usar
   um domínio próprio, salve-a em `/plataforma → Integrações de mensagens`; a URL salva tem
   prioridade sobre o domínio da Railway.
3. Em **Variables** do serviço web, defina:
   - `VIE_DATABASE_URL` = `${{Postgres.DATABASE_URL}}` (referência ao serviço Postgres;
     ajuste o nome se o mudou).
   - `VIE_SECRET`, `VIE_CREDENTIALS_KEY` e `VIE_PII_KEY`: gere cada uma com
     `python -c "import secrets; print(secrets.token_urlsafe(48))"` para `VIE_SECRET` e
     `secrets.token_urlsafe(32)` para as outras duas. `VIE_CREDENTIALS_KEY` cifra as
     credenciais SMTP/Twilio e a chave API do assistente; `VIE_PII_KEY` cifra a PII e deve
     ser guardada fora da Railway (sem ela a PII não é decifrada; se faltar, o app a deriva
     de `VIE_SECRET` com aviso).
   - `VIE_COOKIE_SECURE=1`.
   - `VIE_CLIENT_IP_HEADER=x-real-ip` e `VIE_PROXY_CONFIABLE=1`: a Railway termina TLS na
     borda e encaminha `X-Real-IP` com o IP do cliente (veja
     [docs/seguridad-ddos.md](docs/seguridad-ddos.md)).
   - `VIE_GITHUB_REPO=mapacho314/VIE` e, se quiser publicar relatórios de suporte,
     `VIE_GITHUB_TOKEN` com `issues:write` e `contents:write`; sem token os relatórios ficam
     pendentes.
   - `VIE_FEEDBACK_DIR=data/feedback`. Sem volume o disco é efêmero: para conservar anexos
     entre reimplantações, monte um volume em **Settings → Volumes** e aponte
     `VIE_FEEDBACK_DIR` para dentro dele.
   - Se usar o modo desenvolvedor, o vídeo e o JSON são salvos no equipamento local
     escolhido no navegador; o servidor não precisa de volume nem espaço para as capturas.
   - Opcionais: `VIE_MERCADOPAGO_ACCESS_TOKEN_PROD`, `VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD` e as
     variáveis legadas `VIE_SMTP_*`, `VIE_WHATSAPP_*` se você vem de configuração por
     ambiente.
   - Não defina `RAILWAY_PUBLIC_DOMAIN`, `RAILWAY_GIT_COMMIT_SHA` nem `PORT`: a Railway as
     injeta. O app usa `RAILWAY_GIT_COMMIT_SHA` em `/health` e nos relatórios.
4. Em **Settings → Deploy → Healthcheck Path**, defina `/health`. O endpoint valida app,
   banco de dados e commit, e não consome o limite de taxa.
5. Clique em **Deploy**. A primeira compilação instala as dependências fixadas em `uv.lock`. HTTPS
   está incluído, então a câmera do vigilante funciona. Se o deploy falhar, verifique os
   logs de build; se o app iniciar mas `/health` retornar 503, verifique `VIE_DATABASE_URL`
   e se o serviço Postgres está ativo.

> **Variáveis e blueprint.** O repo não inclui um blueprint da Railway: a compilação e a
> inicialização ficam em `railpack.json`, e as variáveis e segredos são definidos no painel
> do serviço. `railpack.json` instala `git` no runtime para que o assistente de suporte
> clone a wiki.

### Passo 3 — Criar o superadministrador

Copie `DATABASE_PUBLIC_URL` do serviço Postgres (ou abra um túnel com
`railway connect postgres --tunnel-only` usando a CLI da Railway) e execute do seu PC:

```powershell
$env:VIE_DATABASE_URL = "<DATABASE_PUBLIC_URL da Railway>"
$env:VIE_SEED_CLAVE = "una-clave-segura"
.venv\Scripts\python seed_platform.py --usuario jefe --nombres "María" --apellidos "Pérez"
```

Sem `VIE_SEED_CLAVE` o script pede a senha pelo console. `--clave` continua existindo para
automação, mas deixa a senha no histórico do shell e na lista de processos.

Entre com código `plataforma` e crie em `/plataforma` a organização, o condomínio e seu
primeiro administrador por convite. Esse administrador já entra com o código do condomínio.

> O seed migra o esquema (colunas e índices). Pare o serviço antes de executá-lo
> contra um banco em uso.

### Migrar dados do Neon

Se você já tem dados no Neon, exporte-os antes de mudar o tráfego para o serviço novo:

1. Faça um dump lógico com `pg_dump` do seu PC:
   `pg_dump "<connection string do Neon>" --format=custom --no-owner --file=vie-neon.dump`.
2. Crie um banco vazio na Railway e restaure:
   `pg_restore --no-owner --dbname="<DATABASE_PUBLIC_URL da Railway>" vie-neon.dump`.
3. Pare o serviço web durante a cópia final para não perder escritas e depois aponte a
   Railway para o Postgres com `VIE_DATABASE_URL`. Se você usa webhooks do Mercado Pago,
   atualize a URL pública no painel deles.

> Restaurar sobre um banco em uso é uma operação destrutiva: exige aprovação prévia do
> mantenedor humano por operação (`AGENTS.md`). O procedimento de backup e a verificação
> estão em [docs/runbook-respaldos.md](docs/runbook-respaldos.md).

## Importar usuários por CSV

Administração → "Importar usuários de CSV". Há um arquivo de exemplo pronto para copiar
no próprio app: `/static/ejemplo_usuarios.csv`.

### Formato

A primeira linha deve ser exatamente o cabeçalho, nesta ordem:

| Coluna | Obrigatória | Regras |
|---|---|---|
| `nombres` | Sim | Nomes |
| `apellidos` | Sim | Sobrenomes |
| `usuario` | Sim | snake_case: minúsculas e dígitos, palavras separadas por um sublinhado (`laura_restrepo`); 3 a 50; não pode se repetir dentro do condomínio |
| `clave` | Sim | Mínimo 8 caracteres. O usuário pode alterá-la depois em "Minha senha" |
| `rol` | Sim | `residente`, `guarda`, `piscina` ou `admin` |
| `torre` | Somente moradores | String alfanumérica da torre, por exemplo `B`, `A1` ou `PH` (vazia para vigilante, piscina e admin). Se o condomínio não usa torre, a coluna deve existir mas seu valor é ignorado |
| `apartamento` | Somente moradores | String alfanumérica, por exemplo `502`, `A1` ou `101-A` (vazia para vigilante, piscina e admin) |
| `celular` | Não | WhatsApp dos avisos de pacotes: 7 a 15 dígitos; o perfil do país decide o prefixo e as regras (Colômbia: 10 dígitos que começam com 3 recebem 57; México: 10 nacionais recebem 52; Estados Unidos e Canadá: 10 nacionais recebem 1, com `+1` compartilhado; Brasil: 11 nacionais recebem 55) |
| `email` | Não | E-mail dos avisos de pacotes. Só se antes vier `celular`. Salvo em minúsculas |

Exemplo de 8 colunas, sem e-mail:

```csv
nombres,apellidos,usuario,clave,rol,torre,apartamento
Camila,Rojas,camilar,clave123,residente,3,301
Pedro,Gómez,pgomez,clave456,guarda,,
Laura,Restrepo,lrestrepo,clave789,residente,5,1204
Sofía,Marín,smarin,clave321,piscina,,
```

Com e-mail, o arquivo adiciona `celular` e `email` depois de `apartamento`:

```csv
nombres,apellidos,usuario,clave,rol,torre,apartamento,celular,email
Camila,Rojas,camilar,clave123,residente,3,301,300 123 4567,persona@correo.com
Pedro,Gómez,pgomez,clave456,guarda,,,,
```

### Regras e dicas

- Espaços ao redor dos valores são tolerados, mas o limpo é não colocá-los.
- O usuário vai em **snake_case**: minúsculas e dígitos, palavras separadas por um único
  sublinhado. Maiúsculas são convertidas em minúsculas; hífens, pontos, espaços ou sublinhados
  seguidos são rejeitados com o número da linha.
- Codificação UTF-8. Do Excel: "Salvar como → **CSV UTF-8 (delimitado por vírgulas)**".
  Atenção: no Excel em português NÃO use "CSV (delimitado por ponto e vírgula)" — o importador espera
  vírgulas (também aceita o CSV clássico do Windows, codificação cp1252).
- As linhas vazias são ignoradas. `celular` e `email` são opcionais; se usar `email`, a
  coluna `celular` deve vir antes. Não adicione mais colunas nem mude a ordem.
- Um e-mail inválido rejeita só essa linha; o resto do arquivo é importado igual.
- O CSV cria contas ativas com a senha indicada. Para contas novas uma a uma, use
  **Criar conta** em `/admin/cuentas`: ficam pendentes até aceitar seu convite.
- Um morador exige apartamento; se o condomínio usa torre, também a torre. Vigilante,
  piscina e admin deixam esses campos vazios. Se o condomínio desativou a torre, a coluna
  `torre` deve existir mas pode ir vazia (seu valor é ignorado; veja
  [docs/configuracion-conjunto-pt.md](docs/configuracion-conjunto-pt.md)).
- Se uma linha falhar (usuário repetido, papel inválido, senha curta, e-mail inválido...), o
  resto é importado igual e no final os erros são listados com seu número de linha.

Pronto: entre em `https://vie-XXXX.up.railway.app` com o código do condomínio e o
administrador convidado (ou crie moradores e vigilantes por CSV), e configure as integrações
de mensagens em `/plataforma` quando quiser envios automáticos.

### Despertar do serviço gratuito

A Railway suspende o serviço gratuito após 5 a 10 minutos sem tráfego de saída e o reativa
com a requisição seguinte; a primeira inicialização pode demorar. Ao iniciar, o app abre a
porta HTTP sem esperar pelas migrações: a preparação do banco roda em segundo plano,
`/health`, `/i18n` e `/static` respondem imediatamente, e as demais rotas esperam até que o
esquema esteja pronto (ou retornam 503 com `Retry-After` se a espera superar 75 segundos). A
conexão ao Postgres tem um timeout de 10 segundos, cada tentativa de inicialização é cortada
aos 60 segundos e os erros de conexão são repetidos a cada 5 segundos até 12 tentativas,
para que um Postgres da Railway suspenso não deixe a inicialização pendurada sem abrir a
porta. Se se esgotarem as tentativas, as rotas retornam 503 imediatamente e o log registra
`arranque_db_fallo`.

Se o serviço não responder ou responder `503`, verifique os logs do deploy e do app na
Railway e se o serviço Postgres está ativo. O plano Free inclui 5 USD de uso mensal; se
acabar, os serviços param até o próximo ciclo. Este comportamento do app não evita a
suspensão do plano gratuito.

## Importar pacotes por CSV durante uma queda

Se o app não estiver disponível, a portaria registra as recepções na planilha CSV
[`docs/plantilla-paquetes-contingencia.csv`](docs/plantilla-paquetes-contingencia.csv)
(disponível para download em `/admin/paquetes/csv` com **Baixar planilha CSV**). Quando o
serviço voltar, a administração entra em `/admin/paquetes/csv`, envia o arquivo, revisa a
pré-visualização linha por linha e confirma a importação. O guia completo para portaria e
administração está em
[`docs/contingencia-paquetes-csv-pt.md`](docs/contingencia-paquetes-csv-pt.md) e sua versão em
inglês em
[`docs/contingencia-paquetes-csv-en.md`](docs/contingencia-paquetes-csv-en.md).

- **Formato:** CSV UTF-8 separado por vírgulas, máximo 1 MB e 1000 linhas de dados. O
  cabeçalho é
  `fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica`.
  A data e a hora são escritas no fuso horário efetivo do condomínio (`AAAA-MM-DD HH:MM`).
  Se o condomínio não usa torre, `torre` pode ir vazia ou ser omitida; aceitam-se os
  rótulos configurados de torre e apartamento e valores alfanuméricos como `A1`, `PH` ou
  `101-A`.
- **Moradores e terceiros:** o morador é identificado por `usuario` ou por correspondência
  exata de nomes, sobrenomes e localização; se não existir ou for ambíguo, a linha é rejeitada.
  Os terceiros são criados com `tercero=True` e os dados disponíveis.
- **Status:** só são importadas recepções (`estado` vazio ou `en_porteria`). As linhas com
  `entregado`, `devuelto` ou `cancelado` são rejeitadas com um motivo claro: a entrega ou
  cancelamento é concluído na portaria com o fluxo normal. Os pacotes importados ficam
  em `en_porteria`, aparecem no histórico e são entregues como qualquer outro.
- **Idempotência:** enviar o mesmo arquivo novamente não duplica pacotes. Cada linha é
  reconhecida por `marca_unica` ou por um hash determinístico de seu conteúdo, e um rastreio de um
  pacote que continua na portaria também impede duplicação; um rastreio de um pacote entregue,
  cancelado ou histórico pode ser reutilizado.
- **Sem avisos:** os pacotes importados de uma contingência não disparam avisos imediatos
  nem lembretes automáticos ao morador.
- **Auditoria:** cada importação confirmada fica no controle de edições com o
  usuário, a data, quantas linhas foram criadas, duplicadas ou rejeitadas e a referência do
  arquivo; o conteúdo das linhas não é salvo.
- **Permissões:** só o papel `admin` do condomínio pode pré-visualizar e importar, e os
  dados ficam isolados por `conjunto_id`.

## Segurança

- Senhas com bcrypt (mínimo 8), sessões assinadas com expiração, autorização por condomínio,
  por papel e por proprietário.
- 2FA TOTP obrigatório para administração e plataforma ([guia](docs/2fa-admin-pt.md)); QR
  assinados com HMAC (sal separado) e uso único.
- Sessão única por conta: concluir o login em outro dispositivo encerra as sessões
  anteriores ([guia](docs/sesion-unica-pt.md)); o dispositivo deslocado vê um aviso em
  `/login` e suas ações JSON respondem `401` com detalhe próprio.
- Limite global por IP (token bucket configurável, `429` com `Retry-After`), limites por
  rota para login, 2FA, convite, escaneamentos, troca de senha e integrações, e tamanho
  máximo de requisição (`413`) com memória limitada ou backend distribuído em Redis
  (`VIE_REDIS_URL`, política `fail_closed` por padrão em rotas críticas). O IP do cliente
  é resolvido com política de proxy para Railway (`X-Real-IP` e uvicorn sem proxy
  headers); veja [docs/seguridad-ddos.md](docs/seguridad-ddos.md).
- Monitoramento somente leitura de sequências `INT4` no PostgreSQL
  (`/api/plataforma/secuencias` e manutenção periódica) com script opt-in e runbook de
  migração para `BIGINT`; veja [docs/runbook-bigint.md](docs/runbook-bigint.md).
- Armazenamento de objetos opcional compatível com S3/Cloudflare R2/MinIO
  (`VIE_STORAGE_BACKEND=s3`) via SigV4 sobre `httpx`, com guarda de criptografia PII antes
  do envio, leitura dupla, fila transacional de purga (`storage_delete_queue`) e cache
  `ETag`/`304` em logos; veja [docs/almacenamiento-objetos.md](docs/almacenamiento-objetos.md).
- Cabeçalhos de segurança (CSP, HSTS...), fotos validadas e sem EXIF.
- Convites de uso único com token HMAC e vencimento em 72 horas; links ativos anteriores continuam sendo verificados até serem regenerados.
- PII cifrada em repouso e com HMAC cego para buscas exatas, com migração idempotente, rotação de chave e redação em logs ([política](docs/pii-pt.md)).
- Logs JSON, `/health`, retenção de 12 meses para visitas e pacotes, 30 dias para
  fotos de pacotes e 12 meses para fotos de suporte de documento (cifradas), CI com
  pytest, Bun (lint, check, test e formato), pip-audit e backups verificados.

**Análise estática.** O CodeQL revisa `main` com [Code Scanning](https://github.com/mapacho314/VIE/security/code-scanning).
Depois de cada merge as alertas abertas são revisadas: são corrigidas ou descartadas com a
justificativa técnica registrada na alerta. Os comentários `codeql[...]` no código não
silenciam a análise.

Auditoria completa e mapeamento para SOC 2 / Lei 1581 em
[auditoria_seguridad.md](auditoria_seguridad.md). Como reportar uma vulnerabilidade:
[SECURITY.md](SECURITY.md).

## Testes e CI

```powershell
.venv\Scripts\python -m pytest
bun install
bun run hooks:install
bun test
bun lint
bun check
bun fmt --check
```

`bun run hooks:install` configura `core.hooksPath=.githooks` localmente no clone. A
partir daí, `.githooks/pre-commit` executa `bun install --frozen-lockfile --ignore-scripts`
e `bun run precommit` (`bun fmt --check`, `bun lint`, `bun check` e `bun test`) em cada
commit, as mesmas verificações do job `js`; não executa `pytest` para não bloquear o
commit com a suíte completa, que continua no CI. Se `bun fmt --check` falhar, execute
`bun fmt`, adicione as mudanças e tente o commit novamente. O hook pode ser ignorado com
`git commit --no-verify`; o CI continua sendo a barreira final.

Cada push e cada PR executam em [`.github/workflows/ci.yml`](.github/workflows/ci.yml) a
suíte completa de `pytest` contra SQLite e contra PostgreSQL, as verificações de
JavaScript/TypeScript com Bun (`js`: `bun fmt --check`, `bun lint`, `bun check`, `bun test`)
e `pip-audit`. Os checks obrigatórios são `tests` e `pip-audit`: uma atualização de
dependências que quebre o PostgreSQL ou introduza uma vulnerabilidade conhecida não é
mesclada. O `pip-audit` roda depois de `tests` e `js` (`needs: [tests, js]`) e, se terminou
há mais de 10 minutos ou `main` recebeu commits novos, o CI é reexecutado no SHA da PR
antes do merge; o GitHub não oferece fila de
merge para repositórios de contas pessoais. As actions estão fixadas por SHA e o Dependabot
ativa o auto-merge em suas PRs e o workflow as aprova automaticamente salvo se uma pessoa
solicitou mudanças; o merge aguarda esses checks.

Enquanto o Pillow 13.0.0 não tiver uma versão corrigida publicada para `CVE-2026-137940`,
o `pip-audit` ignora esse ID com uma exceção justificada em `ci.yml` e registrada em
[`SECURITY.md`](SECURITY.md); o issue #293 acompanha a remoção.

O workflow que ativa esse auto-merge,
[`.github/workflows/dependabot-auto-merge.yml`](.github/workflows/dependabot-auto-merge.yml),
usa `pull_request_target` porque precisa do token de escrita do repo base e não executa
código da PR. Desde 2 de dezembro de 2026 o GitHub bloqueia esse evento por padrão nos
repos públicos; o repo o permite apenas para esse arquivo com uma política de Actions
(`Permitir pull_request_target en dependabot-auto-merge`) que não vive no Git. Se faltar, cada
execução termina em `startup_failure`, com 0 jobs e sem logs. Para recriá-la, e para ver por que
`pull_request` e `workflow_run` foram descartados, consulte
[`docs/dependabot-auto-merge.md`](docs/dependabot-auto-merge.md).

[OpenCodeReview](https://open-codereview.ai/) revisa também o diff de uma PR e publica os
achados como comentários (`.github/workflows/ocr-review.yml`). A revisão é invocada com
um comentário explícito: abrir ou atualizar uma PR não a dispara por si só, porque cada
execução consome orçamento do modelo. Só um mantenedor do repositório com permissão
`admin`, `maintain` ou `write` —ou um agente ou orquestrador autorizado por ele que comenta com
sua conta— a invoca escrevendo `/open-code-review` ou `@open-code-review` na PR. O
mantenedor pré-autoriza seus agentes a fazê-lo após cada abertura, atualização ou push,
sem intervir em cada rodada; o fluxo é automático para seus agentes. A barreira é que
só uma conta de mantenedor pode invocá-lo: o workflow consulta a permissão com a API
do GitHub e ignora bots, comentários fora de uma PR e autores sem permissão de mantenedor.
Para ativá-lo, configure em GitHub → *Settings → Secrets and variables → Actions*:

| Tipo | Nome | Valor |
|---|---|---|
| Secret | `OCR_LLM_URL` | Endpoint do modelo (por exemplo, `https://api.openai.com/v1/chat/completions`) |
| Secret | `OCR_LLM_AUTH_TOKEN` | Token do provedor |
| Variable | `OCR_LLM_MODEL` | Nome do modelo |
| Variable | `OCR_LLM_USE_ANTHROPIC` | `true` para Claude; `false` ou vazio para OpenAI-compatible |

Sem essas credenciais o job de OCR é omitido com um aviso e o CI continua verde.
O OpenCodeReview revisa o diff com um modelo; não executa o app nem substitui os testes. O
detalhe do disparo, a verificação de permissões e o motivo do controle de custo estão em
[`docs/revision-opencode-review.md`](docs/revision-opencode-review.md).

Se você usa o **OpenCode Go**, o endpoint é
`https://opencode.ai/inference/go/openai/v1/chat/completions`, o modelo
`deepseek-v4.1-flash` e `OCR_LLM_USE_ANTHROPIC=false`. Crie uma **service account key** no
OpenCode Console para o CI. O workflow já envia o header `x-opencode-session` que o Go
requer.

## Contribuir

Qualquer pessoa pode abrir uma issue ou uma PR; não precisa de autorização prévia. Quem não
tem permissão de escrita trabalha a partir de um fork.

O projeto segue estas regras:

- **Issue e PR**: toda mudança nasce de uma issue. A PR a vincula com `Closes #N` e segue o
  [template](.github/PULL_REQUEST_TEMPLATE.md). Nunca se faz push direto em `main`.
- **Documentação na mesma PR**: `README.md`, `docs/`, `.env.example` e `/acerca` são
  atualizados quando a mudança os afeta. Se não se aplica, a PR diz isso com o motivo.
- **Qualidade**: antes de pedir revisão, o CI deve passar e o OpenCodeReview não deve ter
  achados pendentes (é invocado pelo agente autorizado do mantenedor com
  `/open-code-review` na PR). Depois de cada merge as alertas do
  [Code Scanning](#segurança) são revisadas e corrigidas ou descartadas com justificativa.
- **Frontend**: Jinja2 e JavaScript vanilla, sem bundler nem framework, com o Zen de Python
  como guia de estilo.
- **Merge**: só o mantenedor (`@mapacho314`) aprova ou faz merge de PRs. Se o mantenedor pedir para ativar o auto-merge, esse pedido equivale à sua aprovação; o agente conclui o merge quando os checks, o Code Scanning e o OpenCodeReview estiverem verdes.

As regras completas —documentação, stacks de PRs, modo assembleia com perfis funcionais e
frontend— estão em [AGENTS.md](AGENTS.md); o protocolo, os modelos e o plano de avaliação
da assembleia estão em [docs/modo-asamblea.md](docs/modo-asamblea.md) (espanhol e inglês).
Problemas de segurança não vão para uma issue pública: use [SECURITY.md](SECURITY.md).

## Licença

[MIT](LICENSE) — use, adapte e melhore. Feito com o coração, para quem cuida da
porta.
