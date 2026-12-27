# Paramètres de la caméra

[Español](configuracion-camara.md) | [English](configuracion-camara-en.md) | [Português](configuracion-camara-pt.md) | Français

Les trois visionneuses de la guérite et des colis, la caméra des pièces et le dialogue de photo sur bureau (colis, pièce et assistance) utilisent la caméra de l’appareil et partagent la préférence de caméra. La préférence de caméra, celle de stabilisation par rafale et celle de restauration expérimentale par IA sont par appareil et navigateur, pas par compte; `vie_camara_id` n’envoie pas de noms d’appareils au serveur. Les captures de `/developer` enregistrent à part la référence et les spécifications de la caméra dans leurs métadonnées chiffrées (voir [modo-developer.md](modo-developer.md)). La stabilisation s’applique aux visionneuses et à la caméra des pièces; la restauration s’applique seulement aux visionneuses. Les scanners acceptent les codes QR et les codes à barres; le format des laissez-passer et réclamations générés se choisit dans **Mon profil** (voir [codigos-generados-fr.md](codigos-generados-fr.md)).

| Écran | Scanner | Usage |
|---|---|---|
| `/guarda` | `#reader` | Valider les laissez-passer de visite et les réclamations de colis (QR ou code à barres) |
| `/guarda/paquetes` | `#reader-guia` | Lire le numéro de suivi du colis (code à barres; QR si le navigateur possède `BarcodeDetector`) |
| `/guarda/paquetes` | `#reader-pkg` | Lire une réclamation de colis (QR ou code à barres) |

Les trois visionneuses partagent le même lecteur de caméra (`EscaneoBarras`), le traitement d’image, le zoom et l’indicateur de mise au point/qualité sur le cadre de lecture.
La **caméra des pièces** (`identificacion.js`) utilise aussi la stabilisation : avec le mode actif, elle construit la même rafale avant `jsQR`, `BarcodeDetector` (PDF417) et ZXing. Dans le repli QR des visionneuses, `jsQR` décode l’image stabilisée. La restauration expérimentale par IA reste indépendante : lorsqu’elle est active, elle s’applique à l’image déjà stabilisée.

## Caméra

Le dialogue **Paramètres de la caméra** (`#dialogo-config-camara`, dans `app/templates/_configuracion_camara.html`) contient :

