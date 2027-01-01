**Langue / Language:** [Español](residente) | [English](residente-en) | [Português](residente-pt) | Français

# Résident

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Le compte résident se connecte par `/login` avec le code de l’immeuble et son nom d’utilisateur. `/residente` contient **Ma résidence**, **Nouvelle visite**, **Mes visites**, **Mes colis** et les colis à la guérite.

## Visites

Les listes **Mes visites** et **Mes colis** se paginent par 25 : elles affichent le total des résultats, « Page X sur Y » et un saut direct à la page ; le changement de page revient à la section de la liste.

1. Dans **Nouvelle visite**, saisissez les prénoms et le nom de famille du visiteur séparément, l’objet, le **rôle du visiteur**, la pièce d’identité (facultative) et le contact : cellulaire compatible WhatsApp ou **courriel**. Lorsque vous choisissez **Livreur ou messager**, l’écran marque **Cellulaire (WhatsApp)** et **Courriel du visiteur** comme **Facultatif** et modifie l’aide de chaque champ ; les deux peuvent rester vides pour télécharger l’image du laissez-passer et l’envoyer dans le clavardage d’une appli de livraison (comme Rappi). Les autres rôles exigent toujours un mobile avec WhatsApp ou un courriel.
2. Choisissez la période de validité : de 1 à 24 heures (le rôle **Livreur ou messager** présélectionne `2` heures si vous ne l’avez pas modifiée), ou une visite prolongée de 2 à 30 jours pour de la famille en visite ou des rénovations.
3. À l’enregistrement, vous recevez le laissez-passer avec un code QR ou un code à barres (l’image PNG inclut code court, destination et validité locale, sans PII), un code court de 6 caractères et les actions d’envoi. Si vous avez saisi un courriel et que le canal courriel de l’immeuble est actif, l’application met l’envoi SMTP en file en arrière-plan ; vous verrez l’état (`programado`, `desactivado`, `sin_configurar`, `sin_contacto` ou, si le quota est atteint à la création, `limitado`). **Programado** signifie mis en file, pas livré.
4. Vous pouvez **Télécharger l’image** (télécharge le PNG depuis le serveur sur Android et ordinateur ; sur iPhone ouvre le menu de fichier natif pour choisir « Enregistrer l’image » dans Photos et la joindre dans les applis de livraison), **Partager le laissez-passer** (ouvre la feuille du système avec image et texte pour toute appli ; fait par le navigateur, pas par le serveur), **Copier le code** ou **Renvoyer par courriel** au courriel enregistré tant qu’il est `programado`. L’envoi par courriel est fait par le serveur et n’accepte pas d’autre adresse que l’enregistrée.
5. Tant que la visite est `pendiente`, vous pouvez l’annuler. Dans **Mes visites** (en cartes sur mobile), vous pouvez utiliser **Voir le code** ou **Télécharger l’image** directement tant qu’elle reste `pendiente` ou `dentro` ; une visite `pendiente` dont le laissez-passer a expiré s’affiche comme `vencida` et ne propose ni action sur le laissez-passer ni annulation. Avec **Corriger le contact** sur la carte du laissez-passer, vous modifiez le courriel ou le cellulaire d’une visite active sans l’annuler ; l’aide visible et la marque **Facultatif** suivent le rôle enregistré de la visite. La correction n’envoie pas le laissez-passer automatiquement, et vous devez utiliser **Renvoyer par courriel** ensuite.
6. Le laissez-passer est à usage unique pour l’entrée. Un deuxième scan marque la sortie; si personne ne la marque, l’application ferme la visite automatiquement à la fin de la période de validité.

Le rôle du visiteur se choisit parmi Visiteur, Ami ou famille, Livreur, Travailleur ou technicien, Service domestique, Fournisseur, Santé ou proche aidant, Promeneur d’animaux et **Autre** (avec un détail jusqu’à 60 caractères). Le rôle ne fait que classer la visite; il ne change pas les permissions ni le flux du laissez-passer. Détails dans [Visites](visitas-fr).

Le courriel du visiteur est enregistré chiffré comme PII avec son hachage. Vous seul le voyez et le corrigez sur vos visites actives ; le garde ne voit pas l’adresse des visites que vous créez comme résident (il voit s’il y a un courriel et l’état), et le garde ou l’administration peut modifier le courriel des entrées manuelles selon ses règles. L’envoi automatique et le renvoi par courriel partagent un quota en mémoire de l’instance : si le processus redémarre, il n’y a pas de nouvelle tentative automatique et les quotas se réinitialisent ; vous pouvez renvoyer manuellement tant que la visite reste active.

Dans une nouvelle visite, le numéro de pièce d’identité est facultatif et, s’il est saisi, est enregistré comme référence manuelle : les résidents n’ont normalement pas la pièce physique du visiteur. Si vous avez une caméra, vous pouvez aussi scanner le code de la pièce. Voir [Pièces d’identité](documentos-de-identidad-fr).

![Écran /residente avec le formulaire Nouvelle visite et le rôle Livreur ou messager sélectionné ; le cellulaire et le courriel sont marqués Facultatif.](residente-fr.webp)

*Exemple de l’application : Écran /residente avec le formulaire Nouvelle visite et le rôle Livreur ou messager sélectionné ; le cellulaire et le courriel sont marqués Facultatif.*

![Laissez-passer prêt avec QR ou code-barres, code court, validité et actions pour partager ou renvoyer.](residente-pase-fr.webp)

*Exemple de l’application : Laissez-passer prêt avec QR ou code-barres, code court, validité et actions pour partager ou renvoyer.*

