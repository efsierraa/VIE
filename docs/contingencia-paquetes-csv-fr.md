**Langue / Language:** [Español](contingencia-paquetes-csv.md) | [English](contingencia-paquetes-csv-en.md) | [Português](contingencia-paquetes-csv-pt.md) | Français

# Réception de colis par CSV pendant une panne

Cette procédure permet à la guérite de continuer à enregistrer les colis pendant que l’application VIE est indisponible et à l’administration de charger ces registres au retour du service. Elle s’applique aux gardes et à l’administration du même immeuble; les données de chaque immeuble restent isolées et seul le compte `admin` de l’immeuble peut importer.

## Quand elle est utilisée

- **Pendant la panne :** l’application ne répond pas ou on ne peut pas s’y connecter. La guérite enregistre chaque colis reçu sur le modèle CSV.
- **Au retour du service :** l’administration téléverse le fichier, examine l’aperçu ligne par ligne et confirme l’importation. Les colis restent à la guérite (`en_porteria`) pour la livraison normale dans VIE.

```mermaid
flowchart TD
  A["L’application est indisponible"] --> B["La guérite enregistre les réceptions sur le modèle CSV"]
  B --> C["Le service revient"]
  C --> D["L’administration téléverse le CSV dans /admin/paquetes/csv"]
  D --> E["Aperçu : lignes valides, doublons et erreurs avec motifs"]
  E -->|"Confirmer l’importation"| F["Colis valides en en_porteria"]
  E -->|"Corriger le fichier"| D
  F --> G["Historique et livraison normale à la guérite"]
  F --> H["Journal des modifications : utilisateur, compteurs et fichier"]
```

## Avant une panne

1. Connectez-vous comme administration à `/admin/paquetes/csv` et appuyez sur **Télécharger le modèle CSV**.
   Il se trouve aussi dans le dépôt sous
   [`docs/plantilla-paquetes-contingencia.csv`](plantilla-paquetes-contingencia.csv) et à
   `/static/ejemplo_paquetes_contingencia.csv`.
2. Imprimez le modèle ou partagez-le avec la guérite. Gardez-le disponible hors ligne : pendant une panne, il ne peut pas être téléchargé depuis l’application.
3. Si l’immeuble n’utilise pas de tours ou utilise des étiquettes personnalisées (par exemple **Bloc** et **Département**), dites-le à la guérite : le CSV utilise les mêmes valeurs et étiquettes que celles affichées par l’application.

Le modèle a exactement cet en-tête :

```csv
fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica
```

## Pendant la panne : ce que la guérite enregistre

Une ligne par colis reçu. Fichier **UTF-8**, séparé par des **virgules** (`,`), avec l’en-tête comme première ligne. Les lignes vides sont ignorées. Depuis Excel : « Enregistrer sous → CSV UTF-8 (délimité par des virgules) ». Un fichier en `cp1252` ou `ISO-8859-1` est rejeté comme non UTF-8.

| Colonne | Obligatoire | Règle |
|---|---|---|
| `fecha_hora` | Oui | Date et heure de réception dans la zone horaire effective de l’immeuble (sa surcharge IANA ou la zone du profil du pays; `America/Bogota` par défaut), format `AAAA-MM-JJ HH:MM`. Les secondes et les valeurs ISO 8601 avec un décalage explicite (`AAAA-MM-JJTHH:MM:SS-05:00` ou `Z`) sont acceptées; une valeur avec `T` sans décalage est rejetée. Elle ne peut pas être dans le futur (marge de 5 minutes permise). Enregistrée comme date de création du colis en UTC. |
| `destinatario` | Oui | `residente` ou `tercero`. |
| `usuario` | Dépend | Pour un résident : son nom d’utilisateur actif dans l’immeuble. S’il est fourni, `torre` et `apartamento` doivent correspondre à ceux du résident. |
| `nombres` | Dépend | Obligatoire pour un `tercero` et pour un résident identifié sans `usuario`. Prénoms; jusqu’à 80 caractères. |
| `apellidos` | Dépend | Obligatoire pour un `tercero` et pour un résident identifié sans `usuario`. Nom de famille; jusqu’à 80 caractères. |
| `torre` | Si l’immeuble utilise des tours | Valeur de la tour ou de l’étiquette configurée (par exemple `B`, `A1`, `PH`), jusqu’à 10 caractères; enregistrée en majuscules. Si l’immeuble n’utilise pas de tours, elle peut être vide ou omise et sa valeur est ignorée. |
| `apartamento` | Oui | Valeur de l’appartement ou de l’étiquette configurée (par exemple `502`, `A1`, `101-A`), jusqu’à 10 caractères. |
| `descripcion` | Non | Brève description du colis; jusqu’à 200 caractères. |
| `guia` | Non | Numéro de suivi de l’étiquette : lettres, chiffres et traits d’union, jusqu’à 40 caractères; enregistré en majuscules. Il ne peut pas se répéter tant qu’un colis avec ce numéro de suivi reste à la guérite; un numéro de suivi d’un colis livré, annulé ou historique peut être réutilisé dans une autre réception. |
| `recibido_por` | Oui | Nom de la personne qui a reçu le colis à la guérite; jusqu’à 120 caractères. |
| `estado` | Non | Vide ou `en_porteria`. Toute autre valeur rejette la ligne (voir la section sur les colis déjà livrés ou retournés). |
| `celular` | Non | Pour un `tercero` : 7 à 15 chiffres; validé selon le profil du pays de l’immeuble (Colombie : les 10 chiffres commençant par 3 reçoivent 57; Mexique : les 10 numéros nationaux reçoivent 52; États-Unis et Canada : les 10 numéros nationaux reçoivent 1; Brésil : les 11 numéros nationaux reçoivent 55). Non utilisé pour envoyer des avis. |
| `marca_unica` | Non | Identifiant de ligne, jusqu’à 80 caractères. Sert à reconnaître une ligne déjà importée; il est comparé sans tenir compte de la casse, des accents ni des espaces répétés. S’il manque, un hachage du contenu de la ligne est utilisé. |

