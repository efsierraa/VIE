**Langue / Language:** [Español](paquetes) | [English](paquetes-en) | [Português](paquetes-pt) | Français

# Colis

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Module de réception, avis, livraison et confirmation des colis. Le garde enregistre le colis avec une photo, le résident reçoit un code de réclamation et confirme la livraison, et l’administration supervise l’historique et les litiges.

![Écran /guarda/paquetes avec la carte Scanner un code et la liste des colis en attente à la guérite.](guarda-paquetes-fr.webp)

*Exemple de l’application : Écran /guarda/paquetes avec la carte Scanner un code et la liste des colis en attente à la guérite.*

## Flux

```mermaid
flowchart TD
  A[Un colis arrive] --> B[Le garde scanne le numéro de suivi ou enregistre sans suivi]
  B --> C[Photo + résident enregistré]
  B --> D[Destinataire NON enregistré : nom, cellulaire, tour et appt, photo]
  C --> E[Colis en_porteria avec code de réclamation et code court]
  D --> E
  E --> F[Avis par courriel ou WhatsApp si un contact et un canal actif existent]
  F --> G[Le garde livre : QR, code ou recherche avec pièce d’identité]
  G --> H[Colis livré]
  H --> I{Le résident confirme ou conteste}
  I -->|Confirme ou 30 jours passent| J[confirmado]
  I -->|Je ne l’ai pas reçu| K[disputa]
  K -->|Résolu par la guérite et l’administration| J
```

![Écran /guarda/paquetes avec la carte Scanner un code et la liste des colis en attente à la guérite.](guarda-paquetes-fr.webp)

*Exemple de l’application : Écran /guarda/paquetes avec la carte Scanner un code et la liste des colis en attente à la guérite.*

## Statuts

| Statut | Signification | Règles |
|---|---|---|
| `en_porteria` | Le colis est à la guérite et pas encore livré. | Il peut être modifié, assigné ou annulé. L’annulation d’un enregistrement erroné s’applique seulement depuis `en_porteria` et supprime immédiatement la photo. |
| `entregado` | Le garde a marqué la livraison. | Le résident doit confirmer ou marquer « Je ne l’ai pas reçu ». S’il ne fait ni l’un ni l’autre dans les 30 jours, le colis se confirme automatiquement. La photo est supprimée 30 jours après la livraison. |
| `disputa` | Le résident a marqué « Je ne l’ai pas reçu ». | Arrête l’horloge d’autoconfirmation. L’administration et le personnel de guérite examinent la preuve et résolvent le litige; à la résolution, le colis revient à `confirmado`. |
| `confirmado` | Le résident a confirmé la réception ou l’application a confirmé automatiquement. | Statut final; purgé après 12 mois. |
| `cancelado` | Enregistrement erroné annulé à la guérite. | Purgé après 12 mois. |

![Liste Mes colis avec états, méthode de remise et boutons pour confirmer la réception ou marquer Non reçu.](residente-paquetes-fr.webp)

*Exemple de l’application : Liste Mes colis avec états, méthode de remise et boutons pour confirmer la réception ou marquer Non reçu.*

## Réception à la guérite

Les listes des colis en attente, des litiges ouverts et des colis livrés du jour se paginent côté serveur : elles affichent le total des résultats, « Page X sur Y » et un saut direct, conservent les filtres et reviennent à la section de la liste au changement de page.

Dans `/guarda/paquetes`, la carte **Scanner un code** permet de lire le **Numéro de suivi du colis** avec le lecteur USB ou la caméra, ou de saisir le numéro de suivi. Le numéro de suivi est facultatif; si le code dépasse 40 caractères, la carte avertit et n’enregistre pas de numéro tronqué. Avec la **Stabilisation par rafale** activée (activée par défaut dans **Paramètres de la caméra**), chaque tentative de la caméra utilise une rafale courte d’images alignées pour lire les codes et les QR. Après la lecture du numéro de suivi, **Enregistrer le colis** et **Livrer le colis** apparaissent; **Continuer** est masqué tant que ces actions sont visibles.

