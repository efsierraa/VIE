**Langue / Language:** [Español](multi-conjunto) | [English](multi-conjunto-en) | [Português](multi-conjunto-pt) | Français

# Mode multi-immeuble

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Le **mode multi-immeuble** permet d’exploiter plusieurs immeubles d’une même **organisation** avec un seul compte d’administration, le rôle **administrateur d’organisation (`org_admin`)**, un seul deuxième facteur TOTP et un sélecteur d’immeuble actif dans l’en-tête. Il sert lorsqu’une entreprise de sécurité, une agence immobilière ou une administration multi-sites gère plus d’un immeuble et veut éviter un compte `admin` avec sa propre 2FA pour chacun. Il n’exploite que les immeubles actifs de sa propre organisation et ne donne pas accès à `/plataforma`.

## Comment ça fonctionne

1. Vous vous connectez par `/login` avec le code de votre organisation (`org-<slug>-<id>`), votre nom d’utilisateur et votre mot de passe. Le code n’est pas celui d’un immeuble : c’est celui de l’organisation.
2. Vous configurez ou saisissez votre unique code TOTP à 6 chiffres. L’étiquette dans l’application TOTP est `<usuario>@<org.code>`.
3. L’application ouvre l’immeuble actif dans `/admin`. Depuis l’en-tête, vous passez à n’importe quel autre immeuble actif de l’organisation sans fermer la session ni redemander la 2FA.
4. Toutes les opérations s’appliquent à l’immeuble actif et sont consignées dans son contrôle des modifications.

```mermaid
flowchart LR
  A[Connexion avec le code org-...] --> B[Une seule 2FA TOTP]
  B --> C[Immeuble actif dans l’en-tête]
  C --> D[Vous gérez /admin de l’immeuble actif]
  C --> E[Vous passez à un autre immeuble actif sans vous reconnecter]
```

![Sélecteur d’immeuble actif dans l’en-tête avec la recherche d’immeubles.](multi-conjunto-selector-fr.webp)

*Exemple de l’application : Sélecteur d’immeuble actif dans l’en-tête avec la recherche d’immeubles.*

## Ce que le compte org_admin peut faire

- Exploiter tout immeuble **actif** de sa propre organisation dans `/admin`, `/admin/cuentas`, `/admin/historial`, `/admin/paquetes/csv`, `/suscripcion`, `/cuenta` et `/soporte`.
- Voir dans `/cuenta` le nom de l’organisation, son code `org-...` avec un bouton pour le copier, l’immeuble actif et le formulaire de contact.
- Changer d’immeuble depuis `/suscripcion` avec le bouton **Gérer cet immeuble**, ou depuis le sélecteur de l’en-tête sur n’importe quel écran.
- Conserver les comptes `admin` locaux qui existaient déjà dans chaque immeuble. Le compte `org_admin` ne duplique pas les comptes `admin` lorsqu’on ajoute des immeubles supplémentaires.

**Limites :** le compte `org_admin` n’entre pas dans `/plataforma` ni dans les API de la plateforme ; il ne voit pas et ne peut pas passer aux immeubles d’une autre organisation ; il ne peut pas exploiter d’immeubles inactifs ni désactiver sa propre 2FA obligatoire. Les comptes `org_admin` ne consomment pas le quota de comptes de chaque immeuble.

## Comment changer d’immeuble

Dans l’en-tête, un bouton affiche le nom de l’immeuble actif. Il ouvre la boîte de dialogue **Changer d’immeuble**, qui permet de :

- chercher par nom ou code de l’immeuble ;
- voir jusqu’à 20 immeubles actifs et taper pour filtrer les autres ;
- choisir l’immeuble de destination et continuer sur le même écran d’administration.

Le changement conserve la session et le deuxième facteur : inutile de se déconnecter ou de saisir de nouveau le code TOTP.

## Protection entre onglets

Si vous changez d’immeuble dans un autre onglet, l’application vous avertit avant d’enregistrer des modifications depuis un onglet obsolète. Cet onglet affiche un avis avec un bouton de rechargement et rejette les mutations pour éviter d’écrire dans le mauvais immeuble. Rechargez l’onglet et répétez l’action. Dans `/suscripcion`, les formulaires de paiement, d’annulation, de paiement manuel et d’achat d’immeubles appliquent la même protection.

## États particuliers

| Situation | Ce qui se passe |
|---|---|
| L’abonnement de l’immeuble actif est expiré | Entrer dans `/admin` redirige vers `/suscripcion`, mais le sélecteur reste disponible pour passer à un autre immeuble à jour. |
| L’immeuble actif est désactivé pendant votre travail | À la requête suivante, l’application vous bascule vers le premier immeuble actif restant et affiche un avis en haut. |
| L’organisation n’a aucun immeuble actif | Les écrans opérationnels redirigent vers `/org/sin-conjuntos` et les API opérationnelles répondent `403`. Vous gardez l’accès à `/cuenta`, `/soporte` et à vos données de profil. |
| Le compte tente d’exploiter un immeuble d’une autre organisation | L’application répond `404` ; l’immeuble n’apparaît pas dans le sélecteur. |

## Comment l’obtenir

- **Libre-service avec le forfait Organisation :** dans `/suscribirse`, vous choisissez **VIE Organisation**, définissez votre code `org-...` et souscrivez entre 2 et la limite en vigueur (10 immeubles par défaut). L’application crée un seul compte `org_admin` au lieu de dupliquer les administrations locales. Vous pouvez ajouter des immeubles dans `/suscripcion` tant que la limite n’est pas atteinte ; une fois atteinte, l’avis des ventes affiche le courriel de contact.
- **Inscription depuis la plateforme :** la superadministration crée le compte `org_admin` dans `/plataforma/organizaciones/{id}` et envoie l’invitation à usage unique, valide 72 heures. Après avoir activé son mot de passe, l’utilisateur se connecte avec le code de l’organisation et configure sa 2FA.

## Voir aussi

- [Administration](administracion-fr) : écrans et tâches de chaque immeuble.
- [Entreprise de sécurité](empresa-de-seguridad-fr) : organisations, immeubles et abonnements dans `/plataforma`.
- [Comptes](cuentas-fr) : invitations, mots de passe, 2FA et permissions par rôle.
- Détail technique du rôle dans [`docs/org-admin.md`](https://github.com/mapacho314/VIE/blob/main/docs/org-admin.md).
