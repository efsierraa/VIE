**Langue / Language:** [Español](cuentas) | [English](cuentas-en) | [Português](cuentas-pt) | Français

# Comptes et invitations

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Les comptes appartiennent à un immeuble et ont l’un de ces rôles : `admin` (administration), `guarda`, `residente` ou `piscina`. La superadministration de la plateforme utilise un code d’accès distinct (`plataforma`) et n’est pas un compte d’immeuble. Voir [Entreprise de sécurité et plateforme](empresa-de-seguridad-fr).

| Rôle | Où il travaille | Tour/appt |
|---|---|---|
| `admin` | `/admin`, `/admin/cuentas`, `/admin/historial`, `/admin/soporte`. | Non requis. |
| `guarda` | `/guarda` et `/guarda/paquetes`. | Non requis. |
| `residente` | `/residente`. | Appartement requis; tour si l’immeuble utilise des tours. |
| `piscina` | `/piscina`. | Non requis. |

L’administration décide dans `/admin` → **Configuration de l’immeuble** si l’immeuble utilise des tours et comment s’appellent les champs de tour et d’appartement. Les étiquettes changent les formulaires, tableaux, filtres, laissez-passer, messages et exportations sans réécrire les données historiques. Si les tours sont désactivées, le champ disparaît de la création et de la modification, les résidents sont enregistrés avec l’appartement seulement et les comptes historiques conservent leur tour visible. Voir [`docs/configuracion-conjunto-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-fr.md).

![Connexion avec le code de la copropriété, l’utilisateur, le mot de passe et le sélecteur de langue dans l’en-tête.](login-fr.webp)

*Exemple de l’application : Connexion avec le code de la copropriété, l’utilisateur, le mot de passe et le sélecteur de langue dans l’en-tête.*

## Création d’un compte

Depuis `/admin/cuentas` (administration de l’immeuble) ou `/plataforma` (premier administrateur d’un immeuble) :

1. Le compte est créé **inactif** avec prénoms et nom de famille, nom d’utilisateur, rôle et au moins un contact : courriel ou cellulaire compatible WhatsApp.
2. L’application essaie d’envoyer l’invitation par **courriel** et, s’il manque, est désactivé ou échoue, par **WhatsApp**. Elle n’envoie jamais les deux si le premier a réussi.
3. Si aucun canal n’est configuré ou s’il échoue, le compte n’est pas annulé : le lien d’invitation s’affiche une fois avec **Copier le lien**, **Ouvrir WhatsApp** et **Ouvrir le courriel**.
4. La personne invitée ouvre `/invitacion/<token>`, définit son mot de passe (8 à 72 caractères ; les accents et les emojis comptent pour plusieurs), devient active et se connecte à `/login` avec le code de l’immeuble.

```mermaid
stateDiagram-v2
  [*] --> pendiente: Compte créé avec invitation
  pendiente --> activa: La personne invitée définit son mot de passe
  pendiente --> pendiente: Renvoyer / nouvelle invitation (invalide la précédente)
  pendiente --> inactiva: Désactiver (révoque le lien)
  activa --> inactiva: Désactiver
  inactiva --> activa: Activer
```

![Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.](admin-cuentas-fr.webp)

*Exemple de l’application : Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.*

![Liste des comptes de la copropriété avec rôle, état, invitation et actions d’administration.](admin-cuentas-lista-fr.webp)

*Exemple de l’application : Liste des comptes de la copropriété avec rôle, état, invitation et actions d’administration.*

![Page d’invitation où la personne invitée définit son mot de passe avant sa première connexion.](invitacion-fr.webp)

*Exemple de l’application : Page d’invitation où la personne invitée définit son mot de passe avant sa première connexion.*

## Invitations

- Une invitation dure **72 heures**, ne fonctionne qu’une seule fois et se régénère depuis le même compte.
- **Renvoyer l’invitation** ou **Nouvelle invitation** génère un nouveau lien et invalide le précédent.
- Tant que le compte est en attente d’invitation, **vous ne pouvez pas attribuer de mot de passe manuellement ni l’activer**.
- La liste de comptes affiche `pendiente de invitación`, `invitación vencida` ou `invitación revocada`.
- La liste des comptes est paginée par 50 avec le total déjà affiché dans le résumé, « Page X sur Y » et un saut direct à la page ; les filtres sont conservés et la vue revient à **Comptes** au changement de page.
- Désactiver le compte révoque le lien en attente.
- L’invitation n’est envoyée que s’il existe une URL publique HTTPS valide; sinon le lien manuel reste disponible (en HTTP local, il utilise l’origine du navigateur).
- L’invitation est rédigée dans la langue enregistrée sur le compte invité; si celui-ci n’a pas de préférence, elle utilise la langue active de la requête de la personne qui l’envoie et, par défaut, l’espagnol. Le sélecteur de l’en-tête met à jour la préférence du compte lorsque la session est ouverte.

![Page d’invitation où la personne invitée définit son mot de passe avant sa première connexion.](invitacion-fr.webp)

*Exemple de l’application : Page d’invitation où la personne invitée définit son mot de passe avant sa première connexion.*

![Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.](admin-cuentas-fr.webp)

*Exemple de l’application : Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.*

## Mot de passe et 2FA

- Le mot de passe doit contenir entre 8 et 72 caractères ; les accents et les emojis comptent pour plusieurs. Il se change dans **Mon profil** (`/cuenta` → **Changer mon mot de passe**).
- Une fois le compte actif, l’administration peut attribuer un mot de passe depuis **Comptes**.
- **2FA TOTP obligatoire** pour l’administration et la plateforme : sans code à 6 chiffres, impossible d’entrer dans `/admin` ou `/plataforma`. Les gardes et les résidents peuvent l’activer ou le sauter.
- Chaque compte qui active la 2FA reçoit 8 codes de secours à usage unique. L’administration peut réinitialiser la 2FA d’un autre compte de son immeuble avec un motif; le superadministrateur de la plateforme se récupère depuis la console (`seed_platform.py --reset-2fa`). Voir [`docs/2fa-admin-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/2fa-admin-fr.md).

