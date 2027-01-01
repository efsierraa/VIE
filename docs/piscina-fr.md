# Piscine : entrées et sorties avec accompagnateur

[Español](piscina.md) | [English](piscina-en.md) | [Português](piscina-pt.md) | Français

Rôle `piscina` (garde de piscine). Enregistre qui se trouve dans l’aire. Une règle tient tout le flux : **un adulte résident entre seul; les enfants n’entrent ni ne sortent jamais seuls**, toujours liés à leur accompagnateur.

## Règles d’affaires

- **Un adulte résident entre.** Seulement les résidents actifs avec résidence enregistrée : appartement et, si l’immeuble utilise des tours, tour (voir [configuracion-conjunto-fr.md](configuracion-conjunto-fr.md); `_residente_piscina`, `app/routers/api.py`). L’invité est une ligne séparée liée à un résident *hôte*.
- **Les enfants entrent avec un adulte.** Chaque enfant est enregistré avec **prénoms et nom de famille** (âge facultatif, 0-17) et reste lié à la ligne de l’adulte par `acompanante_acceso_id`. Jusqu’à 10 enfants par enregistrement (`MAX_NINOS_PISCINA`).
- **Invités.** Un invité adulte est lié à un résident **hôte** (`resident_id`). Il peut amener ses propres enfants et sa destination est la résidence de l’hôte. Que l’hôte soit à l’intérieur ou non, l’invité ne le représente pas.
- **Une entrée par personne.** On ne fait pas entrer quelqu’un déjà à l’intérieur : adulte, enfant (même nom avec son accompagnateur) ou invité (même nom complet).

## Sortie

- **Un enfant ne peut pas sortir seul** : `POST /piscina/salida/{fila_id}` sur une ligne d’enfant répond **400** (« utilise sa sortie en groupe »).
- La sortie d’un adulte ou d’un invité ferme son groupe : sa ligne plus ses **enfants ouverts** (`acompanante_acceso_id == fila.id`), avec la même heure et le même garde.
- Invité et résident sont indépendants : chacun sort avec ses enfants sans toucher la ligne de l’autre.
- La sortie d’un groupe est sérialisée : si deux requêtes tentent de fermer le même groupe en même temps, une seule le ferme et l’autre reçoit **404** (« Registro no encontrado o ya fuera de la piscina ») sans modifier l’heure ni le garde.
- Une entrée d’enfants simultanée à la sortie du même résident est sérialisée avec la sortie : soit les enfants entrent avant et se ferment avec le groupe, soit la sortie se termine d’abord et l’entrée enregistre une nouvelle ligne pour l’adulte. Aucun enfant ne reste ouvert lié à une ligne déjà fermée.

Sur la page, le bouton de sortie d’un groupe ouvre une boîte de confirmation qui liste
tous ceux qui sortent (adulte ou invité et ses enfants). **Annuler** reçoit le focus
initial; **Annuler** ou **Échap** ferment la boîte sans envoyer et le focus revient au
bouton qui l’a ouverte. Si le groupe est déjà sorti pendant que la boîte était ouverte, la
page affiche l’avis et actualise la liste.

## Validations

- Prénoms et nom de famille obligatoires (adulte, invité et enfants), avec longueur maximale. L’âge de l’enfant, s’il est saisi, va entre 0 et 17.
- L’accompagnateur ou l’hôte doit être un résident actif avec résidence enregistrée (appartement et, si l’immeuble utilise des tours, tour).
- Les entrées et sorties concurrentes du même résident sont sérialisées par un verrou de ligne (`FOR UPDATE` ; pour la sortie, sur le résident et la ligne d’en-tête du groupe) : un double toucher ne crée pas de lignes en double et ne ferme pas deux fois le même groupe. Sous SQLite, où `FOR UPDATE` ne bloque pas, la transaction s’ouvre avec `BEGIN IMMEDIATE`.

## Écrans et points de terminaison

