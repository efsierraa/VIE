# 2FA para administração e plataforma — ativar e usar

[Español](2fa-admin.md) | [English](2fa-admin-en.md) | Português | [Français](2fa-admin-fr.md)

Administração e plataforma exigem segundo fator (TOTP, 6 dígitos a cada 30 s). Sem ele, você não entra em `/admin` nem em `/plataforma`.

## Primeira vez (ativar)

1. Digite usuário e senha em `/login`.
2. Você verá **Ative seu segundo fator** com um QR e um segredo.
3. Abra seu app (Google Authenticator, Authy, 1Password, Bitwarden) → adicionar conta → escaneie o QR. Se não conseguir escanear, digite o segredo manualmente.
4. Digite o código de 6 dígitos exibido pelo app → **Ativar e entrar**.
5. Guarde os 8 códigos de backup exibidos. Eles aparecem uma única vez. Cada um serve uma única vez.

Pronto. Você está dentro com sessão normal (12 h).

## Uso diário

1. Digite usuário e senha em `/login`.
2. Você verá **Verificação em duas etapas**.
3. Digite o código atual do seu app (ou um código de backup se perdeu o telefone).
4. Você entra em `/admin`.

Você tem 5 tentativas a cada 5 min. Na 6.ª, verá `429`. Aguarde e tente novamente.

## Códigos de backup

- Formato: `XXXX-XXXX`. Cada um serve uma única vez.
- Ficam guardados com hash SHA-256. O servidor nunca os mostra novamente.
- Veja quantos restam: **Meu perfil → Verificação em duas etapas**.
- Regenere: mesma seção → **Regerar códigos**. Os antigos são invalidados.
- Se você usar um para entrar, ele é descontado sozinho.

## Reconfigurar (você trocou de telefone)

1. Entre em **Meu perfil → Verificação em duas etapas**.
2. Pressione **Ativar / Reconfigurar** → escaneie o novo QR → confirme com um código.
3. Você recebe códigos de backup novos.

## Regras

- Nem administração nem plataforma podem desativar o 2FA. A API `POST /api/me/2fa/disable` rejeita com `400`.
- Guarda e residente: opcional, mesmo fluxo em **Meu perfil**.
- Digitar a senha em outro dispositivo não substitui a sessão vigente se a conta tiver 2FA: apenas emite a pré-sessão para pedir o código. Concluir o segundo fator (código do app ou de backup) substitui a sessão anterior; ver [`docs/sesion-unica-pt.md`](sesion-unica-pt.md).
- O reinício de 2FA (pela administração ou pelo console da plataforma com `--reset-2fa`) encerra a sessão ativa da conta e obriga a entrar de novo; a pessoa reconfigura o segundo fator no próximo login (administração) ou em **Meu perfil** (outros papéis).
- Se a plataforma regenerar o convite de um admin ativo, a conta fica pendente e perde o 2FA: ao entrar, ele terá de configurá-lo de novo.
- O segredo vive em `users.totp_secret`. Só é criado ao iniciar o setup. É ativado com `totp_enabled = true` após verificar um código.
- A conta é registrada no seu app como `usuario@código-do-conjunto`. Se a plataforma mudar esse código, o nome exibido no app muda na próxima reconfiguração; o segredo e os códigos já gerados continuam funcionando.
- Pré-sessão 2FA: cookie `vie_pre2fa`, 5 min, HttpOnly, SameSite=Lax. Não autoriza nada. Só leva você a `/login/2fa` ou `/login/2fa-setup`.
- Eventos no log: `admin_sin_2fa_setup_requerido`, `setup_2fa_ok`, `login_2fa_ok`, `login_2fa_fallido`, `2fa_respaldo_regenerado`.

## Se algo falhar

| Sintoma | O que fazer |
|---|---|
| Código sempre inválido | Verifique a hora do telefone (TOTP exige relógio exato). Há tolerância de ±30 s. Tente o próximo código. |
| Perdi o telefone e não tenho backups (administração do conjunto) | Peça a outro admin que, em **Contas**, pressione **2FA** na sua linha e informe o motivo. Fica no log (`2fa_reiniciado`) e no controle de edições (`/admin/historial`). No seu próximo login, você repete a ativação. Via API: `POST /api/users/{id}/2fa/reset {"motivo": "…"}`. |
| Perdi o telefone e não tenho backups (superadministrador de plataforma) | Não há outro admin para redefinir para você: execute no servidor `seed_platform.py --reset-2fa --usuario <usuario>` e ative o segundo fator ao entrar. |
| Vejo `429 Demasiados intentos` | Aguarde 5 min. São 5 tentativas por janela para `/login/2fa`. |
| QR não carrega | Use o segredo manual. Se persistir, verifique `/static` e a CSP. |

## Desativar em testes

Só para testes: `VIE_ENFORCE_ADMIN_2FA=0`. Aplica-se a administração e a plataforma. Em produção, sempre `1` (valor padrão).

## Testar

```powershell
.venv\Scripts\python -m pytest tests/test_2fa.py -v
```

Cobre: setup obrigatório no login admin, bloqueio sem código, login com TOTP válido, consumo de backup, admin não pode desativar, guarda pode usá-lo como opcional.
