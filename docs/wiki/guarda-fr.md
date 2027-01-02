**Langue / Language:** [Español](guarda) | [English](guarda-en) | [Português](guarda-pt) | Français

# Garde

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Le compte de garde travaille à la guérite d’un immeuble. Il a deux écrans principaux : `/guarda` pour les visites et `/guarda/paquetes` pour les colis. Le compte du rôle `piscina` utilise `/piscina` (voir [Piscine](piscina-fr)).

## Guérite : visites

- **Scanner un laissez-passer :** dans `/guarda`, choisissez le mode **Entrée** ou **Sortie**, scannez le code avec le lecteur USB (par défaut) ou avec la caméra, ou saisissez le code court de 6 caractères. Le serveur enregistre l’entrée ou la sortie.
- **Lecteur USB :** fonctionne avec les lecteurs qui émulent un clavier. La lecture est traitée même si le focus n’est pas dans le champ. Si la caméra est ouverte, elle s’arrête à l’arrivée de la lecture.
- **Caméra :** lit les codes QR et les codes à barres. Elle suit la caméra choisie dans **Paramètres de la caméra**; si la caméra enregistrée n’est pas disponible, elle utilise la caméra automatique et l’avertit. Si le serveur rejette le code (4xx), la caméra se ferme et l’erreur reste visible; si le réseau échoue ou s’il y a un 5xx, vous pouvez réessayer avec la caméra ouverte. Avec la **Stabilisation par rafale** activée (activée par défaut dans **Paramètres de la caméra**), chaque tentative utilise une rafale courte d’images alignées pour lire les codes QR et les codes à barres.
- **Entrée manuelle :** enregistre une personne sans laissez-passer. Demande prénoms et nom de famille séparés, objet, **au moins un contact valide** (cellulaire mobile compatible WhatsApp ou courriel), rôle du visiteur et, au besoin, pièce d’identité. Le courriel est facultatif s’il y a un cellulaire compatible WhatsApp ; le cellulaire est facultatif s’il y a un courriel. Si la pièce n’a pas de code lisible, la photo justificative est obligatoire et la preuve documentaire de l’entrée manuelle est conservée. Si vous saisissez un courriel et que le canal courriel est actif, le courriel du laissez-passer est mis en file lors de l’enregistrement de l’entrée.
- **Visites actives :** montre qui est à l’intérieur et encore valide, avec recherche et pagination. La liste affiche le total des résultats, « Page X sur Y » et un saut direct, conserve le texte recherché et revient à sa section au changement de page.
- **Laissez-passer de visite et renvoi :** la carte affiche l’image PNG avec code, destination et validité (sans PII), le code court et l’état du courriel (`programado`, mis en file en arrière-plan et pas une livraison confirmée ; `desactivado` ; `sin_configurar` ; `sin_contacto` ; ou `limitado` à la création par quota). **Télécharger l’image** télécharge le PNG authentifié ; **Partager le laissez-passer** ouvre la feuille de partage du navigateur ; **Copier le code** copie le code court ; **Renvoyer par courriel** envoie le laissez-passer uniquement au courriel enregistré tant que l’état est `programado`. Le garde ne voit pas l’adresse d’une visite créée par un résident : il voit s’il y a un courriel et l’état de l’avis, et peut renvoyer sans la voir. Dans sa propre entrée manuelle modifiable pendant l’heure de grâce, il voit et corrige le courriel.
- **Modifier l’entrée manuelle :** vous pouvez corriger vos propres entrées manuelles tant qu’elles sont `pendiente` et valides ou `dentro`, pendant les 60 premières minutes, y compris le cellulaire et le courriel du visiteur. Au moins un contact valide doit rester. Une visite manuelle avec sortie enregistrée, annulée ou `pendiente` expirée est figée. Le contrôle des modifications consigne « courriel mis à jour » ou « courriel supprimé » sans la valeur.
- **Fermeture automatique :** si personne ne marque la sortie, la visite `dentro` passe à `finalizada` lorsque le laissez-passer expire et reçoit la note « sortie automatique ».

Les détails du laissez-passer, les statuts et les rôles du visiteur sont dans [Visites](visitas-fr). Les limites de renvoi par courriel et la portée des canaux sont dans [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Écran /guarda pour lire les laissez-passer avec un lecteur USB ou la caméra, choisir Entrée ou Sortie et voir les visites actives.](guarda-visitas-fr.webp)

*Exemple de l’application : Écran /guarda pour lire les laissez-passer avec un lecteur USB ou la caméra, choisir Entrée ou Sortie et voir les visites actives.*

![Résultat de la lecture d’un laissez-passer : l’application confirme l’entrée du visiteur et sa destination.](guarda-visita-resultado-fr.webp)

*Exemple de l’application : Résultat de la lecture d’un laissez-passer : l’application confirme l’entrée du visiteur et sa destination.*

