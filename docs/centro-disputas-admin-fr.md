# Centre des litiges de l’administration

[Español](centro-disputas-admin.md) | [English](centro-disputas-admin-en.md) | [Português](centro-disputas-admin-pt.md) | Français

Le **centre des litiges** est l’écran de travail de l’administration de l’immeuble pour
les colis livrés qu’un résident a marqués « Je ne l’ai pas reçu ». On y accède depuis le
panneau **Litiges ouverts** de `/admin` ou depuis le lien **Litiges** du menu flottant, qui
affiche sur tous les écrans d’administration dotés du menu un compteur accessible des
litiges ouverts lorsqu’il y en a au moins un.

Seul un compte avec le rôle `admin` de l’immeuble peut ouvrir `/admin/disputas` et
consulter le détail d’un cas. L’administration d’un autre immeuble ne voit pas les cas
étrangers et reçoit `404` en tentant d’ouvrir leur détail ou de confirmer leur côté. Les
gardes, résidents, personnel de piscine et plateforme n’entrent pas dans le centre.
L’administration de l’immeuble ne résout pas un litige pour les deux parties : la
résolution est un accord à deux parties confirmé depuis la guérite ou l’administration et
depuis l’application du résident.

```mermaid
stateDiagram-v2
  [*] --> Ouvert: résident marque « Je ne l’ai pas reçu »
  Ouvert --> GueriteEnAttente: résident confirme dans son application
  Ouvert --> AttenteResident: guérite confirme
  GueriteEnAttente --> Resolu: guérite confirme
  AttenteResident --> Resolu: résident confirme dans son application
  Resolu --> [*]
```

## Panneau de `/admin`

Le panneau **Litiges ouverts** apparaît avant les indicateurs opérationnels. Il montre le
total des litiges ouverts, combien attendent la confirmation de la guérite et combien
attendent le résident, un bouton **Ouvrir le centre des litiges** et les trois cas les plus
anciens par date de livraison, avec référence, destination, destinataire, statut des deux
parties et ancienneté. Chaque ligne ouvre le centre avec ce cas sélectionné.

Sans litige ouvert, le même panneau affiche l’état positif **Tout est en ordre.**, l’aide
rappelant qu’un signalement du résident apparaîtra ici et le bouton **Voir les litiges
résolus récemment**, qui ouvre `/admin/disputas?estado=resuelta&dias=30`.

## Résumé et filtres

Dans `/admin/disputas`, le résumé propose quatre accès : **Ouverts**, **Guérite en
attente**, **En attente du résident** et **Résolus · N jours**. Un litige est ouvert tant
que le colis est au statut `disputa` ; les résolus sont ceux qui ont une date de résolution
(`resuelta_at`) et ne se confondent pas avec un colis confirmé. La période des résolus se
choisit entre 7, 30 ou 90 jours.

Les filtres s’appliquent sur le serveur et vivent dans l’URL :

- **Rechercher :** référence courte, nom du destinataire ou du résident, numéro de suivi ou
  description du colis.
- **Statut :** les quatre pastilles du résumé. Leurs compteurs utilisent le reste des
  filtres appliqués et non le statut, afin que chaque nombre corresponde à la vue affichée.
- **Plus de filtres :** tour (dont le libellé et le champ dépendent de la configuration de
  l’immeuble), appartement, date de livraison depuis et jusqu’au, et tri par ancienneté ou
  livraison la plus récente. Les dates sont interprétées dans le fuseau horaire effectif de
  l’immeuble. Pour les litiges résolus, le tri par défaut est la date de résolution, de la
  plus récente à la plus ancienne.
- **Effacer les filtres** revient à la liste des ouverts sans recherche.

La pagination conserve tous les filtres dans ses liens et affiche le total des cas déjà visible, « Page X sur Y », un saut direct et une ancre vers la liste ; un numéro de page hors plage est ramené à la dernière page valide.

## Cartes de cas

Chaque carte présente la référence du colis (`short_code`, le nom du destinataire non
enregistré ou **Sans code**), la destination avec les libellés configurés, le destinataire,
qui a livré, le numéro de suivi s’il existe et l’ancienneté. L’ancienneté est calculée
depuis la date de livraison (`delivered_at`) et libellée **Livré…** : le modèle ne conserve
pas de date d’ouverture du litige. Si un colis n’a pas de date de livraison enregistrée, il
affiche **Sans date de livraison** et ne reçoit pas d’urgence faible. Un rail latéral et
une barre de 7 jours sont des repères visuels de priorité ; le texte de l’âge fait foi.

Le statut des deux parties est affiché séparément : guérite et résident, chacun **En
attente** ou **Confirmé**, avec sa note. Les cartes ouvertes indiquent s’il manque la
guérite, le résident ou les deux. Les cartes résolues sont estompées, montrent la date de
résolution et n’ont aucune action de confirmation.

La preuve visible sur la carte résume la méthode de livraison (QR, code ou recherche) et
si elle dégage le garde, la pièce du réclamant et sa dernière vérification s’il y en a une,
la photo du colis et la photo de la pièce lorsqu’elles sont disponibles. Les images ne sont
pas chargées dans la liste ; à l’ouverture du détail, la miniature réelle de la photo du
colis s’affiche, et la miniature comme le lien **Voir la photo** ouvrent la visionneuse. Si
la photo manque, a expiré ou échoue au chargement, la carte affiche l’icône du colis avec
l’état vide ou supprimé au lieu d’une image cassée.

