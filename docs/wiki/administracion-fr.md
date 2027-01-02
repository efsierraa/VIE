**Langue / Language:** [Español](administracion) | [English](administracion-en) | [Português](administracion-pt) | Français

# Administration

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Le compte d’administration appartient à un immeuble et se connecte par `/login` avec le code de l’immeuble et son nom d’utilisateur. Si votre organisation gère plusieurs immeubles, le rôle **administrateur d’organisation (`org_admin`)** existe également : il se connecte par `/login` avec le code de son organisation (`org-<slug>-<id>`), utilise un seul deuxième facteur TOTP et bascule entre les immeubles actifs de son organisation depuis le sélecteur de l’en-tête sans fermer sa session ni accéder à `/plataforma`. Si vous changez d’immeuble dans un autre onglet, l’application vous avertit avant d’enregistrer une modification depuis un onglet obsolète; si l’organisation n’a aucun immeuble actif, vous conservez l’accès à `/cuenta` et `/soporte`. Détails techniques dans [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md). L’explication complète du mode multi-immeuble se trouve dans [Mode multi-immeuble](multi-conjunto-fr). L’authentification à deux facteurs TOTP est obligatoire : sans code à 6 chiffres, impossible d’entrer dans `/admin`.

![Tableau de bord /admin avec litiges ouverts, indicateurs du jour, accès à l’assistant et carte des colis par CSV.](admin-inicio-fr.webp)

*Exemple de l’application : Tableau de bord /admin avec litiges ouverts, indicateurs du jour, accès à l’assistant et carte des colis par CSV.*

## Premier accès et 2FA

1. Saisissez votre nom d’utilisateur et votre mot de passe.
2. À votre première visite, l’application affiche **Activer votre deuxième facteur** avec un code QR et un secret manuel.
3. Ajoutez le compte dans Google Authenticator, Authy, 1Password, Bitwarden ou une autre application TOTP et saisissez le code à 6 chiffres.
4. Enregistrez les 8 codes de secours; ils ne sont affichés qu’une seule fois et chacun ne fonctionne qu’une fois.

Pour l’usage quotidien, saisissez le code courant (ou un code de secours). Il y a 5 tentatives toutes les 5 minutes; à la sixième, l’application répond `429`. L’administration et la plateforme ne peuvent pas désactiver la 2FA; les gardes et les résidents l’utilisent à leur choix. Le guide complet et la récupération sont dans [`docs/2fa-admin-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/2fa-admin-fr.md).

![Connexion avec le code de la copropriété, l’utilisateur, le mot de passe et le sélecteur de langue dans l’en-tête.](login-fr.webp)

*Exemple de l’application : Connexion avec le code de la copropriété, l’utilisateur, le mot de passe et le sélecteur de langue dans l’en-tête.*

![Second facteur : l’application demande le code à 6 chiffres de votre application TOTP.](login-2fa-fr.webp)

*Exemple de l’application : Second facteur : l’application demande le code à 6 chiffres de votre application TOTP.*

![Première connexion de l’administration : QR code et secret pour activer le second facteur dans une application TOTP.](login-2fa-setup-fr.webp)

*Exemple de l’application : Première connexion de l’administration : QR code et secret pour activer le second facteur dans une application TOTP.*

![Codes de secours à usage unique affichés une seule fois à l’activation du second facteur.](login-2fa-respaldo-fr.webp)

*Exemple de l’application : Codes de secours à usage unique affichés une seule fois à l’activation du second facteur.*

## Accueil

`/admin` montre les métriques du jour, les alertes **colis sans résident** et **livrés sans confirmation**, et les interrupteurs de canaux de l’immeuble :

- **Avis et invitations par courriel :** actifs par défaut lorsque l’interrupteur maître de la plateforme et SMTP sont configurés. Active aussi l’envoi automatique du laissez-passer de visite par courriel et les renvois manuels des laissez-passer de visite et de colis au contact enregistré.
- **Rappels WhatsApp (Twilio) :** inactifs par défaut. Le laissez-passer de visite n’utilise pas de modèle Twilio : **Partager par WhatsApp** ouvre la feuille du système et ne dépend pas de cet interrupteur.
- **Configuration de l’immeuble :** définit si l’immeuble utilise des tours, comment s’appellent les champs de tour et d’appartement et la zone horaire de l’immeuble; voir les sections suivantes.

Les interrupteurs sont désactivés si la configuration manque ou si l’interrupteur maître global de la plateforme est éteint. Chaque changement est consigné dans le journal des modifications.

![Tableau de bord /admin avec litiges ouverts, indicateurs du jour, accès à l’assistant et carte des colis par CSV.](admin-inicio-fr.webp)

*Exemple de l’application : Tableau de bord /admin avec litiges ouverts, indicateurs du jour, accès à l’assistant et carte des colis par CSV.*

## Configuration de tour et d’étiquettes

Dans `/admin` → **Configuration de l’immeuble**, l’administration décide si l’immeuble utilise des tours et comment s’appellent les champs de tour et d’appartement (par exemple **Bloc** et **Département**; jusqu’à 40 caractères, lettres et espaces seulement). Le changement s’applique aux formulaires, tableaux, filtres, laissez-passer, alertes, messages et exportations, et est consigné dans le journal des modifications. Il ne modifie pas les valeurs enregistrées dans les registres historiques. Les champs « Étiquette pour tour » et « Étiquette pour appartement » s’empilent à pleine largeur sur mobile (jusqu’à 560 px) et partagent deux colonnes alignées à partir de 561 px, avec des contrôles de 44 px jusqu’à 700 px et un focus visible.

Si l’immeuble n’utilise pas de tours, le champ disparaît des formulaires, filtres et validations; un résident est enregistré avec l’appartement seulement. Les registres existants conservent leur tour et les vues continuent de l’afficher lorsqu’elle est présente. L’importation CSV conserve les colonnes `torre` et `apartamento` : avec les tours désactivées, `torre` doit exister mais peut être vide. Le guide complet est dans [`docs/configuracion-conjunto-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-fr.md).

