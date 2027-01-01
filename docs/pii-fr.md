[Español](pii.md) · [English](pii-en.md) · [Português](pii-pt.md) · [Français](pii-fr.md)

# Politique de protection des données personnelles (PII) (#263)

Cette politique décrit comment VIE traite les données personnelles qu’il conserve :
quels champs sont chiffrés, lesquels utilisent un index aveugle HMAC, lesquels restent
hors du chiffrement et pourquoi, et comment la décision s’articule avec SOC 2 et la
loi 1581 de Colombie. La couche commune se trouve dans [`app/pii.py`](../app/pii.py).

## Acteurs et termes

| Terme | Signification dans VIE |
|---|---|
| **Titulaire** | Personne dont les données sont traitées : résident, visiteur, livreur, gardien, administrateur ou invité de la piscine. |
| **Responsable** | Celui qui décide du traitement. Dans le modèle multi-entreprise, l’entreprise de sécurité pour l’exploitation qu’elle administre ; l’administration et le conseil pour les données qu’ils décident. |
| **Sous-traitant** | Celui qui traite des données pour le compte du responsable. VIE est l’outil ; le fournisseur qui l’exploite est sous-traitant et Railway est le sous-traitant ultérieur pour le calcul et la base de données. |
| **Immeuble (`conjunto`)** | Unité opérationnelle et frontière des données. Chaque compte, visite, colis, entrée de piscine et modification appartient à un `conjunto_id`. |
| **PII** | Donnée personnelle identifiant une personne ou permettant de l’identifier : noms, prénoms, document, téléphone, courriel, utilisateur, destination, texte libre, photos et métadonnées d’assistance. |
| **Donnée sensible** | Donnée dont la divulgation peut porter atteinte à la vie privée ou entraîner une discrimination. Dans VIE, le cas principal est la photo justificative d’identité et, indirectement, la combinaison document, nom et destination. |
| **Identifiant** | Secret d’authentification ou d’intégration : mot de passe, code de secours 2FA, secret TOTP, jeton d’invitation et identifiants SMTP/Twilio/clé API. |
| **Pseudonyme** | Identifiant stable qui ne révèle pas seul la valeur d’origine : UUID de visite ou de colis, code court, numéro de suivi et clés de contingence. |

## Portée

La politique couvre les tables métier de SQLite et PostgreSQL, les fichiers de preuve,
les exports autorisés, les notifications, l’audit et les journaux de l’application.
Elle ne couvre pas le wiki public ni la documentation du dépôt, qui ne contiennent pas
de données personnelles de titulaires.

Les acteurs responsables conservent les obligations que le logiciel ne résout pas :
avis de confidentialité, autorisation des visiteurs, canal pour les droits, contrat de
traitement et enregistrement auprès de la SIC le cas échéant.

## Format de chiffrement et clés

- **Chiffrement réversible.** Les champs texte sont stockés sous la forme `enc:v1:`
  suivi d’un jeton Fernet (AES-128-CBC + HMAC-SHA-256). Les champs binaires (photo de
  colis) utilisent le même préfixe sur des octets. Une valeur commençant déjà par
  `enc:v1:` n’est pas chiffrée deux fois ; la migration détecte le texte hérité en clair
  et le chiffre sur place.
- **Clé actuelle.** `VIE_PII_KEY` est la clé dédiée recommandée. Si elle manque, la clé
  est dérivée de `VIE_SECRET` avec séparation de domaine et un avertissement est
  enregistré une fois ; les installations existantes continuent de fonctionner, mais la
  politique recommande la clé dédiée.
- **Clé précédente.** `VIE_PII_KEY_PREVIA` permet de déchiffrer les jetons de l’ancienne
  clé pendant une rotation et fait accepter aux comparaisons HMAC le hash actuel comme
  l’ancien pendant que la migration les recalcule. Si l’ancienne clé était dérivée de
  `VIE_SECRET`, mettez la valeur de `VIE_SECRET` dans `VIE_PII_KEY_PREVIA` pendant la
  rotation ; si vous l’omettez, l’application utilise `VIE_SECRET` comme clé précédente
  implicite pendant le rechiffrement. Ne servez pas de nouvelles requêtes avant la fin
  de la migration ; retirez ensuite la clé précédente.
