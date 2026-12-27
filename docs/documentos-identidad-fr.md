# Documents d’identité dans VIE

[Español](documentos-identidad.md) | [English](documentos-identidad-en.md) | [Português](documentos-identidad-pt.md) | Français

Les champs qui demandent une identification — entrée manuelle et modification de visite dans `/guarda`, nouvelle visite dans `/residente`, modification dans `/admin/historial` et réclamation d’un colis de non-enregistré dans `/guarda/paquetes` — acceptent les types de pièces du pays de l’immeuble. En Colombie, les cartes d’identité offrent **recevoir la pièce par son code** comme méthode recommandée; au Mexique, aux États-Unis, au Canada et au Brésil, les types initiaux sont manuels avec photo justificative.

La recherche sur les documents (formats, codes lisibles et limites des navigateurs) est dans [`outputs/identificacion-documentos-co.md`](../outputs/identificacion-documentos-co.md).

Le pays de l’immeuble (`Conjunto.pais`, voir [`docs/paises-fr.md`](paises-fr.md)) décide quels types de pièces sont offerts pour les nouveaux registres et avec quelles règles. La liste initiale active la Colombie (`CO`), le Mexique (`MX`), les États-Unis (`US`), le Canada (`CA`) et le Brésil (`BR`). Les étiquettes des types historiques viennent du registre global de `app/paises.py`, pas de la liste du pays actuel; modifier un enregistrement sans changer sa pièce conserve la valeur enregistrée sans la revalider.

Quand le contenu identifie lui-même le type, ce type dérivé a priorité sur le sélecteur : PDF417 correspond à `CC` et MRZ TD3 à `PAS`. Pour un QR opaque ou une MRZ TD1/TD2, le serveur valide le type choisi contre les types activés du profil. Un PDF417 ou un passeport non activé dans le pays est rejeté avec un message spécifique.

## Types de pièces

| Type | Code enregistré | Numéro | Ce que fait VIE |
|---|---|---|---|
| Carte d’identité de citoyenneté (défaut) | `CC` | 3 à 10 chiffres | Reçoit par PDF417 de la carte jaune ou par QR de la carte numérique; s’il n’y a pas de code lisible, photo justificative |
| Carte d’identité d’étranger | `CE` | 3 à 15 lettres ou chiffres | Reçoit par QR de la carte d’étranger (enregistré comme preuve) et demande le numéro; s’il n’y a pas de code, photo justificative |
| Passeport | `PAS` | 4 à 20 lettres ou chiffres | Le numéro est saisi et une photo de la page des données est prise en appui; la puce NFC n’est pas lue dans le navigateur |

Le Mexique (`MX`) offre `INE` (défaut, 10 à 20 lettres ou chiffres), `CURP` (18 caractères) et `PAS`; les États-Unis (`US`) offrent `DL` (défaut, 4 à 20 lettres ou chiffres), `ID` (4 à 20 lettres ou chiffres) et `PAS`; le Canada (`CA`) offre `DL` (défaut, permis de conduire, 4 à 20 lettres ou chiffres), `PID` (carte d’identité provinciale, 4 à 20 lettres ou chiffres, enregistrée en majuscules) et `PAS`; le Brésil (`BR`) offre `CPF` (défaut, 11 chiffres), `RG` (Registro Geral, 5 à 14 lettres ou chiffres, enregistré en majuscules), `CNH` (Carteira Nacional de Habilitação, 11 chiffres) et `PAS`. Ces types n’ont pas de lecteur de code dans l’interface : ils demandent un numéro manuel et une photo justificative. Les formats provinciaux canadiens varient et peuvent contenir des traits d’union : l’application demande de les omettre avec les espaces et refuse le numéro s’ils sont écrits. Le Canada ne recueille ni le numéro d’assurance sociale (NAS) ni les cartes de santé provinciales.

Sans type explicite, l’API utilise le type par défaut du pays (`CC` en Colombie, `INE` au Mexique, `DL` aux États-Unis, `DL` au Canada, `CPF` au Brésil). Les registres historiques conservent leur type et leur étiquette.

