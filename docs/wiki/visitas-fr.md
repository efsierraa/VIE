**Langue / Language:** [Español](visitas) | [English](visitas-en) | [Português](visitas-pt) | Français

# Visites QR

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Module de contrôle des visiteurs : le résident génère un laissez-passer à usage unique, la guérite le valide et l’administration supervise l’historique. Le rôle du visiteur ne fait que classer la visite; il n’accorde aucune permission et ne change pas le flux du laissez-passer.

## Flux

```mermaid
sequenceDiagram
  participant R as Résident
  participant V as Visiteur
  participant G as Garde
  participant A as Administration
  R->>R: Crée la visite et choisit la validité
  R-->>V: Partage le laissez-passer par WhatsApp (navigateur) ou le reçoit par courriel SMTP
  V->>G: Arrive à la guérite
  G->>G: Scanne avec le lecteur USB ou la caméra, ou saisit le code court (Entrée)
  G->>G: Deuxième scan en mode Sortie (facultatif)
  A->>A: Supervise et filtre dans /admin/historial
```

![Laissez-passer prêt avec QR ou code-barres, code court, validité et actions pour partager ou renvoyer.](residente-pase-fr.webp)

*Exemple de l’application : Laissez-passer prêt avec QR ou code-barres, code court, validité et actions pour partager ou renvoyer.*

## Statuts

| Statut | Signification | Comment il est atteint | Ce qui peut être fait |
|---|---|---|---|
| `pendiente` | Laissez-passer émis, pas encore utilisé pour l’entrée. | À la création de la visite. | Entrer avant `expires_at`; annuler; réémettre ou montrer le laissez-passer de nouveau; modifier s’il est manuel et a moins d’1 heure. |
| `vencida` (effectif) | Laissez-passer émis qui a expiré avant l’entrée du visiteur. | Dérivé lorsque `status` est `pendiente` et `expires_at <= maintenant`; il n’est pas enregistré en base. | Consultation seulement; le laissez-passer ne peut être utilisé, annulé, renvoyé, corrigé ni modifié. |
| `dentro` | Le visiteur est entré. | Entrée enregistrée. | Marquer la sortie; montrer ou réémettre le laissez-passer; modifier s’il est manuel et a moins d’1 heure. |
| `finalizada` | La visite est terminée. | Sortie marquée ou sortie automatique à l’expiration. | Consultation seulement; figée. |
| `cancelada` | La visite n’a pas été utilisée. | Annulation d’une visite `pendiente`. | Consultation seulement; figée. |

Une visite qui est `dentro` quand son laissez-passer expire passe automatiquement à `finalizada`, avec heure de sortie égale à l’expiration et la note « sortie automatique ». Les statuts terminaux (`finalizada` et `cancelada`) et les visites `pendiente` expirées (12 mois après l’expiration) sont purgés après 12 mois; les `pendiente` actives et `dentro` ne sont pas purgées. Une visite `pendiente` expirée affiche l’état effectif `vencida` pour le résident et l’historique, et l’administration peut filtrer par `vencida`; le scan à la guérite répond « Laissez-passer expiré ».

![Liste Mes visites avec une visite en attente valide et une visite expirée ; l’expirée ne propose aucune action.](residente-visitas-fr.webp)

*Exemple de l’application : Liste Mes visites avec une visite en attente valide et une visite expirée ; l’expirée ne propose aucune action.*

![Résultat de la lecture d’un laissez-passer : l’application confirme l’entrée du visiteur et sa destination.](guarda-visita-resultado-fr.webp)

*Exemple de l’application : Résultat de la lecture d’un laissez-passer : l’application confirme l’entrée du visiteur et sa destination.*

## Création et partage du laissez-passer

Le résident crée la visite dans `/residente` avec ces exigences :