- **Caméra à utiliser pour scanner** : **Automatique (celle choisie par le navigateur)** ou l’une des caméras vidéo disponibles. Enregistrée dans `localStorage` sous la clé `vie_camara_id` et contient seulement le `deviceId` choisi. Dans `/guarda`, `/guarda/paquetes`, `/developer` et `/admin/historial`, l’action **Paramètres de la caméra** se trouve dans le menu flottant (`menu_extra`) et ouvre le dialogue partagé; `/admin/historial` montre la caméra et la stabilisation par rafale et masque la restauration expérimentale. Dans `/soporte`, la même action est un bouton secondaire en ligne à côté des contrôles de photo qui ouvre le dialogue, et n’affiche que la caméra (sans stabilisation ni restauration); `/soporte` n’a toujours ni menu flottant ni assistant. `/developer` masque la case de restauration expérimentale parce que le laboratoire la force activée en mémoire, mais la stabilisation reste disponible. `/admin/soporte` reste sans paramètres de caméra parce qu’il n’a pas de capture avec caméra. La préférence est partagée dans ce navigateur avec la caméra des pièces et le dialogue de photo de colis, pièce et assistance (`/guarda`, `/guarda/paquetes`, `/soporte` et `/admin/historial`), et `/developer` enregistre aussi la référence et les spécifications de la caméra utilisée dans les métadonnées de chaque capture. Sur mobile, les visionneuses et la caméra des pièces utilisent toujours `getUserMedia` avec cette préférence; seul le dialogue de photo sur mobile utilise la caméra native (`input capture`).
- **Stabilisation par rafale** : case décochée par défaut. Enregistrée dans `localStorage` sous la clé `vie_estabilizacion_imagen` (`"1"` activée, `"0"` désactivée; si la clé n’existe pas, elle est désactivée). Avec le mode actif, chaque tentative de lecture des visionneuses et de la caméra des pièces capture 3 images, estime la translation entre elles, construit la fusion alignée et utilise l’image la plus nette ou la fusion si elle est plus nette. Fonctionne avec la restauration expérimentale par IA active ou désactivée; si elle est active, la restauration s’applique à l’image stabilisée. Détail technique dans [escaneo-barras.md](escaneo-barras.md).
- **Restauration expérimentale par IA** : case décochée par défaut. Enregistrée dans `localStorage` sous la clé `vie_restauracion_ia` (`"1"` activée, `"0"` désactivée; si la clé n’existe pas, elle est désactivée). La préférence est par appareil et s’applique aux scanners de `/guarda` et `/guarda/paquetes`. Tant qu’elle est désactivée, le lecteur ne demande pas `modelo_lector_ctc_b*.json/.bin` ni `modelo_lector_ctc_d*.json/.bin`, n’exécute pas le réseau de neurones et ne crée pas de votes ni de consensus de lecture; le lecteur Code128, les passes d’image et `mejorarCuadroGris` restent disponibles. L’activer charge la branche directe CTC 1D (réseaux B et D avec accord et seuil calibré en validation) et conserve le consensus temporel; la chaîne U-Net précédente reste seulement pour le drapeau de retour arrière d’une version.
- Le bouton **Autoriser la caméra**, visible quand le navigateur ne fournit pas encore les noms ou identifiants des appareils.
- Les boutons **Annuler** et **Enregistrer**.
- Une ligne d’état (`role="status"`) et un avis (`role="alert"`) pour les erreurs ou pour une caméra enregistrée qui n’est plus disponible.

Changer la caméra s’applique la prochaine fois qu’une caméra démarre; cela ne redémarre pas un scanner déjà ouvert. Si aucune caméra n’est disponible ou si l’énumération échoue, **Enregistrer** reste activé lorsqu’une case de préférences (restauration ou stabilisation) existe : cela applique seulement ces préférences et ne change pas `vie_camara_id`. Changer la restauration expérimentale s’applique à la prochaine tentative de repli du lecteur, y compris à un scanner ouvert. Quand la restauration est désactivée, `/guarda` et `/guarda/paquetes` affichent la ligne `#estado-restauracion` : « Restauration expérimentale par IA désactivée : le lecteur n’utilise que le traitement d’image. ». Le format des codes générés (QR ou code à barres avec code court et horodatage) ne se configure pas ici : l’administration de l’immeuble le choisit dans **Mon profil** et il s’applique à tout l’immeuble (voir [codigos-generados-fr.md](codigos-generados-fr.md)).

```mermaid
flowchart TD
  A[Menu flottant] -->|Paramètres de la caméra| B[Ouvrir le dialogue]
  B --> R[Lire localStorage vie_restauracion_ia et vie_estabilizacion_imagen]
  R --> C{API caméra disponible?}
  C -->|Non| D[Demander HTTPS ou localhost]
  C -->|Oui| E[enumerateDevices]
  E --> F{deviceId et libellés disponibles?}
  F -->|Pas de permission ou pas de libellés| G[Afficher Automatique et Autoriser la caméra]
  G -->|Autoriser la caméra| H[getUserMedia temporaire et arrêter les pistes]
  H --> E
  F -->|Lister les disponibles| I[Sélectionner la caméra enregistrée ou Automatique]
  I -->|Enregistrer| J[localStorage vie_camara_id, vie_restauracion_ia et vie_estabilizacion_imagen]
  J --> K[Fermer le dialogue]
```

## Fonctionnement des scanners

Les trois visionneuses utilisent `iniciarEscanerAmbos()` de `porteria.js`, qui ouvrent la caméra et exécutent le même lecteur `EscaneoBarras` :