- **Clé incorrecte ou absente.** Un jeton qui ne s’ouvre ni avec la clé actuelle ni avec
  la précédente lève `PiiDescifradoError` ; la migration arrête le démarrage avec un
  message explicite et ne renvoie jamais une valeur erronée en silence. Si
  `VIE_PII_KEY` et `VIE_SECRET` manquent tous les deux, l’application échoue
  explicitement ; le secret local de développement n’est accepté qu’avec `VIE_DEV=1`.
- **HMAC aveugle.** Les champs comparés par égalité ou détectés en double possèdent une
  colonne annexe `*_hash` avec HMAC-SHA-256 d’une clé dérivée séparément
  (`vie-pii-hmac-v1`) et la valeur normalisée par champ : utilisateur et courriel en
  minuscules, téléphone en chiffres seuls, document en majuscules sans séparateurs et
  textes sans accents ni espaces répétés. Aucun hachage non keyé n’est stocké. Les
  comparaisons ORM `champ == valeur` et `champ.in_(valeurs)` sont traduites vers l’index
  aveugle ; les recherches partielles se font en mémoire, limitées à l’immeuble.
- **Jeton d’invitation.** Les nouveaux jetons sont stockés sous la forme `hmac:v1:` +
  HMAC-SHA-256 ; les liens actifs antérieurs à #263 conservent leur SHA-256 hérité et
  restent vérifiés jusqu’à régénération.
- **Secrets.** `VIE_PII_KEY`, `VIE_PII_KEY_PREVIA` et `VIE_SECRET` ne sont jamais écrits
  dans les journaux, réponses, dépôt ou sauvegardes sortant du serveur.

### Rotation de `VIE_PII_KEY`

1. Définissez `VIE_PII_KEY` avec la nouvelle clé et `VIE_PII_KEY_PREVIA` avec l’ancienne.
2. Exécutez `python scripts/rotar_clave_pii.py` avec la même `VIE_DATABASE_URL` que
   l’application, ou démarrez l’application : `_migrar_pii()` rechiffre les valeurs qui
   s’ouvrent avec la clé précédente et recalcule tous les HMAC aveugles avec la nouvelle
   clé. Les valeurs qui s’ouvrent déjà avec la clé actuelle restent inchangées.
3. Vérifiez que l’application démarre, permet la connexion et affiche un enregistrement
   avec PII ; retirez ensuite `VIE_PII_KEY_PREVIA`.

Le script est idempotent et n’imprime ni PII ni clé. Au démarrage normal,
`_ensure_schema()` enregistre dans `schema_migration_state` une empreinte
HMAC-SHA-256 du schéma PII et de la clé active pour éviter un balayage complet une
fois migré ; définir `VIE_PII_KEY_PREVIA` ou `VIE_FORZAR_MIGRACION_PII=1` force
toujours un passage complet. Conservez une copie de la clé hors de la base et des
sauvegardes : sans elle, les données chiffrées ne sont pas récupérables.

## Inventaire des champs

Classification : **P** personnel, **S** sensible, **C** identifiant, **Se** pseudonyme.
Traitement : **Chiffré** réversible `enc:v1:`, **HMAC** index aveugle, **Hash** hachage
existant non réversible, **Exception** documentée ci-dessous.

