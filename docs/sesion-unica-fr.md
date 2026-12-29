# Une seule session par compte

[Español](sesion-unica.md) | [English](sesion-unica-en.md) | [Português](sesion-unica-pt.md) | [Français](sesion-unica-fr.md)

Chaque compte VIE ne dispose que d’une seule session active à la fois. Lorsque le même compte termine une connexion sur un autre appareil, la session précédente cesse de fonctionner à sa requête suivante. Ce document explique le flux pour les personnes utilisatrices et le support : ce que voit l’appareil déplacé, le comportement avec la 2FA, les actions qui ferment la session et la façon de revenir en arrière.

## Ce que signifie « une seule session »

Un compte est personnel : il n’est pas conçu pour être utilisé en même temps à deux postes. La connexion complète la plus récente l’emporte. Une connexion est complète lorsque la personne saisit son mot de passe et, si le compte a la 2FA activée, franchit aussi le deuxième facteur avec son application ou avec un code de secours.

À la fin de cette connexion, le serveur émet une nouvelle session et remplace la précédente. L’appareil précédent ne le découvre qu’à sa requête suivante : une page le redirige vers `/login` et une action JSON répond `401`. Dans les deux cas, il faut se reconnecter pour continuer ; en le faisant, la session active sur l’autre appareil est fermée.

```mermaid
sequenceDiagram
  participant A as Appareil A
  participant S as Serveur
  participant B as Appareil B
  A->>S: Termine la connexion (mot de passe et 2FA si activée)
  S-->>A: Session active
  Note over A,B: Le compte n’admet qu’une seule session active
  B->>S: Termine la connexion (mot de passe et 2FA)
  S-->>B: Nouvelle session ; la précédente est remplacée
  A->>S: Requête suivante
  S-->>A: Redirige vers /login ou répond 401
```

## Ce que voit l’appareil déplacé

- Sur `/login`, un avis permanent avec `role="alert"` s’affiche : « Votre compte s'est connecté sur un autre appareil et cette session a été fermée. Ce que vous étiez en train de saisir n'a pas été enregistré. Si ce n'était pas vous, changez votre mot de passe. »
- L’avis reste visible si `/login` est rechargé ou si une tentative de connexion échoue. Il disparaît lorsque la connexion réussit.
- Pour les actions qui envoient des données sans recharger la page (par exemple, enregistrer un formulaire ou un bouton de tableau), l’application affiche une erreur indiquant que la session a été remplacée et demande de se reconnecter ; elle ne la présente pas comme une expiration normale de session.
- Ce que la personne était en train de saisir sur cet appareil n’est pas enregistré. Si elle doit changer d’appareil au milieu d’une tâche, mieux vaut enregistrer avant.
- Si elle ne reconnaît pas la connexion, elle doit changer son mot de passe depuis **Mon profil** ou demander à l’administration de l’attribuer ; ce changement ferme tous les cookies du compte.
- Après une nouvelle connexion, elle arrive à l’accueil de son rôle, pas à l’écran où elle se trouvait.
- L’avis « autre appareil » n’apparaît que lorsque la session a été remplacée par une connexion complète. Si la session s’est terminée par une déconnexion, une réinitialisation de la 2FA par l’administration, une désactivation, un changement de mot de passe ou un cookie antérieur au déploiement, l’application demande de se reconnecter sans cet avis.

## Avec la 2FA activée

Lorsque le compte a la 2FA, saisir le mot de passe sur un autre appareil **ne** déplace **pas** la session active : le serveur ne conserve qu’une pré-session de courte durée pour demander le code.

La session précédente n’est remplacée que lorsque le deuxième facteur est franchi :

- avec le code à 6 chiffres de l’application d’authentification ;
- ou avec un code de secours à usage unique.

Chaque code de secours ne sert qu’une fois. La consommation du code et la nouvelle session sont enregistrées ensemble : si la création de la session échoue, le code n’est pas consommé et peut être réutilisé.

## Fermer la session

- **Se déconnecter** invalide la session sur le serveur en plus de supprimer le cookie du navigateur. Un cookie copié avant la déconnexion ne fonctionne plus ensuite.
- Se déconnecter depuis un appareil déplacé ne ferme pas la session active du compte : cela ne nettoie que le cookie local de ce navigateur.
- La déconnexion conditionnelle n’efface la session que si le cookie correspond à la session active du compte.
- Le lien **Se déconnecter** utilise `GET /logout`, comme avant. Le cookie `SameSite=Lax` n’est pas envoyé dans les requêtes tierces comme `<img>`, donc un autre site ne peut pas invalider la session côté serveur avec une sous-ressource ; une navigation de premier niveau depuis un autre site peut toutefois mener à `/login` et fermer la session (sans exposer de données), et la personne peut se reconnecter quand elle le souhaite.
- Si la base de données ne répond pas lors de l’invalidation de la session côté serveur, le navigateur efface quand même son cookie ; l’empreinte de la session subsiste jusqu’à la prochaine connexion du compte ou jusqu’à l’expiration du cookie (12 h).

## Appareil perdu ou changement de mot de passe

- Si un appareil est perdu, se connecter depuis un autre déplace la session de l’appareil perdu dès que le compte termine sa connexion.
- En cas de soupçon qu’une autre personne connaît le mot de passe, le changer ferme toutes les sessions et tous les cookies du compte ; il faut se reconnecter avec le nouveau mot de passe.
- L’administration peut fermer la session d’un compte sans attendre que la personne l’utilise : lors de l’attribution d’un mot de passe, de la réinitialisation de sa 2FA (par l’administration ou la console de la plateforme), de la désactivation du compte ou, sur la plateforme, du retour d’un administrateur actif à l’état en attente avec une nouvelle invitation.

| Action | Session active |
|---|---|
| Changer son propre mot de passe | Se ferme |
| L’administration attribue un mot de passe | Se ferme |
| L’administration ou la console de la plateforme réinitialise la 2FA | Se ferme ; il faut se reconnecter et reconfigurer la 2FA |
| Désactiver le compte | Se ferme |
| Régénérer l’invitation d’un administrateur actif (redevient en attente) | Se ferme ; perd aussi la 2FA |
| Modifier le profil, les contacts, la tour ou l’appartement | Reste ouverte |
| Changer la langue, la caméra, le thème ou le mode developer | Reste ouverte |
| Activer ou désactiver sa propre 2FA, ou régénérer les codes de secours | Reste ouverte |

## Déploiement et retour en arrière

- Lors du déploiement de ce changement, les sessions ouvertes auparavant demandent de se reconnecter.
- La nouvelle donnée est la colonne `users.sesion_hash` (nullable, uniquement le hash de l’identifiant de session). Elle ne change ni l’expiration de 12 heures, ni la 2FA, ni les rôles, ni les cookies d’immeuble.
- Pour revenir en arrière, annulez la modification du code : la colonne nullable reste sans effet et il n’y a ni données à supprimer ni migration à défaire. Un retour d’urgence cesse d’appliquer la session unique ; les cookies émis avant le déploiement pourraient fonctionner de nouveau pendant 12 heures avec l’ancien code.

## Documents associés

- [Comptes et invitations](https://github.com/mapacho314/VIE/wiki/cuentas-fr) (wiki)
- [2FA pour l’administration et la plateforme](2fa-admin-fr.md)
- [Politique de PII](pii-fr.md)