- **Caméra directe avec QR natif** : si `BarcodeDetector` expose `qr_code`, la caméra s’ouvre directement avec `getUserMedia` (1920×1080 idéal, caméra enregistrée avec repli automatique), les contrôles de mise au point continue, exposition et balance des blancs sont appliqués, et le lecteur traite l’image du `<video>` pour les codes QR et les codes à barres. C’est le même chemin pour `#reader`, `#reader-guia` et `#reader-pkg`.
- **Repli QR sans `BarcodeDetector`** : dans `#reader` et `#reader-pkg`, `html5-qrcode` possède la caméra pour les codes QR et la même boucle `EscaneoBarras` traite les codes à barres et met à jour l’indicateur sur le `<video>`. `#reader-guia` garde la caméra directe sans charger `html5-qrcode` et ne lit les QR que lorsque le navigateur a `BarcodeDetector`. `porteria.js` charge `html5-qrcode` depuis `/static/js/vendor/html5-qrcode.min.js` (auto-hébergée, version figée) à l’ouverture de la caméra, pas à l’entrée de la page ; la CSP n’autorise que les scripts de même origine.
- Dans les trois cas, le premier lecteur qui livre du texte le transmet au flux existant; si le texte est un code court ou un code à barres horodaté, il est envoyé comme `code`; si c’est un jeton signé, il est envoyé comme `token`. L’indicateur rouge/jaune/vert et le cadre de lecture se calculent à partir de l’image et n’attendent pas une lecture (voir [escaneo-barras.md](escaneo-barras.md)).

## Démarrage et repli de la caméra

`app/static/js/camara_dispositivo.js`, chargé dans `base.html`, expose `window.CamaraDispositivo` avec la lecture et l’écriture de `vie_camara_id`, `restriccionesVideoCamara(opciones, usarAutomatica, idCamara)` et `esErrorCamaraNoDisponible(err)`. Il est utilisé par `porteria.js`, `identificacion.js` et `foto_camara.js`. Sur le chemin normal, les consommateurs délèguent à `window.CamaraDispositivo`; si le module n’est pas chargé (par exemple, un HTML en cache), ils utilisent un repli local minimal qui lit `vie_camara_id`, applique `deviceId: {exact: id}` ou `facingMode: {ideal: "environment"}` et reconnaît `OverconstrainedError`/`NotFoundError` par nom et, seulement sans nom, par texte.

`app/static/js/porteria.js` expose les fonctions partagées, qui délèguent à `CamaraDispositivo` lorsqu’il est disponible et utilisent ce repli s’il manque :

