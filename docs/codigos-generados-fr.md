# Codes générés : QR ou code à barres

[Español](codigos-generados.md) | [English](codigos-generados-en.md) | [Português](codigos-generados-pt.md) | Français

Les laissez-passer de visite et les codes de réclamation de colis sont générés dans deux formats possibles : **QR** ou **code à barres Code128**. L’administration de l’immeuble choisit le format et il s’applique à tous les rôles de l’immeuble. Le format par défaut est le code à barres. Les scanners de la guérite acceptent toujours les deux formats.

## Où il est choisi

Dans **Mon profil** (`/cuenta`), section **Format des codes de l’immeuble**, l’administration de l’immeuble (rôle `admin`) a deux options exclusives :

- **Code à barres** (valeur `barras`, défaut) : le code porte le code court avec un horodatage.
- **QR** (valeur `qr`) : le code porte le jeton signé que l’application utilisait déjà.

La préférence est enregistrée sur l’immeuble (`conjuntos.formato_codigo`) et se lit/écrit avec `PATCH /api/perfil` (`{"formato_codigo": "qr"|"barras"}`). Seul le rôle `admin` peut envoyer ce champ; tout autre rôle reçoit `403` et le format de l’immeuble ne change pas. Envoyer `null` ou `""` comme administration le réinitialise à `barras`. La réponse renvoie le format effectif dans `formato_codigo`. Les changements sont consignés dans le contrôle des modifications de l’immeuble.

Les autres comptes voient la section **Format des codes de l’immeuble** avec le format actuel et un avis : seule l’administration de l’immeuble peut le changer. Ces comptes n’ont pas de boutons radio ni de bouton d’enregistrement. La superadministration de la plateforme n’a pas de données opérationnelles et n’affiche pas ce contrôle.

Le format choisi par l’administration s’applique aux codes générés n’importe où dans l’immeuble, quel que soit le rôle qui les crée, réémet, partage ou télécharge :

| Écran / action | Rôle qui génère | Format effectif | Point de génération |
|---|---|---|---|
| Le résident crée, montre ou télécharge un laissez-passer de visite | Résident | Format de l’immeuble | `POST /api/visits`, `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Le garde enregistre une entrée manuelle, renvoie ou télécharge un laissez-passer | Garde | Format de l’immeuble | `POST /api/visits/manual`, `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| L’administration réémet ou télécharge un laissez-passer de visite | Admin | Format de l’immeuble | `GET /api/visits/{uuid}/pass`, `GET /api/visits/{uuid}/pass/imagen` |
| Le résident consulte un code de colis à la guérite | Résident | Format de l’immeuble | `GET /api/packages/mine` et `/residente` |
| Le résident, le garde ou l’administration montre une réclamation de colis | Résident, garde ou admin | Format de l’immeuble | `GET /api/packages/{uuid}/pass` |
| Le garde enregistre un colis de non-enregistré | Garde | Format de l’immeuble | `POST /api/packages/manual` |
| L’administration réémet une visite ou un colis depuis l’historique | Admin | Format de l’immeuble | `GET /api/visits/{uuid}/pass`, `GET /api/packages/{uuid}/pass` |

**Exception dans les avis de colis.** Tout avis par courriel ou WhatsApp (à un résident enregistré ou à un non-enregistré) inclut toujours le **QR signé** de réclamation, même lorsque l’immeuble utilise `barras` ; si l’immeuble utilise `barras`, il ajoute aussi le Code128 du code court. Le QR d’un non-enregistré est une solution de rechange qui ne dégage pas. Les autres codes générés suivent le format effectif.

Le QR pour activer la vérification en deux étapes (`/api/me/2fa/setup/start`) et les codes de pièces d’identité ne changent pas : ils ne dépendent pas de ce format.

## Contenu et unicité

```mermaid
flowchart TD
  A[Compte qui génère le code] --> B{conjuntos.formato_codigo == qr?}
  B -->|oui| T[Jeton signé avec uuid et horodatage]
  B -->|non| C[Code court + '-' + horodatage UTC en base36 de millisecondes]
  T --> I[PNG avec légende : Code et tour·appt]
  C --> I
  I --> S[Le garde scanne avec la caméra : QR ou Code128]
  S --> L{Est-ce un code court ou un code à barres?}
  L -->|non| V[Valider le jeton signé]
  L -->|oui| C2[Chercher le code court dans visites ou colis]
  C2 --> U[Valider l’horodatage dans la durée de vie du registre]
  U --> R[Traiter entrée/sortie ou afficher le colis]
```