## Comment la carte d’identité est reçue

```mermaid
flowchart TD
  A[Champ d’identification] --> B{Type de pièce}
  B -->|Carte d’identité de citoyenneté| C[Recevoir avec le code de la carte]
  B -->|Carte d’identité d’étranger| C
  B -->|Passeport| H[Saisir le numéro : le NFC n’est pas lu dans le navigateur]
  C --> D[Scanner avec la caméra ou un lecteur 2D]
  D --> E{Quel code est-ce?}
  E -->|PDF417 de la carte jaune| F[Lit numéro, prénoms et nom; compare avec l’étiquette ou le formulaire; remplit les noms vides]
  E -->|QR de la carte numérique ou d’étranger| G[Enregistre un HMAC du code comme signature; demande le numéro]
  E -->|Zone MRZ comme texte| I[Valide les chiffres de contrôle; remplit numéro et noms]
  F --> J[Formulaire prêt à enregistrer]
  G --> J
  I --> J
```

### PDF417 de la carte jaune

Le revers de la carte jaune à hologrammes porte un PDF417. VIE essaie de le lire avec la caméra ou avec un lecteur USB 2D en mode clavier. La caméra d’identification utilise le même processus que les lecteurs QR et codes à barres : caméra choisie dans **Paramètres de la caméra** (le dialogue existe dans `/guarda`, `/guarda/paquetes` et `/developer`; la préférence est partagée dans ce navigateur), vidéo haute résolution (1920×1080 idéal), mise au point continue, exposition et balance des blancs lorsque la piste les expose, et la pastille de zoom partagée (`1×`–`10×` natif si la caméra le permet, ou zoom numérique par recadrage central). Pour décoder, il utilise `BarcodeDetector` avec les formats `qr_code` et `pdf417` lorsque le navigateur les prend en charge; sinon il utilise `jsQR` pour le QR haute densité de la carte numérique et le décodeur inclus (`html5-qrcode`/ZXing) pour PDF417, en appliquant d’abord le recadrage de zoom numérique et en réessayant.

- Si le formulaire de prénoms et nom est vide, il le remplit.
- S’il a déjà des noms (ou s’il s’agit d’une réclamation de colis avec les noms de l’étiquette), il les vérifie et affiche « correspond » ou « ne correspond PAS ».

La disposition des octets et les décalages des champs viennent d’un dépôt ouvert unique (rétro-ingénierie, pas une spécification officielle); la lecture par caméra ou lecteur 2D doit être validée avec de vraies cartes d’identité de différentes générations. Le parseur accepte du contenu avec octets NUL (caméra ou lecteur 2D), avec NUL réduits et sans NUL (lecteurs HID qui écartent les caractères de contrôle; dans ce cas il ne peut récupérer que le numéro de la pièce). Un lecteur HID clavier ne conserve pas le remplissage nécessaire pour réparer les champs par position. Détails des champs et décalages dans [`app/documentos.py`](../app/documentos.py).

### QR de la carte numérique et de la carte d’étranger

La carte numérique en polycarbonate remplace le code à barres par un **QR chiffré** contenant des données de sécurité et biométriques, lisibles seulement par des appareils autorisés; la carte d’étranger porte aussi un code bidimensionnel. VIE **ne déchiffre pas** ce QR et ne le valide pas auprès de la Registraduría ni de Migración Colombia : il n’existe pas d’API publique pour le faire.

Ce qu’elle fait :

1. Capture le contenu du QR avec la caméra et l’envoie au serveur.
2. Le serveur renvoie un **HMAC-SHA-256** du contenu (la « signature ») et l’enregistre comme preuve dans le registre (`id_firma` dans les visites, `firma_doc_tercero` dans les colis). Le contenu brut n’est pas conservé.
3. Il demande de saisir le numéro inscrit sur la pièce. Ce numéro est enregistré avec le type (`CC` ou `CE`), la méthode `qr` et la signature.

