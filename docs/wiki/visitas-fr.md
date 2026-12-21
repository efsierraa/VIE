**Langue / Language:** [Español](visitas) | [English](visitas-en) | [Português](visitas-pt) | Français

# Visites QR

Module de contrôle des visiteurs : le résident génère un laissez-passer à usage unique, la guérite le valide et l’administration supervise l’historique. Le rôle du visiteur ne fait que classer la visite; il n’accorde aucune permission et ne change pas le flux du laissez-passer.

## Flux

```mermaid
sequenceDiagram
  participant R as Résident
  participant V as Visiteur
  participant G as Garde
  participant A as Administration
  R->>R: Crée la visite et choisit la validité
  R-->>V: Partage le laissez-passer par WhatsApp (QR ou code à barres et code court)
  V->>G: Arrive à la guérite
  G->>G: Scanne avec le lecteur USB ou la caméra, ou saisit le code court (Entrée)
  G->>G: Deuxième scan en mode Sortie (facultatif)
  A->>A: Supervise et filtre dans /admin/historial
```

## Statuts

| Statut | Signification | Comment il est atteint | Ce qui peut être fait |
|---|---|---|---|
| `pendiente` | Laissez-passer émis, pas encore utilisé pour l’entrée. | À la création de la visite. | Entrer avant `expires_at`; annuler; réémettre ou montrer le laissez-passer de nouveau; modifier s’il est manuel et a moins d’1 heure. |
| `dentro` | Le visiteur est entré. | Entrée enregistrée. | Marquer la sortie; montrer ou réémettre le laissez-passer; modifier s’il est manuel et a moins d’1 heure. |
| `finalizada` | La visite est terminée. | Sortie marquée ou sortie automatique à l’expiration. | Consultation seulement; figée. |
| `cancelada` | La visite n’a pas été utilisée. | Annulation d’une visite `pendiente`. | Consultation seulement; figée. |

Une visite qui est `dentro` quand son laissez-passer expire passe automatiquement à `finalizada`, avec heure de sortie égale à l’expiration et la note « sortie automatique ». Les statuts terminaux (`finalizada` et `cancelada`) sont purgés après 12 mois; `pendiente` et `dentro` ne sont pas purgés.

## Création et partage du laissez-passer

Le résident crée la visite dans `/residente` avec ces exigences :

- Prénoms et nom de famille du visiteur séparément, objet et **cellulaire du visiteur obligatoire** : il doit être un cellulaire compatible WhatsApp, car c’est le canal du laissez-passer.
- Rôle du visiteur : Visiteur, Ami ou famille, Livreur, Travailleur ou technicien, Service domestique, Fournisseur, Santé ou proche aidant, Promeneur d’animaux ou **Autre**. Avec « Autre », le champ **Précisez le rôle** est obligatoire, accepte jusqu’à 60 caractères et est enregistré comme détail.
- Pièce d’identité facultative : type et numéro. Dans une nouvelle visite d’un résident, le numéro peut rester comme référence manuelle (`manual`) sans demander de code ni de photo. Voir [Pièces d’identité](documentos-de-identidad-fr).
- Validité : 1, 2, 4, 8, 12 ou 24 heures; visites prolongées de 2, 7, 15 ou 30 jours pour de la famille en visite ou des rénovations.

Le laissez-passer est partagé par WhatsApp avec une image et du texte, et inclut un **code court de 6 caractères** et un code QR ou un code à barres selon le format de l’immeuble. Il peut être montré de nouveau tant que la visite est `pendiente` (valide) ou `dentro`; une visite `pendiente` expirée répond « Laissez-passer expiré ».

### Format des codes

- Le **code à barres Code128** est le format par défaut. Il porte `CODIGO-TIMESTAMP` et est une solution de rechange valable pour la saisie ou le scan.
- Seule **l’administration de l’immeuble** peut choisir entre **code à barres** et **QR** dans **Mon profil** (`/cuenta`). Le QR porte un jeton signé par HMAC. Le format est enregistré sur l’immeuble et s’applique à chaque laissez-passer créé, réémis, partagé ou téléchargé, quel que soit le rôle.
- Les scanners de la guérite acceptent toujours les deux formats indépendamment de la configuration actuelle : le QR avec la caméra et le code à barres avec le lecteur USB ou la caméra.

