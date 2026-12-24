# Livraison de colis vérifiée par QR

[Español](entrega-qr.md) | [English](entrega-qr-en.md) | [Português](entrega-qr-pt.md) | Français

## L’idée

Le QR de réclamation d’un colis d’un **résident enregistré** porte l’**uuid signé avec HMAC** (`sign_package` dans `app/security.py`) : seul le serveur peut le générer et personne ne peut l’altérer. Si la livraison est marquée après avoir scanné cette réclamation signée à la guérite, il existe une preuve que **le résident a présenté sa réclamation**. Dans un litige « je ne l’ai pas reçu », cette preuve **dégage le garde de responsabilité** : c’est la responsabilité du résident de conserver et présenter son QR.

Le QR d’un colis **enregistré manuellement** porte aussi l’uuid signé et peut être scanné, mais il ne valide que le colis : la livraison est enregistrée comme `busqueda`, la pièce d’identité reste exigée et cela **ne dégage pas** le garde.

Le QR ne prouve pas qui tenait le téléphone; il prouve que la réclamation signée a été utilisée à la guérite — la même logique qu’un laissez-passer de visite à usage unique.

## Méthode de livraison enregistrée (`packages.metodo_entrega`)

| Méthode | Quand | Preuve |
|---|---|---|
| `qr` | La réclamation signée d’un résident enregistré a été scannée | Vérification cryptographique serveur : `decode_package_token(token)` correspond à l’uuid et l’émission tombe dans la durée de vie du colis; dégage |
| `codigo` | Le code court a été saisi ou le colis a été trouvé par numéro de suivi (résident) | Le code/numéro de suivi apparaît dans le tableau en attente : ne prouve pas que le résident était là |
| `busqueda` | Destinataire non enregistré trouvé par code, nom, destination, numéro de suivi, cellulaire ou description, ou avec son QR de réclamation | Compensé avec la **pièce d’identité** de la personne qui réclame; ne dégage pas |
| `NULL` | Livraisons antérieures à l’enregistrement de la méthode | Aucun dégagement documenté |

Un jeton altéré ou un jeton d’un autre colis → **400 et aucune livraison**. Un jeton valide d’un colis avec `tercero = true` est accepté, mais la livraison reste `busqueda` et exige une pièce d’identité : le QR d’un destinataire non enregistré n’est pas une livraison sécurisée.

Le QR inclut l’horodatage d’émission signé. Au scan, il est rejeté si cet horodatage est plus de 5 minutes dans le futur ou plus de 5 minutes avant la création du colis; un colis livré ou annulé est rejeté par son statut. Il n’y a pas d’expiration avec l’âge : tant que le colis est à la guérite, son QR — et une capture d’écran partagée — continue de fonctionner jusqu’à la livraison. Le modèle complet est dans [SECURITY.md](../SECURITY.md).

À la guérite, une réclamation valide ferme la caméra et laisse le focus sur **Marquer comme livré** (ou sur le champ de pièce d’identité si le destinataire n’est pas enregistré). Un jeton invalide ou expiré affiche l’erreur et ferme aussi le scanner; seule une panne réseau ou serveur (5xx) laisse la caméra ouverte pour réessayer.

Si la livraison n’est pas le QR d’un résident enregistré (code court, recherche d’un destinataire non enregistré, son QR de réclamation ou pièce d’identité), **Marquer comme livré** ouvre le dialogue **Livraison sans QR**; pour le QR d’un destinataire non enregistré, le titre est **Livraison avec QR non enregistré** et le texte avertit qu’il s’agit d’une solution de rechange. « Je n’accepte pas » reçoit le focus initial; Échap et cliquer à l’extérieur annulent aussi, sans envoyer la livraison. Seul **J’accepte la livraison** enregistre la méthode alternative. Le QR d’un résident enregistré conserve la confirmation simple.

## Règle de dégagement

Quand un litige est résolu et que le colis a `metodo_entrega = "qr"` et `tercero = false` :

- Le **contrôle des modifications** enregistre « livraison vérifiée par QR (responsabilité du résident) » — permanent et visible dans l’historique d’administration.
- L’alerte de résolution le mentionne au garde.

Un colis avec `tercero = true` ne dégage jamais, même si une ancienne ligne est restée en `qr`; le démarrage la corrige en `busqueda`.

## Comparaison de pièces dans un litige

