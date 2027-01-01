**Langue / Language:** [Español](Home) | [English](Home-en) | [Português](Home-pt) | Français

# VIE — documentation utilisateur

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

VIE est une application pour la guérite des immeubles résidentiels : visites avec laissez-passer QR, colis avec photo et réclamation, piscine, comptes et assistance. Cette wiki explique comment utiliser et exploiter l’application, organisée par rôle et par module.

Pour installer, développer, déployer, sauvegarder ou auditer la sécurité, consultez le [README du dépôt](https://github.com/mapacho314/VIE/blob/main/README.fr.md) et le dossier [`docs/`](https://github.com/mapacho314/VIE/tree/main/docs). La limite entre cette wiki et la documentation technique est décrite dans [ce qui est publié ici](#ce-qui-est-publié-ici).

![Menu flottant de l’application avec les sections du rôle, l’Assistant de soutien et À propos.](home-menu-fr.webp)

*Exemple de l’application : Menu flottant de l’application avec les sections du rôle, l’Assistant de soutien et À propos.*

## Par rôle

| Rôle | Ce qu’il fait | Page |
|---|---|---|
| **Garde** | Enregistre les entrées et sorties des visites, livre les colis et traite les litiges depuis la guérite. | [Garde](guarda-fr) |
| **Administration et conseil** | Gère les comptes, supervise l’historique, contrôle les modifications, réémet les laissez-passer et gère l’assistance. | [Administration](administracion-fr) |
| **Administration multi-immeuble** | Gère plusieurs immeubles d’une même organisation avec un seul compte (`org_admin`), une seule 2FA et un sélecteur dans l’en-tête. | [Multi-immeuble](multi-conjunto-fr) |
| **Résident** | Crée des laissez-passer de visite, partage le code avec son visiteur et confirme ou conteste ses colis. | [Résident](residente-fr) |
| **Entreprise de sécurité et plateforme** | Exploite plusieurs immeubles : organisations, immeubles, comptes et configuration des messages. | [Entreprise de sécurité](empresa-de-seguridad-fr) |

![Écran /guarda pour lire les laissez-passer avec un lecteur USB ou la caméra, choisir Entrée ou Sortie et voir les visites actives.](guarda-visitas-fr.webp)

*Exemple de l’application : Écran /guarda pour lire les laissez-passer avec un lecteur USB ou la caméra, choisir Entrée ou Sortie et voir les visites actives.*

![Tableau de bord /admin avec litiges ouverts, indicateurs du jour, accès à l’assistant et carte des colis par CSV.](admin-inicio-fr.webp)

*Exemple de l’application : Tableau de bord /admin avec litiges ouverts, indicateurs du jour, accès à l’assistant et carte des colis par CSV.*

![Écran /residente avec les colis à la guérite, le formulaire Nouvelle visite et Mes visites.](residente-fr.webp)

*Exemple de l’application : Écran /residente avec les colis à la guérite, le formulaire Nouvelle visite et Mes visites.*

![Panneau /plataforma du superadministrateur avec organisations, copropriétés et recherche.](plataforma-fr.webp)

*Exemple de l’application : Panneau /plataforma du superadministrateur avec organisations, copropriétés et recherche.*

## Par module

| Module | Ce qu’il couvre | Page |
|---|---|---|
| **Visites QR** | Laissez-passer à usage unique, entrée et sortie, visites actives, modification et fermeture automatique. | [Visites](visitas-fr) |
| **Colis** | Réception avec photo, avis au résident, livraison sécurisée par QR, litiges, autoconfirmation et importation CSV des colis reçus pendant une panne. | [Colis](paquetes-fr) |
| **Piscine** | Entrées et sorties d’adultes, d’enfants et d’invités, avec accompagnateur obligatoire. | [Piscine](piscina-fr) |
| **Comptes et invitations** | Création de comptes, invitations de 72 heures, mots de passe, 2FA et permissions par rôle. | [Comptes](cuentas-fr) |
| **Abonnements** | Achat, essai gratuit de 30 jours, activation, renouvellement, grâce et paiement manuel du service hébergé ; le code reste MIT et auto-hébergeable. | [Administration](administracion-fr) |
| **Assistance** | Signalements avec captures ou vidéo publiés comme issues GitHub. | [Assistance](soporte-fr) |
| **Assistant de soutien** | Questions d’utilisation répondues seulement avec la wiki, avec voix, photos facultatives, références, limite journalière, clé du fournisseur configurable dans la plateforme et brouillon pour Assistance. | [Assistant de soutien](asistente-de-soporte-fr) |
| **Pièces d’identité** | Types par pays : la Colombie par code ou photo; le Mexique, les États-Unis, le Canada et le Brésil avec numéro manuel et photo justificative (dont `PID` au Canada). | [Pièces d’identité](documentos-de-identidad-fr) |

![Laissez-passer prêt avec QR ou code-barres, code court, validité et actions pour partager ou renvoyer.](residente-pase-fr.webp)

*Exemple de l’application : Laissez-passer prêt avec QR ou code-barres, code court, validité et actions pour partager ou renvoyer.*

![Écran /guarda/paquetes avec la carte Scanner un code et la liste des colis en attente à la guérite.](guarda-paquetes-fr.webp)

*Exemple de l’application : Écran /guarda/paquetes avec la carte Scanner un code et la liste des colis en attente à la guérite.*

![Écran /piscina avec les groupes actuellement à la piscine, la recherche et le bouton Sortir avec ses enfants.](piscina-ahora-fr.webp)

*Exemple de l’application : Écran /piscina avec les groupes actuellement à la piscine, la recherche et le bouton Sortir avec ses enfants.*

![Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.](admin-cuentas-fr.webp)

*Exemple de l’application : Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.*

![Page publique de vente avec les forfaits, l’essai gratuit de 30 jours et l’avis sur les données personnelles.](suscribirse-fr.webp)

*Exemple de l’application : Page publique de vente avec les forfaits, l’essai gratuit de 30 jours et l’avis sur les données personnelles.*

![Formulaire /soporte pour envoyer une erreur, une suggestion ou un autre signalement avec pièces jointes et consentement.](soporte-fr.webp)

*Exemple de l’application : Formulaire /soporte pour envoyer une erreur, une suggestion ou un autre signalement avec pièces jointes et consentement.*

![Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.](asistente-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.*

![Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.](documento-campo-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.*

## Limites d’utilisation et messages fréquents

- `429` avec `Retry-After` : l’application a reçu trop de requêtes en peu de temps depuis votre connexion ou vous avez dépassé les tentatives permises sur une route protégée (par exemple le code 2FA). Attendez les secondes indiquées par `Retry-After` et réessayez; n’envoyez pas d’autres requêtes.
- `413` : l’envoi dépasse la taille maximale permise. Si cela arrive lors de l’envoi d’un signalement à l’Assistance, vérifiez que les pièces jointes ne dépassent pas 25 Mo au total.

## Appareils et exigences

VIE s’utilise dans le navigateur, sans installer d’application pour les résidents ni les visiteurs.

- **Téléphone :** navigateur à jour ; Android avec Chrome, Edge ou Firefox, et iPhone ou iPad avec Safari. La caméra exige HTTPS et l’autorisation du navigateur. Sur Android, elle peut être installée comme application (PWA).
- **Ordinateur :** la guérite et l’administration fonctionnent dans le navigateur (Chrome, Edge, Firefox ou Safari à jour).
- **De meilleures performances à la guérite :** caméra web 1080p et lecteur de codes-barres USB ou Bluetooth en mode clavier (il envoie le code comme un clavier et se termine par Entrée ou Tabulation). La caméra lit les QR et les codes-barres ; le code court peut être saisi à la main comme solution de repli.
- Un lecteur qui n’utilise que USB-COM/série ou HID POS ne peut pas être lu : il lui faut le mode clavier ou la caméra.

![Écran /guarda pour lire les laissez-passer avec un lecteur USB ou la caméra, choisir Entrée ou Sortie et voir les visites actives.](guarda-visitas-fr.webp)

*Exemple de l’application : Écran /guarda pour lire les laissez-passer avec un lecteur USB ou la caméra, choisir Entrée ou Sortie et voir les visites actives.*

## Langue de l’interface

L’en-tête inclut un sélecteur avec drapeaux (un drapeau hybride de la Colombie et du Mexique pour l’espagnol, États-Unis pour l’anglais, Brésil pour le portugais et Canada pour le français) et les sigles **ES**, **EN**, **PT** et **FR**. La documentation est disponible en espagnol neutre d’Amérique latine (LATAM), anglais (États-Unis), portugais du Brésil et français du Canada. L’espagnol est neutre d’Amérique latine (LATAM), pas d’Espagne. Lorsque vous choisissez une option, l’écran se recharge dans la langue choisie sans changer de route et la préférence est enregistrée dans ce navigateur pendant un an et, lorsque la session est ouverte, aussi sur le compte pour les avis de colis et les invitations; l’espagnol est la langue par défaut. Le sélecteur fonctionne au clavier et avec un lecteur d’écran, et la langue active est mise en évidence.

![Connexion avec le code de la copropriété, l’utilisateur, le mot de passe et le sélecteur de langue dans l’en-tête.](login-fr.webp)

*Exemple de l’application : Connexion avec le code de la copropriété, l’utilisateur, le mot de passe et le sélecteur de langue dans l’en-tête.*

## Ce qui est publié ici

- **Dans cette wiki :** les flux d’utilisation et d’exploitation par rôle et par module, les statuts, les exigences, les messages visibles, la configuration opérationnelle de haut niveau et les règles d’affaires.
- **Seulement dans le dépôt :** développement et architecture, déploiement, variables d’environnement, sauvegardes et restauration, sécurité et audit, preuves de QA, expérimentations et configuration détaillée des fournisseurs (SMTP, Twilio, jeton GitHub).
- **Règle de mise à jour :** les pages sources vivent dans `docs/wiki/` du dépôt et sont publiées par un workflow lors de l’intégration de changements dans `main`. Les changements se font par PR dans le dépôt; modifier une page directement sur GitHub est écrasé à la synchronisation suivante. Détails dans [wiki-publicacion.md](https://github.com/mapacho314/VIE/blob/main/docs/wiki-publicacion.md).
