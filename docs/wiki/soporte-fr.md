**Langue / Language:** [Español](soporte) | [English](soporte-en) | [Português](soporte-pt) | Français

# Assistance

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Tout compte authentifié peut envoyer un signalement depuis `/soporte` pour rapporter une erreur, une suggestion ou un autre problème. Le signalement est publié comme issue dans le dépôt GitHub du projet, avec le contexte nécessaire pour le reproduire.

![Formulaire /soporte pour envoyer une erreur, une suggestion ou un autre signalement avec pièces jointes et consentement.](soporte-fr.webp)

*Exemple de l’application : Formulaire /soporte pour envoyer une erreur, une suggestion ou un autre signalement avec pièces jointes et consentement.*

## Envoyer un signalement

1. Ouvrez `/soporte` et choisissez le type : **erreur**, **suggestion** ou **autre**.
2. Écrivez un titre et une description; joignez jusqu’à 4 images ou vidéos au besoin. **Prendre une photo** ouvre la caméra avec aperçu sur bureau et utilise la caméra native sur mobile; vous pouvez aussi choisir un fichier. Sur bureau, le dialogue demande la caméra choisie dans **Paramètres de la caméra** (le dialogue existe dans `/guarda`, `/guarda/paquetes`, `/admin/historial` par le menu flottant et `/developer`; dans `/soporte`, il s’agit d’un bouton en ligne à côté des contrôles de photo, et cet écran n’a ni menu flottant ni assistant; `/admin/soporte` n’a pas de paramètres de caméra; la préférence est partagée dans ce navigateur) et, si elle n’est pas disponible, utilise la caméra automatique avec un avertissement et conserve la préférence; sur mobile, le sélecteur natif n’accepte pas `deviceId`.
3. Cochez la case de consentement. Sans elle, l’application rejette l’envoi.
4. Soumettez le formulaire.

L’application complète le contexte : immeuble, rôle et utilisateur, écran, version déployée, navigateur et date. Le signalement est enregistré avant de tenter de le publier, donc il n’est pas perdu si GitHub n’est pas configuré ou échoue.

![Formulaire /soporte pour envoyer une erreur, une suggestion ou un autre signalement avec pièces jointes et consentement.](soporte-fr.webp)

*Exemple de l’application : Formulaire /soporte pour envoyer une erreur, une suggestion ou un autre signalement avec pièces jointes et consentement.*

![Formulaire /soporte prérempli depuis l’assistant avec la question, la réponse, les références et une photo jointe.](soporte-handoff-fr.webp)

*Exemple de l’application : Formulaire /soporte prérempli depuis l’assistant avec la question, la réponse, les références et une photo jointe.*

![Boîte de dialogue Configuration de la caméra pour choisir la caméra, la stabilisation par rafale et la restauration IA.](configuracion-camara-fr.webp)

*Exemple de l’application : Boîte de dialogue Configuration de la caméra pour choisir la caméra, la stabilisation par rafale et la restauration IA.*

## Limites

| Donnée | Limite |
|---|---|
| Type | `error`, `sugerencia` ou `otro`. |
| Titre | 5 à 160 caractères. |
| Description | 20 à 6000 caractères. |
| Pièces jointes par signalement | 4. |
| Image PNG, JPEG ou WebP | 5 Mo chacune; vérifiée avec Pillow. |
| Vidéo WebM, MP4 ou MOV | 15 Mo chacune. |
| Total des pièces jointes | 25 Mo. |
| Signalements par compte | 5 par heure. |

L’envoi complet du formulaire ne peut pas dépasser 32 Mio; s’il le dépasse, l’application répond `413` sans enregistrer le signalement.

![Formulaire /soporte pour envoyer une erreur, une suggestion ou un autre signalement avec pièces jointes et consentement.](soporte-fr.webp)

*Exemple de l’application : Formulaire /soporte pour envoyer une erreur, une suggestion ou un autre signalement avec pièces jointes et consentement.*

## Confidentialité

- **L’issue et ses pièces jointes sont publiques.** Ne joignez pas de mots de passe, de pièces d’identité ni de données de tiers; l’application ne peut pas les détecter et l’avertissement et votre révision avant l’envoi sont la barrière.
- Les mentions `@` dans le titre et la description sont neutralisées pour que GitHub n’avise personne.
- Les fichiers sont enregistrés hors de `app/static`, avec un nom aléatoire, et leur téléchargement exige une session d’administration du même immeuble (ou la superadministration).
- Si les signalements appartiennent à un compte en essai gratuit, le balayage de purge du 30e jour supprime les signalements et pièces jointes locales avec les données de l’immeuble ; les issues et assets déjà publiés sur GitHub restent publics et ne sont pas supprimés automatiquement.
- `page_url` et l’agent utilisateur sont tronqués; le chemin est enregistré relatif, sans domaine.

