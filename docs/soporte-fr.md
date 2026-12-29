# Assistance : signalements avec captures d’écran et vidéos

[Español](soporte.md) | [English](soporte-en.md) | [Português](soporte-pt.md) | Français

Tout compte authentifié peut signaler une erreur, une suggestion ou un autre problème depuis `/soporte`, avec jusqu’à 4 images ou vidéos. L’application enregistre le signalement et ses pièces jointes avant de tenter de le publier; si GitHub n’est pas configuré ou échoue, le signalement n’est pas perdu et l’administration le réessaie depuis `/admin/soporte`.

L’issue est créée dans le dépôt configuré avec le contexte qui permet de reproduire le problème : type, immeuble, rôle et utilisateur, écran, version déployée, navigateur et date.

## Flux

1. La personne remplit le type, le titre, la description et les pièces jointes, puis autorise la publication. Sans cette case, l’API rejette l’envoi.
2. L’API valide le contenu et les fichiers, enregistre le `Feedback` et ses `FeedbackAttachment` en base, et écrit les fichiers dans `VIE_FEEDBACK_DIR`.
3. S’il y a un jeton, le module `app/github_issues.py` réutilise ou crée le release `feedback-media`, téléverse les pièces jointes comme assets et crée l’issue.
4. Si le signalement a été enregistré, la réponse arrive avec `200` : `estado` vaut `enviado`, `pendiente` ou `error`, et `issue_url` reste vide jusqu’à l’existence de l’issue. Un envoi invalide répond `4xx` et n’enregistre rien.

Dans le champ des pièces jointes, **Prendre une photo** ouvre la caméra avec aperçu sur bureau (**Capturer la photo** remet un JPEG de l’image) ou utilise la caméra native sur mobile; **Choisir un fichier** est aussi disponible. Sur bureau, le dialogue demande la caméra enregistrée dans **Paramètres de la caméra** (ce dialogue existe dans `/guarda`, `/guarda/paquetes` et `/developer`, mais la préférence est partagée dans ce navigateur); si elle n’est pas disponible, il utilise la caméra automatique, l’avertit et conserve la préférence. Sur mobile, le sélecteur natif n’accepte pas `deviceId`. La compression actuelle ne change pas : une image de plus de 5 Mo est réduite avant l’envoi.

Un échec de création de l’issue laisse le signalement en `error`. Un échec du release ou d’un asset **ne** le laisse **pas** en `error` : l’issue est créée quand même et le corps inclut une note sur les pièces jointes qui n’ont pas pu être publiées.

## Activer la publication

### Jeton GitHub

Le jeton doit avoir des permissions sur le dépôt où les issues sont publiées :

| Type de jeton | Permissions |
|---|---|
| Fine-grained | Accès au dépôt `mapacho314/VIE`; **Issues: Read and write** et **Contents: Read and write** (les assets du release utilisent Contents) |
| Classique | `repo`; si le dépôt est public, `public_repo` suffit |

Configurez `VIE_GITHUB_TOKEN` dans l’environnement. Sur Railway, c’est une variable du service; en local, dans `.env`. Le jeton est lu à chaque appel et n’est jamais écrit dans les journaux ni dans le champ `error` du signalement.

`VIE_GITHUB_REPO` définit le dépôt et vaut `mapacho314/VIE` par défaut. `VIE_GITHUB_API_URL` et `VIE_GITHUB_UPLOADS_URL` existent pour pointer vers un serveur de test; en production, ils restent à leurs valeurs par défaut (`https://api.github.com` et `https://uploads.github.com`).

### Release des pièces jointes

Le module cherche le release par l’étiquette `feedback-media`. S’il n’existe pas, il le crée comme *prerelease* avec le nom « Adjuntos de soporte » et le corps « Capturas y videos de reportes. ». Chaque asset est téléversé avec le MIME de la pièce jointe et le nom `<uuid court>-<nom original assaini>`, pour que deux fichiers du même nom n’entrent pas en collision.

L’URL publique de l’asset est enregistrée dans `public_url`. Un nouvel essai ne téléverse que les pièces jointes qui ne l’ont pas encore, ainsi il ne duplique pas les assets déjà publiés.

## Confidentialité

- L’issue et les assets sont **publics**. Le formulaire l’avertit et exige un consentement explicite à chaque envoi.
- La description est publiée telle quelle, sauf les mentions : chaque `@` est remplacé par `@` plus un espace de largeur nulle pour que GitHub n’avise personne. Le titre de l’issue reçoit le même traitement.
- Ne joignez pas de mots de passe, de pièces d’identité ni de données de tiers. L’application ne peut pas les détecter; l’avertissement et la révision avant l’envoi sont la barrière.
- Les fichiers vivent dans `VIE_FEEDBACK_DIR`, hors de `app/static`, avec un nom aléatoire de 32 caractères hexadécimaux et l’extension dérivée du MIME. Le téléchargement exige une session d’administration du même immeuble; la superadministration peut télécharger ceux de n’importe quel immeuble.
- `page_url` et l’agent utilisateur sont tronqués avant l’enregistrement. Le chemin est enregistré relatif, sans domaine.

