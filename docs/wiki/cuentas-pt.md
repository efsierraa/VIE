**Idioma / Language:** [Español](cuentas) | [English](cuentas-en) | Português | [Français](cuentas-fr)

# Contas e convites

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

As contas pertencem a um condomínio e têm um destes papéis: `admin` (administração), `guarda`, `residente` ou `piscina`. A superadministração da plataforma usa um código de acesso à parte (`plataforma`) e não é uma conta de condomínio. Ver [Empresa de segurança e plataforma](empresa-de-seguridad-pt).

| Papel | Onde trabalha | Torre/apto |
|---|---|---|
| `admin` | `/admin`, `/admin/cuentas`, `/admin/historial`, `/admin/soporte`. | Não exigidos. |
| `guarda` | `/guarda` e `/guarda/paquetes`. | Não exigidos. |
| `residente` | `/residente`. | Apartamento obrigatório; torre se o condomínio a usa. |
| `piscina` | `/piscina`. | Não exigidos. |

A administração decide em `/admin` → **Configuração do condomínio** se o condomínio usa torre e como se chamam os campos de torre e apartamento. Os rótulos mudam formulários, tabelas, filtros, passes, mensagens e exportação sem reescrever dados históricos. Se a torre estiver desativada, o campo desaparece de cadastros e edição, os moradores são guardados apenas com apartamento e as contas históricas conservam sua torre visível. Ver [`docs/configuracion-conjunto-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-pt.md) e sua versão em inglês [`docs/configuracion-conjunto-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-en.md).

![Entrada com código do condomínio, usuário, senha e seletor de idioma no cabeçalho.](login-pt.webp)

*Exemplo do app: Entrada com código do condomínio, usuário, senha e seletor de idioma no cabeçalho.*

## Cadastro de uma conta

Em `/admin/cuentas` (administração do condomínio) ou `/plataforma` (primeiro administrador de um condomínio):

1. A conta é criada **inativa** com nomes, sobrenomes, usuário, papel e pelo menos um contato: e-mail ou celular móvel com WhatsApp.
2. O aplicativo tenta enviar o convite por **e-mail** e, se faltar, estiver desligado ou falhar, por **WhatsApp**. Nunca envia ambos se o primeiro tiver sucesso.
3. Se não houver canal configurado ou se ele falhar, a conta não é revertida: o link do convite é mostrado uma única vez com **Copiar link**, **Abrir WhatsApp** e **Abrir e-mail**.
4. O convidado abre `/invitacion/<token>`, define sua senha (8 a 72 caracteres; acentos e emojis contam como vários), fica ativo e entra por `/login` com o código do condomínio.

```mermaid
stateDiagram-v2
  [*] --> pendiente: Conta criada com convite
  pendiente --> activa: Convidado define sua senha
  pendiente --> pendiente: Reenviar / novo convite (invalida o anterior)
  pendiente --> inactiva: Desativar (revoga o link)
  activa --> inactiva: Desativar
  inactiva --> activa: Ativar
```

![Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.](admin-cuentas-pt.webp)

*Exemplo do app: Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.*

![Lista de contas do condomínio com papel, status, convite e ações de administração.](admin-cuentas-lista-pt.webp)

*Exemplo do app: Lista de contas do condomínio com papel, status, convite e ações de administração.*

![Página do convite onde a pessoa convidada define a senha antes do primeiro acesso.](invitacion-pt.webp)

*Exemplo do app: Página do convite onde a pessoa convidada define a senha antes do primeiro acesso.*

## Convites

- O convite dura **72 horas**, serve uma única vez e é regenerado a partir da mesma conta.
- **Reenviar convite** ou **Novo convite** gera um link novo e invalida o anterior.
- Enquanto a conta estiver pendente de convite **não se pode atribuir senha manualmente nem ativar**.
- A lista de contas mostra o estado `pendiente de invitación`, `invitación vencida` ou `invitación revocada`.
- A lista de contas é paginada de 50 em 50 com o total já visível no resumo, «Página X de Y» e salto direto para a página; os filtros são preservados e a visualização volta para **Contas** ao mudar de página.
- Desativar a conta revoga o link pendente.
- O convite só é enviado se houver uma URL pública HTTPS válida; se não houver, fica o link manual (em HTTP local usa a origem do navegador).
- O convite é redigido no idioma salvo na conta convidada; se ela não tiver preferência, usa o idioma ativo da requisição de quem o envia e, por padrão, o espanhol. O seletor do cabeçalho atualiza a preferência da conta com sessão iniciada.

![Página do convite onde a pessoa convidada define a senha antes do primeiro acesso.](invitacion-pt.webp)

*Exemplo do app: Página do convite onde a pessoa convidada define a senha antes do primeiro acesso.*

![Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.](admin-cuentas-pt.webp)

*Exemplo do app: Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.*

## Senha e 2FA