| Table / fichier | Champ | Class. | Stockage actuel | Traitement | Recherche / index |
|---|---|---|---|---|---|
| `users` | `username` | P | Texte chiffré | Chiffré + HMAC | Unique par immeuble sur `username_hash` ; connexion et recherche |
| `users` | `nombres`, `apellidos` | P | Texte chiffré | Chiffré + HMAC | Recherche partielle en mémoire ; égalité par hash |
| `users` | `celular`, `email` | P | Texte chiffré | Chiffré + HMAC | Égalité par hash ; recherche partielle en mémoire |
| `users` | `tower`, `apartment` | P | Texte chiffré | Chiffré | Filtre/tri en mémoire dans l’immeuble |
| `users` | `full_name` | P | Hérité chiffré | Chiffré | Non interrogé |
| `users` | `totp_secret` | C | Texte chiffré | Chiffré | Déchiffré uniquement pour vérifier 2FA |
| `users` | `password_hash` | C | bcrypt | Hash existant | Vérification du mot de passe |
| `users` | `totp_backup_hashes` | C | JSON avec SHA-256 | Hash existant | Usage unique ; exception documentée |
| `invitations` | `token_hash` | C | `hmac:v1:` + HMAC ou SHA-256 hérité | HMAC nouveau / hérité vérifié | Recherche par candidats ; unique |
| `visits` | `visitor_name`, `visitor_nombres`, `visitor_apellidos` | P | Texte chiffré | Chiffré + HMAC (`visitor_name`) | Recherche partielle en mémoire |
| `visits` | `visitor_celular` | P | Texte chiffré | Chiffré + HMAC | Égalité par hash ; recherche partielle en mémoire |
| `visits` | `visitor_email` | P | Texte chiffré | Chiffré + HMAC (`visitor_email_hash`) | Égalité par hash ; seulement le résident propriétaire, le garde sur son entrée manuelle modifiable et l’administration ; jamais dans les journaux ni le contrôle des modifications |
| `visits` | `id_number` | S | Texte chiffré | Chiffré + HMAC | Égalité par hash ; visible seulement aux rôles autorisés |
| `visits` | `subject`, `visitor_role_otro` | P | Texte chiffré | Chiffré | Recherche partielle en mémoire (`subject`) |
| `visits` | `tower`, `apartment` | P | Texte chiffré | Chiffré | Filtre/tri en mémoire |
| `packages` | `description` | P | Texte chiffré | Chiffré + HMAC | Recherche partielle en mémoire ; égalité par hash |
| `packages` | `nombre_tercero`, `tercero_nombres`, `tercero_apellidos` | P | Texte chiffré | Chiffré + HMAC (`nombre_tercero`) | Recherche partielle en mémoire |
| `packages` | `tercero_celular` | P | Texte chiffré | Chiffré + HMAC | Recherche partielle en mémoire ; égalité par hash |
| `packages` | `tercero_email` | P | Texte chiffré | Chiffré + HMAC (`tercero_email_hash`) | Aucune recherche actuelle ; HMAC disponible pour l’égalité |
| `packages` | `cedula_tercero` | S | Texte chiffré | Chiffré + HMAC | Égalité par hash ; masqué au résident |
| `packages` | `recibido_por` | P | Texte chiffré | Chiffré | Recherche en mémoire ; sans index |
| `packages` | `tower`, `apartment` | P | Texte chiffré | Chiffré | Filtre/tri en mémoire |
| `packages` | `photo` | S | Binaire `enc:v1:` | Chiffrement réversible | Déchiffrée seulement pour gardien/admin ; effacée après 30 jours |
| `packages` | `clave_contingencia` | Se | HMAC de marque ou contenu | HMAC | Index unique par immeuble |
| `document_evidence_photos` | `image` | S | Fernet hérité | Chiffrement existant | Gardien/admin seulement ; rétention 12 mois |
| `suscripciones` | `payer_email`, `ultimo_error` | P | Texte chiffré | Chiffré | Panneau de plateforme seulement ; sans recherche partielle |
| `suscripciones` | `checkout_token` | Se | Jeton aléatoire URL-safe | Sans PII ; lien public de suivi | Unique ; `/suscripcion/estado/<token>` |
| `solicitudes_prueba` | `email`, `organizacion`, `conjunto`, `extras`, `nombres`, `apellidos`, `username` | P | Texte chiffré | Chiffré + HMAC (`email_hash`) | `email_hash` unique d’éligibilité ; supprimé à la confirmation ou à l’expiration |
| `solicitudes_prueba` | `token_cifrado` | C | Texte chiffré | Chiffré | `token_hash` HMAC ; lien à usage unique |
| `solicitudes_prueba` | `password_hash` | C | bcrypt | Hash existant | Utilisé pour confirmer le compte ; non réversible |
| `pagos_suscripcion` | `registrado_por`, `detalle` | P | Texte chiffré | Chiffré | Visible seulement au rôle autorisé dans l’historique |
| `solicitudes_pago_manual` | `nota`, `atendida_por` | P | Texte chiffré | Chiffré | Superadministration seulement dans `/plataforma` |
| `suscripcion_config` | `actualizado_por` | P | Texte chiffré | Chiffré | Affiché déchiffré dans le panneau de plateforme |
| `prueba_elegibilidad` | `email_hash` et signaux HMAC | Se | Hashes HMAC seulement | HMAC | Antifraude de l’essai ; sans PII réversible |
| `pool_access` | `menor_nombre`, `invitado_nombre` | P | Texte chiffré | Chiffré + HMAC | Égalité par hash ; index partiel enfant ouvert |
| `pool_access` | `tower`, `apartment` | P | Texte chiffré | Chiffré | Filtre/tri en mémoire |
| `notification_logs` | `destinatario`, `error` | P | Texte chiffré | Chiffré | Sans recherche ; `clave_unica` n’est pas PII |
| `edit_logs` | `cambios` | P | Texte chiffré | Chiffré | Visible seulement dans l’historique d’administration |
| `edit_logs` | `entity_uuid` | Se/P | Texte clair | Exception | Référence d’audit ; voir exceptions |
| `feedback` | `username`, `title`, `description`, `page_url`, `error` | P | Texte chiffré | Chiffré | Admin de l’immeuble/superadmin seulement ; publication avec consentement |
| `feedback_attachments` | `filename` | P | Texte chiffré | Chiffré | `storage_key` aléatoire hors base |
| `feedback` | `user_agent` | P | Texte clair | Exception | Métadonnée technique d’assistance ; voir exceptions |
| `asistente_config` | `api_key_cifrada` | C | Fernet avec `VIE_CREDENTIALS_KEY` | Chiffrement existant | Jamais exposée |
| `asistente_config` | `actualizado_por` | P | Texte chiffré | Chiffré | Affiché déchiffré dans le panneau |
| `asistente_config` | `export_token_hash` | C | `hmac:v1:` + HMAC ou SHA-256 hérité | HMAC nouveau / hérité vérifié | Jeton aléatoire ; hash seulement |
| `asistente_precio` | `actualizado_por` | P | Texte chiffré | Chiffré | Affiché déchiffré dans le panneau |
| `asistente_usuario_politica` | `username`, `actualizado_por` | P | Texte chiffré | Chiffré + HMAC (`username`) | Unique sur `username_hash` ; recherche par égalité |
| `asistente_uso_evento` | `username` | P | Texte chiffré | Chiffré + HMAC | Agrégé par `username_hash` ; ne stocke jamais question ni réponse |
| `asistente_auditoria` | `actor`, `entidad`, `detalle` | P | Texte chiffré | Chiffré + HMAC (`actor`) | Audit de plateforme ; `detalle` peut contenir le nom d’utilisateur |
| `integration_settings` | `smtp_cifrado`, `twilio_cifrado` | C | Fernet avec `VIE_CREDENTIALS_KEY` | Chiffrement existant | Jamais exposés |
| `integration_settings` | `actualizado_por` | P | Texte chiffré | Chiffré | Affiché déchiffré dans le panneau |
| `asistente_uso_diario` | `fecha`, `solicitudes` | — | Sans identité | Exclusion | Comptage quotidien global seulement |
| `visitas_web_hora` | `hora_utc`, `pais`, `ciudad`, `visitas` | — | Sans identité ; agrégat | Exclusion | Pages publiques anonymes seulement ; ne conserve ni IP, ni utilisateur, ni route, ni requête ; rétention 13 mois ; les noms de villes ne sont jamais publiés sur la page d’accueil |
| `estadisticas_web_config` | `actualizado_por` | P | Texte chiffré | Chiffré | `superadmin` seulement ; interrupteur `mostrar_en_landing` désactivé par défaut |
| `marca_logos` | `imagen` | — | Binaire PNG | Sans PII ; `creado_por_id` est dissocié lors de la purge des utilisateurs | Logo servi avec session ou jeton de réclamation ; la rétention payante le conserve ; la purge d’essai le supprime selon la portée |
| `auditoria_marca_organizacion` | `actor_username`, `actor_id` | P | Texte chiffré / entier | Nom chiffré ; anonymisé lors de la suppression de l’Organisation par la purge d’essai | BD uniquement ; `detalle` contient thèmes et hashes ; sans binaires |
| `developer_captures` | `username`, `email_error` | P | Texte chiffré | Chiffré | Propriétaire de la capture uniquement ; `email_error` est un détail expurgé sans destinataire ni secret |
| `developer_access_audit` | `actor_username`, `target_username` | P | Texte chiffré | Chiffré | Journal d’audit de la plateforme ; supprimé lors de la purge d’essai de l’immeuble ou de l’utilisateur cible |
| `developer_captures` | `logs_json`, `metadata_json` | P/Se | Texte chiffré | Chiffré | Propriétaire de la capture uniquement et `superadmin` pour l’activation ; journaux et métadonnées bornés, sans cookies ni jetons. `metadata_json` contient la référence et les spécifications de la caméra de la capture (`device_id` du navigateur, étiquette de l’appareil et capacités de la piste). La vidéo et son JSON ne sont pas conservés sur le serveur : ils restent sur l’appareil local, dans la boîte `soporte@vie-app.co` et, lorsque l’opérateur ingère le courriel, dans le staging local ignoré `ignored/ingesta-correo/<uuid>/<hash-message-id>/` avec manifeste de provenance ; conservation de la boîte et du staging : TBD de politique |

