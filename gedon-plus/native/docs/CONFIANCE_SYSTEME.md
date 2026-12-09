# GED&ON Plus — confiance du système

Ce document répond à une question simple : **pourquoi Windows ou macOS affichent-ils un avertissement, et que fait GED&ON pour inspirer confiance sans contourner la sécurité du système ?**

GED&ON Plus est une application de bureau locale. Elle ne demande pas les droits administrateur, n’installe pas de service système et n’envoie pas vos documents sur un service cloud. Ce build de test n’est pas signé avec un certificat d’éditeur : le système ne peut donc pas authentifier son origine. C’est la cause des avertissements observés, pas un manque de droits à « contourner ».

## 1. Ce que l’application présente au système

| Élément | Valeur dans ce build | Où le voir |
|---|---|---|
| Nom du produit | GED&ON Plus | Propriétés du fichier, panneau Confiance |
| Version | 1.10.0 | Propriétés du fichier, `--version` |
| Description | GED&ON Plus — référentiel documentaire local | Propriétés du fichier |
| Manifeste Windows | `asInvoker` (aucune élévation), Windows 10/11, DPI par moniteur, chemins longs, UTF-8 | `resources/app.manifest`, panneau Confiance |
| Signature Authenticode | Absente | `Get-AuthenticodeSignature`, panneau Confiance |
| Empreinte SHA-256 | Calculée sur l’exécutable au moment de la vérification | Paramètres → Confiance système, `--trust-info` |
| Marque « téléchargé » | Signalée si Windows a marqué le fichier | Panneau Confiance |
| Dossier de données | `%LOCALAPPDATA%\GED&ON Plus` par défaut, choisi et affiché | Paramètres → Stockage |
| Réseau | Aucun appel sortant par défaut | Panneau Confiance, guide |

Le manifeste et les informations de version sont compilés dans l’exécutable par `build.rs` lorsque le SDK Windows est disponible. Ce sont des éléments d’identité, **pas une signature** : ils rendent le fichier lisible et cohérent, mais ne prouvent pas l’éditeur.

## 2. Vérifier l’exécutable soi-même

Dans GED&ON : **Paramètres → Confiance système → Revérifier**. Le panneau calcule l’empreinte du fichier réellement lancé et indique si un bloc de signature est présent.

En ligne de commande Windows :

```powershell
Get-FileHash .\gedon-plus.exe -Algorithm SHA256
Get-AuthenticodeSignature .\gedon-plus.exe | Format-List Status, StatusMessage, SignerCertificate
```

La valeur SHA-256 doit être identique à celle publiée avec le build. Si elle diffère, ne lancez pas le fichier : il a été modifié ou le téléchargement est incomplet.

Pour inspecter le manifeste embarqué avec le SDK Windows :

```powershell
mt.exe -inputresource:gedon-plus.exe -out:manifeste.xml
```

## 3. Avertissements fréquents et conduite à tenir

### SmartScreen au premier lancement

Windows affiche « Windows a protégé votre PC » lorsqu’un exécutable téléchargé n’a pas encore de réputation ni de signature reconnue.

1. Vérifiez l’empreinte SHA-256 avec celle du build.
2. Si elle correspond et que vous connaissez la source, cliquez sur **Informations complémentaires**, puis **Exécuter quand même**.
3. Ne le faites jamais pour un fichier reçu sans vérification.

GED&ON ne retire pas la marque « téléchargé » (`Zone.Identifier`) à votre place : cette décision doit rester la vôtre. Un fichier non signé n’est pas dangereux en soi, mais il est impossible à authentifier par le système.

### « Accès contrôlé aux dossiers » (Bureau, Documents, OneDrive)

Windows peut refuser l’écriture d’une application non reconnue dans les dossiers protégés contre les ransomwares. C’est ce qui produit le message **« Windows protège ce dossier »** dans GED&ON.

Trois solutions, dans l’ordre recommandé :

