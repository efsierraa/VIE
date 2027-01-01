**Langue / Language:** [Español](empresa-de-seguridad) | [English](empresa-de-seguridad-en) | [Português](empresa-de-seguridad-pt) | Français

# Entreprise de sécurité et plateforme

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Une installation de VIE peut servir plusieurs organisations. L’**organisation** exploite l’application : une entreprise de sécurité, une société immobilière ou une administration d’immeuble. Chaque organisation a un ou plusieurs **immeubles**, et chaque immeuble est une frontière de données.

```mermaid
flowchart TD
  P[Superadministration de la plateforme] --> O[Organisation]
  O --> C1[Immeuble A]
  O --> C2[Immeuble B]
  C1 --> U1[Comptes : admin, garde, résident, piscine]
  C1 --> D1[Visites, colis, piscine et historique]
  C2 --> U2[Comptes propres]
  C2 --> D2[Données propres]
```

« Entreprise de sécurité » n’est pas un rôle ni une entité de l’application : c’est un type d’organisation. Les comptes de garde appartiennent à l’immeuble, pas à l’entreprise.

![Panneau /plataforma du superadministrateur avec organisations, copropriétés et recherche.](plataforma-fr.webp)

*Exemple de l’application : Panneau /plataforma du superadministrateur avec organisations, copropriétés et recherche.*

## Ce que fait l’entreprise de sécurité

- Exploite la guérite des immeubles qu’elle gère et crée ses organisations et ses immeubles depuis la plateforme.
- Crée le premier administrateur de chaque immeuble par invitation et décide de la configuration des messages de la plateforme.
- L’administration et le conseil de chaque immeuble supervisent leurs propres données; l’entreprise ne voit ni ne modifie les données opérationnelles depuis la plateforme.

![Panneau /plataforma du superadministrateur avec organisations, copropriétés et recherche.](plataforma-fr.webp)

*Exemple de l’application : Panneau /plataforma du superadministrateur avec organisations, copropriétés et recherche.*

![Organisation dans /plataforma avec marque, copropriétés, administrateurs et invitations.](plataforma-organizacion-fr.webp)

*Exemple de l’application : Organisation dans /plataforma avec marque, copropriétés, administrateurs et invitations.*

## Plateforme

La **superadministration de la plateforme** se connecte par `/login` avec le code réservé `plataforma` et son nom d’utilisateur. La 2FA y est aussi obligatoire. Depuis `/plataforma` :