### Exports, notifications et journaux

- **Exports Excel/CSV.** Le serveur déchiffre uniquement pendant la génération et
  seulement pour le rôle autorisé (`admin` de l’immeuble pour Excel ; `admin` pour
  l’import CSV de contingence). Les rôles non autorisés reçoivent 403. Le fichier exporté
  contient de la PII en clair : gardez-le sur l’appareil autorisé, ne le partagez pas et
  ne l’envoyez pas à Git ; le responsable définit sa suppression.
- **Notifications.** Le destinataire et le détail d’erreur sont stockés chiffrés dans
  `notification_logs`. Le texte de l’avis est construit en mémoire avec les données du
  résident ou visiteur autorisé et n’est pas écrit dans les journaux. `detalle_error()`
  retire le destinataire avant de persister une erreur. Dans le courriel du laissez-passer
  de visite, l’adresse du visiteur (`visits.visitor_email`, chiffrée avec
  `PiiVisitanteEmail` et son `visitor_email_hash`) ne sert qu’à l’envoi ; elle n’entre ni
  dans l’objet, ni dans le corps, ni dans le HTML, ni dans les journaux, ni dans les
  erreurs SMTP, ni dans `edit_logs` (qui consigne seulement « courriel mis à jour » ou
  « courriel supprimé »).