- A senha deve ter entre 8 e 72 caracteres; acentos e emojis contam como vários. É alterada em **Meu perfil** (`/cuenta` → **Alterar minha senha**).
- Quando a conta já está ativa, a administração pode atribuir uma senha em **Contas**.
- **2FA TOTP obrigatório** para administração e plataforma: sem o código de 6 dígitos não se entra em `/admin` nem em `/plataforma`. Guarda e morador podem ativá-lo ou omiti-lo.
- Cada conta que ativa o 2FA recebe 8 códigos de backup de uso único. A administração pode reiniciar o 2FA de outra conta do seu condomínio com um motivo; o superadministrador da plataforma é recuperado por console (`seed_platform.py --reset-2fa`). Ver [`docs/2fa-admin-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/2fa-admin-pt.md).

![Segundo fator: o app pede o código de 6 dígitos do app TOTP.](login-2fa-pt.webp)

*Exemplo do app: Segundo fator: o app pede o código de 6 dígitos do app TOTP.*

![Primeiro acesso da administração: QR e segredo para ativar o segundo fator em um app TOTP.](login-2fa-setup-pt.webp)

*Exemplo do app: Primeiro acesso da administração: QR e segredo para ativar o segundo fator em um app TOTP.*

![Códigos de reserva de uso único exibidos uma única vez ao ativar o segundo fator.](login-2fa-respaldo-pt.webp)

*Exemplo do app: Códigos de reserva de uso único exibidos uma única vez ao ativar o segundo fator.*

![Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.](cuenta-pt.webp)

*Exemplo do app: Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.*

## Sessão única

- Cada conta tem uma única sessão ativa: ao concluir o login em outro dispositivo (senha e, se houver 2FA, também o segundo fator), a sessão anterior é encerrada. A conta é pessoal; não a compartilhe em dois postos ao mesmo tempo.
- O dispositivo deslocado vê um aviso em `/login` («Sua conta entrou em outro dispositivo e esta sessão foi encerrada…») e, se tentar uma ação, o app mostra um erro de sessão substituída. O que não foi salvo se perde: salve antes de trocar de dispositivo.
- Com 2FA ativo, digitar apenas a senha não desloca a sessão vigente; é preciso concluir o segundo fator (código do app ou código de backup de uso único).
- Sair encerra a sessão no servidor. Se o dispositivo for perdido, entrar por outro o invalida; se suspeitar que alguém conhece sua senha, altere-a em **Meu perfil** para encerrar todos os cookies da conta.
- A administração também encerra a sessão de uma conta ao atribuir uma senha, ao reiniciar seu 2FA, ao desativá-la ou, na plataforma, ao regenerar o convite de um administrador ativo.
- Detalhe técnico e operacional: [`docs/sesion-unica-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/sesion-unica-pt.md).

![Aviso na entrada quando a conta entrou em outro dispositivo e esta sessão foi encerrada.](sesion-reemplazada-pt.webp)

*Exemplo do app: Aviso na entrada quando a conta entrou em outro dispositivo e esta sessão foi encerrada.*

## Importar usuários por CSV

Administração → **Importar usuários a partir de CSV** cria contas **ativas** com a coluna `clave`; é diferente de **Nova conta**, que cria contas pendentes de convite.

- Cabeçalho obrigatório, em ordem: `nombres,apellidos,usuario,clave,rol,torre,apartamento`; opcionalmente `celular,email` no final (se usar `email`, `celular` deve vir antes).
- `usuario`: snake_case, de 3 a 50 caracteres, único dentro do condomínio.
- `clave`: mínimo de 8 caracteres.
- `rol`: `residente`, `guarda`, `piscina` ou `admin`.
- `torre` e `apartamento`: para moradores, apartamento obrigatório e torre obrigatória apenas se o condomínio usa torre; vazios para os demais papéis. Com a torre desativada, a coluna `torre` deve existir mas pode ir vazia e seu valor é ignorado.
- `celular`: 7 a 15 dígitos; o perfil do país decide o prefixo e as regras (Colômbia: 10 dígitos que começam por 3 recebem 57; México: 10 nacionais recebem 52; Estados Unidos e Canadá: 10 nacionais recebem 1; Brasil: 11 nacionais recebem 55). Estados Unidos e Canadá compartilham o indicativo `+1` e não se distinguem pelos dígitos. `email` é guardado em minúsculas.
- Se uma linha falhar, o restante é importado igualmente e ao final os erros são listados com seu número de linha.
- Arquivo UTF-8 (ou CSV clássico do Windows); o importador espera vírgulas. Há um exemplo em `/static/ejemplo_usuarios.csv` e o formato completo no [README](https://github.com/mapacho314/VIE/blob/main/README.pt.md#importar-usuários-por-csv).

![Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.](admin-cuentas-pt.webp)

*Exemplo do app: Tela /admin/cuentas com cadastro de conta e importação de usuários por CSV.*

## Contatos e perfil

A administração do condomínio vê o país em modo somente leitura em `/admin/cuentas`, e cada pessoa o vê em **Meu perfil** (`/cuenta`) quando sua conta tem condomínio. Apenas a superadministração muda o país em `/plataforma`. Detalhes em [`docs/paises-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-pt.md).

Cada pessoa atualiza seus dados em **Meu perfil** (`/cuenta`):

- **Meu celular e e-mail:** opcionais no perfil. O celular é o WhatsApp para avisos de encomendas e o e-mail é o outro contato para recebê-los; os avisos ao morador saem pelos contatos de sua conta se o canal estiver ativo, e o QR assinado do morador é enviado apenas a esses contatos. Os destinatários não cadastrados podem receber o aviso no e-mail ou celular informados ao registrar a encomenda, sem usar o contato do guarda. O e-mail da conta não é o e-mail do visitante: o do visitante é guardado por visita, cifrado, e só o morador dono o vê e corrige em suas visitas ativas (o vigilante ou a administração em entradas manuais conforme suas regras).
- **Formato dos códigos do condomínio:** apenas a administração escolhe entre **código de barras** (padrão) e **QR**. A escolha aplica-se a todos os passes e reclamações do condomínio, independentemente do papel; as demais contas veem o formato atual sem controle. As mudanças da administração ficam no controle de edições.
- **Verificação em duas etapas** e **Alterar minha senha**. Os botões de ação de cada seção, como **Reconfigurar segundo fator** e **Regenerar códigos de backup**, ficam separados entre si e quebram linha sem se tocarem no celular e no desktop.

Detalhe técnico de mensagens e convites: [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.](cuenta-pt.webp)

*Exemplo do app: Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.*