- **QR** : le contenu est le même jeton signé que toujours (`uuid.timestamp.firma`), que le serveur valide par signature, validité et statut.
- **Code à barres** : Code128B encode le texte `CODIGO-TIMESTAMP`, par exemple `K7M2PA-1A2B3C`. `CODIGO` est le code court de six caractères du laissez-passer ou du colis; `TIMESTAMP` est l’heure d’émission UTC en base36 de millisecondes en majuscules. L’horodatage rend chaque émission unique et limite son usage à la durée de vie du registre.
- **Validation au scan** : quand le lecteur reçoit du texte sans points (un code court ou `CODIGO-TIMESTAMP`), le serveur sépare le code de l’horodatage, cherche la visite ou le colis dans l’immeuble du garde et exige que l’horodatage se situe entre la création du registre (marge de `5` minutes) et le moment du scan (même marge). Un code court saisi à la main sans horodatage fonctionne comme avant. La lecture de l’un ou l’autre format ne dépend pas de la valeur courante de `conjuntos.formato_codigo` : un QR déjà émis reste validé après le passage de l’immeuble au code à barres, et inversement.
- **Image et téléchargement PNG** : le code à barres utilise un module de `3` px et une
  hauteur de `120` px (environ `606` à `672` px de large), et le QR utilise `box_size=8`
  avec une zone calme de `4` modules pour rester lisible après la recompression JPEG des
  applications de livraison et de messagerie. La légende des visites affiche uniquement le
  code court, la destination avec les étiquettes configurées et l’expiration locale
  (`Valide jusqu’à`), sans PII (nom, pièce d’identité, contact, objet ni rôle libre); celle
  des colis conserve code et destination. La légende utilise `DejaVuSans-Bold.ttf`
  embarquée dans `app/static/fonts/` (couverture latine complète, licence dans
  `LICENSE-DejaVu.txt`). `GET /api/visits/{uuid}/pass/imagen` renvoie le PNG authentifié
  avec `Content-Disposition: attachment` (nom assaini), `Cache-Control: private, no-store`,
  `X-Content-Type-Options: nosniff`, `Cross-Origin-Resource-Policy: same-origin`, rejet des
  requêtes `cross-site` et limite de `40` téléchargements par minute par IP.
- **Code court manquant** : si le format est `barras` et qu’un registre n’a pas de code court, le générateur ne se rabat pas sur le QR : il lève une erreur. Les colis historiques reçoivent un code court au nettoyage du démarrage (`asignar_codigos_faltantes`).

## Sécurité et effet de livraison

Le code à barres utilise le **code court**, pas le jeton signé. Pour les visites, il fonctionne comme la saisie du code court pour l’entrée ou la sortie. Pour les colis, scanner un code à barres est traité comme une livraison par code : c’est une **solution de rechange valable** pour réclamer avec une webcam standard, mais **ce n’est pas aussi sûr que le QR**, car il ne porte pas la signature du résident et ne dégage pas le garde en cas de litige. L’écran de profil l’avertit avant de changer le format. Le code à barres est le format par défaut; le QR est le seul qui produit une livraison vérifiée (`metodo_entrega = "qr"`) pour un résident enregistré. Un QR ou un code à barres d’un colis non enregistré reste toujours `busqueda` et exige une pièce d’identité.

## Migration et source de vérité

La source de vérité est `conjuntos.formato_codigo` (`VARCHAR(10) NOT NULL`, défaut `barras`). `users.formato_codigo` était l’ancienne source; sa colonne peut encore exister dans des bases existantes, mais l’application ne la lit plus et ne l’écrit plus. Aucune colonne n’est supprimée et aucun registre opérationnel n’est touché.

La migration vit dans `app/main.py::_agregar_formato_codigo_conjunto()` et s’exécute depuis `_ensure_schema()` à chaque démarrage. Sur SQLite et PostgreSQL :