- **Journaux.** Le logger `vie` applique `redactar_pii()` avant tout handler : il masque
  les courriels, téléphones/documents et valeurs étiquetées (`usuario=`, `residente=`,
  `invitado=`, `nombre=`, `cambios=`, etc.), remplacés par un pseudonyme HMAC court pour
  garder la corrélation sans exposer la valeur. Les messages d’erreur de l’API et les
  réponses d’assistance ne renvoient pas de PII aux rôles non autorisés. L’IP et l’adresse
  du pair client sont également pseudonymisées dans les journaux.
- **Audit.** `edit_logs.cambios` est chiffré ; `entity_uuid` conserve la référence d’audit
  (UUID, id d’immeuble ou nom d’utilisateur) pour que l’historique relie la ligne à son
  entité, avec l’exception documentée ci-dessous.

## Recherche, tri et performances

- **Égalité et unicité.** Résolues avec la colonne `*_hash` : connexion par utilisateur,
  unicité de l’utilisateur par immeuble, égalité exacte de document/téléphone/description,
  doublons d’invité à la piscine et doublons CSV. L’index unique d’utilisateur est
  `(conjunto_id, username_hash)` et l’index partiel superadmin utilise `username_hash` ;
  l’index partiel enfant ouvert utilise `menor_nombre_hash`.