- `leerCamaraGuardada()` et `guardarCamaraSeleccionada(deviceId)` : lisent et écrivent `vie_camara_id` avec gestion d’erreur (par exemple, mode privé).
- `restauracionIaPermitida()`, `guardarPreferenciaRestauracionIa(activa)`, `actualizarEstadoRestauracion()` et `sincronizarConfigRestauracion()` : lisent, enregistrent et peignent la préférence `vie_restauracion_ia` via `RestauracionBarras.restauracionIaActiva()` et `guardarRestauracionIa()`. La préférence n’est enregistrée qu’en appuyant sur **Enregistrer**; **Annuler** écarte le changement.
- `restriccionesVideoCamara(opciones, usarAutomatica, idCamara)` : renvoie `{...opciones, deviceId: {exact: String(id)}}` s’il y a une caméra enregistrée et que l’automatique n’est pas forcée; sinon, il conserve `opciones.facingMode` s’il est déjà défini et, s’il manque, ajoute `facingMode: {ideal: "environment"}`.
- `iniciarConCamaraSeleccionada(iniciar, opciones)` : enveloppe `getUserMedia` pour la caméra directe des trois visionneuses. Demande `width: {ideal: 1920}` et `height: {ideal: 1080}`.
- `iniciarEscanerQrAltaResolucion(...)` : `Html5Qrcode` avec `videoConstraints` combinant la caméra choisie (ou `facingMode: {ideal: "environment"}`) et la résolution idéale `1920×1080`. Il sert de repli QR dans `#reader` et `#reader-pkg` quand `BarcodeDetector` ne prend pas en charge `qr_code`.
- `iniciarEscanerAmbos(...)` : point d’entrée des trois visionneuses. Si le QR natif est disponible (ou si la visionneuse ne l’exige pas, comme `#reader-guia`), il ouvre la caméra directe, monte le `<video>`, applique `aplicarControlesCamaraDeVideo()` et le zoom, et lie `crearBucleLectorBarras()`. S’il n’y a pas de QR natif et que la visionneuse l’exige, il démarre `iniciarEscanerQrAltaResolucion()` et lie la même boucle sur cette vidéo. Avant de démarrer, il attend le chargement de `restauracion_barras.js` si `vie_restauracion_ia` est activée.
- `crearBucleLectorBarras(video, opciones)` : minuterie de `150 ms` qui crée le lecteur sur un `<video>` existant, livre `alResultado` à chaque passe, appelle `alValor` et `alError`, met à jour l’indicateur de la visionneuse et expose `iniciar`, `pausar`, `reanudar` et `detener`.
- `crearDetectorCodigo(formatos)` : crée `BarcodeDetector` avec les formats pris en charge ou renvoie `null`; les visionneuses passent les formats de code à barres et `qr_code`.
- `aplicarControlesCamara(pista)` : si `getCapabilities()` expose `focusMode`, `exposureMode` ou `whiteBalanceMode` avec la valeur `continuous`, les applique avec `applyConstraints({advanced: [...]})`; si la piste ne les expose pas ou les rejette, la caméra continue de fonctionner.
- `fijarIndicadorCamara()`, `ocultarIndicadorCamara()` et `actualizarIndicadorCamaraResultado()` : peignent l’indicateur rouge/jaune/vert et le cadre dans le `.camara-vista` de chaque visionneuse avec les mêmes textes.

Le module `restauracion_barras.js` n’est pas non plus téléchargé à l’entrée de `/guarda` ou `/guarda/paquetes`. Son URL versionnée voyage dans `data-modulo-restauracion` de `#estado-restauracion`; `configuracion_camara.js` le charge à l’ouverture de **Paramètres de la caméra** et `porteria.js` au démarrage d’une caméra avec la préférence activée. Sans le module, `escaneo_barras.js` continue à lire Code128 avec le traitement d’image normal. Le texte initial de `#estado-restauracion` est rendu dans le gabarit pour être visible sans attendre JavaScript. Le module `lector_ctc.js` accompagne les gabarits de la guérite (via `estatico()` après `escaneo_barras.js`) car il implémente la branche directe CTC; ses poids `modelo_lector_ctc_b*.json/.bin` et `modelo_lector_ctc_d*.json/.bin` ne sont demandés qu’à l’activation de `vie_restauracion_ia`.

Si la caméra enregistrée ne démarre pas (`OverconstrainedError` ou `NotFoundError`), le scanner réessaie une fois avec la caméra automatique (`facingMode: {ideal: "environment"}`), affiche l’avis **La caméra enregistrée n’est pas disponible. La caméra automatique a été utilisée.** et conserve la préférence pour que le garde décide de la changer dans le dialogue. La caméra des pièces (`identificacion.js`) applique le même repli, conserve `vie_camara_id` et affiche `js.id.camara_guardada_respaldo` comme état d’avertissement. Le dialogue de photo sur bureau reprend ce critère avec un avis `role="status"` et n’efface pas non plus la préférence.

## Permissions et états

Avant que la permission soit accordée, `enumerateDevices()` peut renvoyer des appareils sans libellé ou sans `deviceId`. Le dialogue ne demande pas la caméra automatiquement : il montre l’option Automatique et le bouton **Autoriser la caméra**. L’appui appelle `getUserMedia({video: true})`, arrête immédiatement les pistes et énumère de nouveau.