- Prénoms et nom de famille du visiteur séparément, objet, rôle du visiteur et contact : cellulaire mobile compatible WhatsApp ou **courriel valide**. Lorsque le résident choisit **Livreur ou messager**, l’écran marque les deux champs comme **Facultatif** et adapte leurs aides; les deux peuvent rester vides afin de télécharger l’image et de l’envoyer dans le clavardage d’une appli de livraison (comme Rappi). Les autres rôles et les entrées manuelles en personne à la guérite exigent toujours un mobile avec WhatsApp ou un courriel.
- Rôle du visiteur : Visiteur, Ami ou famille, Livreur, Travailleur ou technicien, Service domestique, Fournisseur, Santé ou proche aidant, Promeneur d’animaux ou **Autre**. Avec « Autre », le champ **Précisez le rôle** est obligatoire, accepte jusqu’à 60 caractères et est enregistré comme détail. **Modifier le contact** suit la même règle et affiche l’aide et la marque **Facultatif** selon le rôle enregistré de la visite.
- Pièce d’identité facultative : type et numéro. Dans une nouvelle visite d’un résident, le numéro peut rester comme référence manuelle (`manual`) sans demander de code ni de photo. Voir [Pièces d’identité](documentos-de-identidad-fr).
- Validité : 1, 2, 4, 8, 12 ou 24 heures (le choix **Livreur ou messager** présélectionne `2` heures si le sélecteur n’a pas été modifié); visites prolongées de 2, 7, 15 ou 30 jours pour de la famille en visite ou des rénovations.
- Courriel du visiteur : facultatif, enregistré **chiffré comme PII** avec son hachage. Le résident propriétaire le voit et le corrige sur ses visites actives; le garde ou l’administration selon les règles de modification des entrées manuelles.

Le laissez-passer inclut un **code court de 6 caractères**, un code QR ou un code à barres selon le format de l’immeuble et une image PNG avec une légende minimale sans PII (`Code`, `Destination` et `Valide jusqu’à` dans le fuseau horaire de l’immeuble). Il peut être affiché ou téléchargé tant que la visite est `pendiente` (valide) ou `dentro`; une visite `pendiente` expirée s’affiche comme `vencida` et répond « Laissez-passer expiré ».

**Téléchargement, partage et courriel sont des canaux distincts.** Le bouton principal **Télécharger l’image** télécharge le PNG depuis `GET /api/visits/{uuid}/pass/imagen` (sans cache et avec limite de taux); sur iPhone, il ouvre la feuille de fichier native sans texte pour choisir « Enregistrer l’image » directement dans Photos et la joindre dans les applis de livraison. **Partager le laissez-passer** ouvre la feuille de partage du navigateur avec image et texte pour toute appli; **Copier le code** copie le code court dans le presse-papiers. Le courriel est envoyé par le serveur via SMTP : à la création de la visite ou de l’entrée manuelle, s’il y a un courriel enregistré et que le canal courriel est actif, le laissez-passer est mis en file en arrière-plan après l’enregistrement de la visite ; un échec SMTP ni ne bloque ni n’annule l’enregistrement. **Renvoyer par courriel** sur la carte répète l’envoi uniquement au courriel enregistré.

Le courriel du laissez-passer porte du texte brut et du HTML avec l’image PNG inline du QR ou du code à barres, le nom du visiteur, l’immeuble, la destination, le rôle, le code court, la validité dans le fuseau horaire effectif de l’immeuble et les instructions selon que la visite est en attente ou déjà entrée. Il n’inclut ni la pièce d’identité ni la photo.

### État du courriel

| État | Signification |
|---|---|
| `programado` | Mis en file pour un envoi en arrière-plan ; ne confirme pas la livraison. |
| `desactivado` | L’interrupteur courriel de l’immeuble ou le maître de la plateforme est éteint. |
| `sin_configurar` | Le canal est allumé mais les identifiants SMTP manquent. |
| `sin_contacto` | La visite n’a pas de courriel enregistré. |
| `limitado` | La limite d’envoi a été atteinte à la création de la visite ; le courriel n’a pas été mis en file. |

![Carte du laissez-passer de visite à la guérite avec code, état du courriel et actions pour partager, renvoyer ou télécharger.](guarda-pase-fr.webp)

*Exemple de l’application : Carte du laissez-passer de visite à la guérite avec code, état du courriel et actions pour partager, renvoyer ou télécharger.*

### Renvoi par courriel et limites

- Le résident propriétaire, le garde et l’administration de l’immeuble peuvent renvoyer le laissez-passer d’une visite `pendiente` (valide) ou `dentro` depuis la carte du laissez-passer. Le serveur envoie **uniquement au courriel enregistré** ; il n’accepte pas une autre adresse dans la requête.
- Le garde ne voit pas l’adresse d’une visite créée par un résident : il voit s’il y a un courriel et l’état de l’avis, et peut renvoyer à la valeur enregistrée. Il la voit dans son entrée manuelle modifiable pendant l’heure de grâce. L’administration voit et renvoie au courriel enregistré, mais ne modifie pas le courriel d’une visite créée par un résident : seul son propriétaire le fait avec **Corriger le contact**. Pour les entrées manuelles, les règles de modification du garde et de l’administration s’appliquent.
- Une visite annulée, expirée ou déjà terminée n’est pas renvoyée. Si le canal est désactivé ou non configuré, le renvoi répond une erreur claire.
- Les limites vivent dans la mémoire du processus : 10 envois toutes les 10 minutes par route et IP, 20 toutes les 10 minutes par compte, 120 toutes les 10 minutes par immeuble, au plus 3 envois par heure par visite en comptant l’automatique et une attente de 60 secondes entre les envois de la même visite. Si le quota est atteint à la création, la visite est enregistrée et l’avis devient `limitado` ; un renvoi explicite répond `429` avec `Retry-After`.
- Il n’y a pas de nouvelle tentative automatique si le processus redémarre, et les quotas se réinitialisent avec lui ; le renvoi manuel reste disponible. Les quotas ne sont pas partagés entre instances : passer à plusieurs instances exige un stockage partagé.