L’en-tête accepte les noms canoniques du tableau et aussi les étiquettes configurées de l’immeuble pour la tour et l’appartement (par exemple `bloque` et `departamento`) à la place de `torre` et `apartamento`. Si une étiquette configurée coïncide avec une colonne réservée (`usuario`, `estado`, `guia`, etc.), utilisez le nom canonique `torre` ou `apartamento`; l’étiquette ne remplace jamais une colonne réservée. L’ordre des colonnes est libre; le modèle inclut déjà l’ordre complet. Les valeurs de tour et d’appartement sont alphanumériques et acceptent les formats déjà utilisés par l’application (`A1`, `PH`, `101-A`).

Exemple avec les étiquettes par défaut :

```csv
fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica
2026-01-15 10:30,residente,residente1,Residenta,Uno,1,101,Boîte moyenne,ABC-12345,Poste de garde,en_porteria,,
2026-01-15 10:35,tercero,,Ana,Martínez,1,101,Enveloppe blanche,,Poste de garde,,3001234567,C-002
```

### Comment le résident est identifié

- **Avec `usuario` :** ce nom d’utilisateur actif du même immeuble est utilisé. Si `torre` et `apartamento` sont aussi écrits, ils doivent correspondre à ceux du résident; sinon la ligne est une erreur.
- **Sans `usuario` :** des correspondances exactes sont cherchées parmi les résidents actifs de l’immeuble par `nombres`, `apellidos`, `torre` (quand l’immeuble utilise des tours) et `apartamento`, sans tenir compte de la casse ni des accents. Si aucun résident ne correspond ou si plusieurs correspondent, la ligne est une erreur et le motif est affiché; écrivez `usuario` pour lever l’ambiguïté.
- Un résident inactif, d’un autre immeuble ou avec un rôle autre que `residente` n’est pas compté.

### Tiers

Avec `destinatario=tercero`, un colis de destinataire non enregistré (`tercero=True`) est créé avec les données disponibles : prénoms, nom de famille, destination, description, numéro de suivi et cellulaire facultatif. Le colis est lié provisoirement au compte qui importe jusqu’à ce que l’administration l’assigne à un résident, comme un colis de tiers enregistré à la guérite. La tour et l’appartement sont enregistrés tels qu’ils apparaissent sur l’étiquette, comme à l’enregistrement manuel; ils ne sont pas vérifiés contre le registre des résidents.

### Colis déjà livrés ou retournés pendant la panne

Le CSV est un **journal de réception**. Seules les lignes avec `estado` vide ou `en_porteria` sont importées. Si une ligne porte `entregado`, `devuelto`, `cancelado` ou tout autre statut, elle est rejetée avec un motif clair et le colis n’est pas créé : VIE n’invente ni livraison ni annulation sans la preuve et le flux normaux de la guérite.

Si un colis a déjà été livré ou retourné pendant la panne, enregistrez-le comme réception dans le CSV (statut vide ou `en_porteria`) et, après l’importation, complétez la livraison ou l’annulation à la guérite comme tout autre colis. La livraison enregistre la méthode et les données de la pièce lorsqu’elles sont exigées; l’annulation ne s’applique que depuis `en_porteria`.

## Au retour du service : importation par l’administration