![Second facteur : l’application demande le code à 6 chiffres de votre application TOTP.](login-2fa-fr.webp)

*Exemple de l’application : Second facteur : l’application demande le code à 6 chiffres de votre application TOTP.*

![Première connexion de l’administration : QR code et secret pour activer le second facteur dans une application TOTP.](login-2fa-setup-fr.webp)

*Exemple de l’application : Première connexion de l’administration : QR code et secret pour activer le second facteur dans une application TOTP.*

![Codes de secours à usage unique affichés une seule fois à l’activation du second facteur.](login-2fa-respaldo-fr.webp)

*Exemple de l’application : Codes de secours à usage unique affichés une seule fois à l’activation du second facteur.*

![Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.](cuenta-fr.webp)

*Exemple de l’application : Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.*

## Session unique

- Chaque compte dispose d’une seule session active : terminer la connexion sur un autre appareil (mot de passe et, si la 2FA est activée, aussi le deuxième facteur) ferme la session précédente. Le compte est personnel ; ne le partagez pas à deux postes en même temps.
- L’appareil déplacé voit un avis sur `/login` (« Votre compte s'est connecté sur un autre appareil et cette session a été fermée… ») et, s’il tente une action, l’application affiche une erreur de session remplacée. Ce qui n’a pas été enregistré est perdu : enregistrez avant de changer d’appareil.
- Avec la 2FA activée, saisir le mot de passe seul ne déplace pas la session active ; il faut franchir le deuxième facteur (code de l’application ou code de secours à usage unique).
- Se déconnecter invalide la session sur le serveur. En cas de perte de l’appareil, se connecter depuis un autre l’invalide ; si vous soupçonnez que quelqu’un connaît votre mot de passe, changez-le depuis **Mon profil** pour fermer tous les cookies du compte.
- L’administration ferme aussi la session d’un compte lors de l’attribution d’un mot de passe, de la réinitialisation de sa 2FA, de sa désactivation ou, sur la plateforme, de la régénération de l’invitation d’un administrateur actif.
- Détails techniques et opérationnels : [`docs/sesion-unica-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/sesion-unica-fr.md).

![Avis à la connexion lorsque le compte s’est connecté sur un autre appareil et que cette session a été fermée.](sesion-reemplazada-fr.webp)

*Exemple de l’application : Avis à la connexion lorsque le compte s’est connecté sur un autre appareil et que cette session a été fermée.*

## Importer des utilisateurs depuis un CSV

Administration → **Importer des utilisateurs depuis un CSV** crée des comptes **actifs** avec la colonne `clave`; cela diffère de **Nouveau compte**, qui crée des comptes en attente d’invitation.

- En-tête requis, dans l’ordre : `nombres,apellidos,usuario,clave,rol,torre,apartamento`; en option `celular,email` à la fin (si vous utilisez `email`, `celular` doit venir avant).
- `usuario` : snake_case, de 3 à 50 caractères, unique dans l’immeuble.
- `clave` : minimum 8 caractères.
- `rol` : `residente`, `guarda`, `piscina` ou `admin`.
- `torre` et `apartamento` : pour les résidents, l’appartement est obligatoire et la tour seulement si l’immeuble utilise des tours; vide pour les autres rôles. Avec les tours désactivées, la colonne `torre` doit exister mais peut être vide et sa valeur est ignorée.
- `celular` : 7 à 15 chiffres; le profil du pays décide du préfixe et des règles (Colombie : les numéros de 10 chiffres commençant par 3 reçoivent `57`; Mexique : les numéros nationaux de 10 chiffres reçoivent `52`; États-Unis et Canada : les numéros nationaux de 10 chiffres reçoivent `1`; Brésil : les numéros nationaux de 11 chiffres reçoivent `55`). Les États-Unis et le Canada partagent le préfixe `+1` et ne se distinguent pas par leurs chiffres. `email` est enregistré en minuscules.
- Si une ligne échoue, les autres sont importées quand même et les erreurs sont listées à la fin avec leur numéro de ligne.
- Fichier UTF-8 (ou CSV Windows classique); l’importateur attend des virgules. Un exemple se trouve dans `/static/ejemplo_usuarios.csv` et le format complet dans le [README](https://github.com/mapacho314/VIE/blob/main/README.fr.md#importation-dutilisateurs-par-csv).

![Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.](admin-cuentas-fr.webp)

*Exemple de l’application : Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.*

## Contacts et profil

L’administration de l’immeuble voit le pays en lecture seule dans `/admin/cuentas`, et chaque personne le voit dans **Mon profil** (`/cuenta`) lorsque son compte a un immeuble. Seule la superadministration change le pays depuis `/plataforma`. Détails dans [`docs/paises-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-fr.md).

Chaque personne met à jour ses données dans **Mon profil** (`/cuenta`) :

- **Mon cellulaire et mon courriel :** facultatifs dans le profil. Le cellulaire est le numéro WhatsApp pour les avis de colis et le courriel est l’autre contact pour les recevoir; les avis au résident partent vers les contacts de son compte si le canal est actif, et le QR signé du résident n’est envoyé qu’à ces contacts. Les destinataires non enregistrés peuvent recevoir l’avis au courriel ou au cellulaire indiqués lors de l’enregistrement du colis, sans utiliser le contact du garde. Le courriel de votre compte n’est pas le courriel du visiteur : celui du visiteur est enregistré par visite, chiffré, et seul le résident propriétaire le voit et le corrige sur ses visites actives (le garde ou l’administration sur les entrées manuelles selon leurs règles).
- **Format des codes de l’immeuble :** seule l’administration de l’immeuble choisit entre **code à barres** (défaut) et **QR**. Le choix s’applique à chaque laissez-passer de visite et réclamation de colis de l’immeuble, quel que soit le rôle; les autres comptes voient le format actuel sans contrôle. Les changements de l’administration sont consignés dans le contrôle des modifications.
- **Vérification en deux étapes** et **Changer mon mot de passe**. Les boutons d’action de chaque section, comme **Reconfigurer le deuxième facteur** et **Régénérer les codes de secours**, sont séparés et s’enroulent sans se toucher sur mobile et ordinateur.

Détails techniques de messagerie et d’invitations : [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.](cuenta-fr.webp)

*Exemple de l’application : Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.*
