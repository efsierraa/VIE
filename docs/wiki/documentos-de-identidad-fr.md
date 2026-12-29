**Langue / Language:** [Español](documentos-de-identidad) | [English](documentos-de-identidad-en) | [Português](documentos-de-identidad-pt) | Français

# Pièces d’identité

**Exemples de l’application :** chaque fonctionnalité décrite inclut de vraies captures de l’application dans cette langue ; l’assistant de soutien peut les renvoyer dans ses réponses.

Les champs qui demandent une identification — entrée manuelle et modification de visite dans `/guarda`, nouvelle visite dans `/residente`, modification dans `/admin/historial` et réclamation d’un colis de non-enregistré dans `/guarda/paquetes` — acceptent les types de pièces du pays de l’immeuble. La liste initiale active la Colombie (`CO`), le Mexique (`MX`), les États-Unis (`US`), le Canada (`CA`) et le Brésil (`BR`).

| Type | Code | Numéro | Comment elle est reçue |
|---|---|---|---|
| Carte d’identité de citoyenneté (défaut) | `CC` | 3 à 10 chiffres. | Par le **PDF417** de la carte jaune ou le **QR** de la carte numérique; s’il n’y a pas de code lisible, photo justificative. |
| Carte d’identité d’étranger | `CE` | 3 à 15 lettres ou chiffres. | Par le **QR** de la carte d’étranger (enregistré comme preuve), puis saisie du numéro; s’il n’y a pas de code, photo justificative. |
| Passeport | `PAS` | 4 à 20 lettres ou chiffres. | Le numéro est saisi et une **photo justificative** de la page des données est prise. La puce NFC n’est pas lue dans un navigateur Web. |

Le Mexique (`MX`) utilise ces types, tous avec numéro manuel et photo justificative (aucun lecteur de code dans l’interface) :

| Type | Code | Numéro | Comment elle est reçue |
|---|---|---|---|
| Carte électorale (défaut) | `INE` | 10 à 20 lettres ou chiffres. | Numéro manuel et photo de la carte. |
| CURP | `CURP` | 18 caractères au format officiel. | Numéro manuel et photo de la pièce. |
| Passeport | `PAS` | 4 à 20 lettres ou chiffres. | Numéro manuel et photo de la page des données. |

Les États-Unis (`US`) utilisent ces types, aussi avec numéro manuel et photo justificative :

| Type | Code | Numéro | Comment elle est reçue |
|---|---|---|---|
| Permis de conduire (défaut) | `DL` | 4 à 20 lettres ou chiffres. | Numéro manuel et photo du permis ou de la carte. |
| Carte d’identité d’État | `ID` | 4 à 20 lettres ou chiffres. | Numéro manuel et photo de la carte. |
| Passeport | `PAS` | 4 à 20 lettres ou chiffres. | Numéro manuel et photo de la page des données. |

Le Brésil (`BR`) utilise ces types, aussi avec numéro manuel et photo justificative :

| Type | Code | Numéro | Comment elle est reçue |
|---|---|---|---|
| CPF (défaut) | `CPF` | 11 chiffres. | Numéro manuel et photo de la pièce. |
| Registro Geral | `RG` | 5 à 14 lettres ou chiffres (enregistré en majuscules). | Numéro manuel et photo de la pièce. |
| Carteira Nacional de Habilitação | `CNH` | 11 chiffres. | Numéro manuel et photo de la CNH. |
| Passeport | `PAS` | 4 à 20 lettres ou chiffres. | Numéro manuel et photo de la page des données. |

Le Canada (`CA`) utilise ces types, aussi avec numéro manuel et photo justificative :

| Type | Code | Numéro | Comment elle est reçue |
|---|---|---|---|
| Permis de conduire (défaut) | `DL` | 4 à 20 lettres ou chiffres. | Numéro manuel et photo du permis. |
| Carte d’identité provinciale | `PID` | 4 à 20 lettres ou chiffres (enregistrée en majuscules; omettez les traits d’union et les espaces). | Numéro manuel et photo de la carte d’identité provinciale. |
| Passeport | `PAS` | 4 à 20 lettres ou chiffres. | Numéro manuel et photo de la page des données. |

Les formats provinciaux varient; le Canada ne recueille ni le numéro d’assurance sociale (NAS) ni les cartes de santé provinciales.

