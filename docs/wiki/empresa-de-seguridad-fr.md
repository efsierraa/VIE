**Langue / Language:** [Español](empresa-de-seguridad) | [English](empresa-de-seguridad-en) | [Português](empresa-de-seguridad-pt) | Français

# Entreprise de sécurité et plateforme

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

## Ce que fait l’entreprise de sécurité

- Exploite la guérite des immeubles qu’elle gère et crée ses organisations et ses immeubles depuis la plateforme.
- Crée le premier administrateur de chaque immeuble par invitation et décide de la configuration des messages de la plateforme.
- L’administration et le conseil de chaque immeuble supervisent leurs propres données; l’entreprise ne voit ni ne modifie les données opérationnelles depuis la plateforme.

## Plateforme

La **superadministration de la plateforme** se connecte par `/login` avec le code réservé `plataforma` et son nom d’utilisateur. La 2FA y est aussi obligatoire. Depuis `/plataforma` :

- Crée et renomme des organisations, crée des immeubles et crée le premier administrateur de chaque immeuble avec au moins un contact (courriel ou cellulaire compatible WhatsApp). Le compte est créé en attente et l’application essaie d’envoyer l’invitation automatiquement; elle affiche aussi le lien manuel une fois.
- Choisit le pays de l’immeuble lors de sa création ou de sa modification. La liste initiale active la Colombie (`CO`), le Mexique (`MX`), les États-Unis (`US`), le Canada (`CA`) et le Brésil (`BR`); changer le pays ne modifie pas les visites, colis, comptes, pièces d’identité ni l’historique enregistrés. Détails dans [`docs/paises-fr.md`](https://github.com/efsierraa/VIE/blob/main/docs/paises-fr.md).
- Configure les **Intégrations de messagerie** : URL publique HTTPS, courriel SMTP et WhatsApp/Twilio. Les identifiants sont conservés chiffrés avec `VIE_CREDENTIALS_KEY` et ne sont jamais renvoyés en entier; vous pouvez tester chaque connexion.
- Active ou désactive les interrupteurs maîtres de courriel et de WhatsApp pour toute la plateforme.
- Configure l’assistant dans la carte **Configuration de l’assistant** : l’active ou le désactive pour toute la plateforme, enregistre ou supprime la clé API du fournisseur (conservée chiffrée avec `VIE_CREDENTIALS_KEY` et jamais affichée; s’il n’y a pas de clé enregistrée, `VIE_AGENTE_API_KEY` est utilisée) et fixe sa limite journalière globale de requêtes (`0` ou vide = sans limite). Le panneau montre si une clé est configurée et combien de requêtes ont été faites dans le jour UTC. Voir [Assistant de soutien](asistente-de-soporte-fr).
- Ne voit pas les visites, colis, résidents ni données de piscine des immeubles.

Le premier superadministrateur se crée depuis la console avec `seed_platform.py`. Si le téléphone et les codes de secours sont perdus, la récupération se fait aussi depuis la console (`seed_platform.py --reset-2fa`). Les étapes de déploiement sont dans le [README](https://github.com/efsierraa/VIE/blob/main/README.fr.md).

## Marque de l’organisation

Dans `/plataforma`, chaque organisation dispose d’une carte **Marque de l’organisation** où la superadministration de la plateforme définit son thème de couleur et son logo de base, avec un **Aperçu** avant l’enregistrement. Cette marque s’applique à tous les immeubles de l’organisation — passés, présents et futurs — tant que l’immeuble n’a pas sa propre personnalisation; l’`admin` de l’immeuble ne modifie que la surcharge de son immeuble dans `/admin` et peut revenir à l’héritage. Les changements de l’organisation sont conservés dans son propre journal d’audit et ceux de l’immeuble dans le journal des modifications. Le logo est validé et converti en PNG par le serveur; les fichiers PNG, JPG ou WebP statiques jusqu’à 2 Mo et 4 MP sont acceptés (au plus 512 px et 256 Ko en sortie), sans SVG, HTML ni animations. `/login` conserve la marque VIE; `/reclamo/<token>` utilise la marque de l’immeuble.

## Isolation et connexion

- **Connexion :** code de l’immeuble + nom d’utilisateur. Le nom d’utilisateur est unique par immeuble; le même nom d’utilisateur peut exister dans deux immeubles. Le navigateur retient le code après l’avoir saisi une fois.
- **Isolation :** les visites, colis, piscine, comptes et l’historique sont filtrés par immeuble. Un utilisateur d’un autre immeuble reçoit 404 ou 400, jamais les données d’autrui.
- **Immeuble inactif :** bloque la connexion et les sessions ouvertes de ses utilisateurs; les données restent intactes.
- **Données héritées :** au démarrage, les données héritées sont migrées vers « Organisation principale / Immeuble principal » avec le code `principal`. Les codes d’immeuble sont uniques sans tenir compte de la casse.

## Messages et invitations

L’administrateur de chaque immeuble décide dans `/admin` si son immeuble utilise le courriel et WhatsApp. La plateforme configure les identifiants et les interrupteurs maîtres :

- **Invitations :** essaient le courriel d’abord et, s’il manque ou échoue, WhatsApp. Les deux ne sont jamais envoyés si le premier réussit. Sans URL publique HTTPS valide, aucun lien automatique n’est envoyé et le lien manuel reste disponible.
- **Avis de colis :** envoyés quand le colis devient `en_porteria`, avec des rappels pour les résidents et une fenêtre de trois jours entre avis réels : aux résidents ayant un compte par les contacts de leur compte (courriel et, si Twilio WhatsApp est actif et qu’un cellulaire existe, WhatsApp) et aux destinataires non enregistrés par le courriel facultatif indiqué à l’enregistrement et, si WhatsApp est actif, par le cellulaire du colis. L’avis inclut le code de réclamation et les instructions ; le résident reçoit toujours son QR signé (et le Code128 du code court si l’immeuble utilise le code à barres). WhatsApp est le canal principal ; si les deux canaux sont actifs et qu’un contact existe, les deux sont essayés.
- Si le canal est désactivé pour l’immeuble ou par l’interrupteur maître, l’avis n’est ni envoyé ni consigné ; actif sans identifiants ou modèle, il reste en mode **sec** (`seco`) dans `notification_logs` sans ouvrir de réseau. Une erreur SMTP ou Twilio est isolée et n’annule pas le colis.
- En production, WhatsApp exige des modèles approuvés par Meta et un expéditeur approuvé. Le sandbox gratuit ne livre qu’aux numéros joints au sandbox.
- Les interrupteurs de l’immeuble commencent ainsi : courriel actif (si SMTP et l’interrupteur maître sont disponibles) et WhatsApp inactif.

Le guide d’exploitation de l’URL publique, SMTP, Twilio, modèles, coûts et diagnostics vit seulement dans le dépôt : [`docs/integraciones.md`](https://github.com/efsierraa/VIE/blob/main/docs/integraciones.md) et [`docs/whatsapp-twilio.md`](https://github.com/efsierraa/VIE/blob/main/docs/whatsapp-twilio.md).

## Abonnements et page d’accueil

La page d’accueil publique est `/` et mène à la connexion actuelle (`/login`) et à la vente (`/suscribirse`). Elle explique que le code de VIE est libre (MIT), que chacun peut le copier, le forker, l’adapter et l’auto-héberger gratuitement, et que l’abonnement du service hébergé finance la maintenance et le développement continu. `/suscripcion` est la gestion de l’administrateur de l’immeuble et `/condiciones` publie les conditions du service.

Chaque **immeuble** a son propre abonnement mensuel et son propre compte d’administration. Le **forfait Organisation** permet à une organisation de plus d’un immeuble d’acheter des immeubles supplémentaires depuis `/suscripcion` jusqu’à la limite configurable (10 par défaut). Le prix initial est de 50 000 COP/mois par immeuble et chaque immeuble admet jusqu’à 10 000 comptes. Les immeubles payés expirés conservent leurs données pendant 6 mois, puis sont purgés automatiquement s’ils ne sont pas renouvelés ; les immeubles existants sans abonnement enregistré et ceux créés directement par la plateforme restent exemptés.

L’**essai gratuit de 30 jours** est désactivé par défaut et s’active dans `/plataforma → Suscripciones`. Avec l’essai actif et SMTP configuré, une nouvelle inscription publique dont le courriel canonique n’a pas déjà utilisé un essai envoie un lien de confirmation valable 24 heures ; une fois le lien confirmé, le premier immeuble et son administration démarrent actifs, et les immeubles supplémentaires du forfait Organisation restent en attente de paiement et inactifs. Sans SMTP ou si l’envoi échoue, l’inscription ne crée ni compte, ni organisation, ni immeuble. L’essai admet jusqu’à 25 comptes au total et bloque les exports de données de l’immeuble. Au 30e jour, l’accès est coupé sans période de grâce et le balayage quotidien supprime les données opérationnelles, les comptes, l’immeuble et l’organisation de l’inscription, les demandes et les signalements avec leurs pièces jointes locales s’il n’y a pas de paiement approuvé ni d’activation manuelle avant la purge ; il ne reste qu’un registre d’éligibilité avec des hachages HMAC. Les immeubles payés, en grâce, exemptés ou hérités ne sont pas touchés. Un paiement approuvé ou activé manuellement avant la purge convertit l’immeuble et le mois payé commence à `max(hoy, fin_en)` s’il reste des jours d’essai. Les avis apparaissent dans l’application (`/suscripcion`, `/admin` et l’état public) et sont envoyés par SMTP aux jours d’avertissement configurés et le dernier jour. Un même courriel canonique ne peut pas commencer deux essais, mais peut commencer une inscription payante. Les sauvegardes externes et les pièces jointes déjà publiées dans des issues GitHub ne sont pas supprimées automatiquement ; la portée de cette exception reste en attente de la décision du mainteneur.

Dans **`/plataforma → Abonnements`**, la superadministration :

- configure le prix mensuel en COP, la limite de comptes, le nombre maximal d’immeubles par organisation, les jours de grâce et le courriel d’assistance ;
- active ou désactive l’essai gratuit (`prueba_habilitada`) et configure sa durée, son quota de comptes et ses jours d’avis ;
- consulte l’état et la date de fin de validité des abonnements.

Les demandes de paiement manuel et leur activation ou écartement se trouvent dans `/plataforma → Paiements manuels` ; la sous-section suivante décrit ce parcours.

Couper l’interrupteur de l’essai empêche les nouveaux essais ; ceux déjà actifs suivent leur cycle jusqu’à `fin_en`. La réversion est additive : aucune table ni donnée n’est supprimée lorsqu’il est désactivé.

Le paiement automatique utilise Mercado Pago Abonnements en COP et un webhook signé sur `/webhooks/mercadopago`. Si Mercado Pago n’est pas configuré ou échoue, l’achat affiche `soporte@vie-app.co` et est enregistré pour activation manuelle. Les identifiants Mercado Pago sont chargés depuis le `.env` local ou les variables Railway ; ils ne sont jamais enregistrés dans la base ni affichés dans le panneau. La procédure technique et le test avec tunnel sont dans [`docs/suscripciones.md`](https://github.com/efsierraa/VIE/blob/main/docs/suscripciones.md).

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

Le détail technique et le contrat de l’API sont dans [`docs/suscripciones.md`](https://github.com/efsierraa/VIE/blob/main/docs/suscripciones.md).

## Comptes du personnel

L’entreprise et l’administration de l’immeuble créent les comptes `guarda`, `piscina` et `admin` par invitation ou CSV. Voir [Comptes](cuentas-fr). Pour la configuration et la récupération de la 2FA, voir [Administration](administracion-fr).