## Limites

| Donnée | Limite |
|---|---|
| Type | `error`, `sugerencia` ou `otro` |
| Titre | 5 à 160 caractères |
| Description | 20 à 6000 caractères |
| Pièces jointes par signalement | 4 |
| Image PNG, JPEG ou WebP | 5 Mo chacune; vérifiée avec Pillow |
| Vidéo WebM, MP4 ou MOV | 15 Mo chacune |
| Total des pièces jointes | 25 Mo |
| Signalements par compte | 5 par heure |

L’extension du fichier enregistré vient du MIME déclaré et permis, jamais du nom original. Les fichiers sont lus par blocs de 64 Kio et l’envoi est coupé avec `413` dès qu’un fichier ou le total dépasse sa limite.

## États et nouvel essai

| État | Ce qu’il signifie |
|---|---|
| `pendiente` | Le signalement est enregistré; le jeton ou la configuration manque. |
| `error` | L’issue n’a pas pu être créée. Le détail reste dans `error`, tronqué à 2000 caractères. |
| `enviado` | L’issue existe; `issue_number` et `issue_url` la désignent. |

L’administration réessaie depuis `/admin/soporte` ou avec `POST /api/admin/feedback/{uuid}/reintentar`. Si le signalement est déjà `enviado`, l’appel renvoie son état actuel sans créer une autre issue. Les assets qui ont déjà `public_url` ne sont pas téléversés de nouveau.

## Points de terminaison

| Méthode et route | Rôle | Ce qu’elle fait |
|---|---|---|
| `POST /api/feedback` | Tout compte authentifié | Reçoit le multipart, enregistre le signalement et ses pièces jointes, et tente de le publier |
| `GET /api/admin/feedback` | Admin ou superadministrateur | Liste jusqu’à 200 signalements, le plus récent d’abord; l’admin ne voit que son immeuble |
| `POST /api/admin/feedback/{uuid}/reintentar` | Admin ou superadministrateur | Réessaie la publication d’un signalement de sa portée |
| `GET /api/feedback/{uuid}/adjunto/{adjunto_uuid}` | Admin ou superadministrateur | Télécharge la pièce jointe si le signalement est dans sa portée |

## Diagnostic

1. Vérifiez `status` et `error` sur le signalement. Le message enregistré est la dernière défaillance GitHub, sans le jeton et tronqué.
2. **401** : le jeton est invalide ou expiré. Générez-en un autre et mettez à jour la variable.
3. **403** : le jeton manque de permissions ou n’a pas accès au dépôt.
4. **404** : vérifiez `VIE_GITHUB_REPO` et que le jeton peut voir le dépôt. Un 404 en cherchant le release est normal : le module le crée ensuite.
5. **Timeout ou erreur de connexion** : la limite est de 20 secondes par requête. Vérifiez l’accès sortant à `api.github.com` et `uploads.github.com`.
6. **Pièces jointes non enregistrées** : vérifiez que `VIE_FEEDBACK_DIR` existe ou peut être créé et que le processus a la permission d’écrire.
7. **Déploiement Railway** : le disque du service est éphémère. Une pièce jointe enregistrée pas encore publiée est perdue au redéploiement; l’issue est créée quand même, avec une note indiquant qu’elle n’a pas pu être téléversée. N’utilisez pas ce dossier comme stockage permanent.

Pour tester sans toucher GitHub, pointez `VIE_GITHUB_API_URL` et `VIE_GITHUB_UPLOADS_URL` vers un serveur local qui répond avec les mêmes points de terminaison. La suite `tests/test_soporte.py` le fait avec `ThreadingHTTPServer`.

## Variables

| Variable | Description | Défaut |
|---|---|---|
| `VIE_GITHUB_TOKEN` | Jeton qui publie les issues et assets | vide : les signalements restent en attente |
| `VIE_GITHUB_REPO` | Dépôt cible | `mapacho314/VIE` |
| `VIE_GITHUB_API_URL` | API GitHub; tests seulement | `https://api.github.com` |
| `VIE_GITHUB_UPLOADS_URL` | Serveur de téléversement; tests seulement | `https://uploads.github.com` |
| `VIE_FEEDBACK_DIR` | Dossier local des pièces jointes | `data/feedback` |
| `VIE_APP_VERSION` | Version affichée dans l’issue; si elle manque, `RAILWAY_GIT_COMMIT_SHA` est utilisée | vide |

## Rétention

Les signalements et leurs pièces jointes sont conservés pour le suivi. Pour les comptes payants, il n’y a pas de purge automatique aujourd’hui : si le signalement a été publié, l’issue et les assets restent sur GitHub même si la copie locale est supprimée. L’exception est la fin d’un essai gratuit : `purgar_pruebas_vencidas` supprime les signalements et pièces jointes locales de l’immeuble (y compris les fichiers dans `VIE_FEEDBACK_DIR`) avec ses données ; les issues et assets déjà publiés sur GitHub ne sont pas supprimés automatiquement. Le propriétaire doit définir une période de rétention et supprimer les deux côtés.
