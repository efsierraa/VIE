# Pays et règles locales

[Español](paises.md) | [English](paises-en.md) | [Português](paises-pt.md) | Français

VIE enregistre le pays sur l’**immeuble** (`Conjunto.pais`) comme code ISO 3166-1 alpha-2 à deux lettres. Le pays n’est pas stocké sur l’organisation, le compte, la visite ou le colis : toutes les règles dépendant du territoire se résolvent avec l’immeuble qui possède le registre ou, lorsque la superadministration de la plateforme agit, avec l’immeuble créé ou géré.

## Portée actuelle

La liste initiale de pays activés inclut **la Colombie (`CO`)**, **le Mexique (`MX`)**, **les États-Unis (`US`)**, **le Canada (`CA`)** et **le Brésil (`BR`)**, dans cet ordre dans le sélecteur. Un code hors catalogue est rejeté avec `400` par l’API et n’apparaît pas dans les sélecteurs. Il n’y a pas de profils partiels ni de pays « en préparation ».

| Règle | Colombie (`CO`) | Mexique (`MX`) | États-Unis (`US`) | Canada (`CA`) | Brésil (`BR`) |
|---|---|---|---|---|---|
| Code ISO | `CO` | `MX` | `US` | `CA` | `BR` |
| Nom visible | Colombie | Mexique | États-Unis | Canada | Brésil |
| Préfixe cellulaire | `57` | `52` | `1` | `1` | `55` |
| Cellulaire national | 10 chiffres; doit commencer par `3` pour WhatsApp | 10 chiffres | 10 chiffres | 10 chiffres | 11 chiffres (indicatif + 9 chiffres de mobile) |
| Contact enregistré | 7 à 15 chiffres; les numéros nationaux de 10 chiffres reçoivent `57` | 7 à 15 chiffres; les numéros nationaux de 10 chiffres reçoivent `52` | 7 à 15 chiffres; les numéros nationaux de 10 chiffres reçoivent `1` | 7 à 15 chiffres; les numéros nationaux de 10 chiffres reçoivent `1` | 10 à 15 chiffres; les numéros nationaux de 11 chiffres reçoivent `55` |
| WhatsApp | 10 à 15 chiffres; les fixes avec `57` ne commençant pas par `3`, les numéros ambigus et les numéros de 7–9 chiffres sont ignorés; les numéros internationaux explicites de 11–15 chiffres sont conservés | 10 à 15 chiffres; les numéros nationaux de 10 chiffres reçoivent `52`; les numéros internationaux explicites de 11–15 chiffres sont conservés | 10 à 15 chiffres; les numéros nationaux de 10 chiffres reçoivent `1`; les numéros internationaux explicites de 11–15 chiffres sont conservés | 10 à 15 chiffres; les numéros nationaux de 10 chiffres reçoivent `1`; les numéros internationaux explicites de 11–15 chiffres sont conservés | 12 à 15 chiffres; les numéros nationaux de 11 chiffres reçoivent `55`; les numéros internationaux explicites de 12–15 chiffres sont conservés |
| Pièces | `CC` (carte d’identité de citoyenneté), `CE` (carte d’étranger), `PAS` | `INE` (carte électorale), `CURP`, `PAS` | `DL` (permis de conduire), `ID` (carte d’État), `PAS` | `DL` (permis de conduire), `PID` (carte d’identité provinciale), `PAS` | `CPF` (défaut), `RG` (Registro Geral), `CNH` (Carteira Nacional de Habilitação), `PAS` |
| Type par défaut | `CC` | `INE` | `DL` | `DL` | `CPF` |
| Zone horaire du profil | `America/Bogota` | `America/Mexico_City` | `America/New_York` | `America/Toronto` | `America/Sao_Paulo` |
| Exemple de cellulaire | `p. ex. 300 123 4567` | `p. ex. 55 1234 5678` | `p. ex. 212 555 1234` | `p. ex. 416 555 1234` | `p. ex. 11 91234 5678` |

Au Brésil, un numéro avec le préfixe `55` ne fonctionne pour WhatsApp que si la partie nationale est `indicatif + 9 + 8 chiffres` (mobile); les fixes avec `55` sont écartés comme en Colombie.

Les États-Unis et le Canada partagent le préfixe `1` : VIE ne distingue pas les deux pays par leurs chiffres. Un numéro national de 10 chiffres reçoit `1` dans l’un ou l’autre profil, et un contact enregistré dans un immeuble `US` reste valable comme numéro national dans `CA` et inversement. Aucune validation NANP supplémentaire n’est appliquée uniquement pour le Canada.

