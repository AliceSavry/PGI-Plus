# Solution Plus V2 · Android

**Android 8 et versions suivantes.** Le fichier APK installe un client : le téléphone ou la tablette n’héberge ni la comptabilité ni le coffre GED&ON. Le client ouvre l’interface complète dans le navigateur Android (sélecteur de fichiers, téléchargement et impression du navigateur). Le choix du serveur est mémorisé sur Android. L’application Android n’enregistre aucun dossier métier ni identifiant.

## Connexion

1. Lancez Solution Plus en mode serveur sur le poste qui conserve les données.
2. Depuis un réseau de confiance / VPN, rendez le serveur joignable à une adresse HTTPS équipée d’un certificat reconnu par Android. Si vous utilisez un proxy, il doit conserver l’hôte public pour les contrôles d’origine, authentifier l’accès et être le seul à pouvoir joindre le service HTTP ; ne publiez pas directement le port HTTP de Solution Plus.
3. Installez `Solution-Plus-V2-Android.apk`, ouvrez **Solution Plus**, puis saisissez l’adresse HTTPS de base (sans sous-répertoire). Respectez les garde-fous du navigateur ; le client ne contourne pas les erreurs de certificat.
4. Si le serveur est éteint ou que le VPN est indisponible, le client ne peut pas travailler hors ligne.

Le paramétrage des accès à une boîte mail GED&ON reste réservé au poste serveur. Le dossier de travail, la sauvegarde et le coffre GED&ON se configurent sur ce même poste et ne dépendent pas de la mémoire du navigateur.

## Compiler

Java 17 ou supérieur, Android SDK Platform 36 et Build Tools 36.0.0. Fournissez votre fichier de signature privé PKCS12 (alias `solution-plus`), le mot de passe via `SOLUTION_PLUS_ANDROID_STORE_PASS`, puis lancez `./construire.sh`. Le résultat est signé et vérifié par `apksigner`. Ne publiez jamais le fichier de clé ni son mot de passe. Conservez la clé pour signer les mises à jour du même identifiant Android.


### Démarrage HTTPS direct sur un réseau privé

Le lanceur `serveur_tls.py` est une option pour un serveur sans proxy. Sur le poste serveur, préparez un nom DNS **qui résout vers l’IPv4 privée ou VPN** et une chaîne de certificat reconnue par le téléphone pour ce nom. Exemple : un nom complet du VPN avec son certificat TLS émis pour ce poste. Les chemins et l’adresse ci-dessous sont des exemples à remplacer par vos valeurs, jamais par celles d’un autre ordinateur.

```sh
python3 android-client/serveur_tls.py \
  --adresse 100.100.10.20 --nom-hote mon-poste.exemple.net --port 8443 \
  --certificat /chemin/prive/chaine.pem --cle /chemin/prive/cle.pem \
  --dossier-donnees "$HOME/Documents/Solution Plus/Données"
```

Le terminal demande un mot de passe serveur d’au moins 16 caractères. Sous Android, ouvrez `https://mon-poste.exemple.net:8443/` dans le client, puis renseignez le mot de passe serveur dans le navigateur. Solution Plus utilise l’authentification HTTP Basic **à l’intérieur de TLS** ; le nom d’utilisateur peut être `solution`. Autorisez uniquement les appareils voulus dans les règles du VPN / pare-feu, n’ouvrez pas ce port sur Internet et n’exécutez pas deux serveurs sur le même répertoire de données. Le serveur n’accepte que le nom DNS choisi. La clé privée du serveur ne doit jamais être envoyée au téléphone ou publiée. N’utilisez pas les fichiers de clé de signature APK pour TLS.