![Liste Mes visites avec une visite en attente valide et une visite expirée ; l’expirée ne propose aucune action.](residente-visitas-fr.webp)

*Exemple de l’application : Liste Mes visites avec une visite en attente valide et une visite expirée ; l’expirée ne propose aucune action.*

## Colis

- Quand un colis arrive pour votre compte, l’application vous avise et l’affiche dans **Colis à la guérite** avec une photo, une description, le code court et le code QR ou le code à barres pour le réclamer.
- **Avis :** si votre compte a un courriel ou un cellulaire mobile compatible WhatsApp et que le canal est actif, vous recevez l’avis par courriel et, si Twilio WhatsApp est actif et que votre compte a un cellulaire, aussi par WhatsApp. L’avis inclut les instructions et toujours votre QR signé ; si l’immeuble utilise le code à barres, aussi le Code128 du code court. Votre QR signé est envoyé uniquement aux contacts de votre compte, jamais à une adresse indiquée par le garde.
- **URL publique de réclamation :** `/reclamo/<token>` (et son image) montre le code et les instructions sans se connecter. Elle équivaut à votre QR : elle ne sert que tant que le colis est à la guérite, n’affiche ni nom, ni pièce d’identité, ni courriel, ni cellulaire, ni photo, et n’est ni indexée ni mise en cache.
- Si un colis à la guérite n’a pas de code court au chargement de la liste, la carte montre un avis traduit à la place de l’image du code; le reste des colis reste disponible.
- À la guérite, montrez votre code QR (livraison sécurisée) ou votre code. Lors de la livraison, le garde enregistre la livraison.
- Après la livraison, dans **Mes colis** vous pouvez **confirmer la réception** ou marquer **Je ne l’ai pas reçu**. Si vous marquez que vous ne l’avez pas reçu, le colis passe à `disputa` pour que l’administration et le personnel de guérite l’examinent.
- Si vous ne confirmez ni ne contestez pendant 30 jours, le colis se confirme automatiquement. Tant que des colis attendent confirmation, l’application montre un rappel avec les jours restants; vous pouvez le fermer avec ✕, mais il réapparaît au chargement suivant tant que des colis restent en attente.
- Dans un litige vous voyez le résultat, mais pas le numéro de pièce ni la signature de la personne qui a réclamé le colis.

Dans **Mes colis** vous voyez les états du colis et confirmez ou contestez la livraison. L’enregistrement et les avis de colis continuent d’utiliser les canaux actifs de votre compte ; le renvoi manuel du laissez-passer d’un colis par courriel va au contact enregistré, jamais à une adresse libre. Le processus complet est dans [Colis](paquetes-fr).

![Liste Mes colis avec états, méthode de remise et boutons pour confirmer la réception ou marquer Non reçu.](residente-paquetes-fr.webp)

*Exemple de l’application : Liste Mes colis avec états, méthode de remise et boutons pour confirmer la réception ou marquer Non reçu.*

![Page publique de retrait avec le code du colis et les instructions pour le récupérer sans se connecter.](reclamo-paquete-fr.webp)

*Exemple de l’application : Page publique de retrait avec le code du colis et les instructions pour le récupérer sans se connecter.*

## Profil et codes

Dans **Mon profil** (`/cuenta`) vous mettez à jour vos données, votre cellulaire et votre courriel, changez votre mot de passe et activez la vérification en deux étapes (facultative pour les résidents). Le cellulaire (mobile compatible WhatsApp) et le courriel sont facultatifs ; si vous les enregistrez, vous recevez les avis de colis sur les canaux actifs de votre compte. Le courriel de votre compte n’est pas utilisé comme courriel du visiteur : celui du visiteur est saisi sur chaque visite et vit dans la visite.

L’administration décide du format des codes dans l’immeuble : il s’applique à chaque laissez-passer de visite et réclamation de colis de l’immeuble, y compris ceux que vous créez, partagez ou téléchargez, et il est le même pour les résidents, les gardes et l’administration. Dans `/cuenta` vous voyez le format actuel sans contrôle pour le changer. Les scanners de la guérite acceptent à la fois le code à barres et le QR.

![Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.](cuenta-fr.webp)

*Exemple de l’application : Écran Mon profil avec données, contacts, format des codes de la copropriété, 2FA et changement de mot de passe.*

## Assistance

Tout compte authentifié peut ouvrir `/soporte` et envoyer un signalement avec des captures d’écran ou une courte vidéo. Voir [Assistance](soporte-fr).

![Formulaire /soporte pour envoyer une erreur, une suggestion ou un autre signalement avec pièces jointes et consentement.](soporte-fr.webp)

*Exemple de l’application : Formulaire /soporte pour envoyer une erreur, une suggestion ou un autre signalement avec pièces jointes et consentement.*

## Tour et étiquettes configurables

L’administration définit les étiquettes de votre résidence, de vos laissez-passer et de vos destinations dans `/admin`. Si l’immeuble n’utilise pas de tours, votre résidence exige seulement l’appartement et les formulaires cachent la tour; si votre compte conserve une tour historique, les vues et laissez-passer continuent de l’afficher. Le format de destination des laissez-passer utilise les étiquettes configurées. Voir [`docs/configuracion-conjunto-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-fr.md).

![Configuration de la copropriété dans /admin : usage des tours, libellés tour et appartement, fuseau horaire et canaux.](admin-configuracion-fr.webp)

*Exemple de l’application : Configuration de la copropriété dans /admin : usage des tours, libellés tour et appartement, fuseau horaire et canaux.*
