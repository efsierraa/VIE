**Idioma / Language:** [Español](Home) | [English](Home-en) | Português | [Français](Home-fr)

# VIE — documentação de usuário

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

O VIE é um aplicativo para a portaria de condomínios residenciais: visitas com passe QR, encomendas com foto e reclamação, piscina, contas e suporte. Esta wiki explica como o aplicativo é usado e operado, organizada por papel e por módulo.

Para instalar, desenvolver, implantar, fazer backup ou auditar segurança, consulte o [README do repositório](https://github.com/mapacho314/VIE/blob/main/README.pt.md) e a pasta [`docs/`](https://github.com/mapacho314/VIE/tree/main/docs). O escopo desta wiki em relação à documentação técnica está em [o que se publica aqui](#o-que-se-publica-aqui).

![Menu flutuante do app com as seções do papel, Assistente de suporte e Sobre.](home-menu-pt.webp)

*Exemplo do app: Menu flutuante do app com as seções do papel, Assistente de suporte e Sobre.*

## Por papel

| Papel | O que faz | Página |
|---|---|---|
| **Guarda** | Registra entradas e saídas de visitas, entrega encomendas e atende disputas na portaria. | [Guarda](guarda-pt) |
| **Administração e conselho** | Administra contas, supervisiona o histórico, controla edições, reemite passes e gerencia o suporte. | [Administração](administracion-pt) |
| **Administração multi-condomínio** | Opera vários condomínios de uma mesma organização com uma única conta (`org_admin`), um só 2FA e um seletor no cabeçalho. | [Multi-condomínio](multi-conjunto-pt) |
| **Morador** | Cria passes de visita, compartilha o código com seu visitante e confirma ou disputa suas encomendas. | [Morador](residente-pt) |
| **Empresa de segurança e plataforma** | Opera vários condomínios: organizações, condomínios, contas e configuração de mensagens. | [Empresa de segurança](empresa-de-seguridad-pt) |

![Tela /guarda para ler passes de visita com leitor USB ou câmera, escolher Entrada ou Saída e ver visitas ativas.](guarda-visitas-pt.webp)

*Exemplo do app: Tela /guarda para ler passes de visita com leitor USB ou câmera, escolher Entrada ou Saída e ver visitas ativas.*

![Painel /admin com disputas abertas, métricas do dia, acesso ao assistente e cartão de encomendas por CSV.](admin-inicio-pt.webp)

*Exemplo do app: Painel /admin com disputas abertas, métricas do dia, acesso ao assistente e cartão de encomendas por CSV.*

![Tela /residente com encomendas na portaria, o formulário Nova visita e Minhas visitas.](residente-pt.webp)

*Exemplo do app: Tela /residente com encomendas na portaria, o formulário Nova visita e Minhas visitas.*

![Painel /plataforma do superadministrador com organizações, condomínios e busca.](plataforma-pt.webp)

*Exemplo do app: Painel /plataforma do superadministrador com organizações, condomínios e busca.*

## Por módulo

| Módulo | O que cobre | Página |
|---|---|---|
| **Visitas QR** | Passe de uso único, entrada e saída, visitas ativas, edição e fechamento automático. | [Visitas](visitas-pt) |
| **Encomendas** | Recebimento com foto, aviso ao morador, entrega segura por QR, disputas, autoconfirmação e importação CSV de encomendas recebidas durante uma queda. | [Encomendas](paquetes-pt) |
| **Piscina** | Entradas e saídas de adultos, crianças e convidados, com acompanhante obrigatório. | [Piscina](piscina-pt) |
| **Contas e convites** | Criação de contas, convites de 72 horas, senhas, 2FA e permissões por papel. | [Contas](cuentas-pt) |
| **Assinaturas** | Compra, teste gratuito de 30 dias, ativação, renovação, carência e pagamento manual do serviço hospedado; o código continua MIT e auto-hospedável. | [Administração](administracion-pt) |
| **Suporte** | Relatos com capturas ou vídeo que são publicados como issues do GitHub. | [Suporte](soporte-pt) |
| **Assistente de suporte** | Dúvidas de uso respondidas apenas com a wiki, com voz, fotos opcionais, referências, limite diário, chave do provedor configurável na plataforma e rascunho para Suporte. | [Assistente de suporte](asistente-de-soporte-pt) |
| **Documentos de identidade** | Tipos por país: Colômbia por código ou foto; México, Estados Unidos, Canadá e Brasil com número manual e foto de comprovação (incluído `PID` no Canadá). | [Documentos de identidade](documentos-de-identidad-pt) |

![Passe de visita pronto com QR ou código de barras, código curto, vigência e ações para compartilhar ou reenviar.](residente-pase-pt.webp)

*Exemplo do app: Passe de visita pronto com QR ou código de barras, código curto, vigência e ações para compartilhar ou reenviar.*

![Tela /guarda/paquetes com o cartão Ler código e a lista de encomendas pendentes na portaria.](guarda-paquetes-pt.webp)

*Exemplo do app: Tela /guarda/paquetes com o cartão Ler código e a lista de encomendas pendentes na portaria.*

![Tela /piscina com os grupos atualmente na piscina, busca e o botão Sair com suas crianças.](piscina-ahora-pt.webp)

*Exemplo do app: Tela /piscina com os grupos atualmente na piscina, busca e o botão Sair com suas crianças.*

![Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.](admin-cuentas-pt.webp)

*Exemplo do app: Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.*

![Página pública de vendas com planos, teste grátis de 30 dias e aviso de dados pessoais.](suscribirse-pt.webp)

*Exemplo do app: Página pública de vendas com planos, teste grátis de 30 dias e aviso de dados pessoais.*

![Formulário /soporte para enviar erro, sugestão ou outro relato com anexos e consentimento.](soporte-pt.webp)

*Exemplo do app: Formulário /soporte para enviar erro, sugestão ou outro relato com anexos e consentimento.*

![Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.](asistente-dialogo-pt.webp)

*Exemplo do app: Diálogo Assistente de suporte com resposta, referências da wiki e uma imagem de exemplo do app.*

![Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.](documento-campo-pt.webp)

*Exemplo do app: Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.*

## Limites de uso e mensagens frequentes

- `429` com `Retry-After`: o aplicativo recebeu solicitações demais em pouco tempo pela sua conexão ou você ultrapassou as tentativas permitidas em uma rota protegida (por exemplo, o código 2FA). Aguarde os segundos indicados em `Retry-After` e tente novamente; não continue enviando solicitações.
- `413`: o envio ultrapassa o tamanho máximo permitido. Se ocorrer ao enviar um relato de suporte, verifique se os anexos não ultrapassam 25 MB no total.

## Dispositivos e requisitos

O VIE é usado pelo navegador, sem instalar aplicativos para moradores nem visitantes.

- **Celular:** navegador atualizado; Android com Chrome, Edge ou Firefox, e iPhone ou iPad com Safari. A câmera exige HTTPS e permissão do navegador. No Android pode ser instalado como aplicativo (PWA).
- **Computador:** portaria e administração funcionam no navegador (Chrome, Edge, Firefox ou Safari atualizado).
- **Melhor desempenho na portaria:** câmera web 1080p e leitor USB ou Bluetooth de códigos de barras em modo teclado (envia o código como teclado e termina com Enter ou Tab). A câmera lê QR e códigos de barras; o código curto pode ser digitado como alternativa.
- Um leitor que só use USB-COM/serial ou HID POS não pode ser lido: precisa de modo teclado ou da câmera.

![Tela /guarda para ler passes de visita com leitor USB ou câmera, escolher Entrada ou Saída e ver visitas ativas.](guarda-visitas-pt.webp)

*Exemplo do app: Tela /guarda para ler passes de visita com leitor USB ou câmera, escolher Entrada ou Saída e ver visitas ativas.*

## Idioma da interface

O cabeçalho inclui um seletor com bandeiras (uma bandeira híbrida da Colômbia e do México para espanhol, Estados Unidos para inglês, Brasil para português e Canadá para francês) e as siglas **ES**, **EN**, **PT** e **FR**. A interface está disponível em espanhol neutro da América Latina (LATAM), inglês dos Estados Unidos, português do Brasil e francês do Canadá. O espanhol é neutro da América Latina (LATAM), não da Espanha. Ao escolher uma opção, a tela recarrega no idioma escolhido sem mudar de rota e a preferência fica salva neste navegador por um ano e, com a sessão iniciada, também na conta para os avisos de pacotes e os convites; o espanhol é o idioma padrão. O seletor funciona com teclado e leitor de tela, e o idioma ativo fica destacado.

![Entrada com código do condomínio, usuário, senha e seletor de idioma no cabeçalho.](login-pt.webp)

*Exemplo do app: Entrada com código do condomínio, usuário, senha e seletor de idioma no cabeçalho.*

## O que se publica aqui

- **Nesta wiki:** fluxos de usuário e operação por papel e por módulo, estados, requisitos, mensagens visíveis, configuração operacional de alto nível e regras de negócio.
- **Só no repositório:** desenvolvimento e arquitetura, implantação, variáveis de ambiente, backups e restauração, segurança e auditoria, evidência de QA, experimentos e configuração detalhada de provedores (SMTP, Twilio, token do GitHub).
- **Regra de atualização:** as páginas-fonte vivem em `docs/wiki/` do repositório e são publicadas por um workflow ao integrar mudanças em `main`. As mudanças são feitas por PR no repositório; editar uma página diretamente no GitHub é sobrescrito na próxima sincronização. Detalhes em [wiki-publicacion.md](https://github.com/mapacho314/VIE/blob/main/docs/wiki-publicacion.md).