1. **Utiliser le dossier recommandé** proposé par GED&ON, dans votre profil (`%LOCALAPPDATA%`), qui n’est pas soumis à cette protection.
2. **Autoriser GED&ON** : Sécurité Windows → Protection contre les ransomwares → Gérer l’accès contrôlé aux dossiers → Autoriser une application → sélectionner `gedon-plus.exe`. Puis revenez dans **Paramètres → Stockage → Tester**.
3. Si l’ordinateur appartient à une organisation, demandez à l’administrateur : une stratégie d’entreprise peut interdire toute autorisation locale.

GED&ON ne demande jamais l’élévation administrateur pour forcer l’écriture, ne modifie pas la liste d’autorisation et ne déplace rien sans confirmation. Un dossier refusé reste intact.

### Antivirus ou stratégie d’entreprise

Un antivirus peut mettre en quarantaine un exécutable non signé. N’ajoutez une exclusion que si votre politique le permet, et vérifiez d’abord l’empreinte. Sur un poste géré, seul l’administrateur peut autoriser l’application.

### macOS : Gatekeeper

macOS peut demander une confirmation pour une application non notariée. Vérifiez l’empreinte, puis ouvrez **Réglages Système → Confidentialité et sécurité** pour autoriser ce build précis. Les dossiers Bureau, Documents et Téléchargements peuvent aussi nécessiter une autorisation d’accès ; refusez si vous ne souhaitez pas la donner et choisissez le dossier recommandé dans `Application Support`.

## 4. Diffuser un build de confiance

La seule manière de supprimer durablement l’avertissement est de **faire signer l’exécutable par un certificat de signature de code reconnu**, puis de le distribuer avec son empreinte.

### Windows — Authenticode

1. Obtenez un certificat de signature de code auprès d’une autorité reconnue (OV ou EV), ou utilisez le certificat de votre organisation. Conservez la clé privée dans un magasin protégé ou un HSM ; ne la mettez jamais dans le dépôt.
2. Signez **après** la compilation finale, sans renommer ni modifier le fichier ensuite :

```powershell
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 `
  /sha1 <empreinte_du_certificat> .\gedon-plus.exe
```

3. Vérifiez :

```powershell
Get-AuthenticodeSignature .\gedon-plus.exe | Format-List Status, SignerCertificate
```

4. Publiez l’exécutable signé, sa version et son SHA-256. Recalculez l’empreinte **après** la signature.
5. Pour une diffusion large, un certificat EV et une réputation établie réduisent les avertissements SmartScreen. Aucune signature ne garantit leur disparition immédiate : la réputation se construit dans le temps.

La signature ne doit pas être automatisée avec un mot de passe en clair dans un script. Utilisez le magasin de certificats Windows, un jeton matériel ou le coffre de votre organisation.

### macOS — Developer ID et notarisation

1. Signez l’application avec un certificat **Developer ID Application** de votre équipe :

```bash
codesign --deep --force --options runtime --sign "Developer ID Application: Votre Société (TEAMID)" GEDONPlus.app
```

2. Notarisez l’archive auprès d’Apple, puis agrafez le ticket :

```bash
xcrun notarytool submit GEDONPlus.zip --keychain-profile <profil> --wait
xcrun stapler staple GEDONPlus.app
```

3. Vérifiez avec `codesign -dv --verbose=4` et `spctl --assess --type execute`.

Aucun certificat, profil de notarisation ou mot de passe n’est présent dans ce dépôt.

### Publier les empreintes

Pour chaque build, publiez un fichier `SHA256SUMS` signé ou hébergé sur un canal sûr, par exemple :

```text
<sha256>  gedon-plus-1.10.0.exe
```

Le panneau **Confiance système** permet de copier l’empreinte du fichier réellement lancé. C’est le contrôle le plus simple pour la personne qui installe.

## 5. Ce que GED&ON ne fera jamais

- Demander les droits administrateur pour écrire dans un dossier protégé.
- Retirer silencieusement une marque de sécurité ou une quarantaine.
- Installer un certificat ou une autorité de confiance à votre insu.
- Envoyer l’exécutable, les documents ou les empreintes à un service de réputation.
- Afficher « signé » ou « vérifié » alors que le fichier ne l’est pas.
- Prétendre à une conformité ou à une certification de sécurité.

La sécurité du système appartient au système et à la personne qui l’utilise. GED&ON se contente de présenter une identité claire, de vérifier ce qu’il peut vérifier, et d’expliquer le reste.