- Consulte le répertoire paginé des organisations en haut de `/plataforma` (25 par page, avec `Page X sur Y` et saut direct), avec recherche par nom d’organisation, nom ou code d’immeuble, pays ou **nom d’utilisateur exact** d’administrateur, filtre « Seulement avec des éléments en attente », tri et accès rapides aux panneaux globaux. Les panneaux **Abonnements**, **Paiements manuels** (demandes en attente et historiques) et **Mode développeur** offrent également une pagination côté serveur et une recherche au besoin. Pour choisir une organisation ou un immeuble dans les abonnements CSV ou l’exportation de l’assistant, un sélecteur à recherche distante limitée indique lorsqu’il existe d’autres correspondances.
- En ouvrant une organisation (`/plataforma/organizaciones/{id}`), elle la renomme, gère sa marque de base, crée de nouveaux immeubles directement dans cette organisation, consulte ses liens de paiement et gère ses immeubles, ses administrateurs locaux et ses **administrateurs d’organisation (`org_admin`)** (avec leur propre code `org-<slug>-<id>`, création par invitation, renvoi et activation/désactivation). Les immeubles disposent de leur propre recherche, pagination et formulaires pliables pour **Modifier l’immeuble** et **Créer un administrateur**. Le premier administrateur de chaque immeuble et chaque `org_admin` requièrent au moins un contact (courriel ou cellulaire compatible WhatsApp) ; le compte est créé en attente, l’application essaie d’envoyer l’invitation automatiquement et affiche le lien manuel une seule fois.
- Consulte **Santé d’échelle** dans la carte pliable à `/plataforma#salud-escala`, qui affiche le moteur du limiteur de tentatives (Redis ou mémoire locale) et le pourcentage d’utilisation des séquences `INT4` dans PostgreSQL afin de planifier les migrations `BIGINT`. Détails dans [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md) et [`docs/runbook-bigint.md`](https://github.com/mapacho314/VIE/blob/main/docs/runbook-bigint.md).
- Choisit le pays de l’immeuble lors de sa création ou de sa modification. La liste initiale active la Colombie (`CO`), le Mexique (`MX`), les États-Unis (`US`), le Canada (`CA`) et le Brésil (`BR`); changer le pays ne modifie pas les visites, colis, comptes, pièces d’identité ni l’historique enregistrés. Détails dans [`docs/paises-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-fr.md).
- Configure les **Intégrations de messagerie** : URL publique HTTPS, courriel SMTP et WhatsApp/Twilio. Les identifiants sont conservés chiffrés avec `VIE_CREDENTIALS_KEY` et ne sont jamais renvoyés en entier; vous pouvez tester chaque connexion.
- Active ou désactive les interrupteurs maîtres de courriel et de WhatsApp pour toute la plateforme.
- Configure l’assistant dans la carte **Configuration de l’assistant** : l’active ou le désactive pour toute la plateforme, enregistre ou supprime la clé API du fournisseur (conservée chiffrée avec `VIE_CREDENTIALS_KEY` et jamais affichée; s’il n’y a pas de clé enregistrée, `VIE_AGENTE_API_KEY` est utilisée) et fixe sa limite journalière globale de requêtes (`0` ou vide = sans limite). Le panneau montre si une clé est configurée et combien de requêtes ont été faites dans le jour UTC. Voir [Assistant de soutien](asistente-de-soporte-fr).
- Consultez **Statistiques web et utilisateurs** dans la carte du même nom (`/plataforma#estadisticas-web`) : choisissez une fenêtre glissante en UTC (24 dernières heures, 7 derniers jours, 30 derniers jours ou 12 derniers mois) et voyez les pages vues publiques par ville, avec le top 10 + « Autres villes » + une ligne distincte « Sans ville ». Seules les pages publiques anonymes sont comptées, sans conserver d’adresse IP, de routes à jeton ni de données personnelles ; la ville est estimée à partir de la base locale `VIE_GEOIP_DB` ou d’en-têtes fiables d’un bord. La carte affiche aussi un bloc **État actuel (UTC)** avec les abonnements actifs, en grâce, expirés, résiliés, en attente et exempts ; les essais actifs, bientôt terminés et expirés ; et les utilisateurs inscrits, activés et inactifs, sans noms ni identifiants ; ces métriques d’utilisateurs ne sont pas publiées sur la page d’accueil. Les huit blocs d’abonnements et d’essais avec abonnement enregistré ouvrent le tableau des abonnements filtré par cet état effectif (`?suscripcion_estado=...#suscripciones-config`), avec le total réel et le filtre actif ; « Exempts » et les comptages d’utilisateurs sont informatifs. Dans le trafic web, pages vues mène à l’évolution et villes distinctes et avec localisation au tableau des villes ; moyenne, pic et variation sont informatifs. Dans la même carte, activez ou désactivez (désactivé par défaut) un bloc public sur la page d’accueil qui n’affiche que les pages vues des 30 derniers jours (UTC) et le nombre de villes distinctes, sans noms de villes. Détail technique dans [`docs/estadisticas-web.md`](https://github.com/mapacho314/VIE/blob/main/docs/estadisticas-web.md).
- Active le **Mode développeur** uniquement sur des comptes précis : active ou révoque l’autorisation dans les lignes d’administration ou en saisissant un nom d’utilisateur et le code de l’immeuble (sans afficher les contacts) et consulte les comptes activés. Le compte activé voit `/developer`, où il choisit la caméra dans **Paramètres de la caméra** (dialogue partagé accessible depuis le menu flottant de `/guarda`, `/guarda/paquetes` et `/admin/historial`, et depuis un bouton en ligne près des contrôles de photo dans `/soporte`, sans menu flottant ni assistant; `/admin/soporte` n’a pas de paramètres de la caméra; même préférence du navigateur que `/guarda`, avec repli automatique), capture la vidéo, les journaux et l’étiquette du restaurateur expérimental par IA et, avec son autorisation, enregistre la vidéo et son JSON sur l’appareil local et envoie la capture à `soporte@vie-app.co` ; en mode développeur, la restauration expérimentale par IA est forcée activée en mémoire seulement et ne modifie pas la préférence partagée `vie_restauracion_ia` ; les métadonnées de la capture conservent la référence et les spécifications de la caméra utilisée, le serveur ne conserve pas la vidéo et la capture reste en attente de confirmation sans modifier le jeu de données curé. L’étiquette du colis peut être remplie avec le lecteur USB ou Bluetooth de codes-barres en mode clavier et corrigée avant de confirmer ; le champ reste éditable et la confirmation n’est pas cochée automatiquement. La liste des captures indique si l’ingestion a été marquée manuellement dans la base de données ; cette marque ne stocke pas la vidéo dans la base ni ne confirme l’étiquette. Dans Chrome et Edge, le sélecteur de dossier ne permet pas de choisir directement les dossiers Téléchargements, Documents ou Bureau entiers (il avertit qu’ils contiennent des fichiers système) : créez et choisissez un sous-dossier comme Téléchargements/VIE. Détail technique dans [`docs/modo-developer.md`](https://github.com/mapacho314/VIE/blob/main/docs/modo-developer.md).
- Ne voit pas les visites, colis, résidents ni données de piscine des immeubles.

Le premier superadministrateur se crée depuis la console avec `seed_platform.py`. Si le téléphone et les codes de secours sont perdus, la récupération se fait aussi depuis la console (`seed_platform.py --reset-2fa`). Les étapes de déploiement sont dans le [README](https://github.com/mapacho314/VIE/blob/main/README.fr.md).

![Organisation dans /plataforma avec marque, copropriétés, administrateurs et invitations.](plataforma-organizacion-fr.webp)

*Exemple de l’application : Organisation dans /plataforma avec marque, copropriétés, administrateurs et invitations.*

![Configuration des intégrations de la plateforme : URL publique, courriel SMTP et WhatsApp/Twilio.](plataforma-integraciones-fr.webp)

*Exemple de l’application : Configuration des intégrations de la plateforme : URL publique, courriel SMTP et WhatsApp/Twilio.*

![Configuration globale de l’assistant : actif, clé API chiffrée et limite journalière.](plataforma-asistente-config-fr.webp)

*Exemple de l’application : Configuration globale de l’assistant : actif, clé API chiffrée et limite journalière.*

![Utilisation et coûts globaux de l’assistant avec dépense, restant, projection, série et budget.](plataforma-asistente-uso-fr.webp)

*Exemple de l’application : Utilisation et coûts globaux de l’assistant avec dépense, restant, projection, série et budget.*

![Statistiques web et utilisateurs dans /plataforma avec état actuel et fenêtre de mesure.](plataforma-estadisticas-fr.webp)

*Exemple de l’application : Statistiques web et utilisateurs dans /plataforma avec état actuel et fenêtre de mesure.*

![Trafic web de la période avec pages vues, villes d’origine et graphique d’évolution.](plataforma-trafico-fr.webp)

*Exemple de l’application : Trafic web de la période avec pages vues, villes d’origine et graphique d’évolution.*

![Mode developer dans /plataforma pour activer des comptes et voir qui détient la permission.](plataforma-developer-fr.webp)

*Exemple de l’application : Mode developer dans /plataforma pour activer des comptes et voir qui détient la permission.*

![Écran /developer avec capture caméra, lecture de l’étiquette, vidéo et envoi de la capture au support.](developer-fr.webp)

*Exemple de l’application : Écran /developer avec capture caméra, lecture de l’étiquette, vidéo et envoi de la capture au support.*

## Marque de l’organisation

Dans `/plataforma`, chaque organisation dispose d’une carte **Marque de l’organisation** où la superadministration de la plateforme définit son thème de couleur et son logo de base, avec un **Aperçu** avant l’enregistrement. Cette marque s’applique à tous les immeubles de l’organisation — passés, présents et futurs — tant que l’immeuble n’a pas sa propre personnalisation; l’`admin` de l’immeuble ne modifie que la surcharge de son immeuble dans `/admin` et peut revenir à l’héritage. Les changements de l’organisation sont conservés dans son propre journal d’audit et ceux de l’immeuble dans le journal des modifications. Le logo est validé et converti en PNG par le serveur; les fichiers PNG, JPG ou WebP statiques jusqu’à 2 Mo et 4 MP sont acceptés (au plus 512 px et 256 Ko en sortie), sans SVG, HTML ni animations. `/login` conserve la marque VIE; `/reclamo/<token>` utilise la marque de l’immeuble.

![Organisation dans /plataforma avec marque, copropriétés, administrateurs et invitations.](plataforma-organizacion-fr.webp)

*Exemple de l’application : Organisation dans /plataforma avec marque, copropriétés, administrateurs et invitations.*

## Isolation et connexion

- **Connexion :** code de l’immeuble + nom d’utilisateur. Le nom d’utilisateur est unique par immeuble; le même nom d’utilisateur peut exister dans deux immeubles. Le navigateur retient le code après l’avoir saisi une fois.
- **Isolation :** les visites, colis, piscine, comptes et l’historique sont filtrés par immeuble. Un utilisateur d’un autre immeuble reçoit 404 ou 400, jamais les données d’autrui.
- **Immeuble inactif :** bloque la connexion et les sessions ouvertes de ses utilisateurs; les données restent intactes.
- **Données héritées :** au démarrage, les données héritées sont migrées vers « Organisation principale / Immeuble principal » avec le code `principal`. Les codes d’immeuble sont uniques sans tenir compte de la casse.

![Connexion avec le code de la copropriété, l’utilisateur, le mot de passe et le sélecteur de langue dans l’en-tête.](login-fr.webp)

*Exemple de l’application : Connexion avec le code de la copropriété, l’utilisateur, le mot de passe et le sélecteur de langue dans l’en-tête.*

![Second facteur : l’application demande le code à 6 chiffres de votre application TOTP.](login-2fa-fr.webp)

*Exemple de l’application : Second facteur : l’application demande le code à 6 chiffres de votre application TOTP.*

![Première connexion de l’administration : QR code et secret pour activer le second facteur dans une application TOTP.](login-2fa-setup-fr.webp)

*Exemple de l’application : Première connexion de l’administration : QR code et secret pour activer le second facteur dans une application TOTP.*

![Codes de secours à usage unique affichés une seule fois à l’activation du second facteur.](login-2fa-respaldo-fr.webp)

*Exemple de l’application : Codes de secours à usage unique affichés une seule fois à l’activation du second facteur.*

## Messages et invitations

L’administrateur de chaque immeuble décide dans `/admin` si son immeuble utilise le courriel et WhatsApp. La plateforme configure les identifiants et les interrupteurs maîtres :

- **Invitations :** essaient le courriel d’abord et, s’il manque ou échoue, WhatsApp. Les deux ne sont jamais envoyés si le premier réussit. Sans URL publique HTTPS valide, aucun lien automatique n’est envoyé et le lien manuel reste disponible.
- **Avis de colis :** envoyés quand le colis devient `en_porteria`, avec des rappels pour les résidents et une fenêtre de trois jours entre avis réels : aux résidents ayant un compte par les contacts de leur compte (courriel et, si Twilio WhatsApp est actif et qu’un cellulaire existe, WhatsApp) et aux destinataires non enregistrés par le courriel facultatif indiqué à l’enregistrement et, si WhatsApp est actif, par le cellulaire du colis. L’avis inclut le code de réclamation et les instructions ; le résident reçoit toujours son QR signé (et le Code128 du code court si l’immeuble utilise le code à barres). WhatsApp est le canal principal ; si les deux canaux sont actifs et qu’un contact existe, les deux sont essayés.
- Si le canal est désactivé pour l’immeuble ou par l’interrupteur maître, l’avis n’est ni envoyé ni consigné ; actif sans identifiants ou modèle, il reste en mode **sec** (`seco`) dans `notification_logs` sans ouvrir de réseau. Une erreur SMTP ou Twilio est isolée et n’annule pas le colis.
- En production, WhatsApp exige des modèles approuvés par Meta et un expéditeur approuvé. Le sandbox gratuit ne livre qu’aux numéros joints au sandbox.
- Les interrupteurs de l’immeuble commencent ainsi : courriel actif (si SMTP et l’interrupteur maître sont disponibles) et WhatsApp inactif.

Le guide d’exploitation de l’URL publique, SMTP, Twilio, modèles, coûts et diagnostics vit seulement dans le dépôt : [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md) et [`docs/whatsapp-twilio.md`](https://github.com/mapacho314/VIE/blob/main/docs/whatsapp-twilio.md).

![Configuration des intégrations de la plateforme : URL publique, courriel SMTP et WhatsApp/Twilio.](plataforma-integraciones-fr.webp)

*Exemple de l’application : Configuration des intégrations de la plateforme : URL publique, courriel SMTP et WhatsApp/Twilio.*

![Page d’invitation où la personne invitée définit son mot de passe avant sa première connexion.](invitacion-fr.webp)

*Exemple de l’application : Page d’invitation où la personne invitée définit son mot de passe avant sa première connexion.*

## Abonnements et page d’accueil

La page d’accueil publique est `/` et mène à la connexion actuelle (`/login`) et à la vente (`/suscribirse`). Elle explique que le code de VIE est libre (MIT), que chacun peut le copier, le forker, l’adapter et l’auto-héberger gratuitement, et que l’abonnement du service hébergé finance la maintenance et le développement continu. `/suscripcion` est la gestion de l’administrateur de l’immeuble et `/condiciones` publie les conditions du service. Sur `/suscribirse`, avant de remplir le formulaire, un avis direct sur les données personnelles renvoie à `/condiciones#datos` ; le même avis apparaît à la confirmation d’un essai et à l’approbation ou la gestion d’un abonnement avec accès.

Les pages publiques anonymes `/`, `/suscribirse`, `/acerca` et `/condiciones`, ainsi que la confirmation d’achat `/suscripcion/confirmada`, chargent Google Tag Manager (`GTM-M8SMKDRH`) pour mesurer les visites et les campagnes Google Ads. La confirmation n’affiche ni données de compte ni jeton et ne répond qu’avec le cookie signé du retour de paiement. Le conteneur se charge en mode restreint et n’active pas les cookies de mesure ni d’analyse tant que la personne n’accepte pas l’avis ; elle peut refuser ou changer sa décision dans « Préférences de mesure » au pied de page. Aucune donnée sur les résidents, les visiteurs, les comptes, les formulaires ou les jetons n’est envoyée ; sur la confirmation d’achat, et seulement si la mesure est acceptée, la conversion d’achat est envoyée avec le montant payé, la devise et le numéro interne de l’abonnement. Google reçoit l’adresse IP, le navigateur, l’URL et des données techniques. L’application authentifiée et les pages avec jeton ne chargent pas la balise. Le détail est dans `/condiciones#medicion`.

Chaque **immeuble** a son propre abonnement mensuel et son propre code pour les résidents et les gardiens. Le **forfait Organisation** permet de souscrire de 2 jusqu’à la limite configurable (10 par défaut) depuis `/suscribirse` — en créant un seul compte multi-immeubles `org_admin` avec code `org-...`, une seule 2FA et un sélecteur rapide — ou d’acheter des immeubles supplémentaires depuis `/suscripcion` ; si elle en a besoin de plus, elle écrit aux ventes à `mariana.vazquez@vie-app.co` et la superadministration la souscrit depuis `/plataforma` avec un CSV. Le prix initial est de 50 000 COP/mois par immeuble et chaque immeuble admet jusqu’à 10 000 comptes. Les immeubles payés expirés conservent leurs données pendant 6 mois, puis sont purgés automatiquement s’ils ne sont pas renouvelés (et les comptes `org_admin` sont purgés lorsque 100 % des immeubles de l’organisation ont été purgés) ; les immeubles existants sans abonnement enregistré et ceux créés directement par la plateforme restent exemptés. Les nouveaux immeubles du CSV de la plateforme ne sont pas exemptés : ils naissent avec un abonnement en attente.

L’**essai gratuit de 30 jours** est désactivé par défaut et s’active dans `/plataforma → Suscripciones`. Avec l’essai actif et SMTP configuré, une nouvelle inscription publique dont le courriel canonique n’a pas déjà utilisé un essai envoie un lien de confirmation valable 24 heures ; une fois le lien confirmé, le premier immeuble et son administration démarrent actifs, et les immeubles supplémentaires du forfait Organisation restent en attente de paiement et inactifs. Sans SMTP ou si l’envoi échoue, l’inscription ne crée ni compte, ni organisation, ni immeuble. L’essai admet jusqu’à 25 comptes au total et bloque les exports de données de l’immeuble. Au 30e jour, l’accès est coupé sans période de grâce et le balayage quotidien supprime les données opérationnelles, les comptes, l’immeuble et l’organisation de l’inscription, les demandes et les signalements avec leurs pièces jointes locales s’il n’y a pas de paiement approuvé ni d’activation manuelle avant la purge ; il ne reste qu’un registre d’éligibilité avec des hachages HMAC. Les immeubles payés, en grâce, exemptés ou hérités ne sont pas touchés. Un paiement approuvé ou activé manuellement avant la purge convertit l’immeuble et le mois payé commence à `max(hoy, fin_en)` s’il reste des jours d’essai. Les avis apparaissent dans l’application (`/suscripcion`, `/admin` et l’état public) et sont envoyés par SMTP aux jours d’avertissement configurés et le dernier jour. Un même courriel canonique ne peut pas commencer deux essais, mais peut commencer une inscription payante. Les sauvegardes externes et les pièces jointes déjà publiées dans des issues GitHub ne sont pas supprimées automatiquement ; la portée de cette exception reste en attente de la décision du mainteneur.

Dans **`/plataforma → Abonnements`**, la superadministration :

- configure le prix mensuel en COP, la limite de comptes, le nombre maximal d’immeubles par organisation, les jours de grâce et le courriel d’assistance ;
- active ou désactive l’essai gratuit (`prueba_habilitada`) et configure sa durée, son quota de comptes et ses jours d’avis ;
- consulte l’état et la date de fin de validité des abonnements.

Les demandes de paiement manuel et leur activation ou écartement se trouvent dans `/plataforma → Paiements manuels` ; la sous-section suivante décrit ce parcours.

Couper l’interrupteur de l’essai empêche les nouveaux essais ; ceux déjà actifs suivent leur cycle jusqu’à `fin_en`. La réversion est additive : aucune table ni donnée n’est supprimée lorsqu’il est désactivé.

Le paiement automatique utilise Mercado Pago Abonnements en COP et un webhook signé sur `/webhooks/mercadopago`. Si Mercado Pago n’est pas configuré ou échoue, l’achat affiche `soporte@vie-app.co` et est enregistré pour activation manuelle. Les identifiants Mercado Pago sont chargés depuis le `.env` local ou les variables Railway ; ils ne sont jamais enregistrés dans la base ni affichés dans le panneau. La procédure technique et le test avec tunnel sont dans [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

### Acheter plus d’immeubles que la limite

Le forfait Organisation en libre-service permet d’acheter jusqu’à la limite en vigueur (10 par défaut), affichée avec sa valeur actuelle à l’écran. Si une organisation a besoin de plus d’immeubles que cette limite, elle doit écrire aux ventes à `mariana.vazquez@vie-app.co`. L’avis apparaît dans `/suscribirse` (forfait Organisation), dans `/suscripcion` (carte Forfait Organisation et lorsque la limite est atteinte), dans les erreurs de limite, dans `/condiciones`, sur la page d’accueil, dans cette wiki et dans les README. Le contact est un lien `mailto:` qui ne dépend ni de SMTP ni de Mercado Pago ; l’opérateur peut le modifier avec `VIE_VENTAS_EMAIL` (par défaut `mariana.vazquez@vie-app.co`). La superadministration traite ces cas avec le CSV de la plateforme ; le libre-service ne change pas.

**À expliquer pour l’assistance.** Si une organisation a besoin de plus de 10 immeubles, le libre-service ne suffit pas : la personne doit écrire aux ventes à `mariana.vazquez@vie-app.co`. Les ventes ou la superadministration importent le CSV dans `/plataforma → Abonnements par CSV`, envoient à chaque responsable le lien de paiement de son immeuble et la personne paie avec Mercado Pago ou demande un paiement manuel ; la superadministration active le paiement dans `/plataforma → Paiements manuels`. L’avis dans l’application et la limite atteinte ressemblent à ceci :

![Avis des ventes du forfait Organisation](suscripciones-mas-10-aviso.png)

![Limite d’immeubles atteinte dans la gestion de l’abonnement](suscripciones-tope-alcanzado.png)

### Paiements manuels pour l’assistance

La superadministration se connecte à `/login` avec le code `plataforma` et la 2FA. Le chemin est `/plataforma → Paiements manuels`. La carte reste toujours visible et regroupe le **paiement manuel**, les **demandes** en attente et leur historique.

**Ce que montre le panneau.** Le compteur de demandes en attente ; le tableau des demandes avec organisation, immeuble et code, administration, prix du forfait, date et note ; l’historique des paiements manuels avec montant, date, personne qui l’a enregistré, échéance et référence ou détail ; et les demandes traitées et écartées avec état, date, responsable et note.

**Comment activer un mois.**

1. Ouvrez **Activer un mois** sur la bonne demande et vérifiez l’organisation, l’immeuble, le code, l’administration et le prix.
2. Saisissez une référence facultative (`referencia`, maximum 500 caractères). Si vous la laissez vide, le numéro de la demande est utilisé.
3. Vérifiez le montant reçu en COP. Il est prérempli avec le prix de cet abonnement et peut différer du prix global, car l’abonnement conserve son prix historique. Si vous le modifiez, le panneau vous avertit et le paiement est enregistré avec le montant saisi.
4. Confirmez avec **Activer pour un mois**. Le paiement manuel est enregistré, un mois est ajouté à partir de la fin en cours ou d’aujourd’hui (pendant un essai gratuit, à partir de `max(hoy, fin_en)`), l’immeuble et l’administration en attente sont activés, l’essai est converti et la demande sélectionnée est fermée. La liste se recharge avec la nouvelle échéance.

**Comment écarter une demande.** Ouvrez **Écarter** sur la bonne ligne. **Annuler** ne change rien. Confirmer l’écartement ferme seulement la demande : cela ne modifie ni l’accès, ni la validité, ni les paiements.

**Référence en double et erreurs fréquentes.** Une référence s’utilise une fois par paiement dans le même abonnement. Si elle existe déjà, l’API n’ajoute aucun mois, renvoie une erreur et laisse la demande en attente ; ne dites pas à la personne que le paiement a été appliqué. Autres réponses fréquentes : session expirée (reconnectez-vous), sans permission (le compte n’est pas de superadministration), demande déjà traitée ou inexistante (rechargez le panneau), montant invalide (doit être un entier positif en COP), référence de plus de 500 caractères et montant différent (accepté et enregistré). Un immeuble désactivé par la plateforme n’est pas réactivé par un paiement manuel. Une demande en attente n’empêche pas la purge d’un essai gratuit expiré.

Le détail technique et le contrat de l’API sont dans [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Paiements manuels dans /plataforma avec demandes en attente, activation d’un mois et historique.](plataforma-pagos-manuales-fr.webp)

*Exemple de l’application : Paiements manuels dans /plataforma avec demandes en attente, activation d’un mois et historique.*

### Abonnement par CSV depuis la plateforme

La superadministration abonne plusieurs immeubles d’une **organisation existante** depuis `/plataforma → Abonnements par CSV` (ancre `#suscripciones-csv`). La carte est toujours visible après **Paiements manuels** et avant la configuration **Abonnements**. Le CSV ne crée pas l’organisation ni les administrations, ne démarre pas d’essai gratuit et ne change ni la limite publique de 10 immeubles par défaut, ni la conservation, ni l’annulation, ni Mercado Pago.

**Étapes de la superadministration.**

1. Connectez-vous à `/plataforma` avec un compte `superadmin` et la 2FA, puis choisissez l’**organisation existante**.
2. Téléchargez le modèle depuis `GET /plataforma/suscripciones/plantilla.csv`. L’en-tête exact est `conjunto,codigo,pais,precio,email_pago`.
3. Remplissez une ligne par immeuble. Le fichier est en UTF-8 (BOM toléré), séparé par des virgules, jusqu’à 1 Mo et 1000 lignes.
4. Téléversez le fichier et utilisez **Aperçu**. Rien n’est enregistré : vous voyez les erreurs par ligne et quels immeubles seraient créés, signalés comme doublons, omis ou convertis.
5. Cochez **Convertir les immeubles exempts en abonnement en attente** (`convertir_exentos`) seulement si vous voulez convertir en abonnement en attente un immeuble existant actuellement exempté. L’écran avertit qu’il perd l’accès jusqu’au paiement. Sans cette case, les exemptés sont omis.
6. Confirmez l’importation. Si une ligne contient une erreur, rien n’est créé ni modifié. Réimporter le même CSV est sûr : les immeubles existants avec abonnement sont signalés comme doublons sans modifier les données ni faire tourner les jetons.
7. Consultez l’aperçu ou le résultat paginé par 25 lignes (avec filtre rapide toutes, avec erreur ou prêtes) et copiez ou téléchargez le tableau complet `conjunto → enlace`. Le bouton **Liens de paiement** de chaque organisation ouvre une boîte de dialogue avec recherche, filtre par statut, pagination côté serveur (25 par page) et téléchargement du CSV complet en continu.
8. S’il manque l’administration d’un immeuble, invitez-la ensuite avec le parcours actuel de `/plataforma` ; le CSV ne crée pas d’utilisateurs. Envoyez à chaque responsable le lien public de son immeuble.

![Aperçu du CSV des abonnements](suscripciones-csv-vista-previa.png)

![Résultat avec les liens de paiement](suscripciones-csv-resultado.png)

![Dialogue des liens de paiement de l’organisation](suscripciones-csv-enlaces.png)

**Colonnes du modèle.**

| Colonne | Obligatoire | Ce qu’elle doit contenir |
|---|---|---|
| `conjunto` | oui | Nom de l’immeuble, de 2 à 120 caractères ; unique dans l’organisation et dans le CSV. |
| `codigo` | oui | Code d’accès de l’immeuble selon la règle des codes de VIE ; unique globalement et dans le CSV. |
| `pais` | non | Pays de l’immeuble ; s’il manque, `CO`. |
| `precio` | non | Prix mensuel en COP, entier positif ; s’il manque, le prix global en vigueur. |
| `email_pago` | non | Courriel du payeur ; s’il manque, le courriel d’une administration de l’organisation. S’il n’y a aucune administration avec courriel, la ligne est une erreur. |

**Ce que signifie chaque résultat.**

- **Nouvel immeuble :** naît actif avec un `Suscripcion` en attente, prix historique, `payer_email` et son propre lien de paiement. L’accès reste bloqué jusqu’au paiement ou à l’activation manuelle ; il n’est pas exempté et n’a pas d’essai gratuit.
- **Immeuble en doublon :** immeuble existant qui a déjà un `Suscripcion`. Signalé comme doublon, non modifié, jeton non renouvelé.
- **Immeuble exempté omis :** immeuble existant sans `Suscripcion` (normalement actif). Omis par défaut ; ne perd pas l’accès.
- **Conversion explicite :** avec `convertir_exentos`, cet immeuble exempté passe en abonnement en attente et **perd l’accès jusqu’au paiement ou à l’activation**. L’avertissement apparaît dans l’aperçu.
- **Ligne en erreur :** bloque l’importation complète jusqu’à correction du fichier.

**Liens, paiement et activation.**

Chaque immeuble importé reçoit son propre lien public `/suscripcion/estado/<checkout_token>` ; la page montre l’état, la validité et le prix et n’affiche pas de données personnelles sans session. Le responsable ouvre le lien et paie avec Mercado Pago ou demande un paiement manuel ; si l’immeuble n’a pas encore d’administration, le lien permet de demander un paiement manuel. La superadministration active le paiement dans `/plataforma → Paiements manuels` : enregistre le paiement manuel, prolonge d’un mois et active l’immeuble et son administration s’ils étaient en attente. Une demande en attente n’arrête pas la purge d’un essai gratuit expiré.

**Erreurs fréquentes.**

- Fichier de plus de 1 Mo ou plus de 1000 lignes, en-tête différent de `conjunto,codigo,pais,precio,email_pago`, encodage autre que UTF-8 ou lignes sans virgule.
- Nom d’immeuble répété dans l’organisation ou dans le CSV, code répété globalement ou dans le CSV, code mal formé, prix qui n’est pas un entier positif en COP.
- `email_pago` vide et organisation sans administration avec courriel.
- L’importation dépasse le plafond dur de 1000 immeubles de l’organisation.
- Session expirée ou compte sans permission de superadministration : reconnectez-vous avec le bon compte ; l’opération n’est pas appliquée.
- Après une erreur, corrigez le fichier et revenez à l’aperçu ; l’importation ne crée rien tant que toutes les lignes ne sont pas valides.

L’opération est auditée dans `EditLog` et réservée à la superadministration. Retirer la carte ou les points de terminaison n’affecte pas les abonnements déjà créés ; nettoyer un lot importé est une opération manuelle et destructive qui exige l’approbation préalable. Le détail technique est dans [`docs/suscripciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/suscripciones.md).

![Abonnement par CSV depuis /plataforma : organisation, fichier, aperçu et liens de paiement.](plataforma-suscripciones-csv-fr.webp)

*Exemple de l’application : Abonnement par CSV depuis /plataforma : organisation, fichier, aperçu et liens de paiement.*

![Page publique de vente avec les forfaits, l’essai gratuit de 30 jours et l’avis sur les données personnelles.](suscribirse-fr.webp)

*Exemple de l’application : Page publique de vente avec les forfaits, l’essai gratuit de 30 jours et l’avis sur les données personnelles.*

![Gestion de l’abonnement de la copropriété : état, échéance, paiements et forfait Organisation.](suscripcion-fr.webp)

*Exemple de l’application : Gestion de l’abonnement de la copropriété : état, échéance, paiements et forfait Organisation.*

![Paiements manuels dans /plataforma avec demandes en attente, activation d’un mois et historique.](plataforma-pagos-manuales-fr.webp)

*Exemple de l’application : Paiements manuels dans /plataforma avec demandes en attente, activation d’un mois et historique.*

## Comptes du personnel

L’entreprise et l’administration de l’immeuble créent les comptes `guarda`, `piscina` et `admin` par invitation ou CSV. Voir [Comptes](cuentas-fr). Pour la configuration et la récupération de la 2FA, voir [Administration](administracion-fr).

![Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.](admin-cuentas-fr.webp)

*Exemple de l’application : Écran /admin/cuentas avec création de compte et importation d’utilisateurs depuis un CSV.*
