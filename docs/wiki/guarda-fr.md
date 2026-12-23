**Langue / Language:** [Español](guarda) | [English](guarda-en) | [Português](guarda-pt) | Français

# Garde

Le compte de garde travaille à la guérite d’un immeuble. Il a deux écrans principaux : `/guarda` pour les visites et `/guarda/paquetes` pour les colis. Le compte du rôle `piscina` utilise `/piscina` (voir [Piscine](piscina-fr)).

## Guérite : visites

- **Scanner un laissez-passer :** dans `/guarda`, choisissez le mode **Entrée** ou **Sortie**, scannez le code avec le lecteur USB (par défaut) ou avec la caméra, ou saisissez le code court de 6 caractères. Le serveur enregistre l’entrée ou la sortie.
- **Lecteur USB :** fonctionne avec les lecteurs qui émulent un clavier. La lecture est traitée même si le focus n’est pas dans le champ. Si la caméra est ouverte, elle s’arrête à l’arrivée de la lecture.
- **Caméra :** lit les codes QR et les codes à barres. Elle suit la caméra choisie dans **Paramètres de la caméra**; si la caméra enregistrée n’est pas disponible, elle utilise la caméra automatique et l’avertit. Si le serveur rejette le code (4xx), la caméra se ferme et l’erreur reste visible; si le réseau échoue ou s’il y a un 5xx, vous pouvez réessayer avec la caméra ouverte.
- **Entrée manuelle :** enregistre une personne sans laissez-passer. Demande prénoms et nom de famille séparés, objet, cellulaire du visiteur (mobile avec WhatsApp, obligatoire), rôle du visiteur et, au besoin, pièce d’identité. Si la pièce n’a pas de code lisible, la photo justificative est obligatoire.
- **Visites actives :** montre qui est à l’intérieur et encore valide, avec recherche et pagination.
- **Modifier l’entrée manuelle :** vous pouvez corriger vos propres entrées manuelles tant qu’elles sont `pendiente` ou `dentro`, pendant les 60 premières minutes. Une visite manuelle avec sortie enregistrée ou annulée est figée.
- **Fermeture automatique :** si personne ne marque la sortie, la visite `dentro` passe à `finalizada` lorsque le laissez-passer expire et reçoit la note « sortie automatique ».

Les détails du laissez-passer, les statuts et les rôles du visiteur sont dans [Visites](visitas-fr).

## Guérite : colis

- **Scanner un code :** la carte initiale a le sélecteur **Numéro de suivi du colis** ou **Code de livraison**. Dans **Numéro de suivi du colis**, la lecture laisse visibles **Enregistrer le colis** et **Livrer le colis**; le bouton **Continuer** n’apparaît que lorsqu’il faut avancer. Un numéro de suivi de plus de 40 caractères est rejeté.
- **Enregistrer le colis :** ajoute la photo, assigne au résident en cherchant par nom ou par tour et appartement ensemble (`T4 1005`, `4 1005`, `4-1005` ou `T4.1005`). Sans numéro de suivi, vous pouvez aussi enregistrer le colis.
- **Avis au résident :** lors de l’enregistrement d’un colis pour un résident ayant un compte, l’avis est envoyé selon les contacts de son compte et le canal actif. Le garde voit si le compte a un courriel (sans l’adresse) et que le résident peut le mettre à jour dans **Mon profil**. Le QR signé du résident est émis uniquement pour les contacts de son compte, jamais pour une adresse saisie par le garde ; l’avis inclut ce QR et, si l’immeuble utilise le code à barres, le Code128 du code court.
- **Destinataire non enregistré :** cochez « Le destinataire n’est PAS enregistré », saisissez prénoms et nom de famille, cellulaire obligatoire (mobile avec WhatsApp), courriel facultatif (conservé chiffré et modifiable pendant l’heure de modification), tour et appartement, et prenez la photo. Aucune pièce d’identité n’est demandée à l’enregistrement. Si vous saisissez un courriel, le destinataire reçoit par SMTP l’avis avec le QR signé et, si l’immeuble utilise `barras`, aussi le Code128 du code court, avec ses données et les instructions. Le colis naît avec un QR de réclamation, le Code128 quand l’immeuble utilise `barras`, et un code court. Le QR d’un non-enregistré reste une solution de rechange et la livraison exige une pièce d’identité.
- **État de l’avis :** après l’enregistrement d’un colis, le garde voit l’état ou le motif de l’avis : **programmé**, **désactivé**, **non configuré** ou **sans contact**. Les messages de colis de tiers n’utilisent pas le contact du garde.
- **Livrer le colis :** scannez le QR ou le code de réclamation dans **Code de livraison**, ou cherchez le colis par code court, nom, tour et appartement, numéro de suivi, cellulaire ou description. **Voir la photo** montre l’image avant de livrer; appuyez sur **Marquer comme livré**.
- **Livraison sécurisée :** seul le QR signé d’un colis d’un résident enregistré est enregistré comme `qr` et dégagerait le garde de responsabilité lors d’un litige. Les autres voies ouvrent le dialogue **Livraison sans QR** et demandent une confirmation explicite; « Je n’accepte pas » est l’option initiale.
- **Litiges ouverts :** apparaissent ceux de n’importe quelle date. Vous pouvez vérifier de nouveau la pièce de la personne qui a réclamé un colis de non-enregistré avec la preuve enregistrée.
- **En attente et livrés :** les listes du jour incluent les colis à la guérite et les colis livrés.

Le flux complet, les statuts et les méthodes de livraison sont dans [Colis](paquetes-fr). La capture des pièces d’identité est dans [Pièces d’identité](documentos-de-identidad-fr).

## Profil et appui

- Dans **Mon profil** (`/cuenta`) se trouvent vos données, contacts, changement de mot de passe et vérification en deux étapes (facultative pour le garde).
- Le format des codes de l’immeuble est choisi seulement par l’administration et s’applique à tous les rôles; le garde voit toujours le format effectif et peut scanner l’un ou l’autre.
- Pour signaler une erreur de l’application, utilisez [Assistance](soporte-fr). Si l’application échoue, enregistrez chaque colis reçu sur le modèle CSV de contingence et remettez-le à l’administration au retour du service. Le modèle et les instructions sont dans [`docs/contingencia-paquetes-csv-fr.md`](https://github.com/efsierraa/VIE/blob/main/docs/contingencia-paquetes-csv-fr.md) et le résumé du flux dans [Colis](paquetes-fr#réception-pendant-une-panne-csv). Ne marquez pas de colis comme livrés ou retournés dans le CSV : notez la réception et complétez la livraison ou l’annulation à la guérite quand l’application revient.

## Configuration de tour et d’étiquettes

Les formulaires et tableaux de la guérite utilisent les étiquettes configurées par l’administration pour la tour et l’appartement. Si l’immeuble n’utilise pas de tour, le champ tour n’apparaît pas dans les formulaires ni dans les filtres; les registres historiques qui conservent une tour la montrent encore dans les tableaux, laissez-passer et résultats. En écrivant une destination ou en cherchant un résident, utilisez l’étiquette configurée. Voir [`docs/configuracion-conjunto.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto.md).
