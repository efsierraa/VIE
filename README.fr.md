# VIE — Vigilancia de Ingresos y Egresos

[Español](README.md) | [English](README.en.md) | [Português](README.pt.md) | Français

[![CI](https://github.com/mapacho314/VIE/actions/workflows/ci.yml/badge.svg)](https://github.com/mapacho314/VIE/actions/workflows/ci.yml)
[![Licence MIT](https://img.shields.io/badge/licencia-MIT-2ea44f.svg)](LICENSE)
[![Python 3.15](https://img.shields.io/badge/python-3.15-3776AB.svg)](https://www.python.org/)

**Le contrôle d’accès de votre immeuble, en un seul scan.**

VIE est une application gratuite et libre pour la guérite des immeubles résidentiels. Le
résident génère un laissez-passer QR à usage unique, le garde le valide en quelques
secondes et l’administration conserve l’historique. Elle enregistre aussi les colis avec
photo, avis et QR de réclamation, contrôle la piscine et reçoit les signalements
d’assistance.

Elle est pensée pour les **entreprises de sécurité** qui exploitent la guérite de
plusieurs immeubles : l’entreprise gère l’exploitation et les comptes de son personnel, et
l’administration et le conseil de chaque immeuble supervisent ses données.

L’idée complète, les objectifs et l’impact sont dans [pitch.md](pitch.md).

## Index

- [Ce qu’est VIE](#ce-quest-vie)
- [Abonnements et page d’accueil](#abonnements-et-page-daccueil)
- [Documentation utilisateur](#documentation-utilisateur)
- [Langues](#langues)
- [Fonctionnement](#fonctionnement)
- [Organisations et immeubles](#organisations-et-immeubles)
- [Pile technologique](#pile-technologique)
- [Démarrer localement](#démarrer-localement)
- [Démonstration mobile](#démonstration-mobile)
- [Déploiement gratuit](#déploiement-gratuit)
- [Importer des utilisateurs par CSV](#importer-des-utilisateurs-par-csv)
- [Importer des colis par CSV pendant une panne](#importer-des-colis-par-csv-pendant-une-panne)
- [Sécurité](#sécurité)
- [Tests et CI](#tests-et-ci)
- [Contribuer](#contribuer)
- [Licence](#licence)

## Ce qu’est VIE

L’application couvre deux flux principaux —**personnes** (visites QR et piscine) et
**colis**— et ajoute l’assistance et l’administration multi-immeuble. Chaque écran résout
une tâche de guérite :

| Module | Ce qu’il résout |
|---|---|
| **Garde · Entrées** | Scanner l’entrée et la sortie, enregistrer les entrées manuelles, consulter les entrées du jour et les visites actives, et modifier ses propres entrées tant qu’elles restent en attente ou à l’intérieur, pendant 1 heure |
| **Garde · Colis** | Enregistrer les colis avec photo, scanner les numéros de suivi et livrer avec QR, code ou pièce d’identité (les types dépendent du pays de l’immeuble); colis en attente et livrés du jour |
| **Admin · Accueil** | Métriques du jour, configuration de tour et d’étiquettes de l’immeuble, interrupteurs de courriel et WhatsApp, et accès à l’importation CSV des colis reçus pendant une panne |
| **Admin · Comptes** | Créer des comptes avec invitation par courriel/WhatsApp ou CSV, renvoyer les invitations, attribuer des mots de passe et activer ou désactiver |
| **Admin · Historique** | Filtrer les entrées, colis et piscine par type, date, statut, texte ou destination; exporter vers Excel; assigner des colis même après livraison; contrôler les modifications (qui a changé quoi et quand); et réémettre le QR des visites `pendiente` ou `dentro` et des colis `en_porteria`, avec envoi WhatsApp et téléchargement depuis une seule carte |
| **Piscine** | Enregistrer les entrées et sorties des adultes, enfants et invités |
| **Assistance** | Envoyer des signalements avec pièces jointes qui deviennent des issues GitHub |
| **Assistant de soutien** | Répondre aux questions d’utilisation seulement avec la wiki, avec voix, photos facultatives, références, limite journalière et brouillon pour l’Assistance |

Les listes longues de l’application (administration, assistant, guérite, résident, piscine et plateforme) affichent le total des résultats, « Page X sur Y » et un saut direct à la page ; le changement de page conserve les filtres et, lorsque la vue se recharge, revient à la section de la liste. Dans `/admin/historial` et `/guarda/paquetes`, un index en haut avec les sections visibles permet d’aller directement à chacune.

Sur mobile, les pages sont organisées avec une barre de navigation inférieure.

## Abonnements et page d’accueil

Le code de VIE est libre (MIT) et peut être copié, forké, adapté et auto-hébergé
gratuitement. L’instance officielle sur `vie-app.co` est financée par un abonnement mensuel
**payant** par immeuble : prix initial de **50 000 COP/mois**, jusqu’à 10 000 comptes par
immeuble, 5 jours de grâce après la fin de la période payée et paiement avec Mercado Pago
Abonnements en COP. Le **forfait Organisation** permet à une organisation de plus d’un
immeuble d’acheter plusieurs immeubles depuis `/suscribirse` (en créant un seul compte
multi-immeubles `org_admin` avec une seule 2FA, un code d’organisation `org-...` choisi à
l’inscription et un sélecteur rapide pour gérer tous les immeubles actifs sans se
déconnecter) ou d’en ajouter depuis `/suscripcion`, jusqu’à 10 par défaut (configurable dans
`/plataforma`). Les organisations qui ont besoin de plus d’immeubles que ce plafond sont
prises en charge par les ventes à `mariana.vazquez@vie-app.co` ; la superadministration les
abonne depuis `/plataforma` avec un CSV (détails dans
[docs/suscripciones.md](docs/suscripciones.md) et [docs/org-admin.md](docs/org-admin.md)). Si Mercado Pago
échoue ou n’est pas configuré, l’achat est traité par courriel à `soporte@vie-app.co`, et
la superadministration l’active depuis `/plataforma → Paiements manuels`. La superadministration peut aussi
désactiver les paiements en ligne depuis `/plataforma → Suscripciones` ; le paiement manuel
reste disponible. Les immeubles payés expirés conservent leurs données pendant 6 mois ; les
immeubles existants sans abonnement enregistré restent exemptés.

L’**essai gratuit de 30 jours** est désactivé par défaut (`VIE_PRUEBA_HABILITADA=0`) et
s’active dans `/plataforma → Suscripciones`. Avec l’essai actif et SMTP configuré, la
nouvelle inscription publique dont le courriel canonique est éligible enregistre une
demande chiffrée pendant 24 heures (`VIE_PRUEBA_VERIFICACION_HORAS`) et envoie un lien de
confirmation ; une fois le lien confirmé, le premier immeuble et son administration sont
activés et les immeubles supplémentaires du forfait Organisation restent en attente de
paiement et inactifs. Sans SMTP ou si l’envoi échoue, l’inscription renvoie une erreur et
ne crée ni compte, ni organisation, ni immeuble. Pendant l’essai, l’immeuble admet jusqu’à
25 comptes au total et ne permet pas d’exporter ses données. Au 30e jour, l’accès est coupé
exactement à `fin_en`, sans période de grâce, et le balayage quotidien supprime les données
opérationnelles, les comptes, les demandes et les signalements d’assistance avec leurs
pièces jointes locales de l’inscription s’il n’y a pas de paiement approuvé ni d’activation
manuelle avant la purge ; il ne reste qu’un registre d’éligibilité avec des hachages HMAC.
Les immeubles payés, en grâce, exemptés ou hérités ne sont pas touchés, et la conservation
de 6 mois des abonnements payés expirés ou annulés reste un parcours séparé. Pendant
l’essai, l’administration peut payer avec Mercado Pago ou demander un paiement manuel ;
s’il est approuvé ou activé avant la purge, le mois payé commence à la fin de l’essai s’il
reste des jours (`max(hoy, fin_en)`). Un paiement refusé n’ouvre pas de période de grâce
pendant l’essai et une demande manuelle en attente n’arrête pas la purge. Les avis
apparaissent dans l’application (`/suscripcion`, `/admin` et l’état public) et par courriel
SMTP : confirmation de l’inscription, rappel aux jours d’avertissement (5 par défaut) et le
dernier jour ; chaque jalon est envoyé une seule fois. Un même courriel canonique ne peut
pas commencer deux essais, mais peut faire une inscription payante. Les sauvegardes
externes et les pièces jointes déjà publiées dans des issues
GitHub ne sont pas supprimées automatiquement ; la portée de cette exception reste en
attente de la décision du mainteneur.

- `/` est la page d’accueil publique ; `/login` reste la connexion actuelle et
  `/suscribirse` est la vente. `/suscribirse` affiche l’avis direct sur les données
  personnelles avant de remplir le formulaire et renvoie à `/condiciones#datos` ; le même
  avis apparaît à la confirmation d’un essai et à l’approbation ou la gestion d’un
  abonnement avec accès. `/suscripcion` est la gestion de l’administrateur et `/condiciones`
  publie les conditions du service. Le flux technique, les variables Mercado Pago et essai,
  et le test avec tunnel sont dans [docs/suscripciones.md](docs/suscripciones.md).

Les pages publiques anonymes `/`, `/suscribirse`, `/acerca` et `/condiciones` chargent
Google Tag Manager (`GTM-M8SMKDRH`) avec Consent Mode v2 refusé par défaut pour mesurer les
visites et les campagnes Google Ads ; l’avis au pied de page permet d’accepter ou de
refuser les cookies de mesure. La confirmation d’achat `/suscripcion/confirmada`, sans
jeton ni données de compte, mesure la conversion d’achat avec le montant payé, la devise et
le numéro interne de l’abonnement seulement si la mesure est acceptée. Aucune donnée sur les
résidents, les visiteurs, les comptes, les formulaires ou les jetons n’est envoyée, et
l’application authentifiée et les pages avec jeton ne chargent pas la balise. L’avis se
trouve dans `/condiciones#medicion` et le détail technique dans
[docs/medicion-publica.md](docs/medicion-publica.md).

### Appareils et exigences

La page d’accueil publique (`/`) explique dans `#dispositivos` sur quoi VIE fonctionne et montre une démonstration animée du parcours avec de nouvelles captures dans `app/static/img/landing/landing-demo-*.webp`, générées depuis l’app locale avec des données synthétiques. La démonstration peut être mise en pause, respecte `prefers-reduced-motion` et laisse la première scène et les étapes lisibles sans JavaScript.

- **Téléphone :** navigateur à jour ; Chrome, Edge ou Firefox sur Android, et Safari sur iPhone ou iPad. La caméra exige HTTPS et l’autorisation du navigateur. Sur Android, l’app peut être installée comme PWA ; le visiteur n’installe rien.
- **Ordinateur :** la guérite et l’administration fonctionnent dans le navigateur (Chrome, Edge, Firefox ou Safari à jour).
- **De meilleures performances à la guérite :** caméra web 1080p et lecteur de codes-barres USB ou Bluetooth en mode clavier (il envoie le code comme un clavier et se termine par Entrée ou Tabulation). La caméra lit les QR et les codes-barres, et le code court peut être saisi à la main comme solution de repli.
- Les lecteurs uniquement USB-COM/série ou HID POS ne peuvent pas être lus : il leur faut le mode clavier ou la caméra.

La QA visuelle de cette page a été exécutée dans Chromium headless à 1280, 390 et 320 px ; elle n’a pas été testée sur de vrais appareils iOS/Android ni sur de vrais Safari/Firefox/Edge. La recette de capture et les limites sont dans [docs/qa/landing-349/README.md](docs/qa/landing-349/README.md).

## Documentation utilisateur

Le guide d’utilisation et d’exploitation pour les gardes, l’administration, les résidents
et l’entreprise de sécurité est dans la [wiki de VIE](https://github.com/mapacho314/VIE/wiki/Home-fr).
Ses pages sources vivent dans [`docs/wiki/`](docs/wiki/) et sont publiées à l’intégration
des changements dans `main`; chaque page utilisateur a ses versions en anglais (`*-en.md`),
portugais (`*-pt.md`) et français (`*-fr.md`), avec un lien de langue en haut et de vraies captures de l’application illustrant chaque fonctionnalité dans les quatre langues. La règle de
ce qui est publié dans la wiki et de sa mise à jour est dans
[docs/wiki-publicacion.md](docs/wiki-publicacion.md). Les versions de ce README sont
[README.md](README.md), [README.en.md](README.en.md) et [README.pt.md](README.pt.md). Le développement, le déploiement, les sauvegardes, la sécurité et les journaux techniques
restent dans ce README et dans [`docs/`](docs/). Le parcours de la première version stable
est dans [docs/mvp.html](docs/mvp.html) : un rapport visuel autonome, en espagnol, avec le
détail des commits, pull requests et issues du MVP.

## Langues

L’interface est disponible en espagnol neutre d’Amérique latine (LATAM), en anglais
(États-Unis), en portugais du Brésil et en français du Canada. L’en-tête montre un
sélecteur avec drapeaux (un drapeau hybride de la Colombie et du Mexique pour l’espagnol,
pas celui de l’Espagne, celui des États-Unis pour l’anglais, celui du Brésil pour le
portugais et celui du Canada pour le français) et les sigles **ES**, **EN**, **PT** et
**FR** qui changent la langue sans quitter l’écran actuel et fonctionnent sans JavaScript;
la préférence est enregistrée dans le cookie `vie_idioma` pendant un an et, lorsque la
session est ouverte, la langue choisie est aussi enregistrée sur le compte pour les avis de
colis et les invitations; l’espagnol est la langue par défaut.
L’application déclare la langue active dans `<html lang="...">` (`es`, `en-US`, `pt-BR` ou
`fr-CA`), traduit les gabarits, les messages JavaScript, les erreurs visibles de l’API et
les étiquettes d’exportation, et lit les textes de `app/i18n/es.json`, `app/i18n/en.json`,
`app/i18n/pt.json` et `app/i18n/fr.json`.

Tout changement d’interface actualise les quatre catalogues dans la même PR;
`tests/test_idiomas.py` échoue si une clé manque dans une langue. La documentation
utilisateur est aussi maintenue dans les quatre langues : `README.md`, `README.en.md`,
`README.pt.md`, `README.fr.md`, les pages `*-en.md`, `*-pt.md` et `*-fr.md` de `docs/wiki/`
et les guides utilisateur de `docs/` avec leurs contreparties et liens de langue.
L’architecture, la portée et les étapes pour ajouter des textes ou des langues sont dans
[docs/idiomas.md](docs/idiomas.md).

## Fonctionnement

### Visites

1. **Résident :** crée une visite avec prénoms et nom de famille séparés, objet, pièce
   d’identité facultative (type du pays de l’immeuble), **rôle** et, sauf avec le rôle
   **Livreur ou messager**, **au moins un contact valide : cellulaire mobile compatible
   WhatsApp ou courriel**. Le courriel est facultatif s’il y a un cellulaire et le
   cellulaire est facultatif s’il y a un courriel; avec **Livreur ou messager** les deux
   sont facultatifs et l’écran les marque **Facultatif** et adapte leurs aides. Le rôle se
   choisit parmi Visiteur, Ami ou famille, Livreur, Travailleur ou technicien, Service
   domestique, Fournisseur, Santé ou proche aidant, Promeneur d’animaux ou **Autre** (avec
   un texte modifiable); détails dans
   [docs/roles-visitante-fr.md](docs/roles-visitante-fr.md). La personne reçoit un **QR à
   usage unique** avec un **code court de 6 caractères**, le rôle et la validité. Il se
   partage par WhatsApp manuellement depuis le navigateur (image et texte) et, si un
   courriel a été saisi et que le canal courriel est actif, l’application envoie le
   laissez-passer par SMTP en arrière-plan. **Renvoyer par courriel** n’utilise que le
   courriel enregistré. La validité va de 1 à 24 heures; pour de la famille en visite ou
   des rénovations, il existe des **visites prolongées** de 2 à 30 jours.
2. **Garde :** scanne le laissez-passer avec le **lecteur USB** (par défaut) ou la caméra,
   ou saisit le code court, et enregistre l’**entrée**. Le lecteur lit à la fois le code à
   barres du laissez-passer lorsque l’administration a choisi ce format et le QR par
   caméra. Un deuxième scan facultatif marque la **sortie** et calcule la durée. Si
   personne ne marque la sortie, l’application la **marque automatiquement à l’expiration
   du QR** et ajoute la note « sortie automatique ».
3. **Visites actives :** le garde peut vérifier à tout moment quelles visites sont **à
   l’intérieur et valides**, avec recherche par nom et pagination.
4. **Administration :** supervise tout depuis l’historique avec une traçabilité complète.

**Courriel du visiteur et état.** Le courriel du visiteur est facultatif, enregistré chiffré comme PII avec son hachage, et seul le résident propriétaire le voit et le corrige sur ses visites actives (le garde ou l’administration sur les entrées manuelles selon les règles de modification). Le garde ne voit pas l’adresse des visites créées par des résidents : il voit s’il y a un courriel et l’état de l’avis, et peut renvoyer uniquement à la valeur enregistrée. L’état visible est `programado` (mis en file en arrière-plan, pas livré), `desactivado`, `sin_configurar`, `sin_contacto` ou `limitado` à la création parce que le quota est atteint. L’envoi et le renvoi partagent des limites en mémoire par route, compte, immeuble et visite (3 envois par heure par visite en comptant l’automatique et une attente de 60 secondes) ; elles se réinitialisent au redémarrage du processus, ne sont pas partagées entre instances et il n’y a pas de nouvelle tentative automatique après redémarrage. **Partager par WhatsApp** ouvre la feuille du système : WhatsApp reste manuel pour les visites, sans modèle Twilio ; le courriel est envoyé par le serveur. Une visite annulée, expirée ou terminée n’est pas renvoyée.

Quand un QR valide est lu, la caméra se ferme et le résultat reste visible. Si le serveur
rejette le code avec un 4xx (QR invalide, visite déjà enregistrée), la caméra se ferme
aussi et l’erreur reste visible; seule une panne réseau ou serveur (5xx) la laisse ouverte
pour réessayer.

**Zoom de caméra :** dans `/guarda`, `/guarda/paquetes` et la caméra des champs
d’identification (guérite, colis de non-enregistré, nouvelle visite du résident et
modification par l’administration), une pastille discrète **− 1× +** apparaît sur le bas
de la vidéo pendant que la caméra est active. Si la piste expose le zoom natif, les boutons
appliquent ce zoom jusqu’à `10×` par rapport au niveau de base; sinon — comme sur les
webcams d’ordinateur — un **zoom numérique** est activé avec les niveaux `1×`, `1.5×`,
`2×`, `3×`, `4×`, `5×`, `6×`, `7×`, `8×`, `9×` et `10×`. Le zoom applique un renforcement
visible du contraste et de la luminosité à la vue et, dans le lecteur de caméra et la
lecture de pièces, le même recadrage central atteint le décodeur.

**Paramètres de la caméra :** dans `/guarda`, `/guarda/paquetes`, `/developer` et `/admin/historial`, le menu flottant
inclut **Paramètres de la caméra** pour choisir la caméra vidéo utilisée sur cet appareil
par les trois visionneuses de la guérite et des colis, la caméra des pièces et le dialogue
de photo sur bureau (colis, pièce et assistance), et pour activer ou désactiver la
**stabilisation par rafale** et la **restauration expérimentale par IA** (dans `/developer` la restauration est forcée activée et aucune case n’est affichée; elle reste isolée en mémoire et ne modifie pas la préférence partagée de `/guarda`). Le dialogue est partagé (même interface) et existe dans `/guarda`, `/guarda/paquetes`, `/developer`, `/admin/historial` et `/soporte`; dans `/soporte`, il s’ouvre par un bouton en ligne à côté des contrôles de photo, sans menu flottant ni assistant, et `/admin/soporte` n’a pas de paramètres de la caméra; la préférence de caméra est partagée dans ce navigateur avec la caméra
des pièces et le dialogue de photo. Les trois préférences sont enregistrées dans le
navigateur. La stabilisation par rafale est activée par défaut : le lecteur de chaque
visionneuse et la caméra des pièces capturent une rafale courte, alignent les images et
utilisent la plus nette ou la fusion si elle améliore le résultat; cela fonctionne avec
ou sans restauration. La restauration est désactivée par défaut; activée, le lecteur
télécharge et exécute les modèles quand la capture est encore floue. Désactivée, elle lit seulement avec
le lecteur Code128 et le traitement d’image, et la page affiche l’avis. Si la caméra
enregistrée disparaît, l’application utilise la caméra automatique, l’avertit et conserve
la préférence. Sur mobile, la caméra enregistrée s’applique aussi aux visionneuses et à la
caméra des pièces; le dialogue de photo sur mobile utilise la caméra native (`input
capture`), qui n’accepte pas `deviceId`. La liste des captures indique avec **Base de
données** si l’ingestion a été marquée manuellement ; la marque ne stocke pas la vidéo
dans la base. Détails dans [docs/configuracion-camara-fr.md](docs/configuracion-camara-fr.md).

**Pièces d’identité :** les champs d’identification acceptent les types de pièces du pays
de l’immeuble. La liste initiale active la Colombie (`CO` : carte d’identité de
citoyenneté, carte d’étranger et passeport), le Mexique (`MX` : INE, CURP et passeport),
les États-Unis (`US` : permis de conduire, carte d’identité d’État et passeport), le
Canada (`CA` : permis de conduire, carte d’identité provinciale `PID` et passeport) et le
Brésil (`BR` : CPF, RG, CNH et passeport). Le pays est enregistré sur chaque immeuble et
définit les règles, étiquettes, la zone horaire et les textes; voir
[docs/paises-fr.md](docs/paises-fr.md). Les types sans lecteur (INE, CURP, permis/carte
d’État, `PID`, CPF, RG, CNH et passeport) demandent un numéro manuel et une photo
justificative et cachent le scan. Pour les cartes d’identité colombiennes, l’option recommandée et par défaut est
**recevoir la pièce par son code** :

- **Carte d’identité jaune à hologrammes :** VIE lit le **PDF417** au revers avec la
  caméra ou un lecteur 2D, extrait le numéro, les prénoms et le nom de famille, et les
  compare aux noms de l’étiquette du colis ou du formulaire. Si les champs de nom sont
  vides, il les remplit. La caméra d’identification utilise le même scanner haute
  résolution, mise au point continue et zoom natif ou numérique (`1×` à `10×`) que les
  lecteurs QR et codes à barres; si le navigateur offre `BarcodeDetector`, il décode QR et
  PDF417 avec lui; sinon il analyse l’image complète avec le décodeur inclus (ZXing) en
  appliquant le recadrage de zoom. Le parseur tolère des NUL présents, réduits ou absents
  (dans ce dernier cas il ne récupère que le numéro). La disposition des champs vient de
  documentation technique ouverte (rétro-ingénierie, pas une spécification officielle).
- **Carte numérique (polycarbonate) et carte d’étranger :** le QR est un code chiffré que
  VIE ne déchiffre ni ne valide auprès de la Registraduría ou de Migración Colombia. Il est
  capturé et un **HMAC-SHA-256** est enregistré comme signature (preuve) sans conserver le
  contenu brut; le numéro inscrit sur la pièce est ensuite saisi. La **zone MRZ** TD1/TD3
  est validée si elle arrive comme texte (chiffres de contrôle), pas par OCR de caméra.
- **Passeport :** le numéro est saisi et une **photo justificative** de la page des
  données est prise. La puce **NFC** du passeport électronique (ICAO 9303) ne peut pas être
  lue dans un navigateur Web : Web NFC ne gère que l’NDEF et l’accès ISO-DEP n’est pas
  disponible; l’interface le dit lorsque Passeport est choisi.
- **Photo justificative :** si la pièce n’a pas de code lisible, la photo est obligatoire;
  avec un code scanné, elle est facultative. Sur bureau, elle est prise dans un dialogue
  avec aperçu de la caméra (`Capturer la photo` remet un JPEG de l’image); sur mobile,
  elle utilise la caméra native ou vous choisissez un fichier. Le serveur valide et
  réencode le JPEG sans EXIF/GPS, la conserve chiffrée dans la table séparée
  `document_evidence_photos` pendant 12 mois et la montre seulement au garde et à
  l’administration; le résident ne la voit pas. L’entrée manuelle d’un visiteur non
  enregistré et la réclamation d’un colis de non-enregistré exigent un code ou une photo,
  pas seulement le numéro saisi.

**Format des codes générés :** dans **Mon profil** (`/cuenta`), seule l’administration de
l’immeuble choisit si les laissez-passer de visite et les codes de réclamation de colis
générés dans l’immeuble sortent en **code à barres Code128** (défaut) ou en **QR**. Le
choix est enregistré sur l’immeuble et s’applique à tous les rôles, y compris résidents et
gardes, et aux codes créés, réémis, partagés ou téléchargés depuis `/residente`,
`/guarda`, `/guarda/paquetes` et `/admin/historial`; la superadministration de la
plateforme n’exploite ni visites ni colis. Le code à barres porte le code court avec un
horodatage unique; les scanners acceptent les deux formats indépendamment de la
configuration actuelle.

**Lecteur USB de codes à barres :** dans `/guarda` et `/guarda/paquetes`, un lecteur USB
en mode clavier (USB-KB) est la méthode par défaut pour lire les codes à barres. Le lecteur
de référence est le **SAT LD101R PLUS 1D laser USB**, qui envoie par défaut le code comme
clavier et termine par Entrée; le lecteur de l’application reconnaît cette rafale (avec
Entrée, Tab ou sans suffixe après `120 ms` de silence) et traite la lecture même si le
focus n’est pas dans le champ du code. Il fonctionne avec les lecteurs USB ou Bluetooth
qui émulent un clavier; ceux qui n’utilisent que USB-COM/série ou HID POS doivent être
configurés en mode clavier. Dans `/guarda` il lit les laissez-passer de visite (entrée et
sortie, y compris ceux générés en code à barres plutôt qu’en QR) et les codes de
réclamation des colis. Dans `/guarda/paquetes`, le **numéro de suivi du colis** se lit avec
le lecteur USB; la caméra reste en solution de rechange.

**Cellulaire et courriel :** une visite active exige au moins un contact valide, un
cellulaire mobile compatible WhatsApp ou un courriel, sauf lors de la création par un
résident avec le rôle **Livreur ou messager**, où les deux sont facultatifs et l’écran les
marque **Facultatif** ; **Modifier le contact** respecte le rôle enregistré de la visite.
Le cellulaire est facultatif s’il y
a un courriel et le courriel est facultatif s’il y a un cellulaire compatible WhatsApp ;
un cellulaire hérité qui ne change pas est maintenu lors de la modification. Les visites
historiques sans numéro restent consultables et une visite héritée active peut être
complétée lors de la modification. Une visite manuelle
avec sortie enregistrée ou annulée est figée : ni la guérite ni l’administration ne
peuvent modifier ses données, pour éviter d’altérer l’historique après le départ de la
personne. Dans les colis de non-enregistré, le numéro est aussi obligatoire pour envoyer le
QR au destinataire; le courriel est facultatif et, s’il est indiqué, l’avis part par SMTP.
Dans les profils, il est facultatif. Les colis historiques sans numéro restent réclamables
et sont complétés lors de la modification.

### Colis

Réception avec photo, avis au résident avec QR de réclamation, livraison vérifiée et
confirmation. Sans cahiers ni appels téléphoniques.

Le numéro de suivi se lit avec le lecteur USB (par défaut); si la caméra est utilisée, le
scanner utilise `BarcodeDetector` quand le navigateur l’offre et, s’il n’y a pas de
lecture, son propre lecteur Code128. Le lecteur de caméra fait la moyenne d’images stables,
cherche d’abord dans le cadre du guide puis dans l’image complète, applique une mise au
point douce, un agrandissement `2×` ou `4×` et un seuillage adaptatif avec bords
sous-pixel, gère les étiquettes tournées et exige un consensus de lignes avant de livrer
le numéro de suivi. Quand la capture est encore floue et que la restauration expérimentale
par IA est activée, un restaurateur 1D dans le navigateur récupère les profils de barres
alignés, les passe par un réseau entraîné avec des profils Code128 synthétiques et réels,
et ne livre le texte que lorsqu’il se répète dans deux images différentes. Le réseau
utilise WebGPU lorsque le navigateur le propose et, sinon, répartit les bandes entre des
workers du processeur; les modèles sont téléchargés une fois et l’inférence ne quitte
pas l’appareil. Avec la
**stabilisation par rafale** activée, chaque tentative des visionneuses et de la caméra
des pièces prend 3 images, les aligne et utilise la plus nette ou la fusion si elle
améliore le résultat; elle s’applique aussi au QR, au PDF417 de pièce d’identité et au
repli QR avec `html5-qrcode`.

La superadministration de la plateforme peut activer le **mode développeur** sur des
comptes précis depuis `/plataforma → Mode développeur`. Le compte activé voit un lien
**Mode développeur** qui ouvre `/developer` : un laboratoire qui réutilise le lecteur et
le restaurateur expérimentaux, enregistre la caméra sans audio avec `MediaRecorder`,
permet de lire et d’inspecter la vidéo, de la découper, de corriger l’étiquette du colis
et d’enregistrer ou d’envoyer la capture à `soporte@vie-app.co` (vidéo + JSON avec
journaux et métadonnées). L’étiquette du colis peut être remplie avec le lecteur USB ou
Bluetooth de codes-barres en mode clavier et corrigée avant de confirmer ; le champ reste
éditable et la confirmation n’est pas cochée automatiquement. La vidéo et son JSON sont enregistrés dans le dossier local que
la personne choisit dans le navigateur (p. ex. `ignored/test_material` de sa copie du
dépôt) ; le serveur ne les conserve pas et ne reçoit la vidéo qu’au moment de l’envoi par
courriel. Dans Chrome et Edge, il n’est pas possible de choisir directement les dossiers
Téléchargements, Documents ou Bureau entiers : l’interface demande de créer et de choisir
un sous-dossier comme Téléchargements/VIE. La capture reste en attente de confirmation et ne modifie pas
`datasets/escaneo-guias/`. Dans `/developer`, la caméra se choisit dans **Paramètres de la caméra** du menu flottant (même préférence du navigateur que `/guarda`), avec repli automatique si celle enregistrée n’est pas disponible ; la restauration expérimentale reste active, isolée en mémoire et sans modifier la préférence partagée de `/guarda`, et la référence et les spécifications de la caméra enregistrée sont conservées dans les métadonnées de la capture. Détails dans [docs/modo-developer.md](docs/modo-developer.md).

1. Un colis arrive. Le **garde** commence à **Scanner un code**, première carte de
   `/guarda/paquetes`, avec la destination **Numéro de suivi du colis**. Passez le **lecteur
   USB** sur le **code à barres** de l’étiquette (Code128, EAN-13 ou QR), ou saisissez le
   **numéro de suivi** et appuyez sur **Continuer**; il est facultatif. La carte affiche
   **Enregistrer le colis** et **Livrer le colis** sans avancer toute seule. Pendant que
   ces actions sont visibles, **Continuer** est masqué; il revient lors de la modification
   ou de l’effacement du numéro de suivi, ou si l’envoi signale une erreur. Quand on
   descend dans **Enregistrer le colis**, la carte répète le numéro de suivi capturé avec
   un lien **Changer**; sans numéro de suivi, elle rappelle qu’on peut enregistrer sans
   numéro ou le capturer ci-dessus avec **Capturer le numéro de suivi**. Si le code dépasse
   40 caractères, la carte avertit et n’enregistre pas de numéro tronqué. Pour enregistrer,
   ajoutez la **photo** (sur bureau, **Prendre une photo** ouvre la caméra dans un dialogue
   avec aperçu; sur mobile, elle utilise la caméra native; vous pouvez aussi choisir un
   fichier; elle est compressée dans le navigateur), assignez le résident et soumettez
   le formulaire; le numéro de suivi reste dans le registre. Pour trouver le résident,
   saisissez au moins deux caractères de son prénom, de son nom, de son utilisateur, de la
   **tour**, de l’**appartement** ou des termes de la destination (par exemple `Bloc 4`,
   `Bloc 4 1005`, `4-1005` ou `4.1005` avec l’étiquette configurée) ; les formats hérités
   `T4 1005` et `T4.1005` restent acceptés. L’étiquette configurée de tour est acceptée
   avec la destination. L’étiquette seule ne liste pas tout le monde, ni un fragment de
   l’étiquette.
2. Le résident voit l’avis dans son application : photo, description, code court et **QR
   ou code à barres pour le réclamer**, selon le format configuré. Si son compte a un
   courriel, il reçoit aussi l’avis par SMTP, et si WhatsApp est actif et qu’il a un
   cellulaire, par WhatsApp; le message inclut toujours le QR signé et, si l’immeuble
   utilise `barras`, aussi le Code128 du code court. Lorsqu’une URL publique HTTPS est
   configurée, l’avis inclut le lien signé `/reclamo/<token>`.
3. À la guérite, le résident montre le QR ou le code à barres. Le garde choisit la
   destination **Code de livraison** et **voit la photo**, trouve le colis et appuie sur
   **Marquer comme livré**. Le lecteur USB lit directement le code à barres; la caméra lit
   les QR et les codes à barres. À la lecture, la caméra se ferme et le focus passe à
   **Marquer comme livré** — ou au champ de la pièce d’identité si le destinataire n’est
   pas enregistré. Si le colis n’apparaît pas, a déjà été livré ou si le code est invalide,
   le scanner se ferme et l’erreur reste visible; seule une panne réseau ou serveur (5xx)
   laisse la caméra ouverte pour réessayer.
4. Le résident **confirme la réception** ou marque « Je ne l’ai pas reçu »; dans ce cas le
   colis passe en litige pour l’administration. Le panneau **Litiges ouverts** de `/admin`
   résume les cas et ouvre le centre **Litiges** (`/admin/disputas`), où l’administration
   filtre par statut, recherche, tour, appartement, date de livraison et tri, examine la
   preuve et confirme le côté guérite. Les litiges ouverts, du jour ou de jours antérieurs,
   sont aussi listés dans **Litiges ouverts** de `/guarda/paquetes`. La résolution est à
   deux parties : la guérite (garde ou administration) et le résident confirment
   séparément et ne se clôt que lorsque les deux acceptent; chaque confirmation est
   consignée dans le contrôle des modifications. Guide dans
   [docs/centro-disputas-admin-fr.md](docs/centro-disputas-admin-fr.md).
5. Si le résident ne confirme pas dans les **30 jours**, le colis **se confirme
   automatiquement**. Son application montre un **rappel en temps réel** avec les jours
   restants, qui peut être fermé. La règle complète est dans
   [docs/paquetes-confirmacion-fr.md](docs/paquetes-confirmacion-fr.md). L’administration
   inspecte les éléments en attente depuis le tableau de bord et l’historique.
6. Les photos des colis livrés sont **supprimées automatiquement 30 jours après** la
   livraison; les photos des colis en attente sont conservées jusqu’à la livraison. Les
   **registres de colis livrés, confirmés ou annulés sont purgés après 12 mois**, comme les
   visites terminales et les visites `pendiente` expirées sans entrée. Une visite `pendiente`
   dont le laissez-passer a expiré s’affiche comme `vencida` et ne propose ni action sur le laissez-passer ni annulation.

**Méthode de livraison.** Le QR signé d’un colis **d’un résident enregistré** est une
**livraison sécurisée** : il est enregistré comme `qr` et, dans un litige, dégage le garde
de responsabilité. Les autres méthodes permettent la livraison mais sont des solutions de
rechange et ne dégagent pas de la même façon :

| Méthode | Comment elle est enregistrée | Ce qu’elle implique |
|---|---|---|
| QR signé d’un résident enregistré | `qr` | Livraison sécurisée; dégage le garde |
| Code court | Solution de rechange · code | Ne prouve pas que le résident a présenté son QR |
| Recherche de non-enregistré par code, nom, destination, numéro de suivi, cellulaire ou description, et pièce d’identité | `busqueda` | La pièce (CC, CE ou passeport) est exigée; le QR identifie seulement le colis |
| QR d’un colis enregistré manuellement | Solution de rechange | Ne dégage pas de la même façon |

La guérite, l’historique et la vue du résident montrent la méthode à côté du statut avec
les puces **Livraison sécurisée · QR**, **Solution de rechange · code**, **Solution de
rechange · recherche** et **Aucune méthode enregistrée** (livraisons antérieures à
l’enregistrement de la méthode). L’export Excel utilise les mêmes termes dans la colonne
**Méthode**.

Quand la livraison n’est pas le QR d’un résident enregistré, l’application demande une
confirmation explicite dans le dialogue **Livraison sans QR** : « Je n’accepte pas »
reçoit le focus initial, annuler avec Échap ou cliquer à l’extérieur n’envoie rien, et seul
**J’accepte la livraison** enregistre la méthode alternative. Le QR d’un destinataire non
enregistré ouvre le même dialogue avec un avertissement qu’il s’agit d’une solution de
rechange et qu’il ne dégage pas. Le QR d’un résident enregistré conserve la confirmation
simple.

#### Colis pour un destinataire non enregistré

Quand un colis arrive par livreur pour une personne sans compte — le plus souvent un
nouveau résident —, le garde coche **« Le destinataire n’est PAS enregistré »** :

1. Saisissez le **nom du destinataire** (prénoms et nom de famille séparément), son
   **cellulaire** (obligatoire, compatible WhatsApp), un **courriel facultatif** — enregistré
   chiffré comme PII et modifiable pendant la fenêtre de modification d’une heure —, la
   **tour et l’appartement** — obligatoires, ils figurent sur l’étiquette — et prenez la
   **photo**. Aucune pièce d’identité n’est demandée à l’enregistrement : le livreur a
   apporté le colis.
2. Le colis est **créé avec un QR de réclamation et un code court**. Si vous avez indiqué
   un courriel, VIE envoie l’avis par SMTP avec le QR signé et, si l’immeuble utilise
   `barras`, aussi le Code128 du code court, le code court, le numéro de suivi, la
   description, la destination et les instructions; réclamer le colis exige une pièce
   d’identité. Si WhatsApp est actif et qu’il y a un cellulaire, l’avis part aussi par
   WhatsApp. Dans tous les cas, vous pouvez le renvoyer avec **Voir le QR** depuis la liste
   des colis en attente; l’image porte le code imprimé.
3. À la réclamation, la personne présente **son QR et sa pièce d’identité**. Le garde
   scanne le QR ou le code du colis, ou le trouve dans **Livrer le colis** par **code
   court** (recherche principale), nom du destinataire, tour et appartement, numéro de
   suivi, cellulaire ou description; chaque résultat montre le code, le nom, la destination
   et d’autres détails du colis. Puis le garde vérifie le nom par rapport à la pièce,
   **reçoit la pièce par son code** (PDF417 de la carte jaune ou QR de la carte numérique
   ou d’étranger comme signature), ou **saisit le numéro** en solution de rechange, et
   confirme dans **Livraison sans QR**. Ce QR est une solution de rechange : il ne dégage
   pas le garde.
4. L’administration reçoit l’**alerte** des « colis sans résident » sur le tableau de bord,
   enregistre le résident dans « Nouveau compte » et appuie sur **Assigner à un résident**.
   Le colis obtient un propriétaire et le résident le voit dans son application.
5. S’il n’est jamais assigné, le colis est livré avec la pièce d’identité et reste dans
   l’historique.
6. La photo est supprimée 30 jours après la livraison; le numéro de la pièce et la
   signature du code scanné restent dans le registre comme preuve.

Le QR d’un non-enregistré est une solution de rechange et ne dégage pas. Le formulaire du
garde et la carte du laissez-passer montrent l’état ou le motif de l’avis (`programado`,
`desactivado`, `sin_configurar`, `sin_contacto`) et n’affirment pas « envoyé » en
arrière-plan : `programado` est mis en file, pas livré. La carte du laissez-passer d’un
colis permet **Renvoyer par courriel** uniquement au contact enregistré, tant que le colis
est `en_porteria` et que l’état est `programado` ; elle n’accepte pas une adresse libre.
Le garde voit si un compte de résident a un courriel, sans l’adresse, et l’état de l’avis;
il n’existe aucun champ pour rediriger le QR signé du résident vers un autre courriel. Sur
la carte d’un non-enregistré, le garde voit l’adresse du destinataire seulement tant que le
colis est modifiable pendant son heure de grâce. Le renvoi manuel ne crée pas de nouvelle
ligne `notification_logs` et partage des limites en mémoire par route, compte, immeuble et
colis (3 renvois par heure et attente de 60 secondes) : au dépassement il répond `429` avec
`Retry-After`, elles se réinitialisent au redémarrage et ne sont pas partagées entre
instances. **Partager par WhatsApp** sur la carte ouvre la feuille du système et n’est pas
un envoi du serveur.

Le **cellulaire du destinataire** est obligatoire pour enregistrer et modifier le colis
tant qu’il reste à la guérite; il doit être un mobile compatible WhatsApp (l’API rejette
les fixes, les numéros sans indicatif et les formats invalides). Les colis historiques
sans numéro de cellulaire **restent réclamables** et le numéro peut être complété lors de
la modification.

Si l’application tombe en panne, le garde enregistre chaque colis reçu sur le modèle CSV
de contingence et l’administration l’importe au retour du service. Voir [Importer des
colis par CSV pendant une panne](#importer-des-colis-par-csv-pendant-une-panne) et le guide
complet dans [docs/contingencia-paquetes-csv-fr.md](docs/contingencia-paquetes-csv-fr.md).

### Piscine

Le rôle piscine enregistre les entrées et sorties des **adultes résidents**, des
**enfants** — toujours avec leur accompagnateur; ils n’entrent ni ne sortent jamais seuls
— et plusieurs mineurs par adulte, avec prénoms et nom de famille. Les **invités** sont
liés à un résident hôte et peuvent aussi amener des enfants. La page montre « À la piscine
maintenant » avec une carte par groupe (adulte ou invité avec ses enfants ouverts) et la
sortie du groupe avec confirmation, un enregistrement guidé par type d’entrée (sans
enfant, avec enfants ou invité) et « Entrées d’aujourd’hui » en liste compacte; la
recherche et la pagination travaillent par groupe, et l’administration supervise tout dans
Historique.
Règle complète dans [docs/piscina-fr.md](docs/piscina-fr.md).

### Assistance

Tout compte authentifié ouvre `/soporte` et envoie un signalement de type **erreur**,
**suggestion** ou **autre**, avec titre, description et jusqu’à 4 images ou vidéos.
L’application complète le contexte — immeuble, rôle, utilisateur, écran, navigateur,
version déployée et date — et crée une issue `[Soporte] <titre>` dans `mapacho314/VIE`. Les
pièces jointes sont téléversées comme assets du release `feedback-media`.

L’issue et ses pièces jointes sont **publiques** : le formulaire exige une case de
consentement et la description est publiée avec les mentions `@` neutralisées. Les pièces
jointes sont enregistrées hors de `app/static`, avec un nom aléatoire, et leur
téléchargement exige une session d’administration du même immeuble.

Sans `VIE_GITHUB_TOKEN`, le signalement reste **en attente**; si la création de l’issue
échoue, il passe en **erreur**. Dans les deux cas il est conservé, l’administration le voit
dans `/admin/soporte` et un nouvel essai est possible. Un échec du release ou d’un asset
n’empêche pas l’issue : elle est créée quand même avec une note dans le corps. Guide
complet, permissions du jeton et diagnostics dans [docs/soporte-fr.md](docs/soporte-fr.md).

### Assistant de soutien

Le bouton flottant inclut **Assistant de soutien**, un dialogue qui répond aux questions
d’utilisation avec la wiki de VIE comme seule source et enlace les pages qui appuient
chaque réponse. Si la wiki ne couvre pas la question, il renvoie vers `/soporte`. Il répond
dans la langue active de l’interface et préfère les pages de la wiki dans cette langue
(`*-fr.md`, `*-en.md`, `*-pt.md` et les pages de base en espagnol) ; s’il n’y a pas de pages
correspondantes, il recourt à celles disponibles comme solution de rechange.

Il comprend un compositeur unique avec microphone (**Dicter la question**, Web Speech API si
le navigateur le permet; le texte reste modifiable et aucun audio n’est envoyé ni
enregistré), jusqu’à **3 photos JPEG/PNG/WebP de 2 Mo chacune** (6 Mo au total) avec aperçu
et retrait, et envoi. Les réponses rendent du Markdown sûr (paragraphes, gras, listes,
code et liens uniquement vers la wiki), avec un état **Réflexion…** en attendant; sur
ordinateur le dialogue peut être redimensionné avec une poignée et se souvient de sa
taille, sur mobile il occupe tout l’écran. Il inclut le lien **Continuer dans
l’Assistance** qui ouvre `/soporte` avec un brouillon `sessionStorage` de la question, la
dernière réponse ou l’avis, les références, les photos si elles tiennent et la langue.
Rien n’est publié automatiquement : le formulaire exige le consentement et le brouillon
est effacé après un envoi réussi.

Il utilise OpenCode Go (`deepseek-v4.1-flash` par défaut). La superadministration de la
plateforme configure la clé API depuis `/plataforma → Configuration de l’assistant`; elle est
enregistrée chiffrée avec `VIE_CREDENTIALS_KEY` et n’est jamais affichée. Si aucune clé
n’est enregistrée, l’application utilise `VIE_AGENTE_API_KEY` en solution de rechange;
sans aucune des deux, elle répond indisponible et le panneau l’affiche. La même carte
active ou désactive l’assistant et fixe une limite journalière **globale** de requêtes
(date UTC; `0` ou vide = sans limite). Le compteur est persistant, et lorsqu’il est épuisé
l’application répond 429 sans appeler le modèle. Architecture, variables, source wiki et
évaluation des réponses dans [docs/asistente-soporte.md](docs/asistente-soporte.md). La
page utilisateur est dans la wiki : [Assistant de soutien](docs/wiki/asistente-de-soporte-fr.md).

Depuis #282, l’administration de chaque copropriété peut enregistrer sa propre clé API
dans `/admin/asistente`, la page **Utilisation et coûts de l’assistant**, accessible
depuis la carte **Utilisation et coûts de l’assistant** de `/admin` et l’entrée **Coûts de
l’assistant** du menu d’administration. Le champ de la clé comporte un œil dans le champ, à droite,
pour afficher ou masquer la saisie sur mobile et ordinateur. Avec une clé propre lisible,
les questions de la copropriété
utilisent cette clé, son budget mensuel en jetons et USD, les prix par modèle avec repli
sur les globaux, l’allocation dynamique, les délais/seuil et le budget strict; son panneau
Utilisation et coûts de l’assistant affiche uniquement l’utilisation de cette copropriété
(résumé, série,
utilisateurs, événements, exportation JSON/CSV et jeton révocable). Sans clé propre, elle
hérite de la plateforme. L’interrupteur global du superadministrateur reste maître et une
clé illisible bloque la copropriété sans repli sur la clé de la plateforme. Les agrégats
globaux de `/plataforma` mesurent seulement `clave_origen='plataforma'`; les limites par
personne restent une politique globale du superadministrateur. Le guide technique et les
points d’accès sont dans
[docs/asistente-soporte-en.md](docs/asistente-soporte-en.md#per-building-own-configuration-282).

### Invitations et rappels automatiques

Les avis de colis et les invitations sont rédigés dans la langue enregistrée sur le compte
du destinataire; sans préférence enregistrée, ils utilisent la langue active de la requête
et, par défaut, l’espagnol. Un tiers sans compte utilise la langue de la requête ou
l’espagnol.

Les inscriptions individuelles — tout rôle depuis `/admin/cuentas` et les administrateurs
depuis `/plataforma` — créent un compte **inactif** avec au moins un contact (courriel ou
cellulaire compatible WhatsApp) et envoient une invitation pour définir le mot de passe.
L’invitation dure **72 heures**, ne fonctionne qu’une seule fois et se régénère depuis le
même compte; tant qu’elle est en attente, un mot de passe ne peut pas être attribué et le
compte ne peut pas être activé manuellement. Le CSV d’administration conserve sa colonne
`clave` et crée des comptes actifs.

L’invitation essaie d’abord le **courriel**; s’il manque, est désactivé ou échoue, elle
essaie **WhatsApp**. Elle n’envoie jamais les deux si le premier a réussi. Le lien manuel
est toujours affiché une fois avec **Copier le lien**, **Ouvrir WhatsApp** et **Ouvrir le
courriel**; si l’API n’est pas configurée ou échoue, le compte n’est pas annulé et le lien
reste disponible.

Un colis `en_porteria` avise immédiatement et rappelle tant qu’il reste en attente, avec
une fenêtre de trois jours entre avis réels. Un **résident ayant un compte** reçoit un
courriel si le compte a `email` et, lorsque WhatsApp est actif et que le compte a un
cellulaire, aussi WhatsApp; l’avis inclut **toujours le QR signé** et, si l’immeuble
utilise `barras`, aussi le Code128 du code court. Un **tiers sans compte** reçoit un avis
si le garde a indiqué le courriel facultatif ou s’il a un cellulaire; le message porte
toujours le QR signé et, si l’immeuble utilise `barras`, aussi le Code128 du code court,
avec le code court, le numéro de suivi, la description, la destination et les
instructions; son QR est une solution de rechange qui ne dégage pas. Si les deux canaux sont actifs et que les contacts existent, WhatsApp et
courriel sont envoyés; WhatsApp est le canal principal et un échec ne bloque pas l’autre.
Aucun avis n’est envoyé à la livraison, la confirmation ou un litige. Le message n’inclut
jamais la photo. Le QR signé du résident ne va qu’aux contacts de son compte : le garde ne
peut pas le rediriger.

**Configuration.** Le superadministrateur configure l’URL publique HTTPS, SMTP et Twilio
dans `/plataforma → Intégrations de messagerie`, enregistre les identifiants chiffrés avec
`VIE_CREDENTIALS_KEY` et peut tester chaque connexion. Dans `/admin`, chaque administrateur
d’immeuble active ou désactive **courriel** et **WhatsApp** pour son immeuble : le
courriel commence actif et WhatsApp inactif. Pour les liens d’invitation, l’URL effective
suit cette priorité : l’URL enregistrée dans le panneau, `RAILWAY_PUBLIC_DOMAIN` de
Railway, converti en `https://`, s’il est défini et valide, puis l’origine HTTPS de la
requête courante. S’il n’y a pas d’URL HTTPS publique, aucun lien automatique n’est envoyé
et le lien manuel reste disponible. Les avis de colis utilisent cette même URL pour le
lien signé `/reclamo/<token>`, l’image du QR `/reclamo/<token>/codigo.png` et, si
l’immeuble utilise `barras`, celle du Code128 `/reclamo/<token>/barras.png` : le jeton
est le même que celui du QR, ne fonctionne que tant que le colis est `en_porteria`,
n’affiche ni nom, ni pièce, ni courriel, ni cellulaire, ni photo, n’est ni mis en cache
ni indexé, et posséder le lien équivaut à posséder le QR.

Chaque message WhatsApp est facturé au compte Twilio et Meta peut facturer par
conversation ou modèle. En production, l’application envoie toujours des modèles approuvés
par Meta pour les invitations et les avis de colis; si le modèle manque, elle n’ouvre pas
de connexion à Twilio et utilise la solution de rechange. Le sandbox permet le texte libre
uniquement vers les numéros joints au sandbox. Twilio exige aussi le consentement du
destinataire. Le laissez-passer de visite n’a pas de modèle Twilio : son WhatsApp est manuel
depuis le navigateur ; son courriel utilise SMTP et le renvoi manuel partage les limites en
mémoire décrites ci-dessus. Les invitations conservent leur propre contrat d’états et de
tentatives ; piscine, assistance, litiges et vérification de l’essai gratuit (SMTP
seulement) ne changent pas dans cette portée.

**Courriel du laissez-passer de visite.** Si la visite a un courriel et que le canal
courriel est actif, la création de la visite du résident ou de l’entrée manuelle met le
laissez-passer en file par SMTP en arrière-plan, après l’enregistrement de la visite et
sans la bloquer ni l’annuler si SMTP échoue. Le courriel est `multipart/alternative` avec
texte et HTML et une image PNG inline du QR ou du code à barres ; il inclut le visiteur, la
destination, le rôle, le code court, la validité dans le fuseau horaire de l’immeuble et
les instructions, jamais la pièce ni la photo. Il n’est renvoyé qu’au courriel enregistré
et n’accepte pas d’autre adresse. Les états sont `programado`, `desactivado`,
`sin_configurar`, `sin_contacto` ou `limitado` à la création par quota ; il n’y a pas de
nouvelle tentative automatique si le processus redémarre. Les limites en mémoire sont 10
envois toutes les 10 minutes par route, 20 par compte, 120 par immeuble, 3 par heure par
visite (en comptant l’automatique) et 60 s d’attente entre les envois de la même visite.
**Partager par WhatsApp** pour les visites ouvre la feuille du système et n’utilise pas
Twilio.

Un interrupteur désactivé dans l’immeuble ou au maître n’envoie rien et n’enregistre rien;
actif sans identifiants ni modèle, il laisse la tentative en `seco` sans ouvrir de réseau;
une erreur SMTP ou Twilio reste en `error` assaini et n’annule pas le colis. Les tentatives
de colis sont consignées dans `notification_logs` avec le statut `enviado`, `error` ou
`seco`, et une clé unique par colis, canal et date locale de l’immeuble empêche les avis
répétés le même jour. Le courriel est enregistré en minuscules; pour WhatsApp, le
profil du pays de l’immeuble s’applique : avec la Colombie (`CO`), les numéros de 10
chiffres commençant par 3 reçoivent le préfixe `57`; le Mexique (`MX`) attribue `52` aux
numéros nationaux de 10 chiffres; les États-Unis (`US`) et le Canada (`CA`) attribuent `1`
aux numéros nationaux de 10 chiffres et partagent le préfixe `+1` sans se distinguer par
les chiffres; le Brésil (`BR`) attribue `55` aux numéros nationaux de 11 chiffres; les
fixes ou numéros sans indicatif sont ignorés.

Le guide pas à pas — URL publique, SMTP, Twilio, variables des modèles, activation par
immeuble, identifiants hérités et diagnostics — est dans
[docs/integraciones.md](docs/integraciones.md). Les coûts Twilio, le sandbox, la
production et la vérification sont dans
[docs/whatsapp-twilio.md](docs/whatsapp-twilio.md).

Sur Railway, les plans Free, Trial et Hobby bloquent le SMTP sortant : avec eux, le
courriel ne peut pas se connecter à Gmail ou à un autre serveur et les invitations
utilisent le lien manuel. Le plan Pro ou supérieur active le SMTP après redéploiement du
service. Gmail sert de SMTP avec la vérification en deux étapes, un mot de passe
d’application et une limite d’environ 500 destinataires par jour. Exigences et
alternatives dans
[docs/integraciones.md](docs/integraciones.md#requisitos-del-proveedor-y-de-red).

## Organisations et immeubles

Une installation — un déploiement de VIE sur un serveur — peut servir plusieurs
organisations, et chaque organisation a un ou plusieurs **immeubles**. L’immeuble est la
frontière des données.

```mermaid
flowchart TD
  P[Superadministration] --> O[Organisation]
  O --> C1[Immeuble]
  O --> C2[Immeuble]
  C1 --> U[Comptes : admin, garde, résident, piscine]
  C1 --> D[Visites, colis, piscine et historique]
```

### Glossaire

| Terme | Définition |
|---|---|
| **Organisation** | Celui qui exploite VIE. Ce peut être une entreprise de sécurité, une société immobilière ou une administration d’immeuble; elle regroupe un ou plusieurs immeubles. |
| **Immeuble** | Le site géré dans VIE et sa frontière de données : il regroupe ses tours ou bâtiments et sa guérite. Chaque immeuble a son propre code d’accès. |
| **Tour / Bloc / Bâtiment** | Le nom visible du champ `tower` à l’intérieur de l’immeuble. Chaque immeuble décide s’il utilise des tours et comment appeler le champ; stocké dans `conjuntos.usa_torre`, `etiqueta_torre` et `etiqueta_apartamento`. Ce n’est pas le site ni une frontière de données. |
| **Guérite** | L’opération d’accès d’un immeuble : le garde valide les entrées, livre les colis et sert les résidents. Chaque immeuble a sa propre guérite et ses propres comptes. |
| **Entreprise de sécurité** | Un type d’organisation : celle qui fournit le personnel de sécurité. Ce n’est pas une entité ni un rôle du modèle; les comptes de garde appartiennent à l’immeuble, pas à l’entreprise. |
| **Administrateur d’organisation (`org_admin`)** | Compte à portée d’organisation créé par invitation dans `/plataforma/organizaciones/{id}`. Il se connecte avec le code de son organisation (`org-<slug>-<id>`), utilise une seule 2FA obligatoire et bascule entre les immeubles actifs de son organisation depuis le sélecteur d’en-tête, sans accès à `/plataforma` ni aux autres organisations. Voir [`docs/org-admin.md`](docs/org-admin.md). |
| **Installation** | Le déploiement de VIE sur un serveur qui sert une ou plusieurs organisations. Les interrupteurs maîtres « de plateforme » s’appliquent à toute l’installation. |
| **Plateforme** | La superadministration de l’installation : crée les organisations, les immeubles et les administrateurs, et ne voit pas les données opérationnelles. On y accède avec le code réservé `plataforma`. |

- **Connexion :** code de l’immeuble + nom d’utilisateur. Le même nom d’utilisateur peut
  exister dans deux immeubles car il est unique **par immeuble**. Le code est saisi une
  fois et le navigateur s’en souvient.
- **Isolation :** les visites, colis, piscine, comptes et l’historique sont filtrés par
  immeuble. Un garde, un admin ou un système d’un autre immeuble reçoit 404 ou 400, jamais
  les données d’autrui.
- **Immeuble inactif :** bloque la connexion et les sessions ouvertes de ses utilisateurs;
  les données restent intactes.
- **Superadministration :** code réservé `plataforma`. Elle crée les organisations, les
  immeubles et les administrateurs, et ne voit pas les visites, colis, résidents ni données
  de piscine.
- **Plusieurs organisations :** une installation sert plusieurs organisations — une
  entreprise de sécurité, une société immobilière ou une administration — et le
  superadministrateur les crée et les renomme depuis `/plataforma`; chacune conserve ses
  immeubles et ses données.
- **Pays de l’immeuble :** chaque immeuble enregistre un code ISO 3166-1 alpha-2 dans
  `pais` (défaut `CO`). Le pays définit le format du cellulaire et de WhatsApp, les types
  et règles de pièces d’identité, la zone horaire et les textes d’aide. La liste initiale
  active la Colombie (`CO`), le Mexique (`MX`), les États-Unis (`US`), le Canada (`CA`) et
  le Brésil (`BR`);
  seule la superadministration de la plateforme change le pays depuis `/plataforma`,
  l’administration de l’immeuble le voit en lecture seule dans `/admin/cuentas` et
  `/cuenta`, et les pages opérationnelles n’ont pas de sélecteur. Les données existantes
  sont préservées et les modifications ultérieures ne valident que les champs modifiés.
  Détails, décision UI/UX et étapes pour ajouter un pays dans
  [docs/paises-fr.md](docs/paises-fr.md).

### Configuration de tour et d’étiquettes

L’administration de chaque immeuble configure dans **Administration → Configuration de
l’immeuble** (`/admin`) si l’immeuble utilise des tours et comment s’appellent les champs
de tour et d’appartement (par exemple **Bloc** et **Département**). L’étiquette est
utilisée dans les formulaires, tableaux, filtres, laissez-passer, alertes, messages et
exportations; elle ne modifie pas les valeurs enregistrées.

Quand l’immeuble n’utilise pas de tours, le champ disparaît des formulaires, filtres et
validations, et un résident est enregistré avec l’appartement seulement. Les registres
existants conservent leur tour et les vues continuent de l’afficher lorsqu’elle est
présente. L’importation CSV conserve sa structure : la colonne `torre` doit exister mais
peut être vide (sa valeur est ignorée). La tour et l’appartement sont des chaînes et
acceptent des valeurs alphanumériques comme `B`, `A1`, `PH` ou `101-A`.

Détails, migration et valeurs par défaut dans
[docs/configuracion-conjunto-fr.md](docs/configuracion-conjunto-fr.md).

### Marque visuelle de l’organisation et de l’immeuble

La superadministration définit dans `/plataforma` la carte **Marque de l’organisation** (thème de base et logo) et l’administration de l’immeuble modifie uniquement sa surcharge dans `/admin` → **Marque de l’immeuble**; les deux affichent un **Aperçu** avant l’enregistrement. La marque de base de l’Organisation s’applique à tous ses immeubles, passés, présents et futurs, tant qu’ils n’ont pas leur propre personnalisation. Les thèmes sont des préréglages sélectionnés (VIE, bleu corporatif, bleu pétrole et bordeaux) sans styles en ligne; les logos acceptent PNG/JPG/WebP statiques jusqu’à 2 Mo et 4 MP, sont convertis en PNG de 512 px maximum et 256 Ko et sont servis versionnés. `/login` conserve la marque VIE et `/reclamo/<token>` utilise la marque de l’immeuble.

### Zone horaire de l’immeuble

Chaque immeuble peut choisir une zone horaire IANA dans **Administration → Configuration de
l’immeuble** (`/admin`). Sans surcharge, il hérite de la zone du profil du pays
(`America/Bogota`, `America/Mexico_City`, `America/New_York`, `America/Toronto` pour le
Canada et `America/Sao_Paulo` pour le Brésil); les options sélectionnées incluent plusieurs
zones au Mexique, aux États-Unis, au Canada et au Brésil. La zone effective sert aux dates
et heures visibles,
à « aujourd’hui », aux filtres par jour, aux métriques journalières, aux exportations, aux
rappels et aux dates du CSV de contingence. Les horodatages enregistrés restent en UTC, et
expirations, codes QR et jetons ne changent pas. La limite journalière de l’assistant
d’assistance reste globale en UTC et ne se réinitialise pas selon la zone horaire de
l’immeuble. Détails dans [docs/paises-fr.md](docs/paises-fr.md).

Le premier superadministrateur se crée depuis la console; tout le reste se fait depuis
`/plataforma` :

```powershell
.venv\Scripts\python seed_platform.py --usuario jefe --clave una-clave-segura --nombres "María" --apellidos "Pérez"
```

Connectez-vous avec le code `plataforma` et ce nom d’utilisateur. Si le superadministrateur
perd le téléphone et les codes de secours, la récupération se fait aussi depuis la
console : `seed_platform.py --reset-2fa --usuario jefe`.

### Statistiques web et utilisateurs

Dans `/plataforma → Statistiques web`, la superadministration consulte les pages vues
publiques regroupées par ville, avec une fenêtre glissante en UTC : 24 dernières heures (par
heure), 7 derniers jours, 30 derniers jours ou 12 derniers mois. Seules les pages publiques
anonymes sont comptées (page d’accueil, connexion, à propos, inscription et conditions) ; les
pages internes, les routes à jeton, les robots, le préchargement et les sessions sont
exclus. Aucune adresse IP, utilisateur, route, chaîne de requête ni identifiant n’est
conservé : uniquement des agrégats par heure UTC, pays et ville. La ville est estimée avec une
base locale configurée dans `VIE_GEOIP_DB` (MaxMind GeoLite2 City ou DB-IP City Lite) ou avec
des en-têtes fiables d’un bord comme Cloudflare ; sans source, les visites sont regroupées
sous « Sans ville ». La carte montre les pages vues totales, les villes distinctes, la
moyenne par heure/jour/mois, le pic de la période, la variation par rapport à la période
précédente et le pourcentage avec localisation connue, ainsi que le top 10 des villes +
« Autres villes » + « Sans ville », avec des pourcentages sur le total ; rétention de
13 mois avec purge quotidienne et au démarrage. Au-dessus du trafic web, elle affiche un
bloc « État actuel (UTC) » avec les abonnements actifs, en grâce, expirés, résiliés, en
attente et exempts ; les essais actifs, bientôt terminés et expirés ; et les utilisateurs
inscrits, activés et inactifs. Ce sont des comptages agrégés sans noms ni identifiants,
non publiés sur la page d’accueil.

Dans le bloc **État actuel (UTC)**, les huit blocs d’abonnements et d’essais avec abonnement
enregistré ouvrent le tableau des abonnements filtré par cet état effectif
(`?suscripcion_estado=...#suscripciones-config`), appliqué côté serveur avant la limite de
100 ; le tableau affiche le total des correspondances, le filtre actif et un lien pour le
retirer, et les lignes d’essai indiquent la date de fin. « Actifs » comprend les abonnements
résiliés qui conservent la période payée, et « Essais bientôt terminés » utilise le même
instant UTC et les mêmes jours d’avis que le résumé. « Exempts » et les comptages
d’utilisateurs restent du texte informatif, car ils n’ont pas d’écran dédié sans exposer
d’identifiants. Dans le trafic web, « Pages vues » mène à l’évolution et « Villes
distinctes » et « Avec localisation » au tableau des villes ; moyenne, pic et variation
restent informatifs, et les liens de trafic sont désactivés lorsqu’il n’y a pas de données.
Les liens conservent la fenêtre, la recherche et les paramètres d’organisation et
d’immeuble.

La même carte active ou désactive, désactivé par défaut, un bloc public facultatif sur la
page d’accueil (`/`). Activé, la page d’accueil affiche seulement le total de pages vues des
30 derniers jours (UTC) et le nombre de villes distinctes, sans noms de villes, sans
JavaScript et sans point d’accès public. S’il n’y a pas de données, si la source de ville
manque ou si la requête échoue, la section est masquée ou n’affiche que le total. Détail
technique dans [docs/estadisticas-web.md](docs/estadisticas-web.md).

### Invitations de comptes

Depuis `/plataforma`, le superadministrateur crée l’organisation, l’immeuble et son
premier administrateur avec au moins un contact (courriel ou cellulaire compatible
WhatsApp). Le compte est créé en attente et l’application essaie d’envoyer l’invitation
automatiquement; elle affiche aussi le lien une fois pour le copier ou l’ouvrir dans
WhatsApp ou le courriel.

L’administration de l’immeuble crée les autres comptes depuis **Comptes** avec le même
flux d’invitation : résident, garde, piscine ou admin. La personne invitée ouvre le lien,
définit son mot de passe (8 à 72 caractères ; les accents et les emojis comptent pour plusieurs), devient active et se connecte par la connexion
normale avec le code de l’immeuble. Le lien est valable **72 heures** et à usage unique;
**Renvoyer l’invitation** ou **Nouvelle invitation** en génère un nouveau et invalide le
précédent. Désactiver le compte révoque le lien en attente. Tant que le compte est en
attente, « Mot de passe » ne peut pas être utilisé et il ne peut pas être activé.

Le CSV d’administration crée toujours des comptes actifs avec sa colonne `clave`.

Les données existantes migrent automatiquement au démarrage vers « Organisation principale
/ Immeuble principal », avec le code `principal`. Les noms et le code s’ajustent avec les
variables `VIE_DEFAULT_*`. Les immeubles antérieurs à #226 restent sur la Colombie (`CO`);
la migration ajoute `pais` sans revalider leurs visites, colis, comptes ni pièces
d’identité. Le démarrage exige aussi que les codes d’immeuble soient uniques sans tenir
compte de la casse : si une ancienne base enregistre `Norte` et `norte`, l’application ne
démarre pas et l’erreur nomme les codes à corriger.

## Pile technologique

| Couche | Technologie |
|---|---|
| **Backend** | Python + FastAPI, SQLAlchemy, SQLite (développement) / Postgres (production) |
| **Frontend** | Jinja2 + CSS personnalisé, sans frameworks. PWA installable sur Android. Ressources statiques avec hachage de contenu, gzip et un service worker cache-first pour les URL versionnées. Le style suit le Zen de Python : règles dans [AGENTS.md](AGENTS.md) |
| **QR** | Signé HMAC (itsdangerous), à usage unique validé sur le serveur |
| **Tests** | pytest (backend) et Bun (`bun test`, `bun lint`, `bun check`, `bun fmt`) |

## Démarrer localement

> Versions d'outils : le dépôt fixe Python 3.15.3 (`.python-version`), Bun 1.5.0 (`.mise.toml` et `package.json`) et uv 0.14.0 (`.mise.toml`). Si vous utilisez [mise](https://mise.jdx.dev), `mise install` prépare les trois ; sinon, installez Python, [Bun](https://bun.sh) et [uv](https://docs.astral.sh/uv/) manuellement (pyenv est équivalent pour Python).

```powershell
uv sync

# secret local (ne pas réutiliser cette valeur en production)
$env:VIE_SECRET = "dev-secret-local-cambia-esto"

# créer le superadministrateur de plateforme (le mot de passe est lu dans l’environnement)
$env:VIE_SEED_CLAVE = "una-clave-segura"
uv run python seed_platform.py --usuario jefe --nombres "María" --apellidos "Pérez"

# démarrer le serveur (sans les en-têtes proxy d’uvicorn : l’IP client vient du socket)
uv run python -m uvicorn app.main:app --reload --no-proxy-headers
```

Ouvrez `http://127.0.0.1:8000`.

> La caméra du scanner ne fonctionne que sur `https://` ou `localhost`. Pour tester depuis
> un téléphone, suivez [Démonstration mobile](#démonstration-mobile).

### Variables d’environnement

| Variable | Description | Défaut |
|---|---|---|
| `VIE_DATABASE_URL` | URL SQLAlchemy; obligatoire en production (Railway ou `VIE_ENV=production`) | `sqlite:///./vie.db` seulement en local |
| `VIE_ENV` | `production` marque la production sur un autre fournisseur ou si l’environnement Railway ne s’appelle pas `production` | vide |
| `VIE_SECRET` | Secret de signature des QR et des sessions | `dev-secret-change-me` (à changer!) |
| `VIE_CREDENTIALS_KEY` | Clé de chiffrement des identifiants SMTP/Twilio et de la clé API de l’assistant enregistrés dans le panneau | vide |
| `VIE_PII_KEY` | Clé dédiée pour chiffrer la PII au repos ([politique](docs/pii-fr.md)) ; si elle manque, elle est dérivée de `VIE_SECRET` avec avertissement | vide |
| `VIE_PII_KEY_PREVIA` | Clé précédente uniquement pendant une rotation de `VIE_PII_KEY` ; à retirer une fois terminée | vide |
| `VIE_COOKIE_SECURE` | `1` pour des cookies HTTPS seulement (production) | `0` |
| `VIE_RETENTION_MONTHS` | Mois avant purge des visites terminales ou `pendiente` expirées et des colis terminaux | `12` |
| `VIE_RETENCION_VENCIDA_MESES` | Mois avant purge des données opérationnelles d’un immeuble dont l’abonnement payant a expiré ou été annulé (ne s’applique pas à la purge de l’essai) | `6` |
| `VIE_SUSCRIPCION_PRECIO_COP` | Prix initial du forfait mensuel par immeuble (COP) | `50000` |
| `VIE_SUSCRIPCION_LIMITE_USUARIOS` | Limite initiale de comptes par immeuble | `10000` |
| `VIE_SUSCRIPCION_MAX_CONJUNTOS_ORGANIZACION` | Limite initiale d’immeubles par organisation pour le forfait Organisation (2 à 1000) | `10` |
| `VIE_SUSCRIPCION_DIAS_GRACIA` | Jours de grâce après la fin de la période payée | `5` |
| `VIE_PRUEBA_HABILITADA` | `1` active l’essai gratuit de 30 jours pour le premier immeuble d’une nouvelle inscription publique ; également modifiable dans `/plataforma → Suscripciones` | `0` |
| `VIE_PRUEBA_DIAS` | Durée initiale de l’essai gratuit en jours | `30` |
| `VIE_PRUEBA_LIMITE_USUARIOS` | Quota initial de comptes au total pour un immeuble en essai | `25` |
| `VIE_PRUEBA_DIAS_AVISO` | Jours avant `fin_en` pour afficher l’avis d’expiration dans l’application et envoyer le premier rappel par courriel | `5` |
| `VIE_PRUEBA_VERIFICACION_HORAS` | Heures de validité du lien de confirmation de l’inscription à l’essai | `24` |
| `VIE_PRUEBA_HMAC_KEY` | Clé HMAC facultative dédiée aux hachages d’éligibilité de l’essai ; si elle manque, la clé HMAC de PII (`VIE_PII_KEY` ou `VIE_SECRET`) est utilisée ; la faire tourner empêche de détecter la réutilisation d’essais déjà effectués | vide |
| `VIE_SOPORTE_EMAIL` | Courriel visible d’assistance dans le repli manuel et les conditions | `soporte@vie-app.co` |
| `VIE_VENTAS_EMAIL` | Courriel visible des ventes pour les organisations au-delà du plafond d’immeubles ; l’avis est un lien `mailto:` | `mariana.vazquez@vie-app.co` |
| `VIE_MERCADOPAGO_ACCESS_TOKEN_TEST` | Access Token Mercado Pago Abonnements pour les tests ; utilisé hors production | vide |
| `VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST` | Signature secrète Webhooks pour les tests ; valide `x-signature` | vide |
| `VIE_MERCADOPAGO_ACCESS_TOKEN_PROD` | Access Token Mercado Pago Abonnements pour la production | vide |
| `VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD` | Signature secrète Webhooks pour la production ; valide `x-signature` | vide |
| `VIE_ENFORCE_ADMIN_2FA` | `1` exige TOTP pour l’admin et le superadmin; `0` seulement pour les tests | `1` |
| `VIE_RATE_LIMIT` | `1` active les limites de débit (globale et par route); `0` pour les tests | `1` |
| `VIE_RATE_LIMIT_GLOBAL` | Rafale maximale par IP; `0` désactive seulement la limite globale | `600` |
| `VIE_RATE_LIMIT_GLOBAL_VENTANA` | Secondes pour recharger la rafale | `60` |
| `VIE_RATE_LIMIT_MAX_CLAVES` | Maximum d’IP enregistrées dans chaque carte de compteurs | `10000` |
| `VIE_MAX_REQUEST_BYTES` | Taille maximale de requête en octets; `0` la désactive | `33554432` (32 MiO) |
| `VIE_CLIENT_IP_HEADER` | En-tête d’IP proxy : vide (socket), `x-real-ip`, `cf-connecting-ip`, `x-forwarded-for` | vide |
| `VIE_PROXY_CONFIABLE` | `1` accepte l’en-tête même sans `VIE_TRUSTED_PROXIES` (seulement derrière un bord) | vide |
| `VIE_PROXY_HOPS` | Sauts de confiance depuis la droite avec `x-forwarded-for` | `1` |
| `VIE_TRUSTED_PROXIES` | IP/CIDR des proxies dont l’en-tête est accepté | vide |
| `VIE_GEOIP_DB` | Chemin vers la base MMDB locale (GeoLite2-City ou DB-IP City Lite) utilisée pour estimer la ville et le pays des pages vues ; vide = seulement les en-têtes fiables ou « Sans ville » | vide |
| `VIE_DEFAULT_ORG_NAME` | Organisation pour les données migrées | `Organización principal` |
| `VIE_DEFAULT_CONJUNTO_NAME` | Immeuble pour les données migrées | `Conjunto principal` |
| `VIE_DEFAULT_CONJUNTO_CODE` | Code de connexion de cet immeuble | `principal` |
| `VIE_GITHUB_TOKEN` | Jeton pour publier les signalements d’assistance; sans lui ils restent en attente | vide |
| `VIE_GITHUB_REPO` | Dépôt où les issues d’assistance sont créées | `mapacho314/VIE` |
| `VIE_FEEDBACK_DIR` | Dossier local des pièces jointes, hors de `app/static` | `data/feedback` |
| `VIE_DEVELOPER_EMAIL` | Adresse qui reçoit les captures envoyées au soutien depuis `/developer` | `soporte@vie-app.co` |
| `VIE_AGENTE_API_KEY` | Clé du modèle de l’assistant en solution de rechange lorsqu’aucune n’est enregistrée dans le panneau; sans aucune des deux l’assistant répond indisponible | vide |
| `VIE_AGENTE_MODELO` | Modèle de l’assistant | `deepseek-v4.1-flash` |
| `VIE_AGENTE_URL` | URL de base du fournisseur compatible OpenAI | `https://opencode.ai/inference/go/openai/v1` |
| `VIE_AGENTE_VISION` | `1` seulement si le modèle configuré accepte les images; les photos vont au modèle de vision et sinon restent pour le brouillon d’Assistance | `0` |
| `VIE_WIKI_DIR` | Dossier local de wiki injectable (tests/exploitation locale) | vide |
| `VIE_WIKI_REMOTE` | Dépôt Git de la wiki que l’assistant lit | `https://github.com/mapacho314/VIE.wiki.git` |
| `VIE_WIKI_BRANCH` | Branche de la wiki | `master` |
| `VIE_WIKI_ALLOW_LOCAL` | Tests/développement seulement : `1` autorise les dépôts `file://`/`http://` et les chemins locaux hors production | `0` |
| `VIE_WIKI_CACHE_DIR` | Dossier de cache du clone de la wiki | dossier temporaire du système |

La messagerie se configure depuis `/plataforma → Intégrations de messagerie`. Les
variables `VIE_SMTP_*` et `VIE_WHATSAPP_*` ne sont importées qu’une fois au démarrage si
la base n’a pas encore d’identifiants; le guide complet est dans
[docs/integraciones.md](docs/integraciones.md). Sur Railway, les plans Free, Trial et
Hobby bloquent le SMTP sortant; le plan Pro ou supérieur l’active après redéploiement.

## Démonstration mobile

Pour tester le scanner sur un téléphone, l’application doit être servie en HTTPS : la
caméra ne fonctionne que dans un contexte sécurisé. En local, uvicorn utilise un
certificat auto-signé émis pour l’IP du réseau local (`192.168.x.x`). Le navigateur montre
un avertissement de connexion non privée (« La connexion n’est pas privée ») parce que le
certificat a été signé par votre PC et non par une autorité reconnue par le navigateur.
**C’est normal et ce n’est pas un échec de l’application.**

En production (Railway), le certificat est émis par une autorité publique et le navigateur
le valide sans avertissement. L’avertissement n’existe que dans la démonstration locale.

### Supprimer l’avertissement avec mkcert

[mkcert](https://github.com/FiloSottile/mkcert) crée une autorité locale, l’installe sur le
PC et émet un certificat pour l’IP. Le téléphone doit faire confiance à cette même
autorité.

Avec le téléphone et le PC sur le **même réseau Wi-Fi** :

1. Installez mkcert sur le PC (`choco install mkcert` ou le binaire des
   [versions](https://github.com/FiloSottile/mkcert/releases)) et créez l’autorité locale :

   ```powershell
   mkcert -install
   ```

2. Émettez le certificat pour l’IP du PC. Remplacez `192.168.1.50` par celle affichée par
   `ipconfig` (Adresse IPv4). Les fichiers vont hors du dépôt, dans votre profil :

   ```powershell
   mkdir $env:USERPROFILE\certs -Force
   mkcert -key-file $env:USERPROFILE\certs\192.168.1.50-key.pem `
     -cert-file $env:USERPROFILE\certs\192.168.1.50.pem `
     192.168.1.50
   ```

3. Copiez l’autorité sur le téléphone et installez-la comme certificat de confiance.
   `mkcert -CAROOT` montre le dossier; le fichier est `rootCA.pem`.
   - **Android** : Paramètres → Sécurité → Chiffrement et identifiants → Installer un
     certificat → Certificat CA → choisissez `rootCA.pem`. Le chemin varie selon le
     fabricant.
   - **iOS** : envoyez `rootCA.pem` par AirDrop ou Courriel, installez-le dans Paramètres
     → Profil téléchargé, puis activez-le dans Paramètres → Général → Informations →
     Réglages de confiance des certificats.

4. Redémarrez uvicorn avec ces fichiers, en écoutant sur le réseau :

   ```powershell
   .venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers `
     --ssl-keyfile $env:USERPROFILE\certs\192.168.1.50-key.pem `
     --ssl-certfile $env:USERPROFILE\certs\192.168.1.50.pem
   ```

5. Ouvrez `https://192.168.1.50:8000` sur le téléphone. L’avertissement disparaît et la
   caméra fonctionne.

Si le téléphone ne peut pas charger la page, vérifiez qu’il est sur le même réseau (un
réseau invité ou un VLAN peut l’isoler) et que le pare-feu du PC autorise le port 8000. Le
certificat est valable pour cette IP : si le routeur change l’IP du PC, émettez-le de
nouveau.

### Ce qu’il ne faut pas faire

Ne désactivez pas la vérification TLS pour supprimer l’avertissement : ni `verify=False`
dans le code, ni `curl -k`, ni des éléments comme `--ignore-certificate-errors`, ni
l’exception permanente de Chrome (« Vous avez choisi de désactiver les avertissements de
sécurité pour ce site »). Cela affaiblit la connexion et masque un vrai problème;
l’autorité mkcert est la solution.

`VIE_COOKIE_SECURE=1` reste défini dans la démonstration HTTPS : avec cette variable, les
cookies de session ne voyagent que sur HTTPS. Ne la mettez pas à `0` pour contourner
l’avertissement (l’avertissement vient du certificat, pas du cookie) : le certificat mkcert
permet d’utiliser HTTPS sans avertissement. Dans le flux HTTP de
[Démarrer localement](#démarrer-localement), la variable est en revanche à `0` : le
navigateur n’envoie pas les cookies `Secure` sur HTTP et la connexion échoue.

## Déploiement gratuit

Railway exécute le service et le Postgres du projet. Le dépôt inclut
[`railpack.json`](railpack.json), qui fixe la commande de démarrage d’uvicorn avec
`--no-proxy-headers`, et [`.python-version`](.python-version), qui fixe Python 3.15.3.
Railpack détecte `pyproject.toml` et `uv.lock` et construit l’image avec uv sans `Dockerfile` propre. Le plan
Free de Railway coûte 0 USD par mois, inclut 5 USD d’utilisation mensuelle et suspend les
services après 5 à 10 minutes sans trafic sortant; la requête suivante les réveille.

> **Courriel SMTP sur le plan gratuit.** Sur Railway, les plans Free, Trial et Hobby
> bloquent le SMTP sortant; le plan Pro ou supérieur l’active et exige de redéployer le
> service. **Tester la connexion** et les envois SMTP échouent même si Gmail est
> correctement configuré, et les invitations restent disponibles comme lien manuel. Pour le
> courriel automatique, passez au plan Pro ou intégrez un fournisseur d’API HTTPS, qui
> n’est pas implémenté aujourd’hui. Exigences Gmail et alternatives dans
> [docs/integraciones.md](docs/integraciones.md#requisitos-del-proveedor-y-de-red).

### Étape 1 — Projet et base de données sur Railway

1. Créez un compte sur [railway.com](https://railway.com) avec votre compte GitHub et un
   nouveau projet.
2. Dans le projet, **New → Database → PostgreSQL**. Railway crée le service Postgres avec
   `DATABASE_URL` sur le réseau privé et `DATABASE_PUBLIC_URL` sur le proxy TCP public.
3. Notez le nom du service Postgres (par défaut `Postgres`). Vous l’utiliserez dans la
   référence du service web `${{Postgres.DATABASE_URL}}`.

### Étape 2 — Créer le service web depuis le dépôt

1. Dans le projet, **New → GitHub Repo** → sélectionnez `mapacho314/VIE`. Railway construit
   avec Railpack en utilisant `railpack.json`.
2. Dans **Settings → Networking → Public Networking**, cliquez sur **Generate Domain**.
   Railway attribue une URL comme `https://vie-production-xxxx.up.railway.app` et expose
   `RAILWAY_PUBLIC_DOMAIN` sans schéma : l’application ajoute `https://` et l’utilise comme
   solution de rechange pour les liens d’invitation même si vous n’enregistrez pas d’URL.
   Pour confirmer une URL ou utiliser un domaine personnalisé, enregistrez-la dans
   `/plataforma → Intégrations de messagerie`; l’URL enregistrée a priorité sur le domaine
   de Railway.
3. Dans **Variables** du service web, définissez :
   - `VIE_DATABASE_URL` = `${{Postgres.DATABASE_URL}}` (référence au service Postgres;
     ajustez le nom si vous l’avez changé).
   - `VIE_SECRET`, `VIE_CREDENTIALS_KEY` et `VIE_PII_KEY` : générez chacune avec
     `python -c "import secrets; print(secrets.token_urlsafe(48))"` pour `VIE_SECRET` et
     `secrets.token_urlsafe(32)` pour les deux autres. `VIE_CREDENTIALS_KEY` chiffre les
     identifiants SMTP/Twilio et la clé API de l’assistant; `VIE_PII_KEY` chiffre la PII et
     doit être conservée hors de Railway (sans elle la PII n’est pas déchiffrable; si elle
     manque, l’application la dérive de `VIE_SECRET` avec un avertissement).
   - `VIE_COOKIE_SECURE=1`.
   - `VIE_CLIENT_IP_HEADER=x-real-ip` et `VIE_PROXY_CONFIABLE=1` : Railway termine TLS à
     son bord et transmet `X-Real-IP` avec l’IP du client (voir
     [docs/seguridad-ddos.md](docs/seguridad-ddos.md)).
   - `VIE_GITHUB_REPO=mapacho314/VIE` et, si vous voulez publier les signalements
     d’assistance, `VIE_GITHUB_TOKEN` avec `issues:write` et `contents:write`; sans jeton
     les signalements restent en attente.
   - `VIE_FEEDBACK_DIR=data/feedback`. Sans volume, le disque est éphémère : pour conserver
     les pièces jointes entre redéploiements, montez un volume dans **Settings → Volumes**
     et pointez `VIE_FEEDBACK_DIR` à l’intérieur.
   - Si vous utilisez le mode développeur, la vidéo et son JSON sont enregistrés sur
     l’appareil local choisi dans le navigateur ; le serveur n’a besoin ni de volume ni
     d’espace pour les captures.
   - Facultatif : `VIE_MERCADOPAGO_ACCESS_TOKEN_PROD`, `VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD` et les
     variables héritées `VIE_SMTP_*`, `VIE_WHATSAPP_*` si vous venez d’une configuration par
     environnement.
   - Ne définissez pas `RAILWAY_PUBLIC_DOMAIN`, `RAILWAY_GIT_COMMIT_SHA` ni `PORT` :
     Railway les injecte. L’application utilise `RAILWAY_GIT_COMMIT_SHA` dans `/health` et
     dans les signalements.
4. Dans **Settings → Deploy → Healthcheck Path**, définissez `/health`. Le point de
   terminaison vérifie l’application, la base de données et le commit, et ne consomme pas
   la limite de débit.
5. Cliquez sur **Deploy**. Le premier build installe les dépendances fixées dans `uv.lock`. HTTPS est
   inclus, donc la caméra du garde fonctionne. Si le déploiement échoue, consultez les
   journaux de build; si l’application démarre mais `/health` répond 503, vérifiez
   `VIE_DATABASE_URL` et que le service Postgres est actif.

> **Variables et blueprint.** Le dépôt n’inclut pas de blueprint Railway : la construction
> et le démarrage vivent dans `railpack.json`, et les variables et secrets se définissent
> dans le panneau du service. `railpack.json` installe `git` dans le runtime pour que
> l’assistant de support puisse cloner le wiki.

### Étape 3 — Créer le superadministrateur

Copiez `DATABASE_PUBLIC_URL` du service Postgres (ou ouvrez un tunnel avec
`railway connect postgres --tunnel-only` depuis la CLI de Railway) et exécutez depuis votre
PC :

```powershell
$env:VIE_DATABASE_URL = "<DATABASE_PUBLIC_URL de Railway>"
$env:VIE_SEED_CLAVE = "una-clave-segura"
.venv\Scripts\python seed_platform.py --usuario jefe --nombres "María" --apellidos "Pérez"
```

Sans `VIE_SEED_CLAVE`, le script demande le mot de passe sur la console. `--clave` existe
encore pour l’automatisation, mais laisse le mot de passe dans l’historique du shell et la
liste des processus.

Connectez-vous avec le code `plataforma` et créez l’organisation, l’immeuble et son premier
administrateur par invitation depuis `/plataforma`. Cet administrateur se connecte ensuite
avec le code de l’immeuble.

> Le seed migre le schéma (colonnes et index). Arrêtez le service avant de l’exécuter
> contre une base en usage.

### Migrer les données depuis Neon

Si vous avez déjà des données sur Neon, exportez-les avant de basculer le trafic vers le
nouveau service :

1. Prenez un vidage logique avec `pg_dump` depuis votre PC :
   `pg_dump "<chaîne de connexion Neon>" --format=custom --no-owner --file=vie-neon.dump`.
2. Créez une base vide sur Railway et restaurez :
   `pg_restore --no-owner --dbname="<DATABASE_PUBLIC_URL de Railway>" vie-neon.dump`.
3. Arrêtez le service web pendant la copie finale pour ne perdre aucune écriture, puis
   pointez Railway vers Postgres avec `VIE_DATABASE_URL`. Si vous utilisez les webhooks de
   Mercado Pago, mettez à jour l’URL publique dans leur panneau.

> Restaurer sur une base en usage est une opération destructive : elle exige
> l’approbation préalable du mainteneur humain par opération (`AGENTS.md`). La procédure de
> sauvegarde et la vérification sont dans
> [docs/runbook-respaldos.md](docs/runbook-respaldos.md).

## Importer des utilisateurs par CSV

Administration → « Importer des utilisateurs depuis un CSV ». Un fichier d’exemple prêt à
copier se trouve dans l’application elle-même : `/static/ejemplo_usuarios.csv`.

### Format

La première ligne doit être exactement l’en-tête, dans cet ordre :

| Colonne | Obligatoire | Règles |
|---|---|---|
| `nombres` | Oui | Prénoms |
| `apellidos` | Oui | Nom de famille |
| `usuario` | Oui | snake_case : lettres minuscules et chiffres, mots séparés par un seul trait de soulignement (`laura_restrepo`); 3 à 50; ne doit pas se répéter dans l’immeuble |
| `clave` | Oui | Minimum 8 caractères. La personne peut le changer plus tard dans « Mon mot de passe » |
| `rol` | Oui | `residente`, `guarda`, `piscina` ou `admin` |
| `torre` | Résidents seulement | Valeur de tour alphanumérique comme `B`, `A1` ou `PH` (vide pour garde, piscine et admin). Si l’immeuble désactive les tours, la colonne doit exister mais sa valeur est ignorée |
| `apartamento` | Résidents seulement | Valeur d’appartement alphanumérique comme `502`, `A1` ou `101-A` (vide pour garde, piscine et admin) |
| `celular` | Non | WhatsApp pour les avis de colis : 7 à 15 chiffres; le profil du pays décide du préfixe et des règles (Colombie : les numéros de 10 chiffres commençant par 3 reçoivent `57`; Mexique : les numéros nationaux de 10 chiffres reçoivent `52`; États-Unis et Canada : les numéros nationaux de 10 chiffres reçoivent `1`, avec `+1` partagé; Brésil : les numéros nationaux de 11 chiffres reçoivent `55`) |
| `email` | Non | Courriel pour les avis de colis. Seulement si `celular` vient avant. Enregistré en minuscules |

Exemple avec 8 colonnes, sans courriel :

```csv
nombres,apellidos,usuario,clave,rol,torre,apartamento
Camila,Rojas,camilar,clave123,residente,3,301
Pedro,Gómez,pgomez,clave456,guarda,,
Laura,Restrepo,lrestrepo,clave789,residente,5,1204
Sofía,Marín,smarin,clave321,piscina,,
```

Avec courriel, le fichier ajoute `celular` et `email` après `apartamento` :

```csv
nombres,apellidos,usuario,clave,rol,torre,apartamento,celular,email
Camila,Rojas,camilar,clave123,residente,3,301,300 123 4567,persona@correo.com
Pedro,Gómez,pgomez,clave456,guarda,,,,
```

### Règles et conseils

- Les espaces autour des valeurs sont tolérés, mais il est plus propre de ne pas en mettre.
- Le nom d’utilisateur est en **snake_case** : lettres minuscules et chiffres, mots
  séparés par un seul trait de soulignement. Les majuscules deviennent minuscules; les
  traits d’union, points, espaces ou traits de soulignement consécutifs sont rejetés avec
  le numéro de ligne.
- Encodage UTF-8. Depuis Excel : « Enregistrer sous → **CSV UTF-8 (délimité par des
  virgules)** ». N’utilisez pas « CSV (délimité par des points-virgules) » — l’importateur
  attend des virgules (il accepte aussi le CSV Windows classique, encodage cp1252).
- Les lignes vides sont ignorées. `celular` et `email` sont facultatifs; si vous utilisez
  `email`, la colonne `celular` doit venir avant. N’ajoutez pas d’autres colonnes et ne
  changez pas l’ordre.
- Un courriel invalide rejette seulement cette ligne; le reste du fichier s’importe
  normalement.
- Le CSV crée des comptes actifs avec le mot de passe indiqué. Pour de nouveaux comptes
  un par un, utilisez **Créer le compte** dans `/admin/cuentas` : ils restent en attente
  jusqu’à accepter leur invitation.
- Un résident exige un appartement; si l’immeuble utilise des tours, aussi une tour. Garde,
  piscine et admin laissent les deux vides. Si l’immeuble a désactivé les tours, la colonne
  `torre` doit exister mais peut être vide (sa valeur est ignorée).
- Si une ligne échoue (nom d’utilisateur en double, rôle invalide, mot de passe court,
  courriel invalide…), le reste s’importe quand même et les erreurs sont listées à la fin
  avec leur numéro de ligne.

### Réveil du service gratuit

Railway suspend le service gratuit après 5 à 10 minutes sans trafic sortant et le réactive
à la requête suivante; le premier démarrage peut prendre du temps. Au démarrage,
l’application ouvre le port HTTP sans attendre les migrations : la préparation de la base
tourne en arrière-plan, `/health`, `/i18n` et `/static` répondent immédiatement, et les
autres routes attendent que le schéma soit prêt (ou répondent 503 avec `Retry-After` si
l’attente dépasse 75 secondes). La connexion Postgres a un délai de 10 secondes, chaque
tentative de démarrage est coupée à 60 secondes et les erreurs de connexion sont
réessayées toutes les 5 secondes jusqu’à 12 tentatives, pour qu’un Postgres de Railway
suspendu ne laisse pas le démarrage bloqué sans ouvrir le port. Si les tentatives sont
épuisées, les routes répondent 503 immédiatement et le journal enregistre l’échec de
démarrage de la base.

Si le service ne répond pas ou répond `503`, vérifiez les journaux du déploiement et de
l’application dans Railway et que le service Postgres est actif. Le plan Free inclut 5 USD
d’utilisation mensuelle; s’ils sont épuisés, les services s’arrêtent jusqu’au cycle suivant.
Ce comportement de l’application n’évite pas la suspension du plan gratuit.

## Importer des colis par CSV pendant une panne

Si l’application est indisponible, la guérite enregistre les réceptions sur le modèle CSV
[`docs/plantilla-paquetes-contingencia.csv`](docs/plantilla-paquetes-contingencia.csv)
(téléchargeable dans `/admin/paquetes/csv` avec **Télécharger le modèle CSV**). Au retour
du service, l’administration va dans `/admin/paquetes/csv`, téléverse le fichier, examine
l’aperçu ligne par ligne et confirme l’importation. Le guide complet pour la guérite et
l’administration est dans
[`docs/contingencia-paquetes-csv-fr.md`](docs/contingencia-paquetes-csv-fr.md).

- **Format :** CSV UTF-8 séparé par des virgules, au plus 1 Mo et 1000 lignes de données.
  L’en-tête est
  `fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,recibido_por,estado,celular,marca_unica`.
  La date et l’heure s’écrivent dans la zone horaire effective de l’immeuble
  (`AAAA-MM-JJ HH:MM`). Si l’immeuble n’utilise pas de tours, `torre` peut être vide ou
  omise; les étiquettes configurées de tour et d’appartement et les valeurs alphanumériques
  comme `A1`, `PH` ou `101-A` sont acceptées.
- **Résidents et tiers :** un résident est identifié par `usuario` ou par une correspondance
  exacte de prénoms, nom de famille et emplacement; si elle manque ou est ambiguë, la ligne
  est rejetée. Les tiers sont créés avec `tercero=True` et les données disponibles.
- **Statut :** seules les réceptions sont importées (`estado` vide ou `en_porteria`). Les
  lignes avec `entregado`, `devuelto` ou `cancelado` sont rejetées avec un motif clair : la
  livraison ou l’annulation se termine à la guérite par le flux normal. Les colis importés
  restent `en_porteria`, apparaissent dans l’historique et sont livrés comme tout autre
  colis.
- **Idempotence :** téléverser le même fichier de nouveau ne duplique pas les colis. Chaque
  ligne est reconnue par `marca_unica` ou par un hachage déterministe de son contenu, et un
  numéro de suivi d’un colis encore à la guérite empêche aussi la duplication; un numéro de
  suivi d’un colis livré, annulé ou historique peut être réutilisé.
- **Aucun avis :** les colis importés d’une contingence ne déclenchent pas d’avis immédiat
  ni de rappels automatiques au résident.
- **Audit :** chaque importation confirmée est consignée dans le journal des modifications
  avec l’utilisateur, la date, combien de lignes ont été créées, dupliquées ou rejetées, et
  la référence du fichier; le contenu des lignes n’est pas conservé.
- **Permissions :** seul le rôle `admin` de l’immeuble peut prévisualiser et importer, et les
  données restent isolées par `conjunto_id`.

## Sécurité

- Mots de passe avec bcrypt (minimum 8), sessions signées avec expiration, autorisation par
  immeuble, rôle et propriétaire.
- 2FA TOTP obligatoire pour l’administration et la plateforme
  ([guide](docs/2fa-admin-fr.md)); codes QR signés par HMAC (sel distinct) et à usage
  unique.
- Session unique par compte : terminer la connexion sur un autre appareil ferme les
  sessions précédentes ([guide](docs/sesion-unica-fr.md)) ; l’appareil déplacé voit un
  avis sur `/login` et ses actions JSON répondent `401` avec un détail propre.
- Limite globale par IP (seau à jetons configurable, `429` avec `Retry-After`), limites
  par route pour connexion, 2FA, invitations, scans, changements de mot de passe et
  intégrations, et taille maximale de requête (`413`) avec mémoire bornée ou backend
  distribué Redis (`VIE_REDIS_URL`, politique `fail_closed` par défaut sur les routes
  critiques). L’IP client est résolue avec une politique de proxy pour Railway
  (`X-Real-IP` et uvicorn sans en-têtes proxy); voir
  [docs/seguridad-ddos.md](docs/seguridad-ddos.md).
- Surveillance en lecture seule des séquences `INT4` PostgreSQL
  (`/api/plataforma/secuencias` et maintenance périodique) avec script opt-in et runbook
  de migration vers `BIGINT`; voir [docs/runbook-bigint.md](docs/runbook-bigint.md).
- Stockage objet optionnel compatible S3/Cloudflare R2/MinIO (`VIE_STORAGE_BACKEND=s3`)
  via SigV4 sur `httpx`, avec garde de chiffrement PII avant envoi, lecture double, file
  transactionnelle de suppression (`storage_delete_queue`) et cache `ETag`/`304` des
  logos; voir [docs/almacenamiento-objetos.md](docs/almacenamiento-objetos.md).
- En-têtes de sécurité (CSP, HSTS…), photos validées sans EXIF.
- Invitations à usage unique avec jeton HMAC et expiration de 72 heures ; les liens actifs antérieurs restent vérifiés jusqu’à régénération.
- PII chiffrée au repos et HMAC keyé pour les recherches exactes, avec migration idempotente, rotation de clé et rédaction dans les journaux ([politique](docs/pii-fr.md)).
- Journaux JSON, `/health`, rétention de 12 mois pour visites et colis, 30 jours pour les
  photos de colis et 12 mois pour les photos chiffrées des pièces d’identité, CI avec
  pytest, Bun (lint, check, test et format), pip-audit et sauvegardes vérifiées.

**Analyse statique.** CodeQL analyse `main` avec
[Code Scanning](https://github.com/mapacho314/VIE/security/code-scanning). Après chaque
fusion, les alertes ouvertes sont examinées : elles sont corrigées ou écartées avec la
justification technique consignée dans l’alerte. Les commentaires `codeql[...]` dans le code
ne silencent pas l’analyse.

Audit complet et correspondance SOC 2 / loi 1581 dans
[auditoria_seguridad.md](auditoria_seguridad.md). Comment signaler une vulnérabilité :
[SECURITY.md](SECURITY.md).

## Tests et CI

```powershell
.venv\Scripts\python -m pytest
bun install
bun run hooks:install
bun test
bun lint
bun check
bun fmt --check
```

`bun run hooks:install` configure `core.hooksPath=.githooks` localement dans le clone.
Ensuite, `.githooks/pre-commit` exécute `bun install --frozen-lockfile --ignore-scripts`
et `bun run precommit` (`bun fmt --check`, `bun lint`, `bun check` et `bun test`) à chaque
commit, les mêmes contrôles que le job `js` ; il n’exécute pas `pytest` pour ne pas
bloquer le commit avec la suite complète, qui reste dans le CI. Si `bun fmt --check`
échoue, lancez `bun fmt`, ajoutez les modifications et relancez le commit. Le hook peut
être ignoré avec `git commit --no-verify` ; le CI reste la garantie finale.

Chaque push et chaque PR exécute la suite `pytest` complète contre SQLite et PostgreSQL,
les contrôles JavaScript/TypeScript avec Bun (`js` : `bun fmt --check`, `bun lint`,
`bun check`, `bun test`) et `pip-audit` dans
[`.github/workflows/ci.yml`](.github/workflows/ci.yml). Les contrôles requis sont `tests`
et `pip-audit` : une mise à jour de dépendance qui casse PostgreSQL ou introduit une
vulnérabilité connue ne fusionne pas. `pip-audit` s’exécute après `tests` et `js`
(`needs: [tests, js]`) et, s’il a terminé il y a plus de 10 minutes ou si `main` a reçu de
nouveaux commits, le CI est relancé sur le SHA de la PR avant la fusion ; GitHub n’offre
pas de file
de fusion pour les dépôts de comptes personnels. Les actions sont épinglées par SHA et
Dependabot active l’auto-fusion sur ses PR; son workflow les approuve automatiquement sauf
si une personne a demandé des modifications, et la fusion attend ces contrôles.

Tant que Pillow 13.0.0 n’a pas de version corrigée publiée pour `CVE-2026-137940`,
`pip-audit` ignore cet identifiant avec une exception justifiée dans `ci.yml` et consignée
dans [`SECURITY.md`](SECURITY.md) ; le ticket #293 suit son retrait.

Le workflow qui active cet auto-merge,
[`.github/workflows/dependabot-auto-merge.yml`](.github/workflows/dependabot-auto-merge.yml),
utilise `pull_request_target` car il a besoin du jeton d’écriture du dépôt de base et
n’exécute pas le code de la PR. Depuis le 2 décembre 2026, GitHub bloque cet événement par
défaut sur les dépôts publics; le dépôt l’autorise seulement pour ce fichier avec une
politique Actions (`Permitir pull_request_target en dependabot-auto-merge`) qui ne vit pas
dans Git. S’il manque, chaque exécution se termine en `startup_failure`, avec 0 job et sans
journaux. Pour le recréer et voir pourquoi `pull_request` et `workflow_run` ont été écartés,
voir [`docs/dependabot-auto-merge.md`](docs/dependabot-auto-merge.md).

[OpenCodeReview](https://open-codereview.ai/) examine aussi le diff d’une PR et publie ses
constats en commentaires (`.github/workflows/ocr-review.yml`). La révision s’invoque par un
commentaire explicite : ouvrir ou mettre à jour une PR ne la déclenche pas toute seule,
car chaque exécution consomme du budget de modèle. Seul un mainteneur du dépôt avec la
permission `admin`, `maintain` ou `write` —ou un agent ou un orchestrateur autorisé par lui
qui commente avec son compte— l’invoque en écrivant `/open-code-review` ou
`@open-code-review` sur la PR. Le mainteneur préautorise ses agents à le faire après chaque
ouverture, mise à jour ou push de PR, sans intervenir à chaque tour; le flux est automatique
pour ses agents.

| Type | Nom | Valeur |
|---|---|---|
| Secret | `OCR_LLM_URL` | Point de terminaison du modèle (par exemple, `https://api.openai.com/v1/chat/completions`) |
| Secret | `OCR_LLM_AUTH_TOKEN` | Jeton du fournisseur |
| Variable | `OCR_LLM_MODEL` | Nom du modèle |
| Variable | `OCR_LLM_USE_ANTHROPIC` | `true` pour Claude; `false` ou vide pour compatible OpenAI |

Sans ces identifiants, le job OCR est omis avec un avertissement et la CI reste verte.
OpenCodeReview révise le diff avec un modèle; il n’exécute pas l’application et ne remplace
pas les tests. Détails sur le déclenchement, la vérification des permissions et la raison
du contrôle des coûts dans
[`docs/revision-opencode-review.md`](docs/revision-opencode-review.md).

Si vous utilisez **OpenCode Go**, le point de terminaison est
`https://opencode.ai/inference/go/openai/v1/chat/completions`, le modèle est
`deepseek-v4.1-flash` et `OCR_LLM_USE_ANTHROPIC=false`. Créez une **clé de compte de
service** dans OpenCode Console pour la CI. Le workflow envoie déjà l’en-tête
`x-opencode-session` qu’exige Go.

## Contribuer

Toute personne peut ouvrir une issue ou une PR; aucune autorisation préalable n’est
nécessaire. Les personnes sans permission d’écriture travaillent depuis un fork.

Le projet suit ces règles :

- **Issue et PR :** chaque changement part d’une issue. La PR la lie avec `Closes #N` et
  suit le [modèle](.github/PULL_REQUEST_TEMPLATE.md). Ne poussez jamais directement sur
  `main`.
- **Documentation dans la même PR :** `README.md`, `docs/`, `.env.example` et `/acerca`
  sont mis à jour quand le changement les affecte. S’ils ne s’appliquent pas, la PR le dit
  avec le motif.
- **Qualité :** avant de demander une révision, la CI doit passer et OpenCodeReview ne doit
  avoir aucun constat en attente (l’agent autorisé du mainteneur l’invoque avec
  `/open-code-review` sur la PR). Après chaque fusion, les alertes de
  [Code Scanning](#sécurité) sont examinées et corrigées ou écartées avec justification.
- **Frontend :** Jinja2 et JavaScript vanilla, sans bundler ni framework, avec le Zen de
  Python comme guide de style.
- **Fusion :** seul le mainteneur (`@mapacho314`) approuve ou fusionne les PR. Si le mainteneur demande d’activer l’auto-fusion, cette demande vaut approbation ; l’agent termine la fusion lorsque les checks, Code Scanning et OpenCodeReview sont au vert.

Les règles complètes — documentation, piles de PR, révision avec trois workers et frontend
— sont dans [AGENTS.md](AGENTS.md). Les problèmes de sécurité ne vont pas dans une issue
publique : utilisez [SECURITY.md](SECURITY.md).

## Licence

[MIT](LICENSE) — utilisez-la, adaptez-la et améliorez-la. Faite avec le cœur, pour ceux
qui gardent la porte.