| État | Texte visible |
|---|---|
| Vérification | `Vérification des caméras…` |
| En attente de permission | `Autorisez l’utilisation de la caméra pour voir les caméras disponibles.` |
| Libellés en attente | `N caméras trouvées. Autorisez l’utilisation de la caméra pour voir leurs noms.` |
| Aucune permission | `Aucune permission pour utiliser la caméra. Activez-la dans les paramètres du navigateur et réessayez.` |
| Aucune caméra | `Aucune caméra n’a été trouvée sur cet appareil.` |
| Pas d’API ou contexte non sécurisé | `La caméra exige une connexion sécurisée (HTTPS) ou localhost.` |
| Caméra enregistrée absente | `La caméra enregistrée n’est plus disponible. Choisissez-en une autre ou utilisez le mode automatique.` |
| Erreur d’enregistrement | `Impossible d’enregistrer la préférence dans ce navigateur.` |
| Erreur d’énumération | `Impossible d’accéder à la caméra. Réessayez.` |

Le dialogue écoute `devicechange` tant qu’il est ouvert et énumère de nouveau si les appareils changent. La liste d’options est construite avec `document.createElement` et `textContent`; le HTML n’est pas inséré avec les noms d’appareils.

## Photo depuis la caméra

Les formulaires de photo du colis (`/guarda/paquetes`), de photo justificative de la pièce
(`/guarda`, `/guarda/paquetes` dans la réclamation d’un colis tiers avec `conFoto: true`
dans `renderTercero`, et `/admin/historial`) et de photo pour l’assistance (`/soporte`)
utilisent le module partagé `app/static/js/foto_camara.js`, chargé dans `base.html` avant
les scripts de page. Son comportement dépend du pointeur :

- **Bureau (pointeur fin)** : le bouton arrête d’abord le scanner de caméra ouvert (guide
  ou livraison dans les colis; code de la pièce dans l’identification) et ouvre un
  `<dialog>` natif avec `showModal()`, un aperçu `<video>` et le son désactivé. Il demande
  la caméra enregistrée avec `deviceId: {exact: id}`; sans préférence, ou si l’appareil
  échoue avec `NotFoundError`/`OverconstrainedError`, il réessaie une fois avec la caméra
  automatique (`facingMode: {ideal: "environment"}`), affiche un avis (`role="status"`,
  `aria-live="polite"`) avec le texte de repli et conserve `vie_camara_id`. Une
  `NotAllowedError`, `NotReadableError` ou `SecurityError` ne réessaie pas et affiche son
  erreur. Le dialogue a
  un titre propre à la surface, une aide visible, un état (`role="status"`), une erreur
  (`role="alert"`) et les actions **Capturer la photo**, **Choisir un fichier** et
  **Annuler**, plus ✕. Le focus commence sur **Annuler** pendant la demande de permission;
  quand la caméra est prête, il passe à **Capturer la photo** si la personne n’a pas déplacé
  le focus. **Capturer la photo** dessine l’image dans un `<canvas>` et remet à chaque flux
  un `File` JPEG (`.jpg`, sans EXIF) généré avec `toBlob("image/jpeg", 0.9)`; elle ne
  redimensionne ni ne compresse : `comprimirFoto` dans les colis, `comprimirFotoDocumento`
  dans la pièce et `archivoPreparado` dans l’assistance le font toujours. Fermer avec ✕,
  **Annuler**, `Escape` ou un clic sur le fond arrête toutes les pistes, vide
  `video.srcObject` et renvoie le focus au déclencheur s’il est encore visible.
- **Mobile (`pointer: coarse`, `pointer: none` ou sans `matchMedia`)** : n’ouvre pas de
  dialogue et n’appelle pas `getUserMedia`; la première opération du clic est le `click()`
  synchrone de `<input type="file" capture="environment">`, puis le scanner ouvert est
  arrêté. La caméra native et la compression actuelle ne changent pas. Le sélecteur natif
  du système n’accepte pas `deviceId`, donc la caméra enregistrée ne s’applique pas dans le
  dialogue de photo sur mobile.