![Carte du laissez-passer de visite à la guérite avec code, état du courriel et actions pour partager, renvoyer ou télécharger.](guarda-pase-fr.webp)

*Exemple de l’application : Carte du laissez-passer de visite à la guérite avec code, état du courriel et actions pour partager, renvoyer ou télécharger.*

![Formulaire d’entrée manuelle à la guérite avec coordonnées du visiteur, contact, rôle, destination et pièce d’identité.](guarda-ingreso-manual-fr.webp)

*Exemple de l’application : Formulaire d’entrée manuelle à la guérite avec coordonnées du visiteur, contact, rôle, destination et pièce d’identité.*

![Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.](documento-campo-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.*

![Boîte de dialogue Configuration de la caméra pour choisir la caméra, la stabilisation par rafale et la restauration IA.](configuracion-camara-fr.webp)

*Exemple de l’application : Boîte de dialogue Configuration de la caméra pour choisir la caméra, la stabilisation par rafale et la restauration IA.*

![Liste des visites actives avec total des résultats, Page X sur Y et saut direct à la page.](guarda-paginacion-fr.webp)

*Exemple de l’application : Liste des visites actives avec total des résultats, Page X sur Y et saut direct à la page.*

## Guérite : colis

- **Scanner un code :** la carte initiale a le sélecteur **Numéro de suivi du colis** ou **Code de livraison**. Dans **Numéro de suivi du colis**, la lecture laisse visibles **Enregistrer le colis** et **Livrer le colis**; le bouton **Continuer** n’apparaît que lorsqu’il faut avancer. Un numéro de suivi de plus de 40 caractères est rejeté.
- **Enregistrer le colis :** ajoute la photo, assigne au résident en cherchant par prénom, nom, utilisateur, tour, appartement ou destination (`Bloc 4`, `Bloc 4 1005`, `4-1005` ou `4.1005` avec l’étiquette configurée ; `T4 1005` et `T4.1005` restent acceptés), avec au moins deux caractères. Sans numéro de suivi, vous pouvez aussi enregistrer le colis.
- **Avis au résident :** lors de l’enregistrement d’un colis pour un résident ayant un compte, l’avis est envoyé selon les contacts de son compte et le canal actif. Le garde voit si le compte a un courriel (sans l’adresse) et que le résident peut le mettre à jour dans **Mon profil**. Le QR signé du résident est émis uniquement pour les contacts de son compte, jamais pour une adresse saisie par le garde ; l’avis inclut ce QR et, si l’immeuble utilise le code à barres, le Code128 du code court.
- **Destinataire non enregistré :** cochez « Le destinataire n’est PAS enregistré », saisissez prénoms et nom de famille, cellulaire obligatoire (mobile avec WhatsApp), courriel facultatif (conservé chiffré et modifiable pendant l’heure de modification), tour et appartement, et prenez la photo. Aucune pièce d’identité n’est demandée à l’enregistrement. Si vous saisissez un courriel, le destinataire reçoit par SMTP l’avis avec le QR signé et, si l’immeuble utilise `barras`, aussi le Code128 du code court, avec ses données et les instructions. Le colis naît avec un QR de réclamation, le Code128 quand l’immeuble utilise `barras`, et un code court. Le QR d’un non-enregistré reste une solution de rechange et la livraison exige une pièce d’identité.
- **État de l’avis :** après l’enregistrement d’un colis, le garde voit l’état ou le motif de l’avis : **programmé**, **désactivé**, **non configuré** ou **sans contact**. **Programmé** signifie mis en file en arrière-plan, pas une livraison confirmée. Sur la carte du laissez-passer d’un colis de non-enregistré, le garde voit l’état du courriel et peut **Renvoyer par courriel** seulement pendant son heure de grâce et tant qu’il est `programado` ; l’envoi va uniquement au courriel enregistré et n’accepte pas une autre adresse. **Partager par WhatsApp** sur cette carte ouvre la feuille du système ; ce n’est pas un envoi du serveur. Les messages de colis de tiers n’utilisent pas le contact du garde. Le garde voit l’adresse du destinataire non enregistré seulement tant que le colis est modifiable pendant son heure de grâce ; ensuite il voit qu’un courriel existe sans l’adresse.
- **Livrer le colis :** scannez le QR ou le code de réclamation dans **Code de livraison**, ou cherchez le colis par code court, nom, tour et appartement, numéro de suivi, cellulaire ou description. **Voir la photo** montre l’image avant de livrer; appuyez sur **Marquer comme livré**.
- **Livraison sécurisée :** seul le QR signé d’un colis d’un résident enregistré est enregistré comme `qr` et dégagerait le garde de responsabilité lors d’un litige. Les autres voies ouvrent le dialogue **Livraison sans QR** et demandent une confirmation explicite; « Je n’accepte pas » est l’option initiale.
- **Litiges ouverts :** apparaissent ceux de n’importe quelle date. Vous pouvez vérifier de nouveau la pièce de la personne qui a réclamé un colis de non-enregistré avec la preuve enregistrée.
- **En attente et livrés :** les listes du jour incluent les colis à la guérite et les colis livrés. Les listes des colis en attente, des litiges ouverts et des colis livrés du jour se paginent avec total, « Page X sur Y », saut direct et retour à leur section. L’index « Sections de cette page » apparaît après la carte **Scanner un code** et mène à **En attente de livraison**, **Litiges ouverts** et **Livrés aujourd’hui**. Il apparaît dans la même barre blanche à boutons vert doux que l’index de l’historique d’administration.

Le flux complet, les statuts et les méthodes de livraison sont dans [Colis](paquetes-fr). La capture des pièces d’identité est dans [Pièces d’identité](documentos-de-identidad-fr).

![Écran /guarda/paquetes avec la carte Scanner un code, l’index des sections et la liste des colis en attente à la guérite.](guarda-paquetes-fr.webp)

*Exemple de l’application : Écran /guarda/paquetes avec la carte Scanner un code, l’index des sections et la liste des colis en attente à la guérite.*

![Formulaire Enregistrer un colis avec recherche du résident, photo, description et numéro de suivi.](guarda-paquetes-registrar-fr.webp)

*Exemple de l’application : Formulaire Enregistrer un colis avec recherche du résident, photo, description et numéro de suivi.*

![Enregistrement de colis avec « Le destinataire N’EST PAS inscrit » : noms, mobile, courriel facultatif, tour, appartement et photo.](guarda-paquetes-tercero-fr.webp)

*Exemple de l’application : Enregistrement de colis avec « Le destinataire N’EST PAS inscrit » : noms, mobile, courriel facultatif, tour, appartement et photo.*

![Résultat de la recherche d’un colis à remettre : photo, destinataire, destination et bouton Marquer remis.](guarda-paquetes-entrega-fr.webp)

*Exemple de l’application : Résultat de la recherche d’un colis à remettre : photo, destinataire, destination et bouton Marquer remis.*

![Boîte de dialogue Remise sans QR qui demande une confirmation explicite lorsque la remise n’utilise pas le QR signé du résident.](guarda-entrega-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue Remise sans QR qui demande une confirmation explicite lorsque la remise n’utilise pas le QR signé du résident.*

![Liste des litiges ouverts à la guérite avec la preuve du colis et l’action pour les résoudre.](guarda-disputas-fr.webp)

*Exemple de l’application : Liste des litiges ouverts à la guérite avec la preuve du colis et l’action pour les résoudre.*

## Profil et appui

- Dans **Mon profil** (`/cuenta`) se trouvent vos données, contacts, changement de mot de passe et vérification en deux étapes (facultative pour le garde).
- Le format des codes de l’immeuble est choisi seulement par l’administration et s’applique à tous les rôles; le garde voit toujours le format effectif et peut scanner l’un ou l’autre.
- Pour signaler une erreur de l’application, utilisez [Assistance](soporte-fr). Si l’application échoue, enregistrez chaque colis reçu sur le modèle CSV de contingence et remettez-le à l’administration au retour du service. Le modèle et les instructions sont dans [`docs/contingencia-paquetes-csv-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv-fr.md) et le résumé du flux dans [Colis](paquetes-fr#réception-pendant-une-panne-csv). Ne marquez pas de colis comme livrés ou retournés dans le CSV : notez la réception et complétez la livraison ou l’annulation à la guérite quand l’application revient.

![Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.](cuenta-fr.webp)

*Exemple de l’application : Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.*

## Configuration de tour et d’étiquettes

Les formulaires et tableaux de la guérite utilisent les étiquettes configurées par l’administration pour la tour et l’appartement. Si l’immeuble n’utilise pas de tour, le champ tour n’apparaît pas dans les formulaires ni dans les filtres; les registres historiques qui conservent une tour la montrent encore dans les tableaux, laissez-passer et résultats. En écrivant une destination ou en cherchant un résident, vous pouvez utiliser l’étiquette configurée, la tour, l’appartement ou leurs termes clés (par exemple `Bloc 4`, `Bloc 4 1005`, `4-1005` ou `1005`) ; l’étiquette seule ou un fragment de celle-ci ne liste pas tous les résidents et les formats hérités `T4 1005` et `T4.1005` restent acceptés. Voir [`docs/configuracion-conjunto-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-fr.md).

![Configuration de la copropriété dans /admin : usage des tours, libellés tour et appartement, fuseau horaire et canaux.](admin-configuracion-fr.webp)

*Exemple de l’application : Configuration de la copropriété dans /admin : usage des tours, libellés tour et appartement, fuseau horaire et canaux.*