1. Allez dans `/admin/paquetes/csv` depuis la carte **Colis reçus pendant une panne (CSV)** de `/admin` ou depuis le menu. Le lien du modèle est aussi sur `/admin`.
2. Appuyez sur **Vérifier le CSV** et choisissez le fichier. L’application valide l’en-tête et chaque ligne et affiche un **aperçu** sans créer de colis : total, lignes à créer, doublons et lignes rejetées, avec le motif par ligne.
3. Corrigez le fichier s’il y a des erreurs et vérifiez-le de nouveau. Les doublons ne sont pas des erreurs : ils indiquent que la ligne a déjà été importée ou qu’un colis à la guérite a déjà ce numéro de suivi.
4. Appuyez sur **Confirmer l’importation**. Seules les lignes valides sont créées; les lignes avec erreurs ou doublons sont ignorées et le résultat final montre les compteurs créés, doublons et rejetés avec le motif de chaque ligne.
5. Vérifiez dans `/admin/historial?tipo=paquetes&estado=en_porteria` que les nouveaux colis apparaissent. Ils se livrent normalement à la guérite avec QR, code ou recherche; ils ont un code court et pas de photo parce qu’ils ont été enregistrés sur papier. La livraison, la confirmation, le litige et la conservation suivent le même flux que tout autre colis.
6. Vérifiez le **Journal des modifications** dans `/admin/historial` : l’importation consigne qui l’a faite, quand, combien de lignes ont été créées, dupliquées ou rejetées, et la référence du fichier (nom et hachage). Le contenu des lignes n’est pas conservé dans ce journal.

### Limites, erreurs et fichier vide

- Taille maximale du fichier : **1 Mo**; maximum **1000 lignes de données** (sans compter l’en-tête). Le fichier est lu avec un plafond et un fichier plus grand est rejeté par une erreur contrôlée sans rien importer.
- Un fichier vide, un fichier sans lignes de données, un fichier avec un en-tête invalide ou un fichier non UTF-8 est rejeté en entier avec un message clair; aucun colis n’est créé.
- Chaque ligne invalide est signalée avec son numéro de ligne et son motif; les autres lignes valides sont quand même importées. Aucune ligne n’est importée en silence.
- Les erreurs de l’API répondent `400` avec le détail traduit dans la langue active.

### Idempotence : téléverser le même fichier de nouveau

Chaque ligne valide reçoit une clé persistée sur le colis :

- Si la ligne a `marca_unica`, la clé est cette marque.
- Sinon, c’est un hachage déterministe de la date, du type de destinataire, de la destination, de la description, du numéro de suivi, du récepteur, du cellulaire et des données du destinataire.

Avant de créer un colis, la clé est vérifiée et l’importation vérifie qu’aucun autre colis à la guérite n’a le même numéro de suivi. Téléverser le même fichier de nouveau ne crée aucun colis : chaque ligne apparaît comme doublon. Une ligne répétée dans le même fichier est aussi marquée comme doublon, et un numéro de suivi d’un colis encore à la guérite (par exemple, un colis enregistré en ligne avant la panne) empêche la duplication. Un numéro de suivi d’un colis livré, annulé ou historique peut être réutilisé dans une autre réception; si la ligne n’a pas de `marca_unica`, la clé de ligne empêche encore de dupliquer la même réception exacte. Une ligne dont le contenu change sans `marca_unica` ni numéro de suivi est considérée comme un autre colis; pour corriger une ligne déjà importée, modifiez-la depuis l’historique ou enregistrez-la de nouveau seulement si c’est vraiment un autre colis.

### Aucune notification automatique

Les colis importés d’une contingence ne déclenchent ni avis immédiat ni rappels périodiques au résident par WhatsApp ou courriel. Le résident les voit dans son application et la guérite les livre par le flux normal. Cette règle est délibérée pour ne pas inonder les résidents d’avis tardifs pour des colis déjà arrivés pendant la panne.

## Référence technique

- Écran : `GET /admin/paquetes/csv` (rôle `admin` seulement). Modèle :
  `GET /admin/paquetes/plantilla.csv` (rôle `admin` seulement).
- API : `POST /api/admin/paquetes/csv/preview` et `POST
  /api/admin/paquetes/csv/importar`, avec `multipart/form-data` et le champ `file`; les deux exigent une session `admin` de l’immeuble.
- Implémentation : [`app/paquetes_csv.py`](../app/paquetes_csv.py). Nouveaux champs sur `packages` : `recibido_por`, `clave_contingencia` (index unique par `conjunto_id`) et `importado_contingencia`; la migration est idempotente sur SQLite et PostgreSQL.
- L’avis immédiat et le balayage des rappels excluent `importado_contingencia=True`.
- Tests : [`tests/test_paquetes_csv_244.py`](../tests/test_paquetes_csv_244.py).
