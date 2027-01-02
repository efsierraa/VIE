**Langue / Language:** [Español](piscina) | [English](piscina-en) | [Português](piscina-pt) | Français

# Piscine

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Le compte avec le rôle `piscina` (ou l’administration) enregistre qui se trouve dans l’aire de la piscine. La règle centrale : **un adulte résident entre seul; les enfants n’entrent ni ne sortent jamais seuls**, toujours liés à leur accompagnateur.

**La piscine n’utilise ni laissez-passer de visite ni avis par canal :** elle ne génère aucun laissez-passer, ne demande ni courriel ni cellulaire au visiteur et n’envoie aucune notification par courriel ou WhatsApp. Les registres se consultent à l’écran et dans l’historique de l’administration, sans carte de laissez-passer ni état d’avis.

## Flux

```mermaid
flowchart TD
  A[Personne arrive à la piscine] --> B[Chercher et sélectionner le résident : accompagnateur ou hôte]
  B --> C{Type d’entrée}
  C -->|Sans enfant| F[Enregistrer l’entrée]
  C -->|Avec enfants| E[Ajouter les enfants : prénoms, nom et âge facultatif]
  C -->|Invité| D[Enregistrer prénoms et nom de l’invité et, le cas échéant, ses enfants]
  E --> F
  D --> F
  F --> G[À la piscine maintenant : carte du groupe]
  G --> H[Sortie : confirmer le groupe complet, adulte ou invité avec ses enfants]
```

![Carte Enregistrer une entrée à la piscine avec résident sélectionné et options Entre seul, Avec enfants ou Invité.](piscina-registrar-fr.webp)

*Exemple de l’application : Carte Enregistrer une entrée à la piscine avec résident sélectionné et options Entre seul, Avec enfants ou Invité.*

## Règles d’entrée

- **Adulte résident :** seulement un résident actif avec tour et appartement. Il est enregistré comme entrée adulte.
- **Enfants :** toujours avec un adulte. Enregistrés avec prénoms et nom de famille; l’âge est facultatif et, s’il est saisi, va de 0 à 17 ans. Jusqu’à 10 enfants par enregistrement.
- **Invités :** un invité adulte est lié à un résident **hôte** et sa destination est la résidence de l’hôte. Il peut amener ses propres enfants. Que l’hôte soit à l’intérieur ou non, l’invité ne le représente pas.
- **Une entrée par personne :** on ne fait pas entrer quelqu’un déjà à l’intérieur : même adulte, même enfant avec son accompagnateur ou même invité avec son nom complet.
- **Prénoms et nom de famille obligatoires** pour l’adulte, l’invité et les enfants, avec une longueur maximale.
- **Destination :** une photo de la tour et de l’appartement est conservée à l’entrée; si le résident change d’unité, les anciens registres ne sont pas modifiés.

![Carte Enregistrer une entrée à la piscine avec résident sélectionné et options Entre seul, Avec enfants ou Invité.](piscina-registrar-fr.webp)

*Exemple de l’application : Carte Enregistrer une entrée à la piscine avec résident sélectionné et options Entre seul, Avec enfants ou Invité.*

## Sortie

- **L’enfant ne peut pas sortir seul** : tenter une sortie individuelle d’un enfant répond 400 avec « utilise sa sortie en groupe ».
- La sortie d’un adulte ou d’un invité **ferme son groupe** : sa ligne plus ses enfants ouverts, avec la même heure et le même garde.
- Invité et résident sont indépendants : chacun sort avec ses enfants sans toucher la ligne de l’autre.
- Dans la liste, chaque groupe d’adulte ou d’invité a un bouton **Sortir**, **Sortir avec 1 enfant** ou **Sortir avec N enfants** selon ses enfants ouverts; les enfants n’ont pas de bouton de sortie.
- Le bouton ouvre une boîte de confirmation qui liste tous ceux qui sortent (adulte ou invité et ses enfants). **Annuler** reçoit le focus initial; **Annuler** ou **Échap** ferment sans envoyer et le focus revient au bouton d’origine. Si le groupe est déjà sorti, la page affiche l’avis et actualise la liste.
- Un enfant ouvert sans accompagnateur ouvert apparaît dans sa propre carte d’avis (« Aucun accompagnateur ouvert : cette personne ne peut pas sortir seule. Prévenez l’administration. ») et n’a pas de bouton de sortie.
- La sortie d’un groupe est sérialisée : si deux requêtes tentent de le fermer en même temps, une seule le ferme et l’autre reçoit **404** (« Registro no encontrado o ya fuera de la piscina ») sans modifier l’heure ni le garde.
- Une entrée d’enfants simultanée à la sortie du même résident est sérialisée avec elle : soit les enfants entrent avant et sortent avec le groupe, soit la sortie se termine d’abord et l’entrée enregistre une nouvelle ligne pour l’adulte. Aucun enfant ne reste ouvert lié à une ligne déjà fermée.

![Écran /piscina avec les groupes actuellement à la piscine, la recherche et le bouton Sortir avec ses enfants.](piscina-ahora-fr.webp)

*Exemple de l’application : Écran /piscina avec les groupes actuellement à la piscine, la recherche et le bouton Sortir avec ses enfants.*

![Boîte de dialogue de confirmation de sortie de la piscine listant l’adulte ou l’invité et ses enfants.](piscina-salida-dialogo-fr.webp)

*Exemple de l’application : Boîte de dialogue de confirmation de sortie de la piscine listant l’adulte ou l’invité et ses enfants.*

## Écran du rôle