![Configuration de la copropriété dans /admin : usage des tours, libellés tour et appartement, fuseau horaire et canaux.](admin-configuracion-fr.webp)

*Exemple de l’application : Configuration de la copropriété dans /admin : usage des tours, libellés tour et appartement, fuseau horaire et canaux.*

## Marque visuelle de l’immeuble

Dans `/admin` → **Marque de l’immeuble**, l’administration personnalise le thème de couleur et le logo de son immeuble. La carte affiche un **Aperçu** de l’en-tête avec le thème et le logo choisis avant l’enregistrement; le fichier est validé dans le navigateur puis de nouveau par le serveur. Les fichiers PNG, JPG ou WebP statiques jusqu’à 2 Mo et 4 MP sont acceptés; l’application les convertit en PNG de 512 px maximum par côté et 256 Ko, supprime les métadonnées et refuse SVG, HTML et animations.

Les thèmes disponibles sont des préréglages sélectionnés (Vert VIE, Bleu corporatif, Bleu pétrole et Bordeaux) et respectent la CSP sans styles en ligne. Si l’immeuble ne définit ni thème ni logo, il hérite de la marque de base de son organisation; en retirant le logo ou en choisissant l’option d’héritage, il revient à cette base. Un `admin` ne peut modifier que la marque de son propre immeuble; `guarda`, `residente` et `piscina` n’y ont pas accès, et la superadministration de la plateforme modifie la base de l’Organisation depuis `/plataforma`. Chaque changement est consigné dans le journal des modifications de l’immeuble. Le logo est servi versionné avec `nosniff`; `/reclamo/<token>` applique la marque de l’immeuble résolu par le jeton. `/login`, le manifest et les icônes PWA conservent la marque VIE.

![Image de marque de la copropriété avec thème de couleur, logo, aperçu et option d’hériter de la marque de l’organisation.](admin-marca-fr.webp)

*Exemple de l’application : Image de marque de la copropriété avec thème de couleur, logo, aperçu et option d’hériter de la marque de l’organisation.*

## Zone horaire de l’immeuble