L’interface évite de promettre une vérification d’authenticité : elle parle de la « signature » ou de la « preuve » du code scanné et de la correspondance des noms, pas d’une vérification officielle.

### MRZ

La carte numérique et la carte d’étranger portent une zone lisible par machine TD1 au revers; les passeports portent une TD3. Quand la MRZ arrive comme texte à `POST /api/documentos/analizar` (par exemple depuis un OCR ou collée par la personne), VIE valide les chiffres de contrôle du numéro, de la naissance et de l’expiration, extrait prénoms et nom, et sur la carte d’identité colombienne prend le NUIP de 10 chiffres dans les données optionnelles de la ligne 2. L’interface actuelle ne fait pas d’OCR de la MRZ : le lecteur de caméra vise le QR et le PDF417.

### Passeport et NFC

La puce du passeport électronique suit l’ICAO Doc 9303 : elle utilise ISO-DEP et des commandes ISO 7816 avec BAC ou PACE. **Un navigateur Web ne peut pas la lire** : Web NFC n’échange que des messages NDEF; WebUSB bloque la classe Smart Card (0x0B) des lecteurs CCID; WebHID ne s’applique pas; et l’API Web Smart Card n’existe que dans ChromeOS pour les Isolated Web Apps. Pour cette raison, lorsque **Passeport** est choisi, VIE cache le bouton de scan, explique que la puce NFC ne peut pas être lue depuis le navigateur et demande de saisir le numéro tel qu’il apparaît sur la pièce.

## Photo justificative de la pièce

Quand la pièce n’a pas de code lisible (passeport, carte endommagée ou pièce sans code) ou lorsque l’opérateur veut une copie supplémentaire, le champ **Identification** permet **Prendre la photo de la pièce** :

- La photo est prise avec la caméra de bureau dans un dialogue avec aperçu (**Capturer la photo** remet un JPEG de l’image) ou avec la caméra native du téléphone en mobile (`capture="environment"`); un fichier JPEG/PNG/WEBP peut aussi être choisi. Sur bureau, le dialogue demande la caméra enregistrée dans **Paramètres de la caméra** (ce dialogue existe dans `/guarda`, `/guarda/paquetes` et `/developer`; la préférence est partagée dans ce navigateur); si elle n’est pas disponible, il utilise la caméra automatique, l’avertit et conserve la préférence. Sur mobile, le sélecteur natif n’accepte pas `deviceId`. Elle est compressée dans le navigateur, et le serveur la valide de nouveau avec Pillow : limites de taille et de pixels, réencodage en JPEG et suppression des EXIF/GPS. Le format HEIC ou l’original n’est pas conservé.
- **Obligatoire** lorsqu’il n’y a pas de code lisible; **facultative** lorsqu’un PDF417, un QR ou une MRZ a déjà été scanné. Sans code, la méthode est `foto` et le serveur calcule une signature d’intégrité HMAC-SHA-256 sur le JPEG normalisé (`firma_foto_documento`). Avec un code, la méthode et la signature sont celles du code et la photo reste comme copie de secours.
- L’image est conservée **chiffrée** (Fernet avec une clé dérivée de `VIE_SECRET`) dans la table `document_evidence_photos`, séparée de la photo du colis et de sa suppression à 30 jours. Elle est associée à une visite ou à un colis par `entity_type` et `entity_uuid`, et expire après **12 mois** (`expires_at`), purgée lors du balayage de démarrage, de la rétention manuelle ou de la purge du registre propriétaire.
- La photo ne peut être vue que par **le garde ou l’administration du même immeuble** aux routes `GET /api/visits/{uuid}/documento-foto` et `GET /api/packages/{uuid}/documento-foto`, avec `Cache-Control: private, no-store` et la requête consignée. Elle n’est pas intégrée au HTML/JSON ni exposée au résident; la liste montre un lien « Voir la photo de la pièce ».
- La photo appuie une révision humaine : aucun QR n’est déchiffré, aucune reconnaissance biométrique n’est faite et l’authenticité du document n’est pas validée. La comparaison ultérieure de code s’applique seulement aux méthodes `pdf417`, `qr` et `mrz`; pour `foto`, la comparaison répond `verificable: false`.
- La clé de chiffrement est dérivée de `VIE_SECRET` : changer le secret empêche de déchiffrer les photos existantes (elles restent jusqu’à l’expiration ou la purge).
- Dans `/guarda`, l’entrée manuelle d’un visiteur non enregistré exige une preuve : un code lisible s’il existe ou une photo s’il n’y en a pas; elle ne peut pas être terminée avec le numéro saisi seul. La même règle s’applique à la réclamation d’un colis de non-enregistré. Dans une nouvelle visite d’un résident, l’identification est facultative et le numéro est enregistré comme référence manuelle sans exiger de code ni de photo, car le résident ne dispose normalement que du numéro; lors d’une modification ou d’un changement de pièce depuis la guérite, les règles de preuve de modification s’appliquent.