Les nouveaux types `INE`, `CURP`, `DL`, `PID`, `ID`, `CPF`, `RG` et `CNH` n’ont pas de lecteur de code propre au pays : l’interface cache le scan, demande le numéro manuellement et une photo justificative. `PID` est la carte d’identité provinciale canadienne; les formats provinciaux varient et peuvent contenir des traits d’union, c’est pourquoi l’application demande de les omettre avec les espaces et refuse le numéro s’ils sont écrits. Le Canada ne recueille ni le numéro d’assurance sociale (NAS) ni les cartes de santé provinciales. `PAS` n’offre pas non plus de lecteur dans l’interface; sa puce NFC n’est pas lue dans un navigateur. `CC` et `CE` conservent les lecteurs PDF417/QR/MRZ de la Colombie. Les codes de pièce sont globaux et stables : un registre enregistré avec un type que le pays actuel n’offre plus conserve son étiquette et sa validation historique.

**Zone horaire du profil :** chaque profil utilise une zone IANA par défaut pour tout le pays. Le Mexique est représenté par `America/Mexico_City`, les États-Unis par `America/New_York`, le Canada par `America/Toronto` et le Brésil par `America/Sao_Paulo`. L’immeuble peut choisir une autre zone sélectionnée de son pays (voir ci-dessous).

## Zone horaire par immeuble

Chaque immeuble stocke une zone horaire IANA facultative dans `Conjunto.zona_horaria` (`VARCHAR(64)`, `NULL` par défaut). Une valeur `NULL` hérite de la zone par défaut du profil du pays (`Conjunto.pais`) : `America/Bogota` en Colombie, `America/Mexico_City` au Mexique, `America/New_York` aux États-Unis, `America/Toronto` au Canada et `America/Sao_Paulo` au Brésil. L’administration de l’immeuble peut choisir une autre zone sélectionnée de son pays pour les territoires à plusieurs zones (par exemple `America/Cancun` ou `America/Monterrey` au Mexique, `America/Los_Angeles` aux États-Unis, `America/Vancouver`, `America/Edmonton`, `America/Halifax` ou `America/St_Johns` au Canada, ou `America/Manaus`, `America/Cuiaba`, `America/Rio_Branco` et `America/Noronha` au Brésil). Le Canada dispose de quatorze zones sélectionnées : `America/Toronto`, `America/Vancouver`, `America/Edmonton`, `America/Winnipeg`, `America/Regina`, `America/Whitehorse`, `America/Yellowknife`, `America/Iqaluit`, `America/Moncton`, `America/Halifax`, `America/St_Johns`, `America/Goose_Bay`, `America/Cambridge_Bay` et `America/Rankin_Inlet`; chacune a son étiquette `zona.lugar.<IANA>` dans les quatre catalogues.

La liste sélectionnée vit dans `ZONAS_POR_PAIS` (`app/paises.py`) pour chaque pays activé. À l’enregistrement, la zone doit appartenir au catalogue du pays de l’immeuble et exister dans `zoneinfo`; les chaînes arbitraires ne sont pas acceptées. À la lecture, `zona_horaria_efectiva(conjunto)` utilise la zone enregistrée si c’est un identifiant IANA valide, même historique et hors liste; si elle est `NULL` ou invalide, elle revient à la zone du profil du pays et finalement à la Colombie. Les instances `ZoneInfo` sont mises en cache par nom. L’origine effective est « selon le pays » lorsqu’elle est héritée ou « personnalisée » lorsqu’il y a une surcharge valide.

Tout ce qui dépend de l’heure locale utilise la zone effective de l’immeuble : dates et heures affichées (`fmt_dt`/`fmt_date`), « aujourd’hui » à l’écran, limites de jour de l’historique, métriques et exportations, `fecha_hoy`, rappels de colis et leur clé journalière, et validation, aperçu et formatage des dates du CSV de contingence. Les données navigateur (`data-perfil-pais`, `perfil_ui` et `perfil_json`) portent la zone effective de l’immeuble. Les horodatages enregistrés restent en UTC, et changer la zone ne modifie pas les instants existants; les expirations, QR et jetons de sécurité ne sont pas réinterprétés en heure locale.