1. **Enregistrer le colis :** ajoutez la photo (sur bureau, **Prendre une photo** ouvre la caméra dans un dialogue avec aperçu; sur mobile, elle utilise la caméra native; vous pouvez aussi choisir un fichier; elle est compressée dans le navigateur). Sur bureau, le dialogue demande la caméra choisie dans **Paramètres de la caméra** et, si elle n’est pas disponible, utilise la caméra automatique, l’avertit et conserve la préférence; sur mobile, le sélecteur natif n’accepte pas `deviceId`. Assignez le résident et soumettez le formulaire. La recherche de résident utilise au moins deux caractères par termes clés sur le prénom ou le nom, l’utilisateur, la **tour**, l’**appartement** ou la destination (`Bloc 4`, `Bloc 4 1005`, `4-1005`, `4.1005` ou l’étiquette configurée ; `T4 1005` et `T4.1005` restent acceptés); l’étiquette seule ou un fragment de celle-ci ne liste pas tous les résidents. Vous pouvez aussi enregistrer le colis sans numéro de suivi.
2. **Destinataire non enregistré :** cochez « Le destinataire n’est PAS enregistré » et complétez prénoms et nom de famille, cellulaire obligatoire (compatible WhatsApp), courriel facultatif (conservé chiffré et modifiable pendant l’heure de modification), tour et appartement obligatoires, et photo. Aucune pièce d’identité n’est demandée à l’enregistrement, car le livreur apporte le colis. Si vous saisissez le courriel, le destinataire reçoit par SMTP l’avis avec le QR signé et, si l’immeuble utilise `barras`, aussi le Code128 du code court, avec ses données et les instructions ; le QR d’un non-enregistré reste une solution de rechange et la livraison exige une pièce d’identité. Le colis est créé avec un QR de réclamation, le Code128 quand l’immeuble utilise `barras`, et un code court. Sur la carte du laissez-passer du colis, le garde voit l’état du courriel et peut renvoyer l’avis uniquement au courriel enregistré tant que le colis reste `en_porteria` ; le garde voit l’adresse seulement tant que le colis est modifiable pendant son heure de grâce.
3. **Cellulaire :** obligatoire pour enregistrer et modifier un colis tant qu’il reste à la guérite; il doit être un cellulaire compatible WhatsApp. Les colis historiques sans numéro de cellulaire restent réclamables et peuvent être complétés lors de la modification.

![Formulaire Enregistrer un colis avec recherche du résident, photo, description et numéro de suivi.](guarda-paquetes-registrar-fr.webp)

*Exemple de l’application : Formulaire Enregistrer un colis avec recherche du résident, photo, description et numéro de suivi.*

![Enregistrement de colis avec « Le destinataire N’EST PAS inscrit » : noms, mobile, courriel facultatif, tour, appartement et photo.](guarda-paquetes-tercero-fr.webp)

*Exemple de l’application : Enregistrement de colis avec « Le destinataire N’EST PAS inscrit » : noms, mobile, courriel facultatif, tour, appartement et photo.*

![Écran /guarda/paquetes avec la carte Scanner un code et la liste des colis en attente à la guérite.](guarda-paquetes-fr.webp)

*Exemple de l’application : Écran /guarda/paquetes avec la carte Scanner un code et la liste des colis en attente à la guérite.*

![Laissez-passer de retrait d’un colis réémis depuis l’historique avec code, partage et téléchargement.](admin-pase-paquete-fr.webp)

*Exemple de l’application : Laissez-passer de retrait d’un colis réémis depuis l’historique avec code, partage et téléchargement.*

## Réception pendant une panne (CSV)

Si l’application n’est pas disponible, la guérite enregistre chaque colis reçu sur un modèle CSV. L’administration l’importe au retour du service :