## Preuve enregistrée

| Champ dans les visites | Champ dans les colis | Valeurs |
|---|---|---|
| `id_tipo` | `tipo_doc_tercero` | Code du registre global (`CC`, `CE`, `DL`, `PID`, `ID`, `INE`, `CURP`, `CPF`, `RG`, `CNH`, `PAS`) |
| `id_metodo` | `metodo_doc_tercero` | `manual` (héritage), `pdf417`, `qr`, `mrz`, `foto` |
| `id_firma` | `firma_doc_tercero` | HMAC-SHA-256 (64 hex) du code scanné ou de la photo normalisée; vide dans les registres manuels historiques |
| `document_evidence_photos` | `document_evidence_photos` | Photo chiffrée, MIME, qui l’a prise, date de capture et expiration à 12 mois |

La méthode et la signature doivent être cohérentes : une méthode de code exige la signature renvoyée par `/api/documentos/analizar`; une méthode `foto` exige la photo normalisée et sa signature d’intégrité calculée par le serveur; un numéro sans signature est `manual` (héritage seulement); `pdf417` ne s’applique qu’à `CC` et `qr` ne s’applique pas à `PAS`. Le serveur analyse le contenu reçu pour calculer la signature : pour PDF417 sur `pdf417\n{número}`, pour MRZ sur `mrz\n{formato}\n{número}` et pour QR sur `qr\n{contenido}`; une signature envoyée par le client sans le contenu n’est pas acceptée. La clé HMAC est dérivée de `VIE_SECRET`. Le HMAC est déterministe : le même code produit la même signature lors de lectures répétées et sur deux déploiements partageant le même secret.

Lors de la modification d’une visite, si le numéro et le type ne changent pas et que l’interface n’envoie pas de nouvelle méthode, la preuve précédente est conservée. Changer le numéro ou le type laisse la pièce en `manual` sans signature.

## Confidentialité

Le QR chiffré de la carte numérique peut contenir des données biométriques, que la loi 1581 de 2012 classe comme données sensibles. VIE ne conserve ni le contenu brut du QR ni le contenu du code scanné : elle conserve un HMAC avec la clé du serveur et seulement les champs nécessaires pour comparer la livraison (type, numéro, prénoms ou nom du visiteur ou destinataire). La photo justificative, lorsqu’elle est capturée, est conservée chiffrée dans une table séparée, réservée au garde et à l’administration, et purgée après 12 mois ou avec le registre; elle n’est jamais exposée dans les réponses au résident. Le HMAC est déterministe (même entrée et même secret donnent la même signature), donc il ne prétend pas empêcher de corréler des lectures; son avantage est de ne pas conserver de biométrie ni de contenu brut. Le Canada
ne recueille ni le numéro d’assurance sociale (NAS) ni les cartes de santé provinciales.

## Comparaison ultérieure et litiges