- **Recherche partielle.** Les écrans qui utilisaient `ILIKE` sur les noms, prénoms,
  description, sujet, destination ou téléphone filtrent désormais en mémoire sur les
  lignes de l’immeuble qui correspondent déjà aux filtres non chiffrés (date, état, rôle,
  type). Le tri et la pagination sont conservés ; les réponses gardent le même format et
  les mêmes limites (par exemple 10 résultats pour les résidents et colis de tiers). Le
  coût croît avec la taille de l’immeuble ; pour les grands immeubles, évaluez un index
  de préfixes avec HMAC ou un moteur de recherche chiffré.
- **Tri.** Les listes triées par `username`, `tower` ou `apartment` trient maintenant en
  mémoire avec la même normalisation de casse et d’accents que la recherche. Le texte
  chiffré n’est pas trié car Fernet est aléatoire.
- **Filtres exacts de destination.** Les écrans d’historique, résidents, piscine et colis
  de tiers comparent la destination déchiffrée en mémoire lorsqu’un filtre ou une recherche
  est présent ; sans filtre, ils conservent la requête paginée d’origine.

## Migration et clés

- Au démarrage, `_ensure_schema()` exécute `_migrar_pii()` avant de créer les index uniques
  dépendant des hash. La migration est idempotente sur SQLite et PostgreSQL : elle ajoute
  les colonnes `*_hash` manquantes, chiffre le texte hérité, rechiffre les jetons de la clé
  précédente, recalcule les HMAC et crée les index `IF NOT EXISTS`. Sur PostgreSQL, elle
  élargit les colonnes de texte chiffré en `TEXT` et `invitations.token_hash` en
  `VARCHAR(128)`.
- Une base nouvelle naît avec les colonnes chiffrées et les index aveugles définis dans les
  modèles. Une base existante de toute version antérieure est migrée au démarrage ; une
  valeur portant déjà `enc:v1:` n’est pas chiffrée à nouveau.
- Si la clé n’ouvre pas un jeton existant, la migration échoue avec une erreur explicite et
  l’application ne démarre pas. La récupération consiste à remettre la bonne clé dans
  `VIE_PII_KEY` ou `VIE_PII_KEY_PREVIA` ; aucune donnée n’est supprimée en silence.
- **Sauvegardes.** Les sauvegardes de base héritent du chiffrement de colonne : un dump ne
  contient pas de PII réversible en clair, mais contient jetons et HMAC. Si une sauvegarde
  quitte le serveur, chiffrez-la avant sa sortie (par exemple avec `age` ou `gpg`) et
  gardez la clé séparément. Voir [`docs/runbook-respaldos.md`](runbook-respaldos.md) et
  [`docs/soc2/06-retencion-privacidad.md`](soc2/06-retencion-privacidad.md). La restauration
  exige la même `VIE_PII_KEY` (ou la précédente avec `VIE_PII_KEY_PREVIA`).

## Rétention

