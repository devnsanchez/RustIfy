# Lecture des textures PVR dans RustIfy

Le 28 décembre 2026, RustIfy a remplacé le lecteur PVR du dossier
« vendor/stb_image » de [projectM](https://github.com/crmne/projectm/tree/ffb109857b9d31d71eef7df44f6e34b5a788e556).
Les deux fichiers modifiés, CMakeLists.txt et stb_image.h, portent une mention datée.
La copie destinée à la compilation et au kit exclut les trois anciens fichiers
stbi_pvr_c.h, stbi_pvr.h et pvr_helper.h.

## Provenance

Le dossier powervr contient le [décodeur](https://github.com/powervr-graphics/Native_SDK/blob/eadb2b7a7a5fc2432ead5ee64c6155e11764370c/framework/PVRCore/texture/PVRTDecompress.cpp),
son [en-tête](https://github.com/powervr-graphics/Native_SDK/blob/eadb2b7a7a5fc2432ead5ee64c6155e11764370c/framework/PVRCore/texture/PVRTDecompress.h)
et la [licence MIT d’Imagination Technologies](https://github.com/powervr-graphics/Native_SDK/blob/eadb2b7a7a5fc2432ead5ee64c6155e11764370c/LICENSE.md).
Les trois fichiers sont fournis sans modification. Les empreintes SHA-256 et les
identifiants des objets Git figurent dans [PROVENANCE.json](PROVENANCE.json).
Conserver la licence complète [powervr/LICENSE.md](powervr/LICENSE.md)
dans les sources et dans les notices de la distribution binaire.

Les nouveaux fichiers rustify_pvr, le script et les tests suivent la licence MIT
de RustIfy. L’adaptateur utilise les champs HeaderV2 et les identifiants OpenGL
du [format documenté par Imagination](https://github.com/powervr-graphics/Native_SDK/blob/eadb2b7a7a5fc2432ead5ee64c6155e11764370c/framework/PVRCore/textureio/FileDefinesPVR.h).
Il conserve les points d’entrée de la bibliothèque pour les fichiers, la mémoire
et les fonctions de rappel, ainsi que la lecture du premier niveau de texture.

Les formats RGBA 4444, RGBA 5551 et RGB 565 conservent leurs deux octets par
pixel. RGBA 8888, RGB 888, I8 et AI88 conservent aussi leurs octets bruts.
Les textures PVRTC1 à 2 ou 4 bits par pixel sont décodées en RGBA par le SDK
officiel. Les dimensions doivent être des puissances de deux pour PVRTC1.
Les petites textures utilisent la taille minimale de bloc prévue par le SDK.
Un flux tronqué ou de taille incohérente est refusé.

## Vérification hors ligne

Utiliser une copie de travail de libprojectM, sans métadonnées Git ni liens
vers un cache Cargo. Le script contrôle les empreintes des fichiers concernés
et accepte une copie qui omet déjà les trois anciens fichiers. Il peut être
réappliqué à l’identique. Depuis la racine de RustIfy, avec un shell MSVC x64
disposant de CMake et Ninja, exécuter les commandes suivantes. Remplacer la
valeur de « copy » par celle de la copie de travail.

~~~powershell
$copy = (Resolve-Path 'target/pvr-work/libprojectM').Path
python -B native/pvr/apply.py $copy
cmake -S native/pvr -B target/pvr-work/test -G Ninja "-DPROJECTM_COPY=$copy" -DCMAKE_BUILD_TYPE=Release
cmake --build target/pvr-work/test --parallel 1
ctest --test-dir target/pvr-work/test --output-on-failure
~~~

Ces tests utilisent exclusivement des données synthétiques. Ils couvrent les sept
formats bruts, les deux modes compressés, les conversions en un à quatre canaux,
les interfaces d’entrée et le rejet des données invalides. La référence pour le
décodage PVRTC est l’API officielle, complétée par des images rouges uniformes
dont les valeurs RGBA sont connues.
