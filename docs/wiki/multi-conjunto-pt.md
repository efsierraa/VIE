**Idioma / Language:** [Español](multi-conjunto) | [English](multi-conjunto-en) | Português | [Français](multi-conjunto-fr)

# Modo multi-condomínio

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

O **modo multi-condomínio** permite operar vários condomínios de uma mesma **organização** com uma única conta de administração, o papel **administrador da organização (`org_admin`)**, um só segundo fator TOTP e um seletor de condomínio ativo no cabeçalho. É usado quando uma empresa de segurança, uma imobiliária ou uma administração multi-site gerencia mais de um condomínio e quer evitar uma conta `admin` com seu próprio 2FA para cada um. Só opera condomínios ativos da própria organização e não dá acesso a `/plataforma`.

## Como funciona

1. Você entra por `/login` com o código da sua organização (`org-<slug>-<id>`), seu usuário e sua senha. O código não é de um condomínio: é o da organização.
2. Você configura ou digita seu único código TOTP de 6 dígitos. O rótulo no app TOTP é `<usuario>@<org.code>`.
3. O app abre o condomínio ativo em `/admin`. Pelo cabeçalho você troca para qualquer outro condomínio ativo da organização sem sair da sessão nem pedir o 2FA novamente.
4. Todas as operações são aplicadas ao condomínio ativo e ficam no controle de edições dele.

```mermaid
flowchart LR
  A[Entrada com código org-...] --> B[Um só 2FA TOTP]
  B --> C[Condomínio ativo no cabeçalho]
  C --> D[Você opera /admin do condomínio ativo]
  C --> E[Troca para outro condomínio ativo sem entrar de novo]
```

![Seletor de condomínio ativo no cabeçalho com a busca de condomínios.](multi-conjunto-selector-pt.webp)

*Exemplo do app: Seletor de condomínio ativo no cabeçalho com a busca de condomínios.*

## O que a conta org_admin pode fazer

- Operar qualquer condomínio **ativo** da própria organização em `/admin`, `/admin/cuentas`, `/admin/historial`, `/admin/paquetes/csv`, `/suscripcion`, `/cuenta` e `/soporte`.
- Ver em `/cuenta` o nome da organização, o código `org-...` com botão para copiar, o condomínio ativo e o formulário de contato.
- Trocar de condomínio em `/suscripcion` com o botão **Operar este condomínio**, ou pelo seletor do cabeçalho em qualquer tela.
- Manter as contas `admin` locais que já existiam em cada condomínio. A conta `org_admin` não duplica contas `admin` ao adicionar condomínios extras.

**Limites:** a conta `org_admin` não entra em `/plataforma` nem nas APIs da plataforma; não vê nem pode trocar para condomínios de outra organização; não pode operar condomínios inativos nem desativar seu próprio 2FA obrigatório. As contas `org_admin` não consomem o limite de contas de cada condomínio.

## Como trocar de condomínio

No cabeçalho há um botão com o nome do condomínio ativo. Ao clicá-lo abre o diálogo **Trocar de condomínio**, que permite:

- buscar pelo nome ou código do condomínio;
- ver até 20 condomínios ativos e digitar para filtrar os demais;
- escolher o condomínio de destino e continuar na mesma tela administrativa.

A troca mantém a sessão e o segundo fator: não é preciso sair nem digitar o código TOTP novamente.

## Proteção entre abas

Se você trocar de condomínio em outra aba, o app avisa antes de salvar alterações em uma aba desatualizada. Essa aba mostra um aviso com botão de recarga e rejeita mutações para evitar gravar no condomínio errado. Recarregue a aba e repita a ação. Em `/suscripcion`, os formulários de pagamento, cancelamento, pagamento manual e compra de condomínios aplicam a mesma proteção.

## Estados especiais

| Situação | O que acontece |
|---|---|
| O condomínio ativo tem a assinatura vencida | Entrar em `/admin` redireciona para `/suscripcion`, mas o seletor continua disponível para trocar para outro condomínio vigente. |
| O condomínio ativo é desativado enquanto você trabalha | Na próxima requisição o app passa para o primeiro condomínio ativo restante e mostra um aviso no topo. |
| A organização não tem condomínios ativos | As telas operacionais redirecionam para `/org/sin-conjuntos` e as APIs operacionais respondem `403`. Você continua com acesso a `/cuenta`, `/soporte` e seus dados de perfil. |
| A conta tenta operar um condomínio de outra organização | O app responde `404`; o condomínio não aparece no seletor. |

## Como obter

- **Autosserviço com o plano Organização:** em `/suscribirse` você escolhe **VIE Organização**, define seu código `org-...` e contrata entre 2 e o limite vigente (10 condomínios por padrão). O app cria uma única conta `org_admin` em vez de duplicar administrações locais. Você pode adicionar condomínios em `/suscripcion` enquanto não atingir o limite; ao atingi-lo, o aviso de vendas mostra o e-mail de contato.
- **Cadastro pela plataforma:** a superadministração cria a conta `org_admin` em `/plataforma/organizaciones/{id}` e envia o convite de uso único, válido por 72 horas. Ao ativar sua senha, o usuário entra com o código da organização e configura o 2FA.

## Veja também

- [Administração](administracion-pt): telas e tarefas de cada condomínio.
- [Empresa de segurança](empresa-de-seguridad-pt): organizações, condomínios e assinaturas em `/plataforma`.
- [Contas](cuentas-pt): convites, senhas, 2FA e permissões por papel.
- Detalhe técnico do papel em [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md).