Les règles de [`docs/soc2/06-retencion-privacidad.md`](soc2/06-retencion-privacidad.md)
restent applicables : photos de colis 30 jours après remise, visites terminales
12 mois, visites `pendiente` expirées 12 mois, colis terminaux 12 mois, photos justificatives d’identité 12 mois, et `edit_logs`/comptages comme preuve
d’audit pendant l’exploitation de l’immeuble. Pour un immeuble dont l’abonnement est
expiré ou annulé, les données opérationnelles et les PII (y compris les `edit_logs`)
sont purgées automatiquement 6 mois calendaires après la fin effective de l’accès ; les
comptages et l’usage/audit de l’assistant sont conservés. Le courriel facultatif d’un
non-enregistré (`packages.tercero_email`) est supprimé avec le colis après 12 mois. Le
courriel du visiteur (`visits.visitor_email`) est supprimé avec la visite lorsque la purge
à 12 mois supprime la ligne (y compris les visites `pendiente` expirées qui ne sont jamais entrées) ; les visites actives et les données de la visite
conservent la rétention existante. Le
chiffrement ne modifie ni les délais ni la suppression ; supprimer une ligne supprime ses
jetons et ses hash.

Les agrégats `visitas_web_hora` sont purgés après 13 mois lors des balayages quotidien et
au démarrage ; ils ne contiennent ni IP ni identifiant. La ligne unique `estadisticas_web_config`
conserve le dernier changement de l’interrupteur public et l’acteur chiffré ; la page
d’accueil ne reçoit que des totaux agrégés, jamais de noms de villes ni de données
personnelles.

## Adéquation SOC 2 et loi 1581

SOC 2 n’exige pas littéralement « chiffrer toute la PII » ni n’impose une technique
précise. Les critères de sécurité (CC6.1 accès logique, CC6.7 transmission et
confidentialité) et de confidentialité (C1.1, C1.2) attendent que l’organisation définisse
quelles données sont sensibles, restreigne l’accès aux comptes autorisés, protège les
données au repos et en transit et conserve la preuve que le contrôle fonctionne.

La décision de VIE est proportionnée :

- les champs que l’application doit afficher, exporter ou envoyer sont chiffrés avec une clé
  gérée hors base et une rotation documentée ;
- les champs uniquement comparés ou recherchés par égalité utilisent un HMAC keyé, pas un
  hachage en clair ;
- les secrets d’authentification conservent bcrypt/SHA-256/HMAC selon le cas et ne
  deviennent pas réversibles ;
- les journaux, erreurs et audits rédigent ou chiffrent le texte libre ;
- les recherches partielles et le tri s’exécutent sur le serveur pour ne pas dégrader l’UX,
  avec le coût de performance documenté ;
- chaque exclusion ou exception comporte un risque et un contrôle compensatoire.

Pour la loi 1581, le responsable conserve l’avis de confidentialité, l’autorisation, le
traitement des droits, la rétention et le contrat de traitement. Cette politique fournit
la preuve technique des mesures de sécurité du traitement ; elle ne remplace pas la revue
juridique ni l’enregistrement auprès de la SIC le cas échéant.

## Exceptions et contrôles compensatoires