| Route | Ce qu’elle fait |
|---|---|
| `GET /piscina` | Page du rôle : **« À la piscine maintenant »** en cartes de groupe avec recherche et pagination de 25 groupes, carte guidée **« Enregistrer une entrée »** et **Entrées d’aujourd’hui** en liste compacte avec pagination de 50 |
| `POST /piscina/ingreso` | Entrée d’un adulte résident (`resident_id`) |
| `POST /piscina/ingreso-nino` | Entrée d’un ou plusieurs enfants avec leur accompagnateur (`acompanante_id`, `ninos[]`). Si l’adulte n’était pas à l’intérieur, il le crée et le lie |
| `POST /piscina/ingreso-invitado` | Entrée d’invité (`nombres`, `apellidos`, `padrino_id`, `ninos[]` facultatif) |
| `POST /piscina/salida/{fila_id}` | Sortie individuelle (adulte/invité) ou du groupe avec ses enfants |
| `GET /api/residentes?q=` | Recherche de résidents pour construire le flux (nom ou destination avec l’étiquette configurée, par exemple `Bloc 4 1005`); disponible pour garde, piscine et admin |

Tous les points de terminaison d’écriture exigent le rôle `piscina` ou `admin`. La page exige la permission `piscina` (`require_page` / `require_api` dans `app/auth.py`).

## Cartes de « À la piscine maintenant »

La liste montre une **carte par groupe** : une pour chaque adulte résident ou invité et
une pour chaque enfant ouvert sans accompagnateur ouvert. Chaque carte montre le nom et
le type de l’en-tête du groupe, la destination enregistrée à l’entrée, l’heure d’entrée
et, pour un invité, le lien avec son hôte. Les enfants ouverts du groupe apparaissent dans
la carte avec leur prénom et leur âge (s’il a été enregistré).

- **Sortie du groupe :** le bouton principal de la carte indique **Sortir**, **Sortir
  avec 1 enfant** ou **Sortir avec N enfants** selon les enfants ouverts du groupe. Les
  enfants n’ont jamais de bouton de sortie.
- **Groupe orphelin :** un enfant ouvert sans accompagnateur ouvert apparaît dans sa
  propre carte d’avis avec le texte « Aucun accompagnateur ouvert : cette personne ne peut
  pas sortir seule. Prévenez l’administration. » et sans bouton de sortie.
- **Résumé :** au-dessus de la liste, la page montre le nombre de groupes et de personnes
  à l’intérieur dans le résultat filtré.
- **Pagination :** 25 groupes par page, avec la page et le filtre dans les liens. Un
  groupe n’est jamais coupé entre deux pages.

Un résident et ses invités sont des groupes indépendants : si le résident et un invité
sont à l’intérieur en même temps, ils apparaissent sur des cartes séparées et chacun
sort avec ses propres enfants.

## Recherche de « À la piscine maintenant »

La recherche travaille par **groupe** : si un membre du groupe correspond, le groupe
complet (l’en-tête et tous ses enfants ouverts) s’affiche avec son bouton de sortie.
Rechercher le nom d’un enfant renvoie la carte de son accompagnateur et permet de sortir
avec lui. Un enfant orphelin se trouve aussi par son nom et s’affiche dans sa carte
d’avis.

- **Termes clés :** chaque mot doit correspondre au nom (adulte résident, enfant, invité ou
  hôte), à l’utilisateur, à la tour, à l’appartement ou à la destination composée avec
  l’étiquette configurée. Accepte l’étiquette avec la tour (`Bloc 4`), la tour ou
  l’appartement (`1005`, `101-A`) et les destinations `Bloc 4 1005`, `4-1005` ou `4.1005` ;
  au moins 2 caractères sont requis. Les formats hérités `T4 1005` et `T4.1005` restent
  acceptés. L’étiquette seule ou un fragment de celle-ci ne liste pas tous les résidents ;
  si l’immeuble n’utilise pas de tours, on recherche par appartement (par exemple `101` ou
  `101-A`) ou par nom.
- **Nom :** chaque mot avec des lettres doit apparaître dans le nom de l’adulte résident,
  de l’enfant, de l’invité ou de l’hôte.
