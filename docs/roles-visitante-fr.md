# Rôles du visiteur

[Español](roles-visitante.md) | [English](roles-visitante-en.md) | [Português](roles-visitante-pt.md) | Français

## Ce qu’il résout

Une visite est enregistrée avec un **rôle du visiteur** pour que la guérite, les résidents et l’administration sachent à qui ils ont affaire : un livreur n’est pas la même chose qu’un plombier, un membre de la famille ou un fournisseur. Le formulaire n’offrait avant que « Visiteur » et « Livreur »; il propose maintenant une liste de catégories courantes et l’option **Autre** avec un détail modifiable pour les cas qui ne cadrent pas.

Le rôle **n’accorde pas** de permissions et ne change pas la validation à la guérite : il classe la visite. Seule exception opérationnelle lors de la création par un résident (`/residente`) : choisir **Livreur ou messager** (`domiciliario`) rend le cellulaire et le courriel facultatifs, marque les deux champs comme **Facultatif** et adapte leurs aides pour télécharger l’image PNG et l’envoyer dans le clavardage d’une appli de livraison (comme Rappi), et présélectionne `2` heures si la durée n’a pas été modifiée manuellement; **Modifier le contact** reflète le rôle enregistré de la visite. Les autres rôles et les entrées manuelles en personne à la guérite exigent toujours un contact.

## Catégories par défaut

| Valeur enregistrée | Étiquette visible |
|---|---|
| `visitante` | Visiteur |
| `familiar` | Ami ou famille |
| `domiciliario` | Livreur ou messager |
| `trabajador` | Travailleur ou technicien |
| `servicio` | Service domestique |
| `proveedor` | Fournisseur |
| `salud` | Santé ou proche aidant |
| `mascotas` | Promeneur d’animaux |
| `otro` | Autre |

L’étiquette du champ est « Rôle du visiteur ». Les valeurs historiques `visitante` et `domiciliario` restent valides.

## Champ modifiable « Autre »

Quand le sélecteur vaut `otro`, le champ **Précisez le rôle** apparaît sous le sélecteur. Il est obligatoire tant qu’il est visible, accepte jusqu’à **60 caractères** et est enregistré dans `visits.visitor_role_otro`; `visits.visitor_role` enregistre toujours la valeur canonique `otro`.

```mermaid
flowchart TD
  F[Formulaire de visite] --> S{Rôle choisi}
  S -->|Catégorie par défaut| R[visitor_role = catégorie]
  S -->|Autre| C[Champ Précisez le rôle visible et obligatoire]
  C -->|Vide ou espaces seulement| E[400 : Écrivez le rôle]
  C -->|Plus de 60 caractères| L[400 : rôle trop long]
  C -->|Texte valide| O[visitor_role = otro + visitor_role_otro normalisé]
  R --> A[Visite enregistrée]
  O --> A
  A --> M[Étiquette lisible dans tableaux, guérite et Excel]
```

Quand le sélecteur passe à une catégorie par défaut, le champ se cache, s’efface et se désactive pour qu’un ancien détail ne soit pas soumis. Lorsqu’on modifie une visite dont la catégorie est `otro`, le formulaire montre le détail enregistré.

## Où il apparaît

La même macro Jinja (`app/templates/_rol_visitante.html`) et le même comportement dans `app/static/app.js` sont utilisés dans les quatre formulaires :

- `/residente` : **Nouvelle visite**.
- `/guarda` : **Entrée manuelle**.
- `/guarda` : **Modifier l’entrée manuelle** (champ Autre synchronisé dans `app/static/js/guarda_ingresos.js`).
- `/admin/historial` : **Modifier l’entrée manuelle** (synchronisé dans `app/static/js/admin_historial.js`).

Les tableaux de `/guarda`, `/residente` et `/admin/historial` montrent l’étiquette lisible du rôle; les messages de la guérite utilisent `visitor_role_label` et l’export Excel des entrées exporte la même étiquette. `GET /api/visits/mine`, `/api/visits` et les réponses de scan incluent `visitor_role`, `visitor_role_otro` et `visitor_role_label`.

## Validation et stockage

- La liste fermée vit dans `VISITOR_ROLES` et les étiquettes dans `VISITOR_ROLE_LABELS` (`app/models.py`). Les gabarits reçoivent `VISITOR_ROLE_OPTIONS` et `rol_visitante_label` de `app/routers/web.py`.
- Les points de terminaison de création par le résident, d’entrée manuelle et de modification par le garde ou l’administration utilisent `_rol_visitante()` dans `app/routers/api.py` : valide la catégorie, exige le détail quand elle vaut `otro`, réduit les espaces répétés et limite le texte à 60 caractères.
- La nouvelle colonne est `visits.visitor_role_otro VARCHAR(60)`, nullable. Sur les bases existantes, `_ensure_schema()` dans `app/main.py` la crée au démarrage.
- Lors de la modification, le détail précédent est effacé si le rôle n’est plus `otro`; le contrôle des modifications consigne le changement avec l’étiquette lisible du rôle.

## Tests

```powershell
.venv\Scripts\python -m pytest tests/test_roles_visitante.py tests/test_sintaxis_js.py -q
bun check
```

`tests/test_roles_visitante.py` couvre les options dans les formulaires, la création avec chaque catégorie, le détail « Autre » normalisé, la validation d’un rôle vide/long/invalide, l’effacement du détail lors du changement de catégorie en modification et la colonne du rôle dans l’export Excel.

La vérification UX/UI avec trois workers (garde, résident et administration) et les captures sont dans [`docs/qa/roles-visitante-160/`](qa/roles-visitante-160/).