**Limite journalière de l’assistant d’assistance (#212) :** la limite de requêtes reste globale pour toute la plateforme et se réinitialise à minuit UTC; elle ne se réinitialise ni ne se découpe par zone horaire d’immeuble (décision explicite de #258).

## Migration et registres existants

`_ensure_schema()` ajoute la colonne `pais VARCHAR(2) NOT NULL DEFAULT 'CO'` en SQLite et PostgreSQL de façon idempotente, avant toute lecture ORM. L’`ALTER` et la normalisation des lignes nulles se font une seule fois, dans la même transaction; si la colonne existe déjà, le démarrage n’ouvre pas de transaction d’écriture. Les immeubles existants restent sur `CO`, et leurs visites, colis, comptes, pièces, signatures, photos et historique ne sont ni réécrits ni revalidés.

La valeur par défaut vient de `PAIS_DEFECTO` dans `app/paises.py`; le modèle `Conjunto` et la migration utilisent la même constante. L’import du module valide que chaque code de `PAISES_HABILITADOS` a un profil dans `PERFILES`, que le pays par défaut est activé et que ses types de pièces existent dans `REGISTRO_DOCUMENTOS`. Un code historique ou désactivé sur un immeuble existant ne casse pas le rendu : `perfil_seguro` et `perfil_json` reviennent explicitement à la Colombie. `zona_horaria_de` renvoie une instance `ZoneInfo` mise en cache par nom; les filtres de date des gabarits résolvent le profil depuis `perfil`, `user` ou le `conjunto` du contexte avant de revenir à la valeur par défaut documentée.

Lors de la modification d’un registre historique :

- Si le cellulaire ou la pièce ne change pas, la valeur enregistrée est conservée sans revalidation, même si elle ne respecte pas la règle actuelle.
- Si le champ change, il est validé avec le pays actuel de l’immeuble.
- Les étiquettes des types de pièces viennent du registre global (`REGISTRO_DOCUMENTOS`), pas de la liste du pays actuel : un registre avec un type que le pays n’offre plus s’affiche encore avec son nom et son étiquette.
- Changer le pays d’un immeuble ne bloque pas l’opération à cause de visites ou colis actifs et ne modifie pas les données déjà enregistrées.

## Permissions

Seule la superadministration de la plateforme crée les immeubles et change `pais` depuis `/plataforma`. L’administration de l’immeuble voit le pays en lecture seule dans `/admin/cuentas`; toute tentative de changement par l’administration, la guérite, le résident ou le personnel de piscine renvoie `403`.

## Interface

### Recommandation de consultation UI/UX et décision finale

Les trois consultations UI/UX de #226 ont convenu du même dessin et le coordinateur l’a adopté comme décision finale :

- **Niveau :** un seul champ `pais` sur l’immeuble. L’organisation peut avoir des immeubles dans différents pays; le pays n’est pas dupliqué sur les comptes, visites ou colis.
- **Modification :** seule la superadministration le change dans `/plataforma`, avec un sélecteur `<select name="pais" required>` dans « Nouvel immeuble » et dans la modification d’immeuble. Les options viennent du catalogue serveur et montrent le pays et l’indicatif (`Colombie (+57)`, `Mexique (+52)`, `États-Unis (+1)`, `Canada (+1)`, `Brésil (+55)`). La création présélectionne `CO`; l’interface envoie toujours le pays explicite. Le sélecteur de pays n’affiche pas de drapeaux; le drapeau du Canada (`bandera-ca.svg`) appartient au sélecteur de langue française.
- **Changement :** changer le pays d’un immeuble existant demande une confirmation explicite et avertit que les données déjà enregistrées ne sont pas modifiées. Le changement est consigné dans le journal des modifications et la page se recharge avec le focus sur l’immeuble.
- **Lecture :** la carte de l’immeuble montre le pays comme une puce et la recherche de la plateforme le trouve. `/admin/cuentas` montre « Pays : Colombie » dans la ligne de contexte de l’immeuble et utilise le placeholder et l’aide du profil, sans sélecteur. `/cuenta` montre « Pays : Colombie » dans « Mes données » lorsque le compte a un immeuble; la superadministration sans immeuble n’affiche pas de pays.
- **Formulaires opérationnels :** `/guarda`, `/guarda/paquetes`, `/residente`, `/piscina` et `/login` n’ont pas de champ pays. Ils adaptent seulement les placeholders, les étiquettes de pièces, l’aide et les textes du profil. `/admin` ne change pas.
- **JavaScript :** le profil du pays arrive par `data-perfil-pais` et alimente le sélecteur de type, l’aide, les étiquettes et le comportement de scan. Un type sans lecteur n’offre pas de scan et conserve le numéro manuel et la photo. Si la page manque l’attribut ou si le profil manque `tipos`, le client utilise un repli explicite : il dérive les options manuelles de `etiquetas_tipo` ou montre un seul type générique; jamais un sélecteur vide. Les types historiques absents du profil sont montrés en mode manuel, sans méthodes de code ni scan.
- **Gabarits :** les macros de livraison et le dialogue de vérification reçoivent le `perfil` explicitement résolu par le gabarit qui les utilise; ils ne résolvent pas `user` eux-mêmes. `/admin/cuentas` évalue le canal de chaque compte avec le profil de son propre immeuble, et la requête charge `User.conjunto` avec `joinedload`.
- **Mobile et ordinateur :** les nouveaux formulaires réutilisent les classes existantes (`form inline form-conjunto`) : à 390 px ils s’empilent à pleine largeur avec des cibles tactiles de 44 px, et à 610/1100 px les lignes s’enroulent sans défilement horizontal.

### Vérification du rendu

Les tests de `tests/test_paises.py` vérifient le sélecteur, la puce et la recherche dans `/plataforma`; le pays en lecture seule dans `/admin/cuentas` et `/cuenta`; l’absence de sélecteur sur les pages opérationnelles et `/login`; que les pages opérationnelles servent le profil au JavaScript; qu’un pays historique invalide ne casse pas le rendu; et le repli client sans profil ou avec `tipos` vide. La vérification visuelle de `/plataforma` dans Chrome headless à 390, 610 et 1100 px, avec une session de superadministration et les quatre langues, est dans [`docs/qa/canada-277/README.md`](qa/canada-277/README.md) : elle confirme les cinq options du sélecteur, l’étiquette localisée du Canada et l’absence de débordement horizontal.

## Ajouter un nouveau pays

1. **Types de pièces :** si le pays a besoin de types inexistants, ajoutez leur `TipoDocumento` dans `REGISTRO_DOCUMENTOS` de `app/paises.py` avec nom, étiquette courte, expression régulière du numéro, message d’erreur, méthodes de code acceptées, lecteurs, mode clavier, indices et aide. Ne retirez pas les types historiques du registre.
2. **Profil :** créez son `PerfilPais` dans `PERFILES` avec préfixe (un à trois chiffres), longueurs de cellulaire, `movil_nacional_empieza` (vide si le pays ne sépare pas de préfixe mobile), `ambiguo_nacional` (vrai seulement si un numéro national commençant par l’indicatif doit rester ambigu), zone horaire, placeholder et textes d’aide dans les quatre catalogues de langue.
3. **Catalogue :** ajoutez le code à `PAISES_HABILITADOS` dans l’ordre où il doit apparaître dans le sélecteur.
4. **Lecteur :** si le pays a besoin d’un format de code que VIE ne lit pas encore, ajoutez la méthode dans `app/documentos.py` et `app/static/js/identificacion.js`. Le profil indique quels types ont un lecteur; ceux qui n’en ont pas gardent le numéro manuel et la photo.
5. **Tests :** ajoutez des cas pour la normalisation des cellulaires, les pièces, les étiquettes, la zone horaire et le rendu du sélecteur. Gardez `python -m pytest -q` et `node --check` en vert.
6. **Documentation :** mettez à jour ce fichier, `docs/documentos-identidad.md`, `docs/whatsapp-twilio.md`, `README.md` et `/acerca`, en espagnol, anglais, portugais et français.

Ne faites pas entrer un pays dans le catalogue sans profil, validations, tests et documentation : l’application n’affiche pas de pays incomplets.

## Tests

- `tests/test_paises.py` : catalogue initial CO/MX/US/CA/BR, profils et configuration JS pour les cinq pays, numéros nationaux et internationaux (dont le `+1` partagé entre les États-Unis et le Canada), pièces et étiquettes globales (dont `PID`), migration d’une base existante, compatibilité historique, permissions de l’API, création/modification avec audit, rendu de `/plataforma`, `/admin/cuentas`, `/cuenta` et des pages opérationnelles, repli sûr pour un pays historique invalide, validation mobile lors de la modification des comptes, repli JS sans profil et zone horaire. Il couvre le rendu du Canada dans `/guarda`, `/admin`, `/admin/cuentas` et `/cuenta`.
- `tests/test_zona_horaria.py` : zone par défaut et zones sélectionnées du Canada, validation, options traduites et changement de pays.
- `tests/test_paquetes_csv_244.py` : l’importation CSV valide le cellulaire avec le profil de l’immeuble propriétaire (régression de la Colombie et cas Canada).
- `tests/test_idiomas.py` : parité des quatre catalogues et nouvelles clés pour le Canada, `PID` et les zones.
- `tests/test_sintaxis_js.py` : `node --check` pour chaque fichier JS.
- `tests/test_paises.py::test_identificacion_js_tiene_fallback_explicito_sin_perfil` : exécute `identificacion.js` dans Node avec un DOM minimal et vérifie les options et le type par défaut quand le profil ou `tipos` manque.
