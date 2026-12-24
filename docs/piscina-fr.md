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

## Validations

- Prénoms et nom de famille obligatoires (adulte, invité et enfants), avec longueur maximale. L’âge de l’enfant, s’il est saisi, va entre 0 et 17.
- L’accompagnateur ou l’hôte doit être un résident actif avec résidence enregistrée (appartement et, si l’immeuble utilise des tours, tour).
- Les entrées concurrentes du même résident sont sérialisées avec `FOR UPDATE` : un double toucher ne crée pas de lignes en double.

## Écrans et points de terminaison

| Route | Ce qu’elle fait |
|---|---|
| `GET /piscina` | Page du rôle : **« À la piscine maintenant »** (avec recherche et pagination) plus **Entrées d’aujourd’hui** |
| `POST /piscina/ingreso` | Entrée d’un adulte résident (`resident_id`) |
| `POST /piscina/ingreso-nino` | Entrée d’un ou plusieurs enfants avec leur accompagnateur (`acompanante_id`, `ninos[]`). Si l’adulte n’était pas à l’intérieur, il le crée et le lie |
| `POST /piscina/ingreso-invitado` | Entrée d’invité (`nombres`, `apellidos`, `padrino_id`, `ninos[]` facultatif) |
| `POST /piscina/salida/{fila_id}` | Sortie individuelle (adulte/invité) ou du groupe avec ses enfants |
| `GET /api/residentes?q=` | Recherche de résidents pour construire le flux (nom ou destination `T4 1005`); disponible pour garde, piscine et admin |

Tous les points de terminaison d’écriture exigent le rôle `piscina` ou `admin`. La page exige la permission `piscina` (`require_page` / `require_api` dans `app/auth.py`).

## Recherche de « À la piscine maintenant »

- **Destination exacte** (avec tour) : tour et appartement ensemble (`T4 1005`, `4-1005`, `T4.1005`). La tour seule ou l’appartement seul ne recherche pas (trop de résultats). Si l’immeuble n’utilise pas de tours, on recherche par appartement (par exemple `101` ou `101-A`) ou par nom.
- **Nom** : chaque mot avec des lettres doit apparaître dans le nom du résident, de l’enfant ou de l’invité. Les nombres isolés ne recherchent pas.
- Dans la liste, chaque adulte/invité avec enfants montre **« Sortir avec N »**; les enfants n’ont pas de bouton de sortie.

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
