# <img src="packaging/icons/RustIfy.png" width="40" height="40" alt="" align="absmiddle"> RustIfy

<!-- rustapps-community -->
[English](README.en.md) · [Site officiel](https://devnsanchez.github.io/RustApps/#RustIfy) · [Discussions](https://github.com/devnsanchez/RustApps/discussions) · [Signaler un bug](https://github.com/devnsanchez/RustIfy/issues/new?template=bug.md) · [Contribuer](CONTRIBUTING.md)
<!-- /rustapps-community -->

RustIfy est un **lecteur indépendant pour Spotify sur Windows x64**. Retrouvez vos playlists, ajoutez des titres à la file d’attente et choisissez un appareil de lecture avec Spotify Connect.

[Première connexion](#première-connexion-et-données-locales) · [Recherche](#rechercher-dans-une-catégorie) · [Paramètres Windows](#fenêtre-et-démarrage-sous-windows) · [Licences](#profil-et-licences)

![Maquette du lecteur RustIfy avec la bibliothèque à gauche, la file d’attente au centre et les commandes de lecture en bas](docs/apercus/file-attente.png)

*Maquette du lecteur avec des titres et des pochettes fictifs. Après **Courants du nord**, les trois morceaux de la section **À suivre** passent avant la reprise de la playlist **Sur la route**.*

<details>
<summary>Voir le panneau réel de la file d’attente dans les deux thèmes</summary>

| Thème sombre | Thème clair |
|:---:|:---:|
| ![Panneau sombre de la file d’attente avec le titre en cours et les prochains morceaux](docs/apercus/file-sombre.png) | ![Panneau clair de la file d’attente avec les sections À suivre et Ensuite](docs/apercus/file-claire.png) |

*Rendus du composant de la version candidate avec des données de démonstration.*

</details>

La connexion demande un **Client ID** issu de votre propre inscription sur le portail développeur Spotify. La lecture locale nécessite **Spotify Premium**. Les paroles, les visualisations MilkDrop et les autres fonctions dépendent des services disponibles et des droits du compte.

> Diffusion à revoir. Les usages de ce client restent à clarifier avec Spotify. La version du code peut différer des installateurs publiés. Vérifiez la signature de l’éditeur avant installation. [Sécurité](SECURITY.md) · [Données personnelles](PRIVACY.md)

RustIfy est dérivé de [Spotifast 0.19.0](https://github.com/crmne/spotifast/releases/tag/v0.19.0) de Carmine Paolino. Il utilise Rust, egui, [fastframe](https://github.com/crmne/fastframe) et librespot. Le projet n’est pas affilié à Spotify.

## Version candidate 1.0.0

La file d’attente repère le titre actif et indique combien de morceaux arrivent dans chaque section. Le lecteur prépare la liste des titres à enregistrer uniquement sur demande. L’export en playlist conserve les titres et épisodes Spotify dans leur ordre de lecture, sans envoyer les noms des fichiers locaux.

Sous Windows, un chemin de profil très long pouvait empêcher l’enregistrement de la copie chiffrée des identifiants ou de la déconnexion. Ces écritures prennent désormais en charge les chemins longs.

La version 1.0.0 est publiée. La lecture et les changements d’appareil restent à vérifier en conditions réelles. Le projet ne dispose pas d’une autorisation écrite de Spotify. Consultez la [politique développeur](https://developer.spotify.com/policy) avant toute utilisation.

## Première connexion et données locales

1. Créez votre propre inscription depuis le [tableau de bord Spotify](https://developer.spotify.com/dashboard) avec l’adresse de retour exacte `http://127.0.0.1:8989/login`.
2. Copiez uniquement le **Client ID** public dans RustIfy. Ne collez jamais de secret client ou de mot de passe. Le contrôle de format ne peut pas distinguer deux valeurs au même format.
3. Vérifiez les autorisations demandées dans le navigateur. La lecture locale exige Spotify Premium. L’accès aux fonctions dépend du compte, des services disponibles et de leurs conditions.

Dans **Paramètres → Confidentialité**, les paroles via **LRCLIB** sont désactivées par défaut, y compris après migration d’un profil ancien. En activant cette option, vous autorisez l’envoi à LRCLIB du titre, de l’artiste, de l’album et de la durée si les paroles manquent, y compris pour un fichier local. Retirer cette autorisation annule les recherches LRCLIB en attente et les tentatives suivantes. Cette action ne rappelle pas les données déjà transmises. Les paroles intégrées aux fichiers et les réponses de Spotify restent utilisables.

Pour effacer les données du lecteur sur ce PC, fermez les autres clients qui partagent le profil Spotifast, arrêtez la lecture et terminez les modifications. Depuis l’écran de connexion ou **Paramètres → Confidentialité**, choisissez **Effacer le profil local…**, puis **Confirmer et quitter**. Cette opération retire les autorisations locales Spotify, Soloist et proxy, les réglages, l’historique, la session et les caches du lecteur. En cas d’erreur, vérifiez l’accès au coffre et les permissions, puis réessayez.

Les morceaux sur disque, les thèmes, les visualisations personnalisées, les journaux de diagnostic, les marqueurs de révocation et les données de votre compte Spotify restent en place. Pour retirer l’accès côté Spotify, utilisez aussi la gestion des applications de votre compte.

## Rechercher dans une catégorie

Utilisez les filtres pour afficher uniquement les titres, artistes, albums, playlists, podcasts ou épisodes. Si la catégorie choisie est vide, **Tout** réaffiche les autres résultats sans ressaisir la recherche. Les titres indisponibles peuvent laisser des emplacements vides dans la première réponse. Quand le service indique une suite, RustIfy peut alors demander la page suivante.

Les grandes listes chargées en mémoire conservent leur ordre. Le lecteur prépare les lignes visibles et leurs voisines pour la navigation au clavier. Les [mesures de copies en mémoire](docs/recherche-0.19.6.md) précisent la portée de cette optimisation.

## Fenêtre et démarrage sous Windows

Les thèmes intégrés clair et sombre utilisent la palette commune de la suite. La barre de titre native suit ces couleurs sur les versions compatibles de Windows. Le logo vert, les pochettes, les visualisations et vos thèmes personnalisés sont conservés.

Dans **Paramètres**, recherchez « Windows » ou « zone de notification ». Les deux choix sont indépendants.

- **Fermer dans la zone de notification** garde la lecture active après la fermeture. Le menu de l’icône près de l’horloge permet de rouvrir le lecteur ou de le quitter avec **Quitter**.
- **Démarrer avec Windows** propose un démarrage avec la fenêtre ou dans la zone de notification. Pour démarrer sans fenêtre, activez aussi la fermeture dans la zone de notification. Si l’icône est indisponible, la fenêtre reste accessible.

## Mises à jour

Dans **Paramètres → Mises à jour → Mettre à jour**, la recherche manuelle interroge les [versions de RustIfy](https://github.com/devnsanchez/RustIfy/releases). La recherche automatique est activée par défaut. Elle s’effectue au démarrage puis toutes les six heures, y compris si le lecteur reste près de l’horloge. Elle attend une connexion utilisable sur un réseau non limité. Une notification dans le lecteur signale une nouvelle version. L’offre reste accessible dans le menu et l’infobulle de l’icône. Si RustIfy est à jour, la recherche automatique reste silencieuse.

Le lecteur recherche une version stable au format `vX.Y.Z`, son paquet `RustIfy-vX.Y.Z-x86_64-pc-windows-msvc.msi` et le fichier `checksums.txt`. Il propose de télécharger une version disponible sur demande. L’assistant RustPilot compatible, lorsqu’il est installé, assure ses propres vérifications et demande confirmation. Sinon, le lecteur renvoie vers la page GitHub de la version.

Le bouton **Installer et relancer** ouvre en priorité l’assistant livré avec RustApps. Une fois la mise à jour confirmée, le lecteur quitte normalement si la lecture est arrêtée et qu’aucune modification de playlist n’est en cours. L’assistant contrôle le MSI puis relance la version installée.

La branche principale produit le MSI x64, les empreintes et la notice de confidentialité à chaque nouvelle version. Le kit de redistributions associe la DLL projectM, les sources LGPL et MPL et les notices à une version exacte des dépendances. Une modification du graphe, du manifeste Cargo hors version ou du kit bloque la publication jusqu’à une nouvelle vérification. La compilation du lecteur utilise les sources du commit courant. Chaque utilisateur fournit sa propre inscription Spotify. Le client indépendant n’inclut aucune clé ni composant Soloist.

## Compiler sous Windows

Utiliser un chemin court, PowerShell 7, Git, Python 3.11 ou plus récent, Rust stable MSVC x64 compatible avec le fichier Cargo.toml, Visual Studio Build Tools avec MSVC x64, le SDK Windows, CMake et Ninja. La compilation de la DLL utilise les sources de [projectM](https://github.com/projectM-visualizer/projectm) et de projectm-eval aux révisions fixées par les scripts.

Préparer les dépendances avant la phase hors ligne. Dans une copie Git du dépôt, exécuter les commandes suivantes.

```powershell
$env:CARGO_HOME = Join-Path $env:LOCALAPPDATA 'RustIfy\cargo'
cargo fetch --locked --target x86_64-pc-windows-msvc
git clone --no-checkout https://github.com/projectM-visualizer/projectm.git target/projectm-src
git -C target/projectm-src checkout --detach ffb109857b9d31d71eef7df44f6e34b5a788e556
git -C target/projectm-src submodule update --init --recursive
cargo fmt --all -- --check
pwsh -NoProfile -File .\tools\Build-RustIfy.ps1 -ProjectMCheckout target/projectm-src
```

Le script vérifie les sources et les ressources, compile les composants et indique le dossier de sortie dans `target`. Garder `RustIfy.exe` et `projectM-4.dll` ensemble. La compilation ne lance ni le lecteur ni un installateur.

## Profil et licences

Le programme reprend le profil historique de Spotifast du même utilisateur Windows et les autorisations du coffre système. Les deux clients partagent le verrou d’instance. Les données du profil, les inscriptions personnelles et les clés d’accès doivent rester sur le poste. Pour la configuration, consulter le [guide du projet d’origine](https://spotifast.rocks/getting-started/).

La [licence MIT d’origine](LICENSE) reste applicable au code du client. Les composants tiers conservent leurs licences respectives. Voir les [icônes](assets/icons/LICENSE.txt), les [polices](assets/fonts), les [sources PowerVR](native/pvr/powervr/LICENSE.md) et la licence LGPL de projectM. La présence du code ne confère aucun droit sur la musique, les contenus ou les marques des services tiers.

Les tests Cast publiés utilisent des données de test pré-signées. Les tests nécessitant une clé privée de test ont été retirés de cette copie publique. Le code de lecture reste identique.