## Détail du cas

**Ouvrir le cas** ouvre un panneau latéral sur ordinateur ou une feuille inférieure sur
mobile. Le détail est chargé à la demande et affiche, dans cet ordre :

1. **Résolution en deux parties :** le statut de la guérite et du résident et la règle
   selon laquelle aucune des deux parties ne peut résoudre seule le litige.
2. **Détails de la livraison :** destinataire (avec la marque de non-enregistré),
   destination, numéro de suivi, téléphone, description, date de livraison et qui a livré.
3. **Preuve de livraison :** méthode de livraison et si elle dégage le garde ; pièce du
   réclamant avec sa méthode, sa dernière vérification, le résultat et les actions pour voir
   la photo de la pièce ou la vérifier de nouveau lorsque la signature le permet ; photo du
   colis avec sa miniature visible, l’avis de conservation de 30 jours après la livraison et
   le lien **Voir la photo**. La miniature et le lien ouvrent la visionneuse d’images ; la
   miniature est un bouton accessible au clavier.
4. **Historique des modifications :** les registres d’édition du colis, du plus récent au
   plus ancien. Chaque modification et confirmation de litige est consignée dans le
   contrôle des modifications.

Le pied affiche un lien vers l’historique des colis de l’immeuble sans filtre de statut,
afin que le lien fonctionne aussi pour un cas résolu, et les actions. La seule action de
résolution est **Confirmer le côté guérite**, visible uniquement pendant que le colis est
encore en `disputa` et que la guérite n’a pas confirmé. Si la guérite a déjà confirmé et
que le résident manque, il indique **La guérite a déjà confirmé; le résident manque.** et
n’offre aucun bouton pour résoudre à la place du résident.

La confirmation demande un accord dans un dialogue qui avertit que l’autre partie doit
aussi confirmer. La requête utilise l’API de résolution existante, qui consigne
l’acceptation dans le contrôle des modifications. Si le résident avait déjà confirmé, le
colis devient confirmé et le litige résolu ; la carte quitte les vues ouvertes, les
compteurs se mettent à jour et le focus passe au cas suivant. Si le cas a été ouvert par un
lien direct hors de la page visible, l’insigne globale et les compteurs de la vue se
mettent à jour lorsqu’ils s’appliquent. S’il manquait la clôture alors que les deux parties
avaient déjà confirmé, la tentative autorisée suivante la complète sans enregistrer
d’acceptation en double. S’il manque le résident, le panneau indique que le côté guérite
est confirmé et la carte reste ouverte dans les vues correspondantes. Une erreur réseau ou
serveur s’affiche dans le panneau sans le fermer.

## États de l’interface

- **Aucun litige ouvert :** état positif avec un lien vers les litiges résolus récemment.
- **Aucune correspondance :** indique qu’aucun cas ne correspond aux filtres et propose
  d’effacer les filtres ou de voir les ouverts.
- **Aucun résolu sur la période :** suggère d’élargir la période ou de voir les ouverts.
- **Chargement du détail :** squelette avec annonce pour lecteur d’écran ; le dialogue
  s’ouvre immédiatement.
- **Erreur de chargement :** message avec bouton **Réessayer** et le bouton de fermeture
  toujours disponible.
- **Enregistrement :** le bouton de confirmation est désactivé et affiche
  **Enregistrement…**, sans permettre les doubles envois.

La fermeture du panneau rend le focus au bouton qui l’a ouvert ; si la carte n’existe plus,
le focus passe au bouton **Ouvrir le cas** suivant ou au titre de la page. Il se ferme avec
le bouton de fermeture, en cliquant en dehors du panneau sur ordinateur ou avec Échap.
Avec `prefers-reduced-motion`, les animations et transitions sont désactivées. Sur mobile,
les cartes, filtres et le panneau s’empilent sans défilement horizontal et les contrôles
gardent des cibles tactiles d’au moins 44 px.

## Permissions, périmètre et vie privée

- Toutes les requêtes sont limitées au `conjunto_id` de l’administration authentifiée ; un
  cas d’un autre immeuble répond `404`.
- Le détail par API (`GET /api/admin/disputas/{uuid}`) exige le rôle `admin`, ne renvoie
  que les cas en litige ou résolus de l’immeuble et n’inclut aucun binaire de photo ; les
  photos sont servies par les points d’entrée existants, qui vérifient rôle, immeuble et
  conservation.
- Le registre de la confirmation conserve l’utilisateur et le côté qui a accepté ; il ne
  journalise jamais le contenu de pièces ni de données personnelles.
- La photo du colis est supprimée 30 jours après la livraison ; la photo justificative de
  la pièce est conservée chiffrée 12 mois et n’est vue que par les gardes et
  l’administration.

## Vérification et captures

Les tests ciblés du centre des litiges se trouvent dans `tests/test_disputas_admin_281.py`
(routes, API, permissions par rôle et immeuble, filtres, états, rendu, syntaxe JS). Les
captures et mesures Chrome headless sont dans
[`docs/qa/disputas-admin-281/`](../qa/disputas-admin-281/README.md) ; celles de la
miniature de la photo sur mobile, ordinateur et avec échec forcé du chargement sont dans
[`docs/qa/disputas-preview-287/`](../qa/disputas-preview-287/README.md).