![Laissez-passer réémis depuis l’historique d’administration avec code, lien WhatsApp, téléchargement et renvoi par courriel.](admin-pase-fr.webp)

*Exemple de l’application : Laissez-passer réémis depuis l’historique d’administration avec code, lien WhatsApp, téléchargement et renvoi par courriel.*

### Format des codes

- Le **code à barres Code128** est le format par défaut. Il porte `CODIGO-TIMESTAMP` et est une solution de rechange valable pour la saisie ou le scan.
- Seule **l’administration de l’immeuble** peut choisir entre **code à barres** et **QR** dans **Mon profil** (`/cuenta`). Le QR porte un jeton signé par HMAC. Le format est enregistré sur l’immeuble et s’applique à chaque laissez-passer créé, réémis, partagé ou téléchargé, quel que soit le rôle.
- Les scanners de la guérite acceptent toujours les deux formats indépendamment de la configuration actuelle : le QR avec la caméra et le code à barres avec le lecteur USB ou la caméra.

![Laissez-passer prêt avec QR ou code-barres, code court, validité et actions pour partager ou renvoyer.](residente-pase-fr.webp)

*Exemple de l’application : Laissez-passer prêt avec QR ou code-barres, code court, validité et actions pour partager ou renvoyer.*

![Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.](cuenta-fr.webp)

*Exemple de l’application : Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.*

![Écran /residente avec le formulaire Nouvelle visite et le rôle Livreur ou messager sélectionné ; le cellulaire et le courriel sont marqués Facultatif.](residente-fr.webp)

*Exemple de l’application : Écran /residente avec le formulaire Nouvelle visite et le rôle Livreur ou messager sélectionné ; le cellulaire et le courriel sont marqués Facultatif.*

![Laissez-passer prêt avec QR ou code-barres, code court, validité et actions pour partager ou renvoyer.](residente-pase-fr.webp)

*Exemple de l’application : Laissez-passer prêt avec QR ou code-barres, code court, validité et actions pour partager ou renvoyer.*

## Enregistrement de l’entrée et de la sortie

Dans `/guarda`, le garde choisit **Entrée** ou **Sortie** et utilise le lecteur USB (défaut), la caméra ou le code court saisi.

- **En attente + entrée :** passe à `dentro` et enregistre l’heure et le garde d’entrée. Si le laissez-passer a expiré, répond « Laissez-passer expiré ». Si la sortie est tentée avant l’entrée : « Le visiteur n’est pas encore entré ».
- **À l’intérieur + sortie :** passe à `finalizada`, enregistre l’heure et le garde de sortie et affiche la durée. Si une nouvelle entrée est tentée : « Le visiteur est déjà entré; utilisez le mode sortie ».
- **Finalisée ou annulée :** le scan est rejeté (« Visite déjà terminée » ou « Visite annulée »).
- **Lecteur USB :** lit les laissez-passer de visite et les réclamations de colis; reconnaît le code court, le code à barres horodaté et le jeton QR. Si la caméra est ouverte, elle s’arrête à l’arrivée de la lecture.
- **Caméra :** lorsqu’elle lit un code valide, elle se ferme et le résultat reste visible. Si le serveur rejette le code (4xx), la caméra se ferme et l’erreur reste visible; seule une panne réseau ou serveur (5xx) la laisse ouverte pour réessayer.

Les visites actives (`pendiente` et `dentro`) sont listées dans `/guarda` avec recherche et pagination. La liste affiche le total des résultats, « Page X sur Y » et un saut direct, et revient à sa section au changement de page.

![Écran /guarda pour lire les laissez-passer avec un lecteur USB ou la caméra, choisir Entrée ou Sortie et voir les visites actives.](guarda-visitas-fr.webp)