![Formulaire /soporte prérempli depuis l’assistant avec la question, la réponse, les références et une photo jointe.](soporte-handoff-fr.webp)

*Exemple de l’application : Formulaire /soporte prérempli depuis l’assistant avec la question, la réponse, les références et une photo jointe.*

## Statuts et nouvel essai

```mermaid
stateDiagram-v2
  [*] --> enviado: Issue créée dans GitHub
  [*] --> pendiente: Aucun jeton ni configuration
  [*] --> error: Échec de création de l’issue
  pendiente --> enviado: L’administration réessaie
  error --> enviado: L’administration réessaie
```

| Statut | Signification |
|---|---|
| `pendiente` | Le signalement est enregistré; le jeton GitHub ou la configuration manque. |
| `error` | L’issue n’a pas pu être créée; le détail est enregistré, tronqué et sans le jeton. |
| `enviado` | L’issue existe; `issue_number` et `issue_url` la désignent. |

Un échec du release des pièces jointes n’empêche pas de créer l’issue : l’issue est créée quand même avec une note dans le corps sur les pièces jointes qui n’ont pas pu être publiées. Un envoi invalide répond 4xx et n’enregistre rien.

L’administration examine les signalements de l’immeuble dans `/admin/soporte` et réessaie ceux qui sont `pendiente` ou `error`. Si un signalement est déjà `enviado`, le nouvel essai renvoie son statut actuel sans créer une autre issue; les pièces jointes déjà publiées ne sont pas téléversées de nouveau. La liste des signalements affiche le total, « Page X sur Y » et un saut direct à la page.

![Écran /admin/soporte avec les signalements de la copropriété et l’action pour réessayer de les publier.](admin-soporte-fr.webp)

*Exemple de l’application : Écran /admin/soporte avec les signalements de la copropriété et l’action pour réessayer de les publier.*

## Assistant de soutien

Le bouton flottant de l’application inclut **Assistant de soutien**, un dialogue pour les questions d’utilisation qui répond à partir de la wiki de VIE comme seule source et cite les pages utilisées. Si la wiki ne couvre pas la question, si l’assistant est désactivé ou hors quota, ou si le modèle ou la wiki échoue, le lien **Continuer dans Assistance** ouvre ce formulaire avec un brouillon de la question, la dernière réponse ou l’avis, les références, les photos jointes si elles tiennent et la langue. Rien n’est publié automatiquement : vérifiez le texte, joignez ce qui manque et cochez la case de consentement avant d’envoyer; le brouillon est effacé après un envoi réussi. L’assistant oriente seulement : il ne signale pas d’erreurs et n’accède pas aux données des résidents, des visites ni des colis. Détails dans [Assistant de soutien](asistente-de-soporte-fr).

![Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.](asistente-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.*

![Formulaire /soporte prérempli depuis l’assistant avec la question, la réponse, les références et une photo jointe.](soporte-handoff-fr.webp)

*Exemple de l’application : Formulaire /soporte prérempli depuis l’assistant avec la question, la réponse, les références et une photo jointe.*

## Configuration de la publication

La publication exige `VIE_GITHUB_TOKEN` dans l’environnement de l’application, avec les permissions **Issues: Read and write** et **Contents: Read and write** sur `mapacho314/VIE` (ou `repo` dans un jeton classique). Le dépôt se configure avec `VIE_GITHUB_REPO` (défaut `mapacho314/VIE`). Le jeton est lu à chaque appel et n’est jamais écrit dans les journaux ni dans le champ d’erreur.

Sans jeton, les signalements restent `pendiente` et l’administration les réessaie une fois la publication configurée. Le guide complet des permissions, du release `feedback-media` et des diagnostics vit seulement dans le dépôt : [`docs/soporte-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/soporte-fr.md).

![Écran /admin/soporte avec les signalements de la copropriété et l’action pour réessayer de les publier.](admin-soporte-fr.webp)

*Exemple de l’application : Écran /admin/soporte avec les signalements de la copropriété et l’action pour réessayer de les publier.*