Dans `/admin` → **Configuration de l’immeuble**, l’administration de l’immeuble choisit la zone horaire IANA d’exploitation. L’option **Selon le pays** (valeur vide) hérite de la zone du profil du pays : `America/Bogota` en Colombie, `America/Mexico_City` au Mexique, `America/New_York` aux États-Unis et `America/Toronto` au Canada. Elle peut aussi choisir une autre zone sélectionnée de son pays (par exemple `America/Cancun` au Mexique, `America/Los_Angeles` aux États-Unis ou `America/Vancouver` au Canada). Chaque option montre l’étiquette localisée et l’identifiant IANA visible; si le registre conserve une zone historique hors de la liste, elle apparaît comme option personnalisée sélectionnée. Sous le sélecteur s’affichent la zone effective et son origine (« selon le pays » ou « personnalisée »), mises à jour quand l’option change.

La zone effective sert aux dates et heures affichées, à « aujourd’hui » sur les écrans, aux limites de jour dans l’historique et les métriques, aux exportations, aux rappels de colis et à la validation, à l’aperçu et au formatage des dates du CSV de contingence. Les horodatages enregistrés restent en UTC : changer la zone ne modifie pas les instants existants, les expirations, les codes QR ni les jetons. La limite journalière de l’assistant de soutien (#212) reste globale en UTC et ne se réinitialise pas selon la zone horaire de l’immeuble.

Le changement est enregistré avec le même bouton **Enregistrer la configuration** et consigné dans le journal des modifications. Seul le rôle `admin` de l’immeuble peut le modifier; la superadministration de la plateforme, les gardes, les résidents et le personnel de piscine ne le peuvent pas. Une zone hors du catalogue du pays est rejetée avec `400`. Détails techniques, catalogue et migration dans [`docs/paises-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-fr.md).

![Configuration de la copropriété dans /admin : usage des tours, libellés tour et appartement, fuseau horaire et canaux.](admin-configuracion-fr.webp)

*Exemple de l’application : Configuration de la copropriété dans /admin : usage des tours, libellés tour et appartement, fuseau horaire et canaux.*

## Comptes

Dans `/admin/cuentas` vous créez et gérez les comptes de votre immeuble : `admin`, `guarda`, `residente` et `piscina`.

- **Nouveau compte :** créé inactif avec au moins un contact (courriel ou cellulaire compatible WhatsApp). L’application essaie d’envoyer l’invitation par courriel et, si elle ne peut pas, par WhatsApp; elle affiche toujours le lien manuel avec **Copier le lien**, **Ouvrir WhatsApp** et **Ouvrir le courriel**.
- **Invitation :** dure 72 heures, ne fonctionne qu’une seule fois et est invalidée lorsqu’on la renvoie ou qu’on en génère une nouvelle. Tant qu’elle est en attente, vous ne pouvez pas attribuer de mot de passe ni activer manuellement. La personne invitée définit son mot de passe (8 à 72 caractères ; les accents et les emojis comptent pour plusieurs) à `/invitacion/<token>` puis se connecte avec le code de l’immeuble.
- **Langue des avis et des invitations :** un avis ou une invitation est rédigé dans la langue enregistrée sur le compte du destinataire; sans préférence, il utilise la langue active de la requête et, par défaut, l’espagnol. Le sélecteur de l’en-tête enregistre la préférence sur le compte lorsque la session est ouverte.
- **Renvoyer l’invitation / Nouvelle invitation :** génère un nouveau lien et invalide le précédent. Désactiver le compte révoque le lien en attente.
- **Importer des utilisateurs depuis un CSV :** crée des comptes actifs avec la colonne `clave`; vérifiez le format dans le [README](https://github.com/mapacho314/VIE/blob/main/README.fr.md#importation-dutilisateurs-par-csv).
- **Activer, désactiver, attribuer un mot de passe et réinitialiser la 2FA :** depuis la même liste de comptes. La réinitialisation de la 2FA exige un motif et est consignée.

Détails dans [Comptes](cuentas-fr).

![Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.](admin-cuentas-fr.webp)

*Exemple de l’application : Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.*

![Liste des comptes de la copropriété avec rôle, état, invitation et actions d’administration.](admin-cuentas-lista-fr.webp)

*Exemple de l’application : Liste des comptes de la copropriété avec rôle, état, invitation et actions d’administration.*

## Colis reçus pendant une panne (CSV)

Si l’application a été indisponible, la guérite enregistre les colis sur un modèle CSV et l’administration les importe au retour du service :

1. Dans `/admin/paquetes/csv`, téléchargez le modèle (**Télécharger le modèle CSV**) ou utilisez [`docs/plantilla-paquetes-contingencia.csv`](https://github.com/mapacho314/VIE/blob/main/docs/plantilla-paquetes-contingencia.csv). Le lien est aussi sur la carte **Colis reçus pendant une panne (CSV)** de `/admin`.
2. Au retour du service, téléversez le CSV, appuyez sur **Vérifier le CSV** et examinez l’aperçu : lignes à créer, doublons et lignes rejetées avec leur motif ligne par ligne. Rien n’est créé tant que vous n’appuyez pas sur **Confirmer l’importation**.
3. Les colis importés restent `en_porteria`, apparaissent dans l’historique et se livrent par le flux normal. Ils n’envoient pas d’avis ni de rappels automatiques.
4. L’importation est consignée dans le **Journal des modifications** avec votre utilisateur, la date, les compteurs créés/doublons/rejetés, et le nom et le hachage du fichier; le contenu des lignes n’est pas conservé.

Limites : 1 Mo, 1000 lignes, UTF-8 séparé par des virgules. Téléverser le même fichier de nouveau ne duplique pas les colis (marque unique, hachage de ligne ou numéro de suivi d’un colis encore à la guérite; un numéro de suivi d’un colis livré ou historique peut être réutilisé). Les lignes avec statut `entregado`, `devuelto` ou `cancelado` sont rejetées : la livraison ou l’annulation se termine à la guérite par le flux normal. Guide complet dans [`docs/contingencia-paquetes-csv-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv-fr.md).

![Écran d’importation des colis reçus pendant une panne avec téléchargement du modèle et envoi du CSV.](admin-paquetes-csv-fr.webp)

*Exemple de l’application : Écran d’importation des colis reçus pendant une panne avec téléchargement du modèle et envoi du CSV.*

![Aperçu du CSV des colis avec lignes à créer, doublons et rejets avant confirmation.](admin-paquetes-csv-vista-fr.webp)

*Exemple de l’application : Aperçu du CSV des colis avec lignes à créer, doublons et rejets avant confirmation.*

## Historique et supervision

**Listes longues et pagination :** les listes de **l’historique** (Entrées, Colis, Piscine et Journal des modifications), **Comptes**, **Litiges**, **Utilisation et coûts de l’assistant** et **Signalements d’assistance** affichent le total des résultats (pour Comptes, Litiges et Signalements d’assistance, le compteur propre à l’écran, sans le dupliquer), « Page X sur Y » et un saut direct à la page ; le changement de page conserve les filtres et revient à la section de cette liste, pas en haut de la page. Un numéro de page hors plage est ramené à la dernière page valide. Dans `/admin/historial` et `/guarda/paquetes`, un index en haut (« Sections de cette page ») renvoie aux sections visibles de la page ; dans l’historique, seules les sections conservées par le filtre apparaissent et le lien Contrôle des modifications descend directement à cette section. L’index et les liens vers les sections d’**Utilisation et coûts de l’assistant** utilisent la même barre blanche à boutons vert doux que les sections de la Plateforme.

- Dans `/admin/historial` vous pouvez activer une, deux ou les trois sections —**Entrées**, **Colis** et **Piscine**— avec les pastilles du filtre ; par défaut, Entrées et Colis sont actives, et la sélection est conservée lors du filtrage, de la pagination et de l’export. Vous pouvez aussi filtrer par type, date, statut, texte ou tour (lorsque l’immeuble utilise des tours) et exporter les lignes visibles vers Excel avec **Exporter en Excel**. Un statut ne s’applique qu’à son domaine (visites ou colis) : lorsqu’il masque une section active, un avis l’explique et permet de le retirer sans perdre la sélection ; **Piscine** n’a pas de statut. Le filtre de statut des visites inclut l’état effectif `vencida` pour une visite `pendiente` dont le laissez-passer a expiré ; les exportations conservent la tour historique de chaque registre lorsqu’elle est présente.
- **Photo justificative de la pièce :** dans `/admin/historial`, le champ d’identification utilise la même capture caméra que la guérite (dialogue avec aperçu sur bureau, caméra native sur mobile et choix de fichier). Sur bureau, le dialogue demande la caméra choisie dans **Paramètres de la caméra** (le dialogue existe dans `/guarda`, `/guarda/paquetes`, `/admin/historial` par le menu flottant et `/developer`; dans `/soporte`, il s’agit d’un bouton en ligne à côté des contrôles de photo, et cet écran n’a ni menu flottant ni assistant; `/admin/soporte` n’a pas de paramètres de caméra; la préférence est partagée dans ce navigateur) et, si elle n’est pas disponible, utilise la caméra automatique avec un avertissement et conserve la préférence; sur mobile, le sélecteur natif n’accepte pas `deviceId`.
- **Réémettre des laissez-passer :** pour les visites en statut `pendiente` ou `dentro` et les colis en `en_porteria`, la carte permet de réémettre ou de montrer le code (QR ou code à barres selon le format de l’immeuble), de le partager par WhatsApp, de le télécharger et de le renvoyer par courriel au contact enregistré. Le renvoi par courriel n’accepte pas une adresse différente de celle enregistrée et affiche l’état de l’avis (`programado`, `desactivado`, `sin_configurar`, `sin_contacto` ou, à la création d’une visite, `limitado`) ; **programado** est mis en file en arrière-plan, pas livré.
- **Courriel du visiteur :** l’administration le voit dans les tableaux et cartes et peut renvoyer le laissez-passer au courriel enregistré, mais ne modifie pas le courriel d’une visite créée par un résident : seul son propriétaire le fait. Pour les entrées manuelles, les règles de modification de l’administration s’appliquent. Le contrôle des modifications consigne « courriel mis à jour » ou « courriel supprimé » sans enregistrer l’adresse. Le garde ne voit pas l’adresse des visites créées par des résidents.
- **Assigner des colis :** vous pouvez assigner un colis à un résident même après la livraison. Les colis de destinataires non enregistrés apparaissent comme alertes jusqu’à leur assignation.
- **Contrôle des modifications :** montre ce qui a changé, qui l’a changé et quand, y compris les modifications de la guérite, les changements de format des codes, les réinitialisations de 2FA et les résolutions de litiges.
- **Modifier une entrée manuelle et un colis de non-enregistré :** depuis l’historique, vous pouvez corriger les données avec les mêmes vérifications d’identité, y compris le cellulaire et le courriel du visiteur de l’entrée manuelle; une visite déjà sortie, annulée ou `pendiente` expirée ne peut pas être modifiée.
- **Renvoi des laissez-passer et limites :** les renvois de visite et de colis partagent des limites en mémoire de l’instance (10 envois toutes les 10 minutes par route et IP, 20 toutes les 10 minutes par compte, 120 toutes les 10 minutes par immeuble, 3 envois par heure par visite en comptant l’automatique et 3 renvois par heure par colis, avec une attente de 60 secondes). Si un renvoi dépasse la limite, il répond `429` avec `Retry-After` ; les quotas ne sont pas partagés entre instances et se réinitialisent au redémarrage du processus.
- **Vérifications de pièces dans les litiges :** l’administration et le personnel de guérite peuvent réanalyser la pièce par rapport à la preuve enregistrée; chaque tentative est consignée dans l’historique en ajout seul.
- **Piscine :** l’administration voit les lignes de piscine avec personne, type, lien, destination, entrée, sortie et durée, et les exporte vers Excel.

Les statuts et règles de chaque module sont dans [Visites](visitas-fr), [Colis](paquetes-fr) et [Piscine](piscina-fr).

![Historique d’administration avec index des sections, sélecteur Entrées, Colis et Piscine avec les trois sections actives, filtres et export Excel.](admin-historial-fr.webp)

*Exemple de l’application : Historique d’administration avec index des sections, sélecteur Entrées, Colis et Piscine avec les trois sections actives, filtres et export Excel.*

![Laissez-passer réémis depuis l’historique d’administration avec code, lien WhatsApp, téléchargement et renvoi par courriel.](admin-pase-fr.webp)

*Exemple de l’application : Laissez-passer réémis depuis l’historique d’administration avec code, lien WhatsApp, téléchargement et renvoi par courriel.*

![Laissez-passer de retrait d’un colis réémis depuis l’historique avec code, partage et téléchargement.](admin-pase-paquete-fr.webp)

*Exemple de l’application : Laissez-passer de retrait d’un colis réémis depuis l’historique avec code, partage et téléchargement.*

![Section Piscine de l’historique avec personne, type, lien, destination, entrée, sortie et durée.](admin-historial-piscina-fr.webp)

*Exemple de l’application : Section Piscine de l’historique avec personne, type, lien, destination, entrée, sortie et durée.*

![Pied de la liste des entrées avec total des résultats, Page X sur Y et saut direct à la page.](admin-historial-paginacion-fr.webp)

*Exemple de l’application : Pied de la liste des entrées avec total des résultats, Page X sur Y et saut direct à la page.*

## Centre des litiges

Le panneau **Litiges ouverts** de `/admin` montre le total des litiges ouverts, combien attendent la guérite et combien attendent le résident, les trois cas les plus anciens et l’accès à `/admin/disputas`. Sans litige ouvert, il montre l’état positif avec un lien vers les litiges résolus récemment. Le menu flottant inclut **Litiges** avec un compteur accessible tant qu’il y a des cas ouverts.

Dans `/admin/disputas`, l’administration de l’immeuble filtre par statut (ouverts, guérite en attente, en attente du résident et résolus sur 7, 30 ou 90 jours), texte (référence, destinataire, résident, numéro de suivi ou description), tour, appartement, date de livraison et tri. Chaque carte montre la référence, la destination, le destinataire, le statut des deux parties, l’ancienneté depuis la livraison (libellée **Livré…**), la méthode de livraison avec son effet de dégagement et la preuve disponible. **Ouvrir le cas** montre le détail avec les données de livraison, la pièce du réclamant et sa vérification, la miniature de la photo du colis (agrandissable dans la visionneuse et remplacée par l’état vide ou supprimé si la photo échoue), l’historique des modifications et l’action **Confirmer le côté guérite**.

Le litige reste à deux parties : l’administration ne confirme que le côté guérite et le résident confirme depuis son application ; une fois la guérite confirmée, aucun bouton ne permet de résoudre à la place du résident. Chaque confirmation est consignée dans le contrôle des modifications. Seul le rôle `admin` de l’immeuble entre, et les cas d’un autre immeuble répondent `404`. Guide complet dans [`docs/centro-disputas-admin-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/centro-disputas-admin-fr.md) et captures dans [`docs/qa/disputas-admin-281/`](https://github.com/mapacho314/VIE/blob/main/docs/qa/disputas-admin-281/README.md), et pour la miniature de la photo dans [`docs/qa/disputas-preview-287/`](https://github.com/mapacho314/VIE/blob/main/docs/qa/disputas-preview-287/README.md).

![Centre des litiges /admin/disputas avec filtres et cartes de cas ouverts et résolus.](admin-disputas-fr.webp)

*Exemple de l’application : Centre des litiges /admin/disputas avec filtres et cartes de cas ouverts et résolus.*

![Détail d’un litige avec données de remise, preuve du document, photo, historique et confirmation de la guérite.](admin-disputa-caso-fr.webp)

*Exemple de l’application : Détail d’un litige avec données de remise, preuve du document, photo, historique et confirmation de la guérite.*

## Abonnement au service hébergé

Le code de VIE est libre (MIT) et peut être copié, forké, adapté et auto-hébergé gratuitement. L’instance officielle sur `vie-app.co` est financée par un abonnement mensuel **payant** par immeuble : prix initial de 50 000 COP/mois, jusqu’à 10 000 comptes et 5 jours de grâce après la fin de la période payée. Le **forfait Organisation** permet de souscrire de 2 jusqu’à la limite configurable (10 par défaut) depuis `/suscribirse` — avec un code d’accès `org-...`, un seul compte `org_admin`, une seule 2FA et un sélecteur rapide pour gérer tous les immeubles actifs — ou d’acheter des immeubles supplémentaires depuis `/suscripcion` ; si elle a besoin de plus d’immeubles, elle écrit aux ventes à `mariana.vazquez@vie-app.co` et la superadministration la souscrit depuis `/plataforma` avec un CSV. L’abonnement paie le service hébergé, la maintenance et le développement continu ; il n’achète pas le code.

L’**essai gratuit de 30 jours** est désactivé par défaut et activé par la superadministration dans `/plataforma → Suscripciones`. Avec l’essai actif et SMTP configuré, une nouvelle inscription publique dont le courriel canonique n’a pas déjà utilisé un essai enregistre une demande chiffrée pendant 24 heures et envoie un lien de confirmation ; une fois le lien confirmé, le premier immeuble et son compte d’administration sont activés, et les immeubles supplémentaires du forfait Organisation restent en attente de paiement et inactifs. Sans SMTP ou si l’envoi échoue, l’inscription affiche une erreur et ne crée ni compte, ni organisation, ni immeuble. L’essai admet jusqu’à **25 comptes au total** dans l’immeuble et ne permet pas d’exporter les données de l’immeuble. Les avis d’expiration apparaissent dans l’application et sont envoyés par SMTP aux jours d’avertissement configurés (5 par défaut) et le dernier jour.

L’administration de l’immeuble ouvre **`/suscripcion`** depuis le menu ou le lien **Abonnement** de l’en-tête. Elle y voit :

- l’état du forfait (y compris l’essai), le prix et la date de fin de validité ;
- pendant l’essai, les jours restants et l’avis d’expiration ;
- le nombre de comptes utilisés par l’immeuble par rapport à la limite ;
- l’historique des paiements approuvés, avec fournisseur et référence ;
- les boutons pour payer ou réessayer avec Mercado Pago, demander un paiement manuel et annuler le renouvellement automatique ;
- le formulaire du **forfait Organisation** (avec un champ numérique de quantité, jusqu’à 50 lignes interactives à la fois) pour acheter un ou plusieurs immeubles supplémentaires tant que la limite n’est pas atteinte ; une fois atteinte, il affiche l’avis des ventes avec un lien `mailto:` vers `mariana.vazquez@vie-app.co` et la limite apparaît avec sa valeur actuelle. Lorsque l’organisation compte plus d’un immeuble, la liste propose une recherche, un filtre par statut et une pagination côté serveur ;
- un avis sur les données personnelles avec un lien vers `/condiciones#datos` lorsque l’abonnement a accès (actif, annulé à la fin, en grâce ou en essai).

États visibles : **paiement en attente** (le compte n’est pas encore actif), **en essai gratuit**, **essai expiré**, **actif**, **en période de grâce**, **expiré**, **annulé** et **annulé jusqu’à la fin de la période**. Pendant l’essai, l’accès est coupé exactement à `fin_en`, sans période de grâce ; le balayage quotidien (au démarrage et toutes les 24 h) supprime jusqu’à ~24 h après les données opérationnelles, les comptes, l’immeuble et l’organisation de l’inscription, les demandes et les signalements avec leurs pièces jointes locales s’il n’y a pas de paiement approuvé ni d’activation manuelle avant la purge ; il ne reste qu’un registre d’éligibilité avec des hachages HMAC. Les immeubles payés, en grâce, exemptés ou hérités ne sont pas touchés ; les immeubles payés expirés conservent leurs données pendant 6 mois et sont réactivés dès la confirmation du paiement avant cette date. Si le paiement est approuvé ou activé manuellement avant la purge, l’immeuble est converti et le mois payé commence à `max(hoy, fin_en)` s’il reste des jours d’essai. Un paiement refusé n’ouvre pas de période de grâce pendant l’essai et une demande manuelle en attente n’arrête pas la purge ; si un preapproval est en attente au 30e jour, il est annulé avant la suppression et, s’il ne peut pas être annulé, la purge est reportée au balayage suivant. L’application affiche les avis dans `/suscripcion`, `/admin` et l’état public ; il n’y a ni courriels automatiques d’essai ni vérification de courriel dans cette livraison. Si le compte a déjà été supprimé, il n’y a aucune donnée à réactiver : la personne doit commencer une inscription payante. Le même courriel canonique peut payer, mais pas commencer un second essai. Les sauvegardes externes et les pièces jointes déjà publiées dans des issues GitHub ne sont pas supprimées automatiquement ; la portée de cette exception reste en attente de la décision du mainteneur. L’annulation arrête le prochain renouvellement et maintient l’accès jusqu’à la fin de la période déjà payée, sans remboursement automatique.

Si Mercado Pago est indisponible ou échoue, le courriel d’assistance (`soporte@vie-app.co` par défaut) est affiché et un paiement manuel peut être demandé. La superadministration active ou prolonge le forfait depuis `/plataforma`, active ou désactive l’essai et ajuste sa durée, son quota et ses jours d’avis, et peut désactiver les paiements en ligne dans `/plataforma → Suscripciones` ; le paiement manuel reste disponible. La page publique de suivi sans session affiche seulement l’état, la validité et la référence manuelle ; l’organisation, l’immeuble, le compte et le prix apparaissent après connexion en tant qu’administration. Le détail technique, les variables et le test avec tunnel sont dans [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Gestion de l’abonnement de la copropriété : état, échéance, paiements et forfait Organisation.](suscripcion-fr.webp)

*Exemple de l’application : Gestion de l’abonnement de la copropriété : état, échéance, paiements et forfait Organisation.*

![Page publique de vente avec les forfaits, l’essai gratuit de 30 jours et l’avis sur les données personnelles.](suscribirse-fr.webp)

*Exemple de l’application : Page publique de vente avec les forfaits, l’essai gratuit de 30 jours et l’avis sur les données personnelles.*

![Paiements manuels dans /plataforma avec demandes en attente, activation d’un mois et historique.](plataforma-pagos-manuales-fr.webp)

*Exemple de l’application : Paiements manuels dans /plataforma avec demandes en attente, activation d’un mois et historique.*

![Abonnement par CSV depuis /plataforma : organisation, fichier, aperçu et liens de paiement.](plataforma-suscripciones-csv-fr.webp)

*Exemple de l’application : Abonnement par CSV depuis /plataforma : organisation, fichier, aperçu et liens de paiement.*

## Assistance et profil

- Dans `/admin/soporte` vous voyez les signalements de votre immeuble et pouvez réessayer ceux qui sont restés `pendiente` ou `error`.
- Le bouton flottant inclut **Assistant de soutien**, qui répond aux questions d’utilisation à partir de la wiki de VIE et renvoie vers `/soporte` lorsque la question n’est pas couverte. La clé du fournisseur se configure dans `/plataforma` ou, pour votre copropriété, dans `/admin/asistente`; elle est conservée chiffrée et n’est jamais affichée. Voir [Assistant de soutien](asistente-de-soporte-fr).
- Dans `/cuenta` (**Mon profil**) vous mettez à jour vos données et contacts, changez votre mot de passe, gérez votre 2FA et, comme administration seulement, choisissez le format des codes générés dans l’immeuble : **code à barres** (défaut) ou **QR**. Le choix est enregistré sur l’immeuble et s’applique à tous les laissez-passer de visite et réclamations de l’immeuble, y compris ceux créés, réémis, partagés ou téléchargés par les résidents, les gardes et l’administration; les autres rôles voient le format actuel sans contrôle. Voir [Visites](visitas-fr) et [Colis](paquetes-fr).

![Écran /admin/soporte avec les signalements de la copropriété et l’action pour réessayer de les publier.](admin-soporte-fr.webp)

*Exemple de l’application : Écran /admin/soporte avec les signalements de la copropriété et l’action pour réessayer de les publier.*

![Panneau Utilisation et coûts de l’assistant de la copropriété avec résumé, série quotidienne, utilisateurs et clé propre.](admin-asistente-fr.webp)

*Exemple de l’application : Panneau Utilisation et coûts de l’assistant de la copropriété avec résumé, série quotidienne, utilisateurs et clé propre.*

![Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.](cuenta-fr.webp)

*Exemple de l’application : Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.*

![Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.](asistente-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.*