*Exemple de l’application : Écran /guarda pour lire les laissez-passer avec un lecteur USB ou la caméra, choisir Entrée ou Sortie et voir les visites actives.*

![Résultat de la lecture d’un laissez-passer : l’application confirme l’entrée du visiteur et sa destination.](guarda-visita-resultado-fr.webp)

*Exemple de l’application : Résultat de la lecture d’un laissez-passer : l’application confirme l’entrée du visiteur et sa destination.*

## Entrée manuelle à la guérite

Le garde enregistre les entrées manuelles depuis `/guarda` :

- Prénoms et nom de famille, objet, **au moins un contact valide** (cellulaire mobile compatible WhatsApp ou courriel), rôle du visiteur, et tour et appartement de destination. Le courriel est facultatif s’il y a un cellulaire compatible WhatsApp ; le cellulaire est facultatif s’il y a un courriel.
- Pièce d’identité avec son type. Sans code lisible de la pièce, la photo justificative est obligatoire; le numéro saisi seul ne suffit pas. La correspondance de signature s’applique à la preuve capturée à la guérite ou par l’administration. La preuve documentaire obligatoire de l’entrée manuelle reste inchangée.
- S’il y a un courriel et que le canal est actif, l’envoi du laissez-passer par courriel est mis en file en arrière-plan à l’enregistrement de l’entrée ; le garde voit l’état de l’avis.
- Le garde peut modifier ses propres entrées manuelles tant qu’elles sont `pendiente` ou `dentro` et pendant la première heure, y compris le courriel du visiteur ; il voit l’adresse sur cette carte modifiable. Une visite manuelle avec une sortie enregistrée ou annulée est figée et ne peut pas être modifiée.
- Dans les visites historiques sans cellulaire, le numéro peut encore être recherché et le contact précédent est conservé ; lors de la modification d’une visite active, un cellulaire hérité qui ne change pas est maintenu et le contact peut être complété.

![Formulaire d’entrée manuelle à la guérite avec coordonnées du visiteur, contact, rôle, destination et pièce d’identité.](guarda-ingreso-manual-fr.webp)

*Exemple de l’application : Formulaire d’entrée manuelle à la guérite avec coordonnées du visiteur, contact, rôle, destination et pièce d’identité.*

![Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.](documento-campo-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.*

## Administration et historique

Les listes **Entrées** et **Journal des modifications** affichent le total des résultats, « Page X sur Y » et un saut direct ; le changement de page conserve les filtres et revient à leur section.

Dans `/admin/historial` → **Entrées**, l’administration filtre par date, statut, texte ou tour et exporte vers Excel. Elle peut :

- Réémettre ou montrer le laissez-passer des visites `pendiente` ou `dentro` et le partager par WhatsApp, le télécharger ou le renvoyer par courriel au contact enregistré depuis une seule carte.
- Modifier les entrées manuelles avec les mêmes règles d’identité; le contrôle des modifications consigne ce qui a changé, qui l’a changé et quand, avec « courriel mis à jour » ou « courriel supprimé » sans enregistrer l’adresse.
- Voir et renvoyer le courriel des visites actives ; l’administration ne modifie pas le courriel d’une visite créée par un résident, que seul son propriétaire corrige.
- Voir le rôle lisible du visiteur dans les tableaux et Excel.

Les formulaires de visite, laissez-passer, filtres et exportations utilisent les étiquettes configurées de tour et d’appartement. Si l’immeuble n’utilise pas de tours, les formulaires cachent le champ tour et les nouvelles visites sont enregistrées avec l’appartement seulement; les visites historiques conservent et montrent leur tour lorsqu’elle est présente. Voir [`docs/configuracion-conjunto-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-fr.md).

Détails techniques pour le développement : [`docs/roles-visitante-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/roles-visitante-fr.md), [`docs/codigos-generados-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/codigos-generados-fr.md), [`docs/escaneo-barras.md`](https://github.com/mapacho314/VIE/blob/main/docs/escaneo-barras.md) et [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Historique d’administration avec sélecteur Entrées, Colis et Piscine avec les trois sections actives, filtres et export Excel.](admin-historial-fr.webp)

*Exemple de l’application : Historique d’administration avec sélecteur Entrées, Colis et Piscine avec les trois sections actives, filtres et export Excel.*

![Laissez-passer réémis depuis l’historique d’administration avec code, lien WhatsApp, téléchargement et renvoi par courriel.](admin-pase-fr.webp)

*Exemple de l’application : Laissez-passer réémis depuis l’historique d’administration avec code, lien WhatsApp, téléchargement et renvoi par courriel.*
