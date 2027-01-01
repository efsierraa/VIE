# Configuration de tour et d’étiquettes par immeuble

[Español](configuracion-conjunto.md) | [English](configuracion-conjunto-en.md) | [Português](configuracion-conjunto-pt.md) | Français

Chaque immeuble décide si ses résidences utilisent des tours et comment s’appellent les
champs de tour et d’appartement. La configuration est enregistrée dans le registre de
l’immeuble et s’applique à tous les écrans de cet immeuble : résidence, guérite, piscine,
colis, comptes, historique, laissez-passer et exportation.

## Qui la change et où

L’administration de l’immeuble (rôle `admin`) la modifie dans **Administration →
Configuration de l’immeuble**, dans `/admin`. La superadministration de la plateforme n’a
pas de données opérationnelles et ne peut pas modifier ces valeurs; les gardes, la piscine
et les résidents non plus.

Le formulaire comporte quatre contrôles :

- **L’immeuble utilise des tours** : active ou désactive le champ de tour.
- **Étiquette pour tour** : nom visible du champ (40 caractères maximum, lettres et espaces seulement).
- **Étiquette pour appartement** : nom visible du champ (40 caractères maximum, lettres et espaces seulement).
- **Zone horaire** : zone IANA de l’immeuble; vide hérite de celle du pays (voir plus bas).

Les deux champs d’étiquette s’empilent à pleine largeur sur mobile (jusqu’à 560 px) et,
à partir de 561 px, partagent deux colonnes de même largeur avec les contrôles alignés sur
la même ligne visuelle. Sur les écrans jusqu’à 700 px, les champs conservent 44 px de
hauteur et le focus affiche le contour et la bordure verts; la disposition ne produit pas
de débordement horizontal. Les captures et mesures sont dans
[`docs/qa/campos-configuracion-245/`](qa/campos-configuracion-245/README.md).

À l’enregistrement, on appelle `PATCH /api/admin/configuracion` avec
`{"usa_torre": bool, "etiqueta_torre": str, "etiqueta_apartamento": str, "zona_horaria": str}`.
La réponse renvoie les valeurs enregistrées, `zona_horaria` et `zona_horaria_efectiva`, et
la modification reste dans le journal des modifications de l’immeuble avec le reste des
changements audités. Si `zona_horaria` n’est pas présent dans le JSON, la valeur actuelle
est conservée; `""` ou `null` efface la surcharge.

## Zone horaire de l’immeuble

Le sélecteur `#config-zona-horaria` (`name="zona_horaria"`) est à pleine largeur sous les
étiquettes de tour et d’appartement, hors de la grille à deux colonnes. L’option vide
**Selon le pays** affiche la zone du profil du pays; les autres options sont les zones
sélectionnées du pays avec leur étiquette localisée et leur ID IANA visible. Une zone
historique hors de la liste apparaît sélectionnée comme option personnalisée. En dessous,
`#config-zona-efectiva` (`role="status"`) indique la zone effective et son origine et se
met à jour quand le sélecteur change. Les contrôles mesurent au moins 44 px de hauteur et
16 px de texte, avec focus visible, et s’empilent sans débordement horizontal sur mobile.

La zone effective est utilisée pour toutes les dates et heures dépendant de l’heure
locale; les horodatages enregistrés restent en UTC et les expirations, codes QR et jetons
ne changent pas. La limite journalière de l’assistant de soutien reste globale en UTC.
Détails du catalogue et des solutions de repli dans [docs/paises-fr.md](paises-fr.md).

## Comportement avec les tours désactivées

```mermaid
flowchart TD
  A[Enregistrer la configuration] --> B{usa_torre}
  B -->|true| C[Les formulaires, tableaux, filtres et CSV affichent tour et appartement]
  B -->|false| D[La tour disparaît des formulaires, filtres et validations]
  D --> E[Un résident est enregistré avec l’appartement seulement]
  D --> F[Le CSV garde sa structure : la colonne torre doit exister; elle peut être vide et est ignorée]
  D --> G[Les registres existants conservent leur tour]
  G --> H[L’historique et l’exportation continuent d’afficher la tour enregistrée lorsqu’elle existe]
```

- Avec les tours désactivées, le champ de tour n’est pas rendu dans les formulaires de
  comptes, de guérite, de colis ni de piscine, pas plus que dans les filtres de
  l’historique; les registres qui conservent une tour continuent de l’afficher dans les
  tableaux, laissez-passer et résultats.
- Un résident exige le champ d’appartement; lors de la création et de la modification de
  comptes, la tour est ignorée si elle arrive dans la requête.
- Les registres historiques ne sont pas modifiés : les utilisateurs, visites, colis et
  accès à la piscine conservent leur tour. Les vues, l’historique et l’exportation
  affichent la tour quand le registre en a une. Si l’administration modifie un registre
  existant avec les tours désactivées, la tour précédente est conservée.
