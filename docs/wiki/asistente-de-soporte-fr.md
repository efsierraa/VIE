**Langue / Language:** [Español](asistente-de-soporte) | [English](asistente-de-soporte-en) | [Português](asistente-de-soporte-pt) | Français

# Assistant de soutien

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Le bouton flottant de l’application inclut **Assistant de soutien**, disponible sur les écrans qui affichent le menu flottant (il n’apparaît pas dans `/soporte` ni dans `/admin/soporte`). Il ouvre un dialogue pour répondre aux questions d’utilisation sans quitter l’application. Le menu flottant apparaît sur chaque écran avec session et accès vigent (ou superadministration), sauf `/soporte`, les codes de secours du second facteur et les écrans bloqués par un abonnement expiré ; dans `/admin/soporte`, le menu reste disponible sans l’assistant.

![Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.](asistente-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.*

## Comment l’utiliser

1. Touchez le bouton flottant et choisissez **Assistant de soutien**.
2. Écrivez la question dans le champ du pied. Les icônes de microphone, de photo et d’envoi sont dans le même compositeur. Au clavier, `Enter` envoie et `Shift+Enter` insère un saut de ligne.
3. Pendant que l’assistant répond, **Réflexion…** s’affiche avec des points animés. La réponse est formatée en paragraphes, gras, listes, code et liens vers la wiki; le HTML qui arrive dans la réponse est affiché comme texte.
4. La réponse inclut des liens vers les pages de la wiki de VIE qui l’appuient. Si la wiki ne couvre pas la question, l’assistant le dit et offre le lien vers `/soporte`.
5. Sur ordinateur, la poignée du coin inférieur droit change la taille du dialogue avec le pointeur ou le clavier (flèches de 16 px, `Shift` + flèche de 48 px et `Home` pour réinitialiser); la taille est mémorisée dans le navigateur. Sur mobile, le dialogue occupe tout l’écran et le compositeur reste fixe au pied.
6. Fermez le dialogue avec **✕**, **Fermer** ou `Escape`.

Le lien vers **Assistance** reste visible dans le dialogue. L’assistant oriente seulement sur l’utilisation de l’application; pour signaler une erreur ou demander un changement, on utilise le formulaire de `/soporte`. Si le système a activé la réduction des mouvements, les animations ne se jouent pas.

![Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.](asistente-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.*

## Voix et photos

- **Dicter la question :** l’icône de microphone du compositeur utilise la reconnaissance vocale du navigateur (Web Speech API) lorsqu’elle est disponible et s’allume pendant l’écoute. Le texte dicté est inséré dans le champ, peut être modifié avant l’envoi et aucun audio n’est enregistré ni envoyé; le microphone exige HTTPS ou `localhost`. Si le navigateur ne le prend pas en charge, le bouton reste désactivé avec un avis visible; si la permission est refusée, le dialogue l’indique et permet d’écrire normalement.
- **Photos :** l’icône de photo joint jusqu’à **3 photos JPEG, PNG ou WebP**, de **2 Mo chacune** et **6 Mo au total**, avec aperçu et bouton **Retirer**. Le texte avec les limites et les types apparaît lorsqu’on sélectionne des photos ou en cas d’erreur, pas de façon permanente. Le serveur vérifie le MIME et le contenu réel avec Pillow, réencode les images pour retirer les métadonnées et ne les enregistre pas. Le modèle reçoit les photos seulement si la plateforme a configuré un modèle avec vision (`VIE_AGENTE_VISION=1`); sinon, il affiche un avis, n’analyse pas les images et les conserve pour le brouillon d’Assistance.
- **Transfert vers Assistance :** le lien **Continuer dans Assistance** du dialogue ouvre `/soporte` avec un brouillon dans `sessionStorage` qui inclut la question, la dernière réponse ou l’avis, les références citées, les photos jointes si elles tiennent et la langue. Rien n’est publié automatiquement : la personne vérifie le formulaire et coche le consentement; le brouillon est effacé au préchargement dans Assistance ou après un envoi réussi et expire au bout de 30 minutes. Si le quota de `sessionStorage` omet les photos, le formulaire l’avertit pour les joindre de nouveau.

![Assistant de soutien avec une photo jointe, aperçu, bouton Retirer et avis que le modèle n’analyse pas les photos.](asistente-fotos-fr.webp)

*Exemple de l’application : Assistant de soutien avec une photo jointe, aperçu, bouton Retirer et avis que le modèle n’analyse pas les photos.*

## Disponibilité et limite journalière

- **Désactivé :** si la superadministration de la plateforme a éteint l’assistant, le dialogue montre un avis persistant et cache le champ de question.
- **Sans quota :** la limite journalière est **globale pour toute la plateforme** et se réinitialise à minuit UTC. Lorsqu’elle est épuisée, le dialogue avertit que le quota du jour est atteint, conserve le texte écrit pour le copier et propose `/soporte`. La question n’est pas envoyée au modèle.
- **Non configuré :** s’il n’y a pas de clé API enregistrée dans le panneau ni de `VIE_AGENTE_API_KEY` dans l’environnement, l’assistant répond indisponible et renvoie vers `/soporte`.
- **Wiki indisponible :** si la wiki ne peut pas être lue et qu’il n’y a pas de copie en cache, l’application montre une erreur contrôlée avec lien vers `/soporte` au lieu d’inventer une réponse.

L’état est vérifié à l’ouverture du dialogue, de sorte qu’un changement de configuration ou la réinitialisation du quota s’affiche en le rouvrant. Le compteur de requêtes est conservé dans la base de données et survit aux redémarrages et aux fermetures de session.

![Configuration globale de l’assistant : actif, clé API chiffrée et limite journalière.](plataforma-asistente-config-fr.webp)

*Exemple de l’application : Configuration globale de l’assistant : actif, clé API chiffrée et limite journalière.*

## Confidentialité

L’assistant ne consulte ni ne retourne de données privées sur les résidents, les visites, les colis, les pièces d’identité ni les comptes. Seuls la question écrite par la personne, les photos qu’elle joint lorsque le modèle a la vision et des extraits de pages publiques de la wiki de VIE sont envoyés au fournisseur du modèle. La dictée n’envoie ni ne stocke d’audio; les photos ne sont pas enregistrées sur le serveur et le brouillon d’Assistance vit seulement dans la session du navigateur jusqu’à l’envoi du formulaire avec consentement. L’assistant n’exécute aucune action dans l’application.

![Assistant de soutien avec une photo jointe, aperçu, bouton Retirer et avis que le modèle n’analyse pas les photos.](asistente-fotos-fr.webp)

*Exemple de l’application : Assistant de soutien avec une photo jointe, aperçu, bouton Retirer et avis que le modèle n’analyse pas les photos.*

## Source des réponses

La seule source permise est la wiki GitHub de VIE (`https://github.com/mapacho314/VIE/wiki`). L’application lit directement les pages publiées de la wiki, sans index fixe : une page nouvelle ou modifiée est disponible dès que la synchronisation la publie dans la branche de la wiki (le cache de lecture dure au plus 60 secondes). Les pages sources vivent dans `docs/wiki/` et sont publiées par le workflow du dépôt; la règle est dans [`docs/wiki-publicacion.md`](https://github.com/mapacho314/VIE/blob/main/docs/wiki-publicacion.md).

L’assistant privilégie les pages de la wiki dans la langue active de l’interface (`*-fr.md`, `*-en.md`, `*-pt.md` ou les pages de base en espagnol) ; si la langue active n’a pas de pages correspondantes, il recourt aux pages en espagnol et, si elles n’existent pas non plus, à celles disponibles comme solution de rechange. Le modèle reçoit l’instruction de répondre dans la langue active. Les références qu’il retourne sont validées sur le serveur contre les pages réelles de la wiki; toute page inexistante est écartée et, si la réponse ne reste appuyée par aucune page réelle, l’avis d’absence de couverture avec lien vers `/soporte` est affiché.

![Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.](asistente-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.*

## Images de l’application

Lorsque la page de la wiki qui appuie la réponse contient de vraies captures, l’assistant peut afficher jusqu’à trois images de l’application dans le dialogue, en plus des liens vers les pages. Les images sont servies par la même instance (`/api/asistente/imagen/<archivo>`) après vérification que le fichier existe dans une page citée ; aucune image n’est inventée et aucune route externe n’est utilisée. Un clic sur une image l’ouvre à taille réelle dans le visualiseur agrandi de l’application ; le bouton « + »/« − » ou un clic sur l’image bascule le zoom, on peut défiler ou utiliser les flèches pour la parcourir, et elle se ferme avec le bouton de fermeture, l’arrière-plan ou Échap. Par exemple, pour plus de 10 immeubles, la wiki montre l’avis des ventes, l’aperçu du CSV, le résultat avec les liens et le dialogue des liens de paiement.

![Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.](asistente-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue Assistant de soutien avec réponse, références de la wiki et une image d’exemple de l’application.*

![Assistant de soutien avec une photo jointe, aperçu, bouton Retirer et avis que le modèle n’analyse pas les photos.](asistente-fotos-fr.webp)

*Exemple de l’application : Assistant de soutien avec une photo jointe, aperçu, bouton Retirer et avis que le modèle n’analyse pas les photos.*

## Clé propre de la copropriété (administration)

L’administration de chaque copropriété peut ouvrir `/admin/asistente` depuis le menu d’administration ou la carte **Utilisation et coûts de l’assistant** de `/admin`. Tant qu’elle n’enregistre pas de clé propre, la copropriété hérite de la clé, du budget et des limites de la plateforme, et la page affiche l’état d’héritage.

Lorsqu’une **clé API OpenCode Go** est enregistrée ou remplacée, elle est chiffrée avec `VIE_CREDENTIALS_KEY`, n’est jamais affichée ni remplie automatiquement, et les questions de la copropriété utilisent cette clé et son propre budget mensuel (jetons et USD), les prix par modèle avec repli sur les prix globaux, l’allocation dynamique, les délais/seuil et le budget strict. Le champ de la clé API comporte un bouton en forme d’œil dans le champ, à droite, qui affiche ou masque la saisie sur mobile et ordinateur ; il ne préremplit jamais la clé enregistrée. Le panneau Utilisation et coûts de l’assistant affiche uniquement l’utilisation de cette copropriété : dépense, restant, projection, série quotidienne, utilisation par utilisateur, événements récents et exportation JSON/CSV avec un jeton révocable limité à la copropriété. Dans la série quotidienne, l’axe X choisit les étiquettes de date pour éviter les chevauchements et garde visibles le début et la fin de la période.

L’interrupteur global de la plateforme reste maître : si la superadministration désactive l’assistant, la clé propre ne le réactive pas. Si la clé propre ne peut pas être déchiffrée, l’assistant de la copropriété devient indisponible et la clé de la plateforme n’est pas utilisée à sa place; il faut la remplacer ou la supprimer. Supprimer la clé renvoie la copropriété à l’héritage de la plateforme et révoque son jeton d’exportation. La limite journalière par personne et les ajustements individuels restent une politique globale du superadministrateur et ne sont pas modifiés sur cette page. Le guide technique est dans [`docs/asistente-soporte-en.md`](https://github.com/mapacho314/VIE/blob/main/docs/asistente-soporte-en.md).

![Panneau Utilisation et coûts de l’assistant de la copropriété avec résumé, série quotidienne, utilisateurs et clé propre.](admin-asistente-fr.webp)

*Exemple de l’application : Panneau Utilisation et coûts de l’assistant de la copropriété avec résumé, série quotidienne, utilisateurs et clé propre.*

![Configuration des coûts de l’assistant de la copropriété : budget, prix, allocation dynamique et budget strict.](admin-asistente-config-fr.webp)

*Exemple de l’application : Configuration des coûts de l’assistant de la copropriété : budget, prix, allocation dynamique et budget strict.*

## Configuration de la plateforme

La superadministration de la plateforme contrôle l’assistant depuis `/plataforma → Configuration de l’assistant` :

- **Assistant activé :** interrupteur pour l’activer ou le désactiver dans toute la plateforme.
- **Clé API OpenCode Go :** champ de mot de passe pour enregistrer ou remplacer la clé du fournisseur. Elle est enregistrée chiffrée avec `VIE_CREDENTIALS_KEY`, n’est jamais affichée et a priorité sur `VIE_AGENTE_API_KEY`. S’il y a déjà une clé enregistrée, laisser le champ vide conserve l’actuelle; **Supprimer la clé enregistrée** l’efface après confirmation. Si `VIE_CREDENTIALS_KEY` manque ou si la clé enregistrée ne peut pas être déchiffrée, le panneau avertit et demande de la saisir de nouveau ou de la supprimer; la solution de rechange de l’environnement continue de fonctionner.
- **Limite journalière de requêtes :** entier entre 0 et 1 000 000. `0` ou vide signifie sans limite. Le panneau montre combien de requêtes ont été faites dans le jour UTC courant et les puces **Configurée**, **Configurée (environnement)** ou **Aucune clé API** selon le cas.

Le changement est consigné dans le journal de l’application avec auteur et valeurs précédentes/nouvelles. Le guide technique, les variables d’environnement et la procédure d’évaluation sont dans [`docs/asistente-soporte.md`](https://github.com/mapacho314/VIE/blob/main/docs/asistente-soporte.md).

![Configuration globale de l’assistant : actif, clé API chiffrée et limite journalière.](plataforma-asistente-config-fr.webp)

*Exemple de l’application : Configuration globale de l’assistant : actif, clé API chiffrée et limite journalière.*

![Utilisation et coûts globaux de l’assistant avec dépense, restant, projection, série et budget.](plataforma-asistente-uso-fr.webp)

*Exemple de l’application : Utilisation et coûts globaux de l’assistant avec dépense, restant, projection, série et budget.*