1. Si `conjuntos.formato_codigo` existe déjà, elle ne fait rien : un changement ultérieur de l’administration n’est pas écrasé par une ancienne valeur de `users.formato_codigo`.
2. Si elle manque, elle ajoute la colonne avec le défaut `barras` et, dans la même transaction, hérite du choix de l’administration pour chaque immeuble.
3. Pour hériter, elle prend l’administrateur ayant une valeur valide (`qr` ou `barras`) et le `users.id` le plus élevé, en préférant les administrateurs actifs aux inactifs, et écrit explicitement le format de chaque immeuble (y compris `barras`). Si aucun administrateur n’a de valeur valide, l’immeuble reste sur `barras`.
4. L’héritage se lit dans la transaction. Sur PostgreSQL, un verrou consultatif sérialise les démarrages concurrents des workers et `ADD COLUMN IF NOT EXISTS` évite de dupliquer la colonne; le deuxième worker attend, voit la colonne créée et ne réapplique pas l’héritage. Sur SQLite, les écritures sont sérialisées par la base; si deux démarrages entrent en collision avec la colonne déjà créée après la validation du gagnant, le perdant tolère l’erreur de colonne existante parce que l’`ALTER` et l’héritage du gagnant ont été validés ensemble. Un échec de verrou ou de connexion n’est pas masqué : le démarrage échoue avec l’erreur d’origine. L’`ALTER` et la mise à jour d’héritage sont validés ensemble; s’il n’existait aucun administrateur valide, la colonne garde la valeur par défaut `barras`.

`_ensure_schema()` exécute `_migrar_multiconjunto()` avant cette migration : dans une base antérieure au support multi-immeuble, l’immeuble par défaut existe déjà et `users.conjunto_id` est rempli lors de l’héritage du choix de l’administration, il n’est donc pas perdu.

Si un colis à la guérite n’a pas de code court au moment du listage, l’API ajoute `codigo_error: "error.api.registro_sin_codigo"` et `/residente` affiche l’avis traduit sans cacher le reste des colis.

## Où vit le code

- `app/codigos.py` : générateur QR et Code128, `formato_efectivo`, `codigo_barras_unico`, séparation et validation de l’horodatage.
- `app/static/fonts/DejaVuSans-Bold.ttf` et `LICENSE-DejaVu.txt` : police embarquée pour la légende; `app/codigos.py` la charge avant les polices système et `scripts/make_icons.py` l’utilise pour régénérer les icônes.
- `app/models.py` et `app/main.py` : colonne `conjuntos.formato_codigo`, migration avec défaut `barras` et héritage du choix de l’administration.
- `app/routers/api.py` : `PATCH /api/perfil` (seul `admin` change le `formato_codigo` de l’immeuble), génération dans les endpoints de visites et colis, et lecture des codes courts ou horodatés dans `/api/scan`, `/api/scan/qr` et `/api/packages/scan`.
- `app/templates/cuenta.html` et `app/static/js/cuenta.js` : sélecteur **Format des codes de l’immeuble** seulement pour l’administration; format actuel et avis pour les autres comptes.
- Gabarits et JS de résident, garde, colis, administration et `porteria.js` : format de l’image, libellés « Voir le code » / « Télécharger le code » et détection de code court/code à barres au scan.
- `app/static/js/escaneo_barras.js` : lecteur Code128 personnalisé qui décode le code à barres dans le navigateur en plus du QR.

## Vérification

```powershell
.venv\Scripts\python -m pytest tests/test_codigos_generados.py tests/test_configuracion_camara.py tests/test_escaneo_barras.py
```

`tests/test_codigos_generados.py` vérifie que seule l’administration voit et enregistre le format, que résidents et gardes reçoivent `403` et voient le format actuel sans contrôles, que le défaut est `barras`, que le format de l’immeuble s’applique au résident, au garde, aux colis et à l’historique et bascule vers le format opposé quand il change, que la migration conserve le choix de l’administration avec une règle déterministe, que les deux formats se scannent même après un changement de configuration et qu’un laissez-passer de visite et une réclamation de colis se décodent avec le lecteur Code128 personnalisé. Elle teste aussi que l’horodatage rend chaque code unique, qu’un horodatage ancien ou futur est rejeté et que les codes courts sans horodatage fonctionnent encore, que la légende charge la police embarquée quand les polices système manquent et que le libellé est traduit en anglais. La QA visuelle du format est dans [`docs/qa/qr-barras-248/README.md`](qa/qr-barras-248/README.md) et celle de la légende dans [`docs/qa/qr-leyenda-acentos/README.md`](qa/qr-leyenda-acentos/README.md).