- Les nouvelles visites, colis et accès à la piscine dérivés d’un résident avec une tour
  historique conservent cette tour pour la traçabilité et l’affichent lorsqu’elle existe.
  Un client hérité qui envoie une tour lors de l’enregistrement d’une visite ou d’un colis
  de tiers la conserve aussi; le formulaire actuel ne l’envoie pas parce que le champ est
  caché.
- Dans le stockage, `tower` est `NULL` dans les utilisateurs, colis et accès à la piscine
  lorsqu’il n’y a pas de tour. `visits.tower` est `NOT NULL` par conception historique,
  donc une visite sans tour enregistre la chaîne vide; `normalizar_destino_visita()`
  centralise cette conversion.
- L’importation CSV garde exactement son en-tête
  `nombres,apellidos,usuario,clave,rol,torre,apartamento` (avec les colonnes facultatives
  `celular` et `email`). Avec les tours désactivées, la colonne `torre` doit exister mais
  peut être vide (sa valeur est ignorée); l’appartement reste obligatoire pour les
  résidents.

## Étiquettes configurables

Les étiquettes remplacent les textes fixes « Torre » et « Apartamento » dans les titres,
espaces réservés, aides, en-têtes de tableaux et exportation, messages d’erreur visibles,
légendes de laissez-passer et messages JavaScript. Le backend expose la configuration
effective aux modèles et à `app/static/app.js` par les attributs
`data-usa-torre`, `data-etiqueta-torre`, `data-etiqueta-apartamento`, `data-formato-compacto`
et `data-max-largo-etiqueta` du `<body>`.

Les étiquettes n’admettent que des lettres (accents et ñ compris) et des espaces simples
entre les mots. Le formulaire l’indique avec `pattern` et `PATCH /api/admin/configuracion`
le valide sur le serveur; ainsi elles n’injectent pas de balisage dans le HTML, les
attributs `data-*` ni les messages.

La saisie manuelle de visites et l’attribution de colis de tiers conservent une tour
héritée même si l’immeuble a les tours désactivées; le formulaire cache le champ, mais
l’API la garde pour les migrations et intégrations et les vues l’affichent lorsqu’elle
existe.

Renommer un champ ne réécrit pas les données enregistrées : cela change seulement la
présentation. Par exemple, un registre avec `tower = "4"` et `apartment = "1005"`
s’affiche toujours comme `T4 · 1005` avec l’étiquette exacte « Torre »; si la tour est
renommée en « Bloc », il s’affiche comme `Bloc 4 · 1005`. Avec des étiquettes composées
(« Tour Centrale »), le format est `Tour Centrale 4 · 1005`.

Les recherches de résidents, piscine, colis de tiers, comptes, historique et litiges
utilisent des termes clés : chaque mot doit correspondre à un champ, y compris la tour,
l’appartement et la destination composée avec l’étiquette effective. L’étiquette configurée
est acceptée avec la tour ou l’appartement (par exemple `Bloc 4`, `Bloc 4 1005`, `1005`,
`101-A`, `4-1005` ou `4.1005`), exige au moins 2 caractères et ne liste pas tous les
résidents lorsqu’elle est saisie seule. L’étiquette ou un fragment de celle-ci utilisés
seuls (par exemple `Blo` ou `Tor`) ne listent pas non plus les résidents ; lorsque le
fragment est combiné à d’autres termes (par exemple `Blo 4`), la recherche fonctionne
toujours et les champs réels (nom, utilisateur, tour, appartement) gardent leur
correspondance. Les formats hérités `T4 1005` et `T4.1005` restent acceptés. Les textes
visibles (aide de recherche, placeholders, CSV et documentation)
utilisent l’étiquette configurée et n’annoncent pas `T4` lorsque l’étiquette n’est pas
« Torre ». Les étiquettes peuvent être n’importe quel mot valide, par exemple `A`, `B`,
`Torre` ou `Bloc`; il n’y a pas de liste fermée. Les filtres séparés de tour et
d’appartement sont conservés là où ils existent.

## Valeurs alphanumériques

`tower` et `apartment` sont des chaînes (`String(10)` dans `app/models.py`), pas des
nombres. Les formulaires, l’API, la recherche et le CSV acceptent des valeurs comme `B`,
`A1`, `PH` ou `101-A`. Il n’y a pas de validation numérique; la limite de 10 caractères
des colonnes est conservée.

## Migration et valeurs par défaut

La migration vit dans `app/main.py::_agregar_configuracion_ubicacion()` et l’exécute
`_ensure_schema()` à chaque démarrage. Elle ajoute de façon idempotente à `conjuntos` :

| Colonne | Type | Valeur par défaut |
|---|---|---|
| `usa_torre` | `BOOLEAN NOT NULL` | `TRUE` |
| `etiqueta_torre` | `VARCHAR(40) NOT NULL` | `Torre` |
| `etiqueta_apartamento` | `VARCHAR(40) NOT NULL` | `Apartamento` |

Les immeubles existants conservent le comportement précédent (utilisent des tours et les
étiquettes « Torre »/« Apartamento »); les données des utilisateurs, visites, colis et
piscine ne sont pas touchées. Elle fonctionne pareil sur SQLite et PostgreSQL.
