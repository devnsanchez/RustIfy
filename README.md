# RustIfy

![Icône verte de RustIfy](packaging/icons/RustIfy.png)

RustIfy est un client de bureau indépendant pour Windows x64, dérivé de [Spotifast 0.19.0](https://github.com/crmne/spotifast/releases/tag/v0.19.0) de Carmine Paolino. Il utilise Rust, egui, [fastframe](https://github.com/crmne/fastframe) et librespot. Le projet n’est pas affilié à Spotify.

L’accueil réunit la recherche, la bibliothèque et les lectures récentes. Le lecteur prend en charge les playlists, la file d’attente, Spotify Connect, les paroles et les visualisations MilkDrop. Certaines fonctions dépendent de la disponibilité des services et des droits du compte.

## Mises à jour

Dans **Paramètres → Mises à jour → Mettre à jour**, la recherche manuelle interroge les [versions de RustIfy](https://github.com/devnsanchez/RustIfy/releases). La recherche quotidienne est facultative et reste silencieuse si aucune version plus récente n’est disponible. Elle ne s’appuie pas sur les versions de Spotifast.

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