Dans `/piscina` :

- **À la piscine maintenant :** une carte par groupe (adulte résident ou invité avec ses enfants ouverts) avec nom et type, destination enregistrée, heure d’entrée, lien de l’invité avec son hôte et bouton de sortie du groupe; un enfant ouvert sans accompagnateur ouvert apparaît dans une carte d’avis sans bouton de sortie. Au-dessus de la liste, un résumé montre le nombre de groupes et de personnes à l’intérieur. La pagination est de 25 groupes par page et un groupe n’est jamais coupé entre deux pages.
- **Entrées d’aujourd’hui :** liste compacte sans défilement horizontal sur mobile avec personne et type, destination, entrée, sortie ou **Encore à l’intérieur**, durée une fois sorti et qui a enregistré l’entrée. La pagination est de 50 registres par page.
- **Enregistrer une entrée :** une seule carte guidée. On cherche et sélectionne le résident dans **Résident (accompagnateur ou hôte)** (bouton **Changer** pour le remplacer), on choisit le type visible **Sans enfant**, **Avec enfants** ou **Invité** et on remplit seulement les champs de ce type. En **Invité**, l’hôte apparaît comme texte dérivé du résident sélectionné (« invité de … »); les enfants sont enregistrés avec prénoms, nom de famille et âge facultatif (0 à 17), jusqu’à 10, et peuvent être ajoutés ou retirés. Le bouton principal indique l’action (**Enregistrer l’entrée**, **Enregistrer avec 1 enfant**, **Enregistrer avec N enfants** ou **Enregistrer l’invité**). Les erreurs s’affichent dans la carte et à côté du champ, sans déplacer la vue ni le focus.

La recherche de **À la piscine maintenant** travaille par groupe : si un membre correspond, le groupe complet s’affiche avec son bouton de sortie, et rechercher le nom d’un enfant renvoie la carte de son accompagnateur. Elle accepte :

- **Termes clés :** chaque mot doit correspondre au nom (adulte résident, enfant, invité ou hôte), à l’utilisateur, à la tour, à l’appartement ou à la destination composée avec l’étiquette configurée. Accepte l’étiquette avec la tour (`Bloc 4`), la tour ou l’appartement (`1005`, `101-A`) et les destinations `Bloc 4 1005`, `4-1005` ou `4.1005` ; au moins 2 caractères sont requis. Les formats hérités `T4 1005` et `T4.1005` restent acceptés. L’étiquette seule (`Bloc`) ou un fragment de celle-ci ne liste pas tous les résidents ; combinez-la avec la tour ou l’appartement. Si l’immeuble n’utilise pas de tours, on recherche par appartement (`101`, `101-A`) ou par nom.
- **Nom :** chaque mot avec des lettres doit apparaître dans le nom de l’adulte résident, de l’enfant, de l’invité ou de l’hôte.
- La pagination conserve le texte recherché et revient à la section **À la piscine maintenant** au changement de page.
- **Entrées d’aujourd’hui** affiche le total des résultats, « Page X sur Y » et un saut direct à la page ; le changement de page revient à sa section.

![Écran /piscina avec les groupes actuellement à la piscine, la recherche et le bouton Sortir avec ses enfants.](piscina-ahora-fr.webp)

*Exemple de l’application : Écran /piscina avec les groupes actuellement à la piscine, la recherche et le bouton Sortir avec ses enfants.*

![Carte Enregistrer une entrée à la piscine avec résident sélectionné et options Entre seul, Avec enfants ou Invité.](piscina-registrar-fr.webp)

*Exemple de l’application : Carte Enregistrer une entrée à la piscine avec résident sélectionné et options Entre seul, Avec enfants ou Invité.*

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

![Section Piscine de l’historique avec personne, type, lien, destination, entrée, sortie et durée.](admin-historial-piscina-fr.webp)

*Exemple de l’application : Section Piscine de l’historique avec personne, type, lien, destination, entrée, sortie et durée.*

## Compte du rôle

Le rôle `piscina` se crée depuis **Administration → Comptes** ou par CSV. Il n’habite pas une unité, donc il se crée **sans tour ni appartement**; seuls les résidents exigent ces champs. S’il fait aussi la guérite sur le plan administratif, son compte de garde est un rôle distinct. Voir [Comptes](cuentas-fr).

![Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.](admin-cuentas-fr.webp)

*Exemple de l’application : Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.*

## Tour et étiquettes configurables

L’administration décide dans `/admin` si l’immeuble utilise une tour et comment s’appellent les champs. Avec la tour active, un résident exige une tour et un appartement et la recherche par termes clés accepte l’étiquette configurée, la tour, l’appartement et les destinations combinées (`Bloc 4`, `Bloc 4 1005`, `4-1005`, `4.1005` ou l’étiquette configurée ; `T4 1005` et `T4.1005` restent acceptés). Avec la tour désactivée, le résident exige seulement un appartement, la recherche accepte l’appartement (`101`, `101-A`) ou le nom, et le champ tour disparaît des formulaires et filtres. Les destinations historiques conservent leur tour et s’affichent avec les étiquettes configurées. Voir [`docs/configuracion-conjunto-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-fr.md).

Détail technique : [`docs/piscina-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/piscina-fr.md).

![Configuration de la copropriété dans /admin : usage des tours, libellés tour et appartement, fuseau horaire et canaux.](admin-configuracion-fr.webp)

*Exemple de l’application : Configuration de la copropriété dans /admin : usage des tours, libellés tour et appartement, fuseau horaire et canaux.*