## Enregistrement de l’entrée et de la sortie

Dans `/guarda`, le garde choisit **Entrée** ou **Sortie** et utilise le lecteur USB (défaut), la caméra ou le code court saisi.

- **En attente + entrée :** passe à `dentro` et enregistre l’heure et le garde d’entrée. Si le laissez-passer a expiré, répond « Laissez-passer expiré ». Si la sortie est tentée avant l’entrée : « Le visiteur n’est pas encore entré ».
- **À l’intérieur + sortie :** passe à `finalizada`, enregistre l’heure et le garde de sortie et affiche la durée. Si une nouvelle entrée est tentée : « Le visiteur est déjà entré; utilisez le mode sortie ».
- **Finalisée ou annulée :** le scan est rejeté (« Visite déjà terminée » ou « Visite annulée »).
- **Lecteur USB :** lit les laissez-passer de visite et les réclamations de colis; reconnaît le code court, le code à barres horodaté et le jeton QR. Si la caméra est ouverte, elle s’arrête à l’arrivée de la lecture.
- **Caméra :** lorsqu’elle lit un code valide, elle se ferme et le résultat reste visible. Si le serveur rejette le code (4xx), la caméra se ferme et l’erreur reste visible; seule une panne réseau ou serveur (5xx) la laisse ouverte pour réessayer.

Les visites actives (`pendiente` et `dentro`) sont listées dans `/guarda` avec recherche et pagination.

## Entrée manuelle à la guérite

Le garde enregistre les entrées manuelles depuis `/guarda` :

- Prénoms et nom de famille, objet, cellulaire du visiteur obligatoire (compatible WhatsApp), rôle du visiteur, et tour et appartement de destination.
- Pièce d’identité avec son type. Sans code lisible de la pièce, la photo justificative est obligatoire; le numéro saisi seul ne suffit pas. La correspondance de signature s’applique à la preuve capturée à la guérite ou par l’administration.
- Le garde peut modifier ses propres entrées manuelles tant qu’elles sont `pendiente` ou `dentro` et pendant la première heure. Une visite manuelle avec une sortie enregistrée ou annulée est figée et ne peut pas être modifiée.
- Dans les visites historiques sans cellulaire, le numéro peut encore être recherché et complété lors de la modification d’une visite active.

## Administration et historique

Dans `/admin/historial` → **Entrées**, l’administration filtre par date, statut, texte ou tour et exporte vers Excel. Elle peut :

- Réémettre le laissez-passer des visites `pendiente` ou `dentro` avec envoi par WhatsApp et téléchargement depuis une seule carte.
- Modifier les entrées manuelles avec les mêmes règles d’identité; le contrôle des modifications consigne ce qui a changé, qui l’a changé et quand.
- Voir le rôle lisible du visiteur dans les tableaux et Excel.

Les formulaires de visite, laissez-passer, filtres et exportations utilisent les étiquettes configurées de tour et d’appartement. Si l’immeuble n’utilise pas de tours, les formulaires cachent le champ tour et les nouvelles visites sont enregistrées avec l’appartement seulement; les visites historiques conservent et montrent leur tour lorsqu’elle est présente. Voir [`docs/configuracion-conjunto.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto.md).

Détails techniques pour le développement : [`docs/roles-visitante-fr.md`](https://github.com/efsierraa/VIE/blob/main/docs/roles-visitante-fr.md), [`docs/codigos-generados-fr.md`](https://github.com/efsierraa/VIE/blob/main/docs/codigos-generados-fr.md) et [`docs/escaneo-barras.md`](https://github.com/efsierraa/VIE/blob/main/docs/escaneo-barras.md).
