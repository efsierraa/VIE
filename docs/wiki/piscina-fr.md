**Langue / Language:** [Español](piscina) | [English](piscina-en) | [Português](piscina-pt) | Français

# Piscine

Le compte avec le rôle `piscina` (ou l’administration) enregistre qui se trouve dans l’aire de la piscine. La règle centrale : **un adulte résident entre seul; les enfants n’entrent ni ne sortent jamais seuls**, toujours liés à leur accompagnateur.

**La piscine n’utilise ni laissez-passer de visite ni avis par canal :** elle ne génère aucun laissez-passer, ne demande ni courriel ni cellulaire au visiteur et n’envoie aucune notification par courriel ou WhatsApp. Les registres se consultent à l’écran et dans l’historique de l’administration, sans carte de laissez-passer ni état d’avis.

## Flux

```mermaid
flowchart TD
  A[Personne arrive à la piscine] --> B{Est-ce un résident, un invité ou un enfant avec adulte?}
  B -->|Adulte résident| C[Chercher un résident actif avec tour et appartement]
  B -->|Invité adulte| D[Choisir le résident hôte et enregistrer prénoms et nom]
  B -->|Enfant| E[Enregistrer avec son accompagnateur : prénoms, nom et âge facultatif]
  C --> F[Entrée enregistrée]
  D --> F
  E --> F
  F --> G[À la piscine maintenant]
  G --> H[Sortie : l’adulte ou l’invité sort avec ses enfants]
```

## Règles d’entrée

- **Adulte résident :** seulement un résident actif avec tour et appartement. Il est enregistré comme entrée adulte.
- **Enfants :** toujours avec un adulte. Enregistrés avec prénoms et nom de famille; l’âge est facultatif et, s’il est saisi, va de 0 à 17 ans. Jusqu’à 10 enfants par enregistrement.
- **Invités :** un invité adulte est lié à un résident **hôte** et sa destination est la résidence de l’hôte. Il peut amener ses propres enfants. Que l’hôte soit à l’intérieur ou non, l’invité ne le représente pas.
- **Une entrée par personne :** on ne fait pas entrer quelqu’un déjà à l’intérieur : même adulte, même enfant avec son accompagnateur ou même invité avec son nom complet.
- **Prénoms et nom de famille obligatoires** pour l’adulte, l’invité et les enfants, avec une longueur maximale.
- **Destination :** une photo de la tour et de l’appartement est conservée à l’entrée; si le résident change d’unité, les anciens registres ne sont pas modifiés.

## Sortie

- **L’enfant ne peut pas sortir seul** : tenter une sortie individuelle d’un enfant répond 400 avec « utilise sa sortie en groupe ».
- La sortie d’un adulte ou d’un invité **ferme son groupe** : sa ligne plus ses enfants ouverts, avec la même heure et le même garde.
- Invité et résident sont indépendants : chacun sort avec ses enfants sans toucher la ligne de l’autre.
- Dans la liste, chaque adulte ou invité avec enfants montre **Sortir avec N**; les enfants n’ont pas de bouton de sortie.

## Écran du rôle

Dans `/piscina` :

- **À la piscine maintenant :** liste avec recherche et pagination.
- **Entrées d’aujourd’hui :** registres du jour.
- **Enregistrer une entrée :** adulte résident, invité ou enfant avec accompagnateur. Les boutons d’enregistrement consécutifs, comme **＋ Ajouter un enfant de l’invité** et **Entrée invité**, restent séparés et s’enroulent sans se toucher sur mobile et ordinateur.

La recherche de **À la piscine maintenant** accepte :

- **Destination exacte :** tour et appartement ensemble (`T4 1005`, `4-1005`, `T4.1005`). La tour seule ou l’appartement seul ne recherche pas.
- **Nom :** chaque mot avec des lettres doit apparaître dans le nom du résident, de l’enfant ou de l’invité; les nombres isolés ne recherchent pas.

## Supervision de l’administration

Dans **Admin → Historique → Piscine**, l’administration voit toutes les lignes avec filtres de date, texte et tour/appt :

| Colonne | Contenu |
|---|---|
| Personne | Résident, enfant ou invité. |
| Type | Adulte, Enfant ou Invité. |
| Lien | « avec {acompanante} » ou « invité de {padrino} ». |
| Destination | Tour et appartement. |
| Entrée / Sortie | Heure locale de l’immeuble (sa zone horaire effective). |
| Durée | Calculée lorsque la personne est déjà sortie. |

L’exportation vers Excel ajoute une feuille **Piscine** avec les mêmes colonnes et « Enregistré par » (qui a enregistré l’entrée). Le tableau de bord de l’administration montre le compteur de personnes actuellement à la piscine.

## Compte du rôle

Le rôle `piscina` se crée depuis **Administration → Comptes** ou par CSV. Il n’habite pas une unité, donc il se crée **sans tour ni appartement**; seuls les résidents exigent ces champs. S’il fait aussi la guérite sur le plan administratif, son compte de garde est un rôle distinct. Voir [Comptes](cuentas-fr).

## Tour et étiquettes configurables

L’administration décide dans `/admin` si l’immeuble utilise une tour et comment s’appellent les champs. Avec la tour active, un résident exige une tour et un appartement et la recherche de destination les combine (`T4 1005`, `4-1005`, `T4.1005` ou l’étiquette configurée). Avec la tour désactivée, le résident exige seulement un appartement, la recherche accepte l’appartement (`101`, `101-A`) ou le nom, et le champ tour disparaît des formulaires et filtres. Les destinations historiques conservent leur tour et s’affichent avec les étiquettes configurées. Voir [`docs/configuracion-conjunto-fr.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto-fr.md).

Détail technique : [`docs/piscina-fr.md`](https://github.com/efsierraa/VIE/blob/main/docs/piscina-fr.md).