Les erreurs de caméra s’affichent dans `role="alert"` avec des textes traduisibles :
permission refusée (`NotAllowedError`), aucune caméra (`NotFoundError`,
`OverconstrainedError`), caméra occupée (`NotReadableError`, `AbortError`), ou pas d’API /
contexte non sécurisé (`SecurityError` ou absence de `mediaDevices`). Une permission refusée
ne réessaie pas automatiquement et **Choisir un fichier** reste disponible en un clic. Une
capture ratée ou annulée n’efface pas une photo précédente du formulaire. Les preuves de QA
sont dans [`docs/qa/foto-camara-325/README.md`](qa/foto-camara-325/README.md) et pour la
préférence de caméra partagée dans
[`docs/qa/camara-consistencia-328/README.md`](qa/camara-consistencia-328/README.md).

## Accessibilité et CSP

- Le dialogue est un `<dialog>` natif ouvert avec `showModal()`, avec `aria-labelledby` et `aria-describedby`; lorsqu’il s’ouvre depuis le menu flottant, le menu se ferme et le focus revient au déclencheur visible ou à `#menu-toggle` s’il a été masqué; lorsqu’il s’ouvre depuis le bouton en ligne de `/soporte`, le focus revient à ce bouton.
- Le bouton hamburger est un vrai `<button>` avec `aria-expanded` et `aria-controls`; le panneau se ferme en touchant à l’extérieur ou en appuyant sur `Escape`.
- Le sélecteur de caméra a une étiquette visible; les états utilisent `role="status"`/`role="alert"` et les boutons respectent des cibles tactiles de 44 px.
- Il n’y a pas de scripts ni de styles en ligne : le comportement vit dans `app/static/js/configuracion_camara.js`, `app/static/js/porteria.js`, `app/static/js/modo_developer.js` et `app/static/js/app.js`; les styles dans `app/static/style.css`.

## Où vit le code

- `app/templates/base.html` : menu flottant accessible et bloc `menu_extra`.
- `app/templates/_configuracion_camara.html` : dialogue de paramètres partagé.
- `app/templates/guarda.html`, `app/templates/guarda_paquetes.html`, `app/templates/developer.html` et `app/templates/admin_historial.html` : entrée de menu (`menu_extra`), inclusion de `_configuracion_camara.html` et chargement des scripts; `developer.html` et `admin_historial.html` masquent la restauration expérimentale. `app/templates/soporte.html` inclut `_configuracion_camara.html` avec le bouton secondaire en ligne à côté des contrôles de photo et n’affiche que la caméra; `admin_historial.html` et `soporte.html` utilisent l’indicateur `mostrar_estabilizacion_camara` pour décider s’ils affichent la stabilisation.
- `app/templates/_vista_camara.html` : macro de visionneuse partagée avec indicateur et aide de mise au point; utilisée par les trois visionneuses.
- `app/static/js/camara_dispositivo.js` : lecture, écriture et restrictions de `vie_camara_id`, et reconnaissance de caméra indisponible; chargé dans `base.html`.
- `app/static/js/configuracion_camara.js` : contrôleur partagé du dialogue (énumération, persistance et focus), chargé dans `base.html`.
- `app/static/js/porteria.js` : helpers de caméra des visionneuses (indicateur partagé et démarrage de caméra); `app/static/js/modo_developer.js` conserve l’enregistrement du flux, les métadonnées et le forçage en mémoire de la restauration.
- `app/static/js/guarda_ingresos.js` et `app/static/js/guarda_paquetes.js` : usage des helpers dans les trois scanners.
- `app/static/js/escaneo_barras.js` : lecteur Code128 personnalisé, recadrage de zoom et validation de texte libre.
- `app/static/js/foto_camara.js` : dialogue de photo avec aperçu sur bureau et clic synchrone sur l’input `capture` sur mobile; utilisé par les colis, la pièce et l’assistance.
- `app/static/app.js` : ouverture/fermeture accessible du menu flottant.
- `app/static/style.css` : styles du menu, du dialogue et de la boîte d’aide.

La vérification du sélecteur de caméra est dans [`docs/qa/selector-camara-164/README.md`](qa/selector-camara-164/README.md). La vérification du scanner de numéros de suivi avec webcam est dans [`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