Quand le résident conteste la livraison d’un colis de non-enregistré, le personnel de guérite ou l’administration peut **vérifier de nouveau** la pièce par rapport à la preuve enregistrée à la livraison. La comparaison utilise la même analyse serveur : le contenu scanné est envoyé (par caméra, lecteur 2D ou collé, jusqu’à 4096 caractères), le serveur calcule la signature canonique et la compare en temps constant avec `firma_doc_tercero`; il exige aussi que le format réanalysé corresponde à la méthode enregistrée à la livraison (`pdf417`, `qr` ou `mrz`) et, si la pièce porte un numéro, qu’il corresponde à `cedula_tercero`. Pour PDF417 et MRZ, le numéro vient du code; pour le QR, le code ne porte pas le numéro en clair, l’interface demande donc de le saisir et le serveur le normalise et le compare.

```mermaid
sequenceDiagram
  actor G as Garde ou admin
  participant UI as Dialogue Cotejar document
  participant API as POST /api/packages/{uuid}/verificar-documento
  participant DB as package_document_checks
  G->>UI: Scanne ou colle la pièce présentée
  UI->>API: type, contenu
  API->>API: analyse côté serveur et calcule la signature canonique
  API->>DB: ajoute une ligne (vérificateur, format, correspondance, date)
  API-->>UI: correspond / ne correspond PAS, numéro et nom présentés
  UI-->>G: résultat; à la fermeture recharge la ligne
```

- **Qui peut comparer :** le garde et l’administration de l’immeuble. Le résident reçoit `403` sur le point de terminaison; sur les écrans il voit le résultat de la comparaison sans le numéro de pièce ni la signature.
- **Historique en ajout seul :** chaque tentative ajoute une ligne dans `package_document_checks` (`conjunto_id`, `package_id`, `package_uuid`, `verifier_id`, `formato`, `coincide`, `created_at`). La ligne précédente n’est pas écrasée; le registre du colis montre la dernière comparaison et le nombre total, et chaque comparaison est aussi ajoutée au contrôle des modifications. Excel ajoute les colonnes « Vérifiée le », « Vérifiée par », « Format vérifié » et « Nombre de vérifications ».
- **Manuel :** une pièce saisie à la main n’a pas de signature de code; le point de terminaison répond `verificable: false` sans ajouter de ligne et l’interface n’affiche pas le bouton de comparaison.
- **Guérite :** `/guarda/paquetes` sépare **Litiges ouverts** (n’importe quelle date) de **Livrés aujourd’hui**; les litiges ouverts ne sont pas dupliqués dans la liste du jour. Chaque ligne de litige montre la preuve, la dernière comparaison, **Vérifier la pièce** et **Résoudre le litige**.
- **Mobile :** les tableaux de colis du garde, de l’administration et du résident deviennent des cartes sous 700 px; les actions restent visibles et les boutons tactiles ont au moins 44 px de haut. Sur ordinateur, la colonne d’actions d’administration reste fixe au bord droit.
- **Dialogue :** identifie le colis et le destinataire, s’ouvre avec le focus sur le champ **Numéro lu sur la pièce** et accepte caméra, collage ou une rafale d’un lecteur USB 2D en mode clavier. Ce champ est en lecture seule sauf après la lecture du QR, où il s’active pour saisir le numéro inscrit sur la pièce et le faire correspondre; il est marqué pour le lecteur USB dans `dialog[open]`. Le captureur du garde ou de l’administration livre la lecture même quand le dialogue est ouvert. Dans les formulaires normaux, le lecteur USB ne consomme que les PDF417/MRZ forts pour éviter de confondre des touches avec un code.
- **Confidentialité des réponses :** `POST /api/packages/{uuid}/confirmar`, `/disputar` et `/resolver` renvoient le colis avec `para_residente=True` quand l’appelant est un résident; ils n’incluent ni `cedula_tercero` ni `firma_doc_tercero`.
- **Limites :** la comparaison confirme que le code présenté correspond à la preuve enregistrée, pas l’identité de la personne qui le présente. Le système suppose que celui qui exploite la base ou le serveur n’altère pas l’historique.

## Où il apparaît

