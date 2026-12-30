# <img src="packaging/icons/RustIfy.png" width="40" height="40" alt="" align="absmiddle"> RustIfy

[Français](README.md) · [Official site](https://devnsanchez.github.io/RustApps/en/#RustIfy) · [Discussions](https://github.com/devnsanchez/RustApps/discussions) · [Report a bug](https://github.com/devnsanchez/RustIfy/issues/new?template=bug.md) · [Contribute](CONTRIBUTING.md)

RustIfy is an independent Spotify player for Windows x64. It displays playlists, a playback queue and a device selector for Spotify Connect.

> **Compatibility and distribution review.** The scope of permitted use and distribution is under review with respect to Spotify’s terms. RustIfy is independent of Spotify. Published installers may differ from the source shown here.

![Player mock-up with a fictional library, current track and queue.](docs/apercus/file-attente.png)

## Read the playback order

In the mock-up, **À suivre** (Up next) lists the three tracks queued after *Courants du nord*. **Ensuite** (After that) shows where the playlist continues.

Compare the queue in [dark mode](docs/apercus/file-sombre.png) and [light mode](docs/apercus/file-claire.png). Both use sample data.

## Requirements and limits

Sign-in requires your own registered Spotify Client ID. Local playback requires Spotify Premium. Availability depends on the account and service terms. The lyrics integration is optional and can send track metadata to LRCLIB. RustIfy is derived from [Spotifast](https://github.com/crmne/spotifast/releases/tag/v0.19.0).

## Give feedback without installing

In the [sample queue](docs/apercus/file-attente.png), how can you tell a queued track from the next playlist track? [Share your answer in RustApps Discussions](https://github.com/devnsanchez/RustApps/discussions) and mention **RustIfy**. English and French are both welcome.

For a code change, see the [build instructions in French](README.md#compiler-sous-windows) and the [contribution guide](CONTRIBUTING.md).

[Privacy](PRIVACY.md) · [Report a security issue privately](SECURITY.md) · [License](LICENSE)