- La pagination conserve le texte recherché (`q`), numérote les groupes, affiche le total, « Page X sur Y » et un saut direct, et revient à la section au changement de page.

## « Enregistrer une entrée » guidé

L’enregistrement se fait sur une seule carte guidée :

1. **Résident :** on cherche et sélectionne un résident actif dans le champ **Résident
   (accompagnateur ou hôte)**, qui accepte un nom ou une destination. Le bouton
   **Changer** efface la sélection et revient à la recherche. Le bouton principal reste
   désactivé jusqu’à la sélection d’un résident.
2. **Type d’entrée :** on choisit **Sans enfant**, **Avec enfants** ou **Invité**. La
   carte n’affiche que les champs du type choisi et conserve la saisie des blocs cachés
   lors d’un changement de type.
3. **Champs du type :** **Sans enfant** ne demande rien de plus. **Avec enfants** ajoute
   des lignes d’enfants avec prénoms, nom de famille et âge facultatif (entier de 0 à 17),
   jusqu’à 10, avec bouton pour ajouter et retirer. **Invité** demande les prénoms et le
   nom de famille de l’invité, affiche l’hôte dérivé du résident sélectionné sous la forme
   « invité de … » (sans champ séparé) et permet d’ajouter les enfants de l’invité avec
   les mêmes règles.
4. **Bouton principal :** son texte indique l’action : **Enregistrer l’entrée**,
   **Enregistrer avec 1 enfant**, **Enregistrer avec N enfants** ou **Enregistrer
   l’invité**. Il est désactivé pendant l’envoi.

Les validations du navigateur et les erreurs de l’API s’affichent dans la carte et à côté
du champ correspondant, avec `aria-invalid` et un avis `role="alert"`, sans déplacer la
vue ni le focus et sans effacer la saisie. La page n’utilise pas `alert()`.

## « Entrées d’aujourd’hui »

La liste est compacte et n’a pas besoin de défilement horizontal sur mobile. Chaque
registre montre la personne et son type, la destination, l’heure d’entrée, la sortie ou
**Encore à l’intérieur**, la durée une fois sorti et qui a enregistré l’entrée comme
donnée secondaire. La pagination est de 50 registres par page.

## Supervision admin

Dans **Admin → Historique → Piscine** (`tipo=piscina`), l’administration voit toutes les lignes avec filtres de **date**, **texte** et **tour/appt** :

| Colonne | Contenu |
|---|---|
| Personne | Résident, enfant ou invité |
| Type | Adulte / Enfant / Invité (puce) |
| Lien | « avec {acompanante} » ou « invité de {padrino} » |
| Destination | Tour et appartement enregistrés à l’entrée; affichés avec les étiquettes configurées de l’immeuble |
| Entrée / Sortie | Heure locale de l’immeuble (sa zone horaire effective) |
| Durée | Calculée lorsque la personne est déjà sortie |

L’**export Excel** (`/admin/exportar?piscina=1`) ajoute une feuille **Piscine** avec les mêmes colonnes plus « Enregistré par » (qui a enregistré l’entrée). Le tableau de bord admin montre le compteur de personnes actuellement à la piscine.

## Création des comptes du rôle

Le rôle `piscina` se crée depuis **Administration → Comptes** ou en important un CSV. Il n’habite pas une unité, donc il se crée **sans appartement** (ni tour si l’immeuble l’utilise; seuls les résidents l’exigent; voir `_crear_usuario`). Le CSV d’exemple inclut déjà un utilisateur piscine (`app/static/ejemplo_usuarios.csv`) et le format est dans le README.

## Relation avec les autres règles

- La destination enregistrée est une **photo** de tour/appartement à l’entrée : si le résident change d’unité, les anciens registres ne sont pas modifiés.
- Pour la portée d’autorisation du rôle et le mappage SOC 2 / loi 1581, voir `auditoria_seguridad.md`.
- Tests : `tests/test_piscina.py`.