1. **Avant la panne :** téléchargez le modèle dans `/admin/paquetes/csv` (**Télécharger le modèle CSV**) ou utilisez [`docs/plantilla-paquetes-contingencia.csv`](https://github.com/mapacho314/VIE/blob/main/docs/plantilla-paquetes-contingencia.csv). Imprimez-le ou partagez-le avec la guérite.
2. **Pendant la panne :** une ligne par colis reçu, UTF-8 séparé par des virgules, avec date et heure de réception à la zone horaire effective de l’immeuble (`AAAA-MM-JJ HH:MM`), destinataire (`residente` ou `tercero`), nom d’utilisateur ou prénoms et nom de famille, tour (lorsque l’immeuble l’utilise) et appartement, description, numéro de suivi facultatif, `recibido_por` et `marca_unica` facultatif.
3. **Au retour du service :** l’administration téléverse le CSV dans `/admin/paquetes/csv`, examine l’aperçu ligne par ligne et confirme. Seules les lignes valides sont créées; chaque erreur est signalée avec sa ligne et son motif.

Règles d’importation :

- Les résidents sont identifiés par `usuario` ou par une correspondance exacte de prénoms, nom de famille et emplacement; si la correspondance manque ou est ambiguë, la ligne est une erreur. Les tiers sont créés avec `tercero=True` et les données disponibles.
- Les colis importés restent `en_porteria`, apparaissent dans l’historique et se livrent par le flux normal.
- Téléverser le même fichier de nouveau ne duplique pas les colis : la ligne est reconnue par `marca_unica` ou par un hachage de son contenu, et un numéro de suivi d’un colis encore à la guérite est aussi reconnu comme doublon; un numéro de suivi d’un colis livré, annulé ou historique peut être réutilisé.
- Le CSV importe seulement des réceptions (`estado` vide ou `en_porteria`). Les lignes avec `entregado`, `devuelto` ou `cancelado` sont rejetées : la livraison ou l’annulation se termine à la guérite par le flux normal.
- La date et l’heure de réception ne peuvent pas être dans le futur; une marge de 5 minutes est permise pour les différences d’horloge.
- Les colis importés **n’envoient pas d’avis ni de rappels automatiques**.
- Le fichier permet jusqu’à 1 Mo et 1000 lignes; un fichier plus grand ou vide est rejeté en entier. L’importation est consignée dans le journal des modifications avec l’utilisateur, les compteurs et la référence du fichier.

Guide complet dans [`docs/contingencia-paquetes-csv-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/contingencia-paquetes-csv-fr.md).

![Écran d’importation des colis reçus pendant une panne avec téléchargement du modèle et envoi du CSV.](admin-paquetes-csv-fr.webp)

*Exemple de l’application : Écran d’importation des colis reçus pendant une panne avec téléchargement du modèle et envoi du CSV.*

![Aperçu du CSV des colis avec lignes à créer, doublons et rejets avant confirmation.](admin-paquetes-csv-vista-fr.webp)

*Exemple de l’application : Aperçu du CSV des colis avec lignes à créer, doublons et rejets avant confirmation.*

## Avis et rappels

- Le texte de l’avis, le HTML, les instructions et le résumé WhatsApp sont rédigés dans la langue enregistrée sur le compte du résident; si le compte n’a pas de préférence, ils utilisent la langue active de la requête et, dans les balayages sans navigateur ou pour les tiers sans compte, l’espagnol.
- Quand un colis devient `en_porteria`, l’application envoie un avis immédiat ; elle envoie aussi des rappels à un résident ayant un compte tant qu’il reste en attente, avec une fenêtre de trois jours entre avis réels.
- Un **résident ayant un compte** reçoit l’avis si son compte a un courriel ou un cellulaire mobile compatible WhatsApp et que le canal est actif ; l’avis inclut les instructions et toujours son QR signé (et aussi le Code128 du code court si l’immeuble utilise le code à barres). Le QR signé du résident est envoyé uniquement aux contacts de son compte, jamais à une adresse indiquée par le garde.
- Un **destinataire non enregistré** reçoit l’avis à l’adresse de courriel facultative indiquée à l’enregistrement si le canal de courriel est actif et, si Twilio WhatsApp est actif, sur le cellulaire du colis. Les messages de colis de tiers n’utilisent pas le contact du garde.
- Si le courriel et WhatsApp sont actifs et que les deux contacts existent, les deux canaux sont essayés ; WhatsApp est principal et un échec ne bloque pas l’autre. Sans Twilio WhatsApp actif, il n’y a pas d’envoi automatique par WhatsApp ; le bouton manuel WhatsApp reste disponible comme solution de rechange.
- Avec Twilio actif, la même logique de destinataire et de contenu s’applique. En production, le modèle approuvé porte l’URL publique signée de réclamation dans la variable de résumé lorsqu’une URL publique est configurée ; en sandbox, il peut inclure l’image.
- L’avis inclut le nombre total de colis, les codes courts, les numéros de suivi et les descriptions; jamais la photo. Le garde voit l’état ou le motif de l’avis : **programmé**, **désactivé**, **non configuré** ou **sans contact**. **Programmé** signifie mis en file en arrière-plan, pas une livraison confirmée.
- Si le canal est désactivé pour l’immeuble ou par l’interrupteur maître, rien n’est envoyé ni consigné. S’il est actif mais que les identifiants ou le modèle manquent, il reste en mode **sec** (`seco`) dans `notification_logs` sans ouvrir de réseau. Une erreur SMTP ou Twilio est isolée et n’annule pas le colis.
- Aucun avis n’est envoyé lors de la livraison, la confirmation ou un litige.
- Les tentatives automatiques sont consignées dans `notification_logs` avec statut `enviado`, `error` ou `seco` et une clé unique par colis, canal et date locale de l’immeuble (sa zone horaire effective) pour éviter des avis répétés le même jour.
- **Renvoyer par courriel :** la carte du laissez-passer du colis (guérite pour les non-enregistrés, administration dans l’historique) montre l’état du courriel et permet de le renvoyer tant que le colis est `en_porteria` et que l’état est `programado`. Le serveur envoie uniquement au contact enregistré — le courriel du destinataire non enregistré ou celui du compte du résident — et n’accepte pas une adresse libre dans la requête. Le résident propriétaire peut aussi renvoyer à son courriel de compte ; le garde ne génère ni ne renvoie le QR d’un colis de résident et ne peut renvoyer par courriel un colis de non-enregistré que pendant son heure de modification. Le renvoi manuel ne crée pas de nouvelle ligne `notification_logs` et n’a pas de nouvelle tentative automatique. **Partager par WhatsApp** sur la carte ouvre la feuille du système ; ce n’est pas un envoi du serveur.
- Les renvois partagent des limites en mémoire du processus : 10 envois toutes les 10 minutes par route et IP, 20 toutes les 10 minutes par compte, 120 toutes les 10 minutes par immeuble, au plus 3 renvois par heure par colis, et une attente de 60 secondes entre les renvois du même colis. Si une limite est dépassée, il répond `429` avec `Retry-After`. Les quotas ne sont pas partagés entre instances et se réinitialisent au redémarrage du processus ; passer à plusieurs instances exige un stockage partagé.

![Page publique de retrait avec le code du colis et les instructions pour le récupérer sans se connecter.](reclamo-paquete-fr.webp)

*Exemple de l’application : Page publique de retrait avec le code du colis et les instructions pour le récupérer sans se connecter.*

## Livraison

À la guérite, le résident montre son QR ou son code à barres, ou le garde recherche le colis.

- **URL publique de réclamation :** `/reclamo/<token>` (et son image) montre le code et les instructions sans se connecter. Elle équivaut au QR : elle ne sert que tant que le colis est à la guérite, n’affiche ni nom, ni pièce d’identité, ni courriel, ni cellulaire, ni photo, et n’est ni indexée ni mise en cache.
- Dans **Code de livraison**, le lecteur USB lit les codes à barres et la caméra lit les codes QR et les codes à barres. **Voir la photo** montre la photo du colis avant la livraison.
- **Rechercher un colis :** par code court (recherche principale), nom du destinataire, tour et appartement, numéro de suivi, cellulaire ou description. Chaque résultat montre le code, le nom, la destination et d’autres détails.
- **Marquer comme livré :** enregistre la livraison et la méthode. Si le colis n’apparaît pas, a déjà été livré ou si le code est invalide, le scanner se ferme et l’erreur reste visible; seul un 5xx laisse la caméra ouverte pour réessayer.
- **Livrer un colis depuis le numéro de suivi :** trouve le colis et laisse le focus sur **Marquer comme livré** ou sur la pièce d’identité si le destinataire n’est pas enregistré. Si le numéro de suivi n’existe pas ou si le colis a déjà été livré, l’erreur s’affiche dans la même carte et propose **Enregistrer ce colis** avec le numéro de suivi chargé.

### Méthodes de livraison et responsabilité

| Méthode | Quand | Effet en cas de litige |
|---|---|---|
| `qr` | Le QR signé d’un colis d’un **résident enregistré** a été scanné. | **Livraison sécurisée** : dégage le garde de responsabilité et laisse un registre permanent dans le contrôle des modifications. |
| `codigo` | Le code court a été saisi ou le colis a été trouvé par numéro de suivi. | Solution de rechange : ne prouve pas que le résident a présenté son QR; ne dégage pas. |
| `busqueda` | Destinataire non enregistré trouvé par code, nom, destination, numéro de suivi, cellulaire ou description, ou avec son QR ou code à barres de réclamation. | Solution de rechange : exige la pièce d’identité du destinataire; ne dégage pas. |
| `NULL` | Livraisons antérieures à l’enregistrement de la méthode. | Aucune méthode enregistrée; aucun dégagement documenté. |

- Le QR signé d’un résident enregistré **conserve la confirmation simple**. Toute autre voie ouvre le dialogue **Livraison sans QR** (ou **Livraison avec QR non enregistré**) : **Je n’accepte pas** reçoit le focus initial, Échap ou cliquer à l’extérieur annule sans soumettre, et seul **J’accepte la livraison** enregistre la méthode alternative.
- Un jeton altéré ou un jeton d’un autre colis répond 400 et ne livre pas. Un colis livré ou annulé est rejeté par son statut. Le QR porte un horodatage d’émission signé avec une marge de 5 minutes; il n’expire pas avec l’âge tant que le colis reste à la guérite.
- Le QR d’un destinataire non enregistré est accepté, mais la livraison est enregistrée comme `busqueda` et exige une pièce d’identité.
- Le code à barres de réclamation est une solution de rechange valable, mais il ne porte pas la signature du résident et ne dégage pas le garde.

![Boîte de dialogue Remise sans QR qui demande une confirmation explicite lorsque la remise n’utilise pas le QR signé du résident.](guarda-entrega-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue Remise sans QR qui demande une confirmation explicite lorsque la remise n’utilise pas le QR signé du résident.*

![Résultat de la recherche d’un colis à remettre : photo, destinataire, destination et bouton Marquer remis.](guarda-paquetes-entrega-fr.webp)

*Exemple de l’application : Résultat de la recherche d’un colis à remettre : photo, destinataire, destination et bouton Marquer remis.*

![Boîte de dialogue Remise sans QR qui demande une confirmation explicite lorsque la remise n’utilise pas le QR signé du résident.](guarda-entrega-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue Remise sans QR qui demande une confirmation explicite lorsque la remise n’utilise pas le QR signé du résident.*

## Destinataire non enregistré et litiges

À la réclamation d’un colis de non-enregistré, la personne présente son QR et sa pièce d’identité. Le garde vérifie le nom par rapport à la pièce, reçoit le colis par code si le type possède un lecteur (PDF417 de la carte d’identité colombienne ou QR de la carte numérique ou d’étranger comme signature), ou saisit le numéro comme solution de rechange; sans code lisible, la photo justificative est obligatoire. La livraison est enregistrée comme `busqueda` et ne dégage pas.

- **Assignation :** l’administration reçoit l’alerte des colis sans résident sur le tableau de bord, enregistre le résident dans **Nouveau compte** et appuie sur **Assigner à un résident**. Le colis obtient un propriétaire et le résident le voit dans son application. Un colis peut aussi être assigné après la livraison.
- **Litiges ouverts :** les litiges de n’importe quelle date apparaissent dans **Litiges ouverts** de `/guarda/paquetes` et dans le centre **Litiges** de l’administration (`/admin/disputas`), avec le panneau résumé sur `/admin`. La résolution est à deux parties : la guérite (garde ou administration) et le résident confirment séparément et le litige ne se ferme que lorsque les deux acceptent; chaque confirmation est consignée dans le contrôle des modifications. Le garde et l’administration peuvent **vérifier de nouveau** la pièce par rapport à la preuve enregistrée; chaque tentative est consignée dans `package_document_checks` avec qui, quand, le format et si elle correspondait. Guide dans [`docs/centro-disputas-admin-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/centro-disputas-admin-fr.md).
- La photo justificative de la pièce n’a pas de vérification automatique de code : un garde ou une personne de l’administration l’examine. Le résident voit l’issue du litige sans le numéro de pièce ni la signature.

![Enregistrement de colis avec « Le destinataire N’EST PAS inscrit » : noms, mobile, courriel facultatif, tour, appartement et photo.](guarda-paquetes-tercero-fr.webp)

*Exemple de l’application : Enregistrement de colis avec « Le destinataire N’EST PAS inscrit » : noms, mobile, courriel facultatif, tour, appartement et photo.*

![Liste des litiges ouverts à la guérite avec la preuve du colis et l’action pour les résoudre.](guarda-disputas-fr.webp)

*Exemple de l’application : Liste des litiges ouverts à la guérite avec la preuve du colis et l’action pour les résoudre.*

![Centre des litiges /admin/disputas avec filtres et cartes de cas ouverts et résolus.](admin-disputas-fr.webp)

*Exemple de l’application : Centre des litiges /admin/disputas avec filtres et cartes de cas ouverts et résolus.*

![Détail d’un litige avec données de remise, preuve du document, photo, historique et confirmation de la guérite.](admin-disputa-caso-fr.webp)

*Exemple de l’application : Détail d’un litige avec données de remise, preuve du document, photo, historique et confirmation de la guérite.*

## Confirmation et conservation

- Dans `/residente`, **Mes colis** permet de confirmer la réception ou de marquer **Je ne l’ai pas reçu**. Tant qu’il y a des colis livrés en attente de confirmation, un rappel montre les jours restants; ✕ le ferme seulement pour le chargement courant.
- L’administration voit **livrés sans confirmation** sur le tableau de bord et dans `/admin/historial?tipo=paquetes&estado=entregado`, avec « N jours sans confirmation (automatique à 30) », et exporte ce filtre vers Excel.
- Les photos des colis livrés sont supprimées 30 jours après la livraison; les photos des colis en attente sont conservées jusqu’à la livraison. Les registres `entregado`, `confirmado` ou `cancelado` sont purgés après 12 mois.

Les formulaires, recherches, laissez-passer et exportations utilisent les étiquettes configurées de tour et d’appartement. Si l’immeuble n’utilise pas de tours, les formulaires de colis cachent le champ tour et la destination est capturée avec l’appartement seulement; les colis historiques conservent et montrent leur tour lorsqu’elle est présente. Voir [`docs/configuracion-conjunto-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-fr.md).

Détails techniques : [`docs/paquetes-confirmacion-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/paquetes-confirmacion-fr.md), [`docs/entrega-qr-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/entrega-qr-fr.md), [`docs/documentos-identidad-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/documentos-identidad-fr.md) et [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Liste Mes colis avec états, méthode de remise et boutons pour confirmer la réception ou marquer Non reçu.](residente-paquetes-fr.webp)

*Exemple de l’application : Liste Mes colis avec états, méthode de remise et boutons pour confirmer la réception ou marquer Non reçu.*