Dans une livraison à un destinataire non enregistré, la preuve d’identité est la pièce reçue : le numéro, le code avec sa signature HMAC (PDF417, QR ou MRZ) ou, s’il n’y a pas de code lisible, une **photo justificative** chiffrée (12 mois, visible seulement du garde et de l’administration) avec sa signature d’intégrité calculée par le serveur. Le numéro saisi seul ne suffit pas à la réclamation d’un colis de non-enregistré. Dans un litige, le personnel de guérite ou l’administration peut scanner de nouveau ou coller la pièce codée de la personne qui a réclamé et l’application l’analyse sur le serveur et la compare à la signature enregistrée; le résultat est consigné dans `package_document_checks` (ajout seul) avec qui, quand, le format et si elle correspondait. Comme le QR ne porte pas le numéro en clair, lorsque cela s’applique le numéro est saisi et comparé.

## Qui peut voir le QR de réclamation

- **Résident :** seulement ses propres colis.
- **Garde :** seulement les colis **non enregistrés** (nécessaire pour renvoyer la réclamation par WhatsApp). Ce QR ne dégage pas : une fois scanné, la livraison est enregistrée comme `busqueda`. Le garde qui livre ne peut pas générer le QR d’un colis de résident — sinon la preuve n’aurait aucune valeur.
- **Administration :** tous (appui lorsque le résident perd WhatsApp).
- Point de terminaison : `/api/packages/{uuid}/pass` (`paquete_pass` dans `app/routers/api.py`).

## Envoi du QR et URL publique

L’avis d’un colis `en_porteria` part par courriel SMTP et/ou WhatsApp selon les contacts et
les interrupteurs de l’immeuble. L’envoyer par ces canaux ne change pas la preuve : la
livraison n’est enregistrée comme `qr` que lorsque la réclamation signée d’un résident
enregistré est scannée.

- **Résident enregistré.** L’avis inclut toujours le **QR signé** ; si l’immeuble utilise
  `barras`, il inclut aussi le Code128 du code court. Le QR signé ne va qu’aux contacts de
  son compte et le garde ne peut ni l’émettre ni le rediriger vers un autre courriel ; le
  garde voit si le compte a un courriel (sans l’adresse) et l’état de l’avis.
- **URL publique.** Si une URL publique HTTPS est configurée (enregistrée ou
  `RAILWAY_PUBLIC_DOMAIN`), l’avis inclut le lien signé `/reclamo/<token>`, l’image du QR
  `/reclamo/<token>/codigo.png` et, si l’immeuble utilise `barras`, celle du Code128
  `/reclamo/<token>/barras.png`. Ils utilisent le même jeton que le QR, ne fonctionnent que
  tant que le colis est `en_porteria`, n’affichent ni nom, ni pièce, ni courriel, ni
  cellulaire, ni photo, et sont servis sans cache et sans indexation. Posséder le lien
  équivaut à posséder le QR.
- **Non-enregistré.** Si le garde a indiqué le courriel facultatif, l’avis part par SMTP ;
  avec WhatsApp actif et un cellulaire enregistré, aussi par WhatsApp. L’avis inclut
  toujours le QR signé et, si l’immeuble utilise `barras`, aussi le Code128 du code court ;
  la réclamation exige une pièce d’identité : ce QR est une solution de rechange et ne
  dégage pas.
- **Renvoi manuel.** La carte du laissez-passer du colis permet de renvoyer par courriel
  uniquement au contact enregistré (le courriel du non-enregistré ou celui du compte du
  résident) ; elle n’accepte pas une adresse libre dans la requête. Le renvoi ne change pas
  la preuve : la livraison reste enregistrée seulement au scan à la guérite et ne
  transforme pas une livraison alternative en `qr`.

## Où la méthode est affichée

- Puce à côté du statut dans « Livrés aujourd’hui » (guérite), historique d’administration et « Mes colis » du résident : **Livraison sécurisée · QR** (vert), **Solution de rechange · code** et **Solution de rechange · recherche** (ambre).
- Feuille **Colis** de l’exportateur Excel, colonne « Méthode » : `QR (sécurisée)`, `code (solution de rechange)`, `recherche (solution de rechange)`.
- Journal JSON lors de la livraison et de la résolution du litige; les comparaisons de pièces sont montrées dans le registre du colis (dernier résultat, qui, date et compteur), dans l’historique d’administration et dans les colonnes Excel « Vérifiée le », « Vérifiée par », « Format vérifié » et « Nombre de vérifications ».

## Livraisons héritées

Les livraisons antérieures à cette fonctionnalité ont `metodo_entrega = NULL` et s’affichent avec la puce grise **Aucune méthode enregistrée** : elles n’ont aucun dégagement documenté. De plus, au démarrage, les anciennes lignes avec `tercero = true` et `metodo_entrega = "qr"` sont converties en `busqueda`; l’`UPDATE` est idempotent. La règle d’autoconfirmation ([docs/paquetes-confirmacion-fr.md](paquetes-confirmacion-fr.md)) s’applique toujours de la même façon.
