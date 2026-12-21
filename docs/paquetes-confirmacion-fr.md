# Colis : confirmation de réception

[Español](paquetes-confirmacion.md) | [English](paquetes-confirmacion-en.md) | [Português](paquetes-confirmacion-pt.md) | Français

Flux d’état du colis : `en_porteria` → `entregado` → `confirmado` (ou `disputa`, résolu par les deux parties, ou `cancelado` à la guérite).

## Règle d’autoconfirmation (30 jours)

- Quand le garde marque un colis comme **livré**, le résident doit **confirmer la réception** dans son application.
- Si le résident ne confirme ni ne conteste dans les **30 jours**, le colis **se confirme automatiquement** : `status = confirmado`, `confirmed_at` = heure de l’autoconfirmation.
- S’applique seulement aux colis au statut `entregado` : les colis en `disputa`, `en_porteria` et `cancelado` ne s’autoconfirment jamais.
- Constante : `DIAS_AUTOCONFIRMACION` dans `app/models.py`.

## Quand elle s’exécute

Au démarrage de l’application (lifespan, avec les autres balayages automatiques de `app/main.py`).

## Rappel en temps réel (résident)

- La bannière de `/residente` est **calculée au chargement de la page** avec ce qui est dans la base aujourd’hui (`texto_recordatorio_paquetes` dans `app/routers/api.py`) : combien de colis `entregado` le résident a en attente de confirmation et **combien de jours restent** pour l’autoconfirmation (selon la livraison la plus ancienne).
- Il n’y a ni planificateurs ni table d’avis : s’il se connecte aujourd’hui, il voit l’état d’aujourd’hui.
- Le résident peut **la fermer avec le ✕** en haut à droite, mais la fermeture est **momentanée** : tant qu’il y a des colis en attente de confirmation, la bannière revient à chaque chargement de page (F5) et disparaît seulement quand il ne reste aucun colis à confirmer.

## Inspection par l’administration

- **Tableau de bord admin :** carte « **livrés sans confirmation** » avec lien direct vers le filtre de l’historique.
- **Historique admin :** filtre `Estado = entregado` (`/admin/historial?tipo=paquetes&estado=entregado`); chaque ligne montre « **hace N días sin confirmar (auto a 30)** » (N jours sans confirmation, automatique à 30).
- L’export Excel utilise les mêmes filtres, donc le rapport « livrés sans confirmation » se télécharge depuis le même filtre.

## Méthode de livraison et litiges

Toutes les livraisons n’ont pas le même poids dans un litige. Si le colis d’un résident enregistré a été livré après avoir scanné son QR signé (`metodo_entrega = qr` et `tercero = false`), cette preuve dégage le garde. S’il a été livré avec le code court (`codigo`) ou en localisant un destinataire non enregistré par code, nom, destination, numéro de suivi, cellulaire ou description et en confirmant avec la pièce d’identité (`busqueda`), y compris le QR d’un colis enregistré manuellement, ce sont des solutions de rechange : elles ne prouvent pas que le résident a présenté son QR et ne dégagent pas le garde. Les livraisons antérieures à l’enregistrement de la méthode (`NULL`) s’affichent comme **Aucune méthode enregistrée** et n’ont aucun dégagement documenté.

La règle complète du QR et qui peut l’émettre sont dans [entrega-qr-fr.md](entrega-qr-fr.md).

Les livraisons par QR conservent la confirmation simple. Toute autre voie ouvre le dialogue **Livraison sans QR** avant d’enregistrer; si le garde annule, le colis reste à la guérite et rien n’est envoyé.

Dans un litige sur un colis de non-enregistré, la preuve de qui l’a réclamé est la pièce reçue : code (PDF417/QR/MRZ) ou **photo justificative** chiffrée (12 mois, visible seulement du garde et de l’administration) s’il n’y a pas de code lisible; le numéro saisi seul ne suffit pas. Le garde et l’administration peuvent **vérifier de nouveau** une pièce codée par rapport à la signature enregistrée; chaque tentative est consignée dans `package_document_checks` et le résultat est montré dans le registre et Excel. La photo n’a pas de comparaison automatique de code. Les litiges ouverts de n’importe quelle date sont listés dans `/guarda/paquetes` → **Litiges ouverts**. Détails dans [documentos-identidad-fr.md](documentos-identidad-fr.md#comparaison-ultérieure-et-litiges).

## Relation avec les autres règles

- La **photo** d’un colis livré est supprimée 30 jours après la livraison (`DIAS_FOTO_ENTREGADA`); l’autoconfirmation ne l’accélère ni ne l’empêche.
- Un **litige** arrête l’horloge : le colis quitte `entregado` et revient à `confirmado` seulement quand les deux parties (guérite et résident) l’ont résolu.