Si aucun type n’est envoyé, l’API utilise le type par défaut du pays (`CC` en Colombie, `INE` au Mexique, `DL` aux États-Unis, `DL` au Canada, `CPF` au Brésil); les registres historiques conservent leur type et leur étiquette. Le pays décide des types offerts pour les nouveaux registres, des règles de cellulaire et WhatsApp, de la zone horaire et des textes; les registres déjà enregistrés conservent leur type et leur étiquette même si le pays change. Au Mexique, aux États-Unis, au Canada et au Brésil, les types actuels sont manuels avec photo justificative : l’interface n’affiche pas de scan pour eux. Détails dans [`docs/paises-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-fr.md).

![Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.](documento-campo-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.*

## Flux de réception

```mermaid
flowchart TD
  A[Champ d’identification] --> B{Type de pièce}
  B -->|Carte d’identité ou d’étranger| C[Scanner le code avec la caméra ou un lecteur 2D]
  B -->|Passeport| D[Saisir le numéro et prendre une photo justificative]
  C --> E{Quel code est-ce?}
  E -->|PDF417 de la carte jaune| F[Lit numéro, prénoms et nom; compare avec l’étiquette ou le formulaire et remplit les noms vides]
  E -->|QR de la carte numérique ou d’étranger| G[Enregistre une signature HMAC du code; demande de saisir le numéro]
  E -->|Zone MRZ comme texte| H[Valide les chiffres de contrôle et extrait numéro et noms]
  E -->|Aucun code lisible| I[Prendre une photo justificative obligatoire]
  F --> J[Enregistrer]
  G --> J
  H --> J
  D --> J
  I --> J
```

![Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.](documento-campo-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.*

![Champ de pièce d’identité avec Passeport sélectionné : demande le numéro manuel et une photo de la page de données.](documento-pasaporte-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec Passeport sélectionné : demande le numéro manuel et une photo de la page de données.*

![Boîte de dialogue Configuration de la caméra pour choisir la caméra, la stabilisation par rafale et la restauration IA.](configuracion-camara-fr.webp)

*Exemple de l’application : Boîte de dialogue Configuration de la caméra pour choisir la caméra, la stabilisation par rafale et la restauration IA.*

## Ce que VIE fait avec chaque type de code

- **PDF417 de la carte jaune :** la caméra ou un lecteur 2D extrait le numéro, les prénoms, le nom de famille et la date de naissance. Si les champs de nom sont vides, il les remplit; s’ils ont déjà des noms, il les vérifie et affiche « correspond » ou « ne correspond PAS ». La lecture d’un vrai PDF417 par caméra reste à valider avec des pièces physiques. La **Stabilisation par rafale** de **Paramètres de la caméra** s’applique aussi à cette caméra avant de lire le PDF417, les QR et les codes à barres.
- **QR de la carte numérique et de la carte d’étranger :** VIE **ne déchiffre pas** le QR et ne le valide pas auprès de la Registraduría ni de Migración Colombia. Le serveur calcule un **HMAC-SHA-256** du contenu, l’enregistre comme signature ou preuve et ne conserve pas le contenu brut. Le numéro affiché sur la pièce est ensuite saisi.
- **MRZ :** quand elle arrive comme texte, VIE valide les chiffres de contrôle et extrait le numéro et les noms; l’interface ne fait pas d’OCR de la MRZ.
- **Passeport :** la puce NFC (ICAO 9303) ne peut pas être lue dans un navigateur Web; c’est pourquoi le numéro est saisi et une photo de la page des données est prise.

![Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.](documento-campo-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.*

![Champ de pièce d’identité avec Passeport sélectionné : demande le numéro manuel et une photo de la page de données.](documento-pasaporte-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec Passeport sélectionné : demande le numéro manuel et une photo de la page de données.*

## Photo justificative

- Choisie avec la caméra de bureau dans un dialogue avec aperçu (`Capturer la photo` remet un JPEG de l’image), avec la caméra native du téléphone en mobile (`capture="environment"`) ou avec un fichier JPEG, PNG ou WebP. Sur bureau, le dialogue demande la caméra choisie dans **Paramètres de la caméra** (le dialogue existe dans `/guarda`, `/guarda/paquetes`, `/admin/historial` par le menu flottant et `/developer`; dans `/soporte`, il s’agit d’un bouton en ligne à côté des contrôles de photo, et cet écran n’a ni menu flottant ni assistant; `/admin/soporte` n’a pas de paramètres de caméra; la préférence est partagée dans ce navigateur) et, si elle n’est pas disponible, utilise la caméra automatique avec un avertissement et conserve la préférence; sur mobile, le sélecteur natif n’accepte pas `deviceId`. Elle est compressée dans le navigateur, le serveur la valide avec Pillow, la réencode en JPEG et retire les EXIF/GPS.
- Elle est **obligatoire** quand la pièce n’a pas de code lisible; elle est facultative quand un PDF417, un QR ou une MRZ a déjà été scanné.
- Elle est conservée chiffrée dans la table séparée `document_evidence_photos` pendant 12 mois et n’est visible que pour le garde et l’administration; le résident ne peut pas la voir.

![Champ de pièce d’identité avec Passeport sélectionné : demande le numéro manuel et une photo de la page de données.](documento-pasaporte-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec Passeport sélectionné : demande le numéro manuel et une photo de la page de données.*

![Formulaire d’entrée manuelle à la guérite avec coordonnées du visiteur, contact, rôle, destination et pièce d’identité.](guarda-ingreso-manual-fr.webp)

*Exemple de l’application : Formulaire d’entrée manuelle à la guérite avec coordonnées du visiteur, contact, rôle, destination et pièce d’identité.*

## Quand le numéro saisi ne suffit pas

- À la **guérite** (entrée manuelle) et à la **réclamation d’un colis de non-enregistré**, un numéro saisi à la main n’est pas une preuve suffisante : un code lisible ou la photo justificative est obligatoire. « Recevoir avec code » est l’option recommandée et par défaut.
- Dans une **nouvelle visite d’un résident**, le numéro est facultatif et enregistré comme référence manuelle (`id_metodo=manual`) sans demander de code ni de photo, car le résident n’a normalement pas la pièce physique du visiteur.
- Une pièce saisie à la main n’a pas de signature et ne peut pas être comparée.

![Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.](documento-campo-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec type de document, numéro et options pour le recevoir par code, photo ou saisie manuelle.*

![Champ de pièce d’identité avec Passeport sélectionné : demande le numéro manuel et une photo de la page de données.](documento-pasaporte-fr.webp)

*Exemple de l’application : Champ de pièce d’identité avec Passeport sélectionné : demande le numéro manuel et une photo de la page de données.*

## Comparaison ultérieure et litiges

Dans un litige, le personnel de guérite ou l’administration peut **vérifier de nouveau** la pièce de la personne qui a réclamé un colis par rapport à la preuve enregistrée :

- La pièce peut être reçue par caméra, lecteur USB 2D ou texte collé; le serveur analyse le contenu, compare la signature et consigne chaque tentative dans l’historique en ajout seul `package_document_checks` avec qui, quand, le format et si elle correspondait.
- Comme le QR ne porte pas le numéro en clair, la comparaison demande le numéro de la pièce et le serveur le compare à celui enregistré avant de déclarer une correspondance.
- La photo justificative n’a pas de comparaison automatique de code : un garde ou une personne de l’administration l’examine.
- Le résident voit l’issue du litige sans le numéro ni la signature et ne peut pas ouvrir la photo.
- La comparaison ne valide pas l’identité et ne consulte pas la Registraduría ni Migración Colombia; elle compare seulement la preuve avec ce qui a été enregistré.

Détail technique : [`docs/documentos-identidad-fr.md`](https://github.com/mapacho314/VIE/blob/main/docs/documentos-identidad-fr.md).

![Liste des litiges ouverts à la guérite avec la preuve du colis et l’action pour les résoudre.](guarda-disputas-fr.webp)

*Exemple de l’application : Liste des litiges ouverts à la guérite avec la preuve du colis et l’action pour les résoudre.*

![Détail d’un litige avec données de remise, preuve du document, photo, historique et confirmation de la guérite.](admin-disputa-caso-fr.webp)

*Exemple de l’application : Détail d’un litige avec données de remise, preuve du document, photo, historique et confirmation de la guérite.*