| Écran | Champ | Comportement |
|---|---|---|
| `/guarda` · entrée manuelle | `id_number`, `id_tipo`, `id_metodo`, `id_firma` | Par code ou saisi; remplit les noms vides |
| `/guarda` · modifier l’entrée manuelle | idem | Précharge le type et le numéro; conserve la preuve si la pièce ne change pas |
| `/guarda/paquetes` · réclamation de non-enregistré | `cedula`, `tipo_documento`, `metodo_documento`, `firma_documento` | Compare les noms PDF417 avec les noms de l’étiquette |
| `/residente` · nouvelle visite | `id_number`, `id_tipo`, `id_metodo`, `id_firma` | Numéro seulement : le résident n’a normalement pas la pièce physique du visiteur; enregistré comme `manual` sans exiger de code ni de photo |
| `/admin/historial` · modifier l’entrée manuelle | idem | Comme la modification du garde |

Un lecteur USB 2D en mode clavier peut envoyer un PDF417 ou une MRZ en rafale : si le focus est dans le champ **Numéro** d’une identification, `identificacion.js` consomme la lecture avant le lecteur de laissez-passer. Il ne consomme que les codes qui identifient sans ambiguïté une pièce (`PubDSK_` ou `<<` dans la MRZ); un laissez-passer opaque ou un jeton de colis, ou un QR chiffré de carte d’identité, n’est pas consommé automatiquement et suit son flux normal (le QR de la carte est lu avec la caméra). L’exception est le dialogue **Vérifier la pièce**, où le focus est dans un champ dédié en lecture seule : toute lecture non vide y est acceptée, y compris le QR d’une carte numérique, car le seul but de ce champ est de recevoir la pièce à comparer.

## Tests

- `tests/test_documentos_identidad.py` : parseur PDF417 (fixe, réduit, sans NUL), MRZ TD1/TD3, normalisation de type et méthode, API et persistance dans visites et colis.
- `ignored/autoresearch-identificacion/bench.py` (local) : benchmark en 16 cas utilisé dans le cycle d’autorecherche; résultat 16/16 après deux améliorations (fenêtre MRZ avec bruit et numéro PDF417 sans NUL).
- QA navigateur et captures avant/après : [`docs/qa/identificacion-documentos-204/README.md`](qa/identificacion-documentos-204/README.md), [`docs/qa/verificacion-documento-208/README.md`](qa/verificacion-documento-208/README.md) et, pour le zoom de caméra et PDF417, [`docs/qa/escaner-cedula/README.md`](qa/escaner-cedula/README.md). La lecture PDF417 a été testée avec des charges utiles construites selon la disposition documentée et un PDF417 synthétique en vidéo Y4M, pas avec une carte d’identité physique. La fidélité d’octets du `rawValue` de `BarcodeDetector` sur un vrai PDF417 reste à tester.
- Journal des expériences : [`docs/experimentos-restauracion.md`](experimentos-restauracion.md).

## Références

- Registraduría Nacional del Estado Civil — Cédula de ciudadanía : <https://www.registraduria.gov.co/-Cedula-de-Ciudadania-.html>
- Registraduría — Seguridad de la cédula digital : <https://wapp.registraduria.gov.co/identificacion/cedula-digital/seguridad.html>
- Migración Colombia — Resolución 1395 de 2025 (cédula de extranjería, ICAO 9303) : <https://cancilleria.gov.co/normograma/compilacion/docs/resolucion_uaemc_1395_2025.htm>
- ICAO Doc 9303, Parties 4, 5, 10 et 11 : <https://www.icao.int/publications/doc-series/doc-9303>
- W3C Web NFC : <https://w3c.github.io/web-nfc/> · MDN : <https://developer.mozilla.org/en-US/docs/Web/API/Web_NFC_API>
- `Eitol/colombian-cedula-reader` (PDF417) et `Eitol/colombian_cedula_mrz_reader` (MRZ TD1) : <https://github.com/Eitol/colombian-cedula-reader>, <https://github.com/Eitol/colombian_cedula_mrz_reader>
- Proposition `NFCIsoDepReader` : <https://github.com/johan-sellstrom/web-nfc-iso-dep>