| Exception | Raison | Risque | Contrôle compensatoire |
|---|---|---|---|
| `edit_logs.entity_uuid` en clair lorsqu’il s’agit d’un nom d’utilisateur | C’est la référence qui relie la modification à l’entité et l’interface l’affiche comme étiquette ; le chiffrer casserait les requêtes d’historique et la résolution d’étiquettes | Un accès en lecture à la base voit le nom d’utilisateur dans l’historique | Seule l’administration de l’immeuble/superadmin le voit ; `cambios` est chiffré ; le mot de passe et le reste du profil sont chiffrés ; à revoir avec un hash de référence |
| `feedback.user_agent` en clair | Sert à reproduire des problèmes d’assistance ; c’est une donnée technique | Peut identifier un appareil ou un navigateur | Seule l’administration de l’immeuble/superadmin le voit ; le signalement exige un consentement et les textes libres sont chiffrés ; rétention à définir par le responsable |
| `invitations.token_hash` SHA-256 hérité sur les anciens liens | Le jeton d’origine n’est pas stocké ; le HMAC ne peut pas être recalculé sans lui | Un lien actif conserve le hash hérité jusqu’à régénération | Jeton aléatoire de 32 octets, expiration 72 h, usage unique, régénération invalide le précédent ; les nouveaux jetons utilisent `hmac:v1:` |
| `asistente_config.export_token_hash` SHA-256 hérité | Les jetons d’export créés avant #263 stockent SHA-256 ; les deux formats sont vérifiés jusqu’à régénération | Un jeton actif conserve le hash hérité | Jeton aléatoire de 32 octets, affiché une seule fois, révoqué ou régénéré depuis le panneau ; les nouveaux jetons utilisent `hmac:v1:` |
| `packages.clave_contingencia` avec marques `marca:`/`auto:` antérieures | Le CSV de contingence doit reconnaître les lignes importées avant #263 sans reconstruire leur HMAC depuis le SHA-256 stocké | Un colis ancien conserve le marqueur hérité et les doublons anciens sont reconnus par le candidat hérité | L’import compare le HMAC nouveau et le marqueur hérité ; les nouvelles lignes utilisent HMAC et l’index unique par immeuble reste actif |
| `users.totp_backup_hashes` SHA-256 non keyé | L’issue conserve l’algorithme actuel des codes de secours et ne les rend pas réversibles | Hash en clair de codes à usage unique | Codes aléatoires à usage unique, limite d’essais de connexion 2FA, supprimés à l’usage ou à la régénération |
| `document_evidence_photos.image` Fernet dérivé de `VIE_SECRET` | Format antérieur à #263 ; le changer sans couche de compatibilité casserait les photos existantes | La clé dépend de `VIE_SECRET` et non de `VIE_PII_KEY` | Maintenir `VIE_SECRET` stable ; la photo reste chiffrée, rétention 12 mois, accès gardien/admin seulement ; une migration future peut ajouter un préfixe et la rotation |
| Recherche partielle et tri en mémoire | Le chiffrement empêche `ILIKE` et `ORDER BY` sur le texte | Coût CPU/mémoire sur les grands immeubles | La requête est limitée à l’immeuble et aux filtres non chiffrés ; limites de résultats et pagination conservées ; évaluer un index de préfixes si le volume croît |
| Journaux avec rédaction par motif | Le texte libre de tiers peut ne pas correspondre à un motif connu | Une valeur atypique pourrait rester dans un journal | Le code évite de journaliser les champs PII et `cambios` ; le logger rédige étiquettes et valeurs connues ; Railway conserve les journaux 3 jours sur Free, 7 sur Trial/Hobby et 30 sur Pro ([rétention](https://docs.railway.com/observability/logs#log-retention)) |
| Exports Excel/CSV téléchargés contiennent de la PII en clair | Le chiffrement des colonnes ne couvre pas le fichier exporté, téléchargé pour un usage autorisé | Copie hors de l’appareil autorisé sans contrôle | Seul un admin autorisé télécharge ; le responsable définit la suppression et l’accès |
| Copie externe de sauvegarde avec clé perdue | La sauvegarde hérite du chiffrement des colonnes, mais la clé est conservée séparément (`VIE_PII_KEY` ou `VIE_PII_KEY_PREVIA`) | Une sauvegarde chiffrée peut devenir inutilisable ou exposée si la clé fuit | Sauvegarde chiffrée avant de quitter le serveur ; clé hors de la sauvegarde ; restauration uniquement avec la bonne clé ; le responsable définit accès et rétention |

## Vérification

Les tests de la politique se trouvent dans [`tests/test_pii.py`](../tests/test_pii.py) :
aller-retour chiffrement/HMAC, pas de double chiffrement, clé absente/incorrecte, migration
idempotente sur base héritée et vide, inspection directe de la base, recherche et tri de
l’interface, exports par rôle, journaux rédigés, invitations et 2FA, et photo de colis
chiffrée.
