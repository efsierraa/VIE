# 2FA pour l’administration et la plateforme — activer et utiliser

[Español](2fa-admin.md) | [English](2fa-admin-en.md) | [Português](2fa-admin-pt.md) | Français

L’administration et la plateforme exigent un deuxième facteur (TOTP, 6 chiffres toutes les 30 s). Sans lui, impossible d’entrer dans `/admin` ou `/plataforma`.

## Première fois (activation)

1. Saisissez le nom d’utilisateur et le mot de passe dans `/login`.
2. Vous verrez **Activer votre deuxième facteur** avec un code QR et un secret.
3. Ouvrez votre application (Google Authenticator, Authy, 1Password, Bitwarden) → ajouter un compte → scanner le QR. Si vous ne pouvez pas scanner, saisissez le secret à la main.
4. Saisissez le code à 6 chiffres affiché par l’application → **Activer et entrer**.
5. Enregistrez les 8 codes de secours qui apparaissent. Ils ne s’affichent qu’une seule fois. Chacun ne fonctionne qu’une fois.

C’est terminé. Vous êtes à l’intérieur avec une session normale (12 h).

## Usage quotidien

1. Saisissez le nom d’utilisateur et le mot de passe dans `/login`.
2. Vous verrez **Vérification en deux étapes**.
3. Saisissez le code courant de votre application (ou un code de secours si vous avez perdu le téléphone).
4. Vous entrez dans `/admin`.

Vous avez 5 tentatives toutes les 5 min. À la 6e, vous verrez `429`. Attendez et réessayez.

## Codes de secours

- Format : `XXXX-XXXX`. Chacun ne fonctionne qu’une fois.
- Ils sont enregistrés avec un hachage SHA-256. Le serveur ne les montre plus jamais.
- Vérifiez combien il en reste : **Mon profil → Vérification en deux étapes**.
- Régénérer : même section → **Régénérer les codes**. Les anciens sont invalidés.
- Si vous en utilisez un pour vous connecter, il est déduit automatiquement.

## Reconfigurer (vous avez changé de téléphone)

1. Allez dans **Mon profil → Vérification en deux étapes**.
2. Appuyez sur **Activer / Reconfigurer** → scannez le nouveau QR → confirmez avec un code.
3. Vous recevez de nouveaux codes de secours.

## Règles

- Ni l’administration ni la plateforme ne peuvent désactiver la 2FA. L’API `POST /api/me/2fa/disable` le refuse avec `400`.
- Garde et résident : facultative, même flux depuis **Mon profil**.
- Saisir le mot de passe sur un autre appareil ne remplace pas la session active si le compte a la 2FA : cela émet seulement la pré-session pour demander le code. Franchir le deuxième facteur (code de l’application ou de secours) remplace la session précédente ; voir [`docs/sesion-unica-fr.md`](sesion-unica-fr.md).
- La réinitialisation de la 2FA (par l’administration ou par la console de la plateforme avec `--reset-2fa`) ferme la session active du compte et oblige à se reconnecter ; la personne reconfigure le deuxième facteur à sa prochaine connexion (administration) ou depuis **Mon profil** (autres rôles).
- Si la plateforme régénère l’invitation d’un administrateur actif, le compte devient en attente et perd sa 2FA : à la prochaine connexion, il doit la configurer de nouveau.
- Le secret vit dans `users.totp_secret`. Il n’est créé que lorsque la configuration commence. Il est activé avec `totp_enabled = true` après vérification d’un code.
- Le compte est enregistré dans votre application sous `usuario@código-del-conjunto`. Si la plateforme change ce code, le nom affiché par l’application change à la prochaine reconfiguration; le secret et les codes déjà générés continuent de fonctionner.
- Pré-session 2FA : cookie `vie_pre2fa`, 5 min, HttpOnly, SameSite=Lax. Il n’autorise rien. Il mène seulement à `/login/2fa` ou `/login/2fa-setup`.
- Événements dans le journal : `admin_sin_2fa_setup_requerido`, `setup_2fa_ok`, `login_2fa_ok`, `login_2fa_fallido`, `2fa_respaldo_regenerado`.

## Si quelque chose échoue

| Symptôme | Que faire |
|---|---|
| Le code est toujours invalide | Vérifiez l’heure du téléphone (TOTP exige une horloge exacte). Il y a une tolérance de ±30 s. Essayez le code suivant. |
| J’ai perdu le téléphone et je n’ai pas de codes de secours (administration de l’immeuble) | Demandez à un autre admin d’appuyer sur **2FA** sur votre ligne dans **Comptes** et de saisir le motif. C’est consigné dans le journal (`2fa_reiniciado`) et dans le contrôle des modifications (`/admin/historial`). À votre prochaine connexion, répétez l’activation. Chemin API : `POST /api/users/{id}/2fa/reset {"motivo": "…"}`. |
| J’ai perdu le téléphone et je n’ai pas de codes de secours (superadministrateur de la plateforme) | Il n’y a pas d’autre admin pour vous réinitialiser : exécutez `seed_platform.py --reset-2fa --usuario <usuario>` sur le serveur et activez le deuxième facteur en vous connectant. |
| Je vois `429 Too many attempts; wait a few minutes` | Attendez 5 min. Il y a 5 tentatives par fenêtre pour `/login/2fa`. |
| Le QR ne se charge pas | Utilisez le secret manuel. Si cela persiste, vérifiez `/static` et la CSP. |

## Désactiver dans les tests

Réservé aux tests : `VIE_ENFORCE_ADMIN_2FA=0`. S’applique à l’administration et à la plateforme. En production, toujours `1` (valeur par défaut).

## Tester

```powershell
.venv\Scripts\python -m pytest tests/test_2fa.py -v
```

Couvre : configuration obligatoire à la connexion admin, blocage sans code, connexion avec un TOTP valide, consommation d’un code de secours, impossibilité pour l’admin de désactiver la 2FA, utilisation facultative par le garde.
