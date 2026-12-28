"""Collect RustIfy's Windows MPL sources or verify them offline (Python 3.11+).

Collection needs the frozen Cargo metadata, the matching JSON build log and
local crates.io cache. Verification needs only the supplied files and Cargo.lock.
No archive member is extracted to disk. No Cargo or Git subprocess is invoked.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import tarfile
import tomllib


TARGET = "x86_64-pc-windows-msvc"
REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"
MPL = "MPL-2.0"
ALTERNATIVE = "LGPL-3.0-or-later OR MPL-2.0"
# Cargo.lock does not carry SPDX expressions. Pin the reviewed set independently
# so replacing an archive together with a lock or inventory cannot clear review.
PINS = {
    "option-ext": ("0.2.0", "04744f49eae99ab78e0d5c0b603ab218f515ea8cfe5a456d7629ad883a3b6e7d"),
    "priority-queue": ("2.7.0", "93980406f12d9f8140ed5abe7155acb10bb1e69ea55c88960b9c2f117445ef96"),
    "symphonia": ("0.5.5", "5773a4c030a19d9bfaa090f49746ff35c75dfddfa700df7a5939d5e076a57039"),
    "symphonia-bundle-flac": ("0.5.5", "c91565e180aea25d9b80a910c546802526ffd0072d0b8974e3ebe59b686c9976"),
    "symphonia-bundle-mp3": ("0.5.5", "4872dd6bb56bf5eac799e3e957aa1981086c3e613b27e0ac23b176054f7c57ed"),
    "symphonia-codec-vorbis": ("0.5.5", "f025837c309cd69ffef572750b4a2257b59552c5399a5e49707cc5b1b85d1c73"),
    "symphonia-core": ("0.5.5", "ea00cc4f79b7f6bb7ff87eddc065a1066f3a43fe1875979056672c9ef948c2af"),
    "symphonia-format-ogg": ("0.5.5", "2b4955c67c1ed3aa8ae8428d04ca8397fbef6a19b2b051e73b5da8b1435639cb"),
    "symphonia-metadata": ("0.5.5", "36306ff42b9ffe6e5afc99d49e121e0bd62fe79b9db7b9681d48e29fa19e6b16"),
    "symphonia-utils-xiph": ("0.5.5", "ee27c85ab799a338446b68eec77abf42e1a6f1bb490656e121c6e27bfbab9f16"),
}
ARCHIVES = {name: f"sources/{name}-{version}.crate" for name, (version, _) in PINS.items()}
DOCUMENTS = frozenset({"README.txt", "inventory.json", "MPL-2.0.txt"})
FILES = DOCUMENTS.union(ARCHIVES.values())
# SHA256SUMS for all 153 original files in the ten checked archives, with
# POSIX paths relative to Sources/MPL sorted lexically, LF after each line.
SOURCES_SHA256 = "5dd3ba5cfee1aa6073fa1e32d3173efedb6cd562f92ff2fe9baef746a64427f5"


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _plain(path):
    flags = getattr(path.lstat(), "st_file_attributes", 0)
    _require(not path.is_symlink() and not flags & stat.FILE_ATTRIBUTE_REPARSE_POINT,
             "Lien ou point de réanalyse interdit")


def _read(path):
    _plain(path)
    _require(path.is_file() and 0 < path.stat().st_size <= 4 * 1024**2, "Fichier source invalide")
    return path.read_bytes()


def _license(name):
    return ALTERNATIVE if name == "priority-queue" else MPL


def _locked(lock_bytes):
    lock = lock_bytes.replace(b"\r\n", b"\n")
    entries = tomllib.loads(lock.decode("utf-8"))["package"]
    roots = [p for p in entries if p["name"] == "rustify" and "source" not in p]
    _require(len(roots) == 1, "Cargo.lock d’un autre projet")
    direct = {dep.split()[0] for dep in roots[0].get("dependencies", [])}
    for name, (version, digest) in PINS.items():
        hits = [p for p in entries if p["name"] == name]
        _require(len(hits) == 1 and hits[0]["version"] == version
                 and hits[0].get("source") == REGISTRY and hits[0].get("checksum") == digest,
                 f"Vérifier la révision de {name} dans Cargo.lock")
    return _sha(lock), direct


def _unpack(data, name):
    version, digest = PINS[name]
    _require(_sha(data) == digest, f"Empreinte de l’archive {name} différente du verrou")
    stem = f"{name}-{version}"
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            parts = member.name.split("/")
            _require(member.isreg() and len(parts) > 1 and parts[0] == stem
                     and all(re.fullmatch(r"[a-zA-Z0-9._+-]+", p) and not p.endswith(".")
                             for p in parts), "Membre d’archive invalide")
            rel = "/".join(parts[1:])
            _require(rel not in files, "Membre d’archive dupliqué")
            files[rel] = archive.extractfile(member).read()
    return files


def _compare_cache(folder, files):
    _plain(folder)
    seen = set()
    for path in folder.rglob("*"):
        _plain(path)
        if path.is_dir() or path == folder / ".cargo-ok":
            continue
        rel = path.relative_to(folder).as_posix()
        _require(rel in files and _read(path) == files[rel], "Source du cache modifiée ou ajoutée")
        seen.add(rel)
    _require(seen == files.keys(), "Source du cache absente")


def _inventory(payload, lock_bytes, cache=None, *, expanded=False):
    lock_hash, direct = _locked(lock_bytes)
    if expanded:
        _require(len(payload) == 153 and all(re.fullmatch(r"[a-zA-Z0-9._+/-]+", k) for k in payload),
                 "Nombre ou nom de fichiers sources inattendu")
        sums = "".join(f"{_sha(payload[p])}  {p}\n" for p in sorted(payload))
        _require(_sha(sums.encode()) == SOURCES_SHA256,
                 "Les chemins ou les octets diffèrent des archives MPL vérifiées")
    packages = []
    for name, (version, digest) in PINS.items():
        if expanded:
            path = f"{name}-{version}"
            prefix = path + "/"
            files = {k[len(prefix):]: data for k, data in payload.items() if k.startswith(prefix)}
        else:
            path = ARCHIVES[name]
            files = _unpack(payload[path], name)
        if cache is not None:
            _compare_cache(cache[name], files)
        manifest = tomllib.loads(files["Cargo.toml"].decode())["package"]
        _require((manifest["name"], manifest["version"], manifest["license"])
                 == (name, version, _license(name)), "Manifeste archivé inattendu")
        vcs = json.loads(files[".cargo_vcs_info.json"])
        revision, subdir = vcs["git"]["sha1"], vcs["path_in_vcs"]
        repo = manifest["repository"].removesuffix(".git")
        _require(re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", repo)
                 and re.fullmatch(r"[0-9a-f]{40}", revision)
                 and not vcs["git"].get("dirty") and subdir in ("", name),
                 "Référence de publication non exploitable")
        if name == "priority-queue":
            license_text = files["MPL-2.0.txt"]
        packages.append(dict(
            name=name, version=version, license=_license(name), selected_license=MPL, scope="target",
            direct=name in direct, mpl_role="alternative" if name == "priority-queue" else "sole",
            path=path,
            source_url=f"https://static.crates.io/crates/{name}/{name}-{version}.crate",
            revision=revision, revision_url=f"{repo}/tree/{revision}" + ("/" + subdir if subdir else ""),
            files=[dict(path=k, sha256=_sha(v), size=len(v)) for k, v in sorted(files.items())],
        ))
        if expanded:
            packages[-1].update(archive_sha256=digest, size=sum(map(len, files.values())))
        else:
            packages[-1].update(sha256=digest, size=len(payload[path]))
    info = dict(target=TARGET, cargo_lock_sha256_lf=lock_hash,
                mpl_sha256=_sha(license_text), packages=packages)
    if expanded:
        info["sources_sha256"] = SOURCES_SHA256
    return info, license_text


def _documents(info, license_text):
    expanded = "sources_sha256" in info
    lines = [
        "RustIfy pour Windows x64 — Sources sous Mozilla Public License 2.0", "",
    ]
    if expanded:
        lines += [
            "Chaque dossier nom-version contient les sources modifiables d’une bibliothèque.",
            "Les 153 fichiers sont identiques au contenu des dix archives Cargo d’origine.",
            "Dans inventory.json, archive_sha256 identifie l’archive complète de crates.io.",
            "Le champ sources_sha256 identifie la liste triée des fichiers de ces dix dossiers.",
            "Chaque ligne de cette liste contient l’empreinte SHA-256 en minuscules, deux espaces,",
            "le chemin relatif à ce dossier MPL avec des barres obliques et un saut de ligne LF.",
        ]
    else:
        lines += [
            "Le dossier sources contient les archives Cargo d’origine. Ce sont des fichiers tar",
            "compressés avec gzip. Ils contiennent les sources modifiables des bibliothèques.",
        ]
    lines += [
        "Le fichier MPL-2.0.txt reproduit le texte fourni dans l’archive priority-queue.",
        "Cette bibliothèque offre le choix entre la MPL 2.0 et la LGPL 3.0 ou ultérieure.",
        "Pour cette distribution de RustIfy, la licence choisie pour priority-queue est la MPL 2.0.",
        "",
        "La préparation compare chaque archive à Cargo.lock, puis ses fichiers aux sources",
        "du cache de compilation. Les révisions Git sont celles déclarées dans les archives.",
        "Les liens ci-dessous permettent de retrouver les archives et leurs révisions.",
        "inventory.json indique les empreintes SHA-256 des fichiers de chaque bibliothèque,",
        "avec des chemins relatifs à la racine du paquet. Pour contrôler un fichier sous",
        "PowerShell, utiliser Get-FileHash -Algorithm SHA256 suivi de son chemin.",
        "",
    ]
    for p in info["packages"]:
        entry = p["path"] + "/" if expanded else f"{p['sha256']}  {p['path']}"
        lines += [f"{p['name']} {p['version']} — {p['license']}", entry,
                  p["source_url"], p["revision_url"], ""]
    return {"README.txt": "\n".join(lines).encode(), "MPL-2.0.txt": license_text,
            "inventory.json": (json.dumps(info, indent=2, ensure_ascii=False) + "\n").encode()}


def validate_payload(files, lock_bytes):
    """Validate all 13 files (relative POSIX names mapped to bytes) with no cache."""
    _require(set(files) == FILES, "Contenu du dossier MPL incomplet ou inattendu")
    info, license_text = _inventory(files, lock_bytes)
    for name, expected in _documents(info, license_text).items():
        _require(files[name] == expected, f"Document MPL différent des archives ({name})")
    return info


def expanded_payload(archives, lock_bytes):
    """Return 156 ZIP entries relative to Sources/MPL, with no nested archives."""
    validate_payload(archives, lock_bytes)
    files = {}
    for name, (version, _) in PINS.items():
        for path, data in _unpack(archives[ARCHIVES[name]], name).items():
            files[f"{name}-{version}/{path}"] = data
    info, license_text = _inventory(files, lock_bytes, expanded=True)
    files.update(_documents(info, license_text))
    return files


def validate_expanded(files, lock_bytes):
    """Verify expanded sources and regenerated notices from the supplied bytes alone."""
    _require(DOCUMENTS.issubset(files), "Documentation MPL incomplète")
    sources = {k: v for k, v in files.items() if k not in DOCUMENTS}
    info, license_text = _inventory(sources, lock_bytes, expanded=True)
    for name, expected in _documents(info, license_text).items():
        _require(files[name] == expected, f"Document MPL différent des sources ({name})")
    return info


def validate(dest, lock_path):
    """Read the standalone MPL bundle from a directory and verify Cargo.lock."""
    root = Path(dest)
    _plain(root)
    files = {}
    for path in root.rglob("*"):
        _plain(path)
        rel = path.relative_to(root).as_posix()
        if path.is_dir():
            _require(rel == "sources", "Dossier MPL inattendu")
        else:
            _require(rel in FILES, "Fichier MPL inattendu")
            files[rel] = _read(path)
    return validate_payload(files, _read(Path(lock_path)))


def _compiled(meta, artifacts_path, lock_bytes):
    """Require the actual Windows build, including any transitive MPL alternatives."""
    packages = {p["id"]: p for p in meta["packages"]}
    root = meta["resolve"]["root"]
    _require(packages[root]["name"] == "rustify", "Métadonnées d’un autre projet")
    locked = tomllib.loads(lock_bytes.decode("utf-8"))["package"]
    def identity(p):
        return p["name"], p["version"], p.get("source")
    _require({identity(p) for p in packages.values()} <= {identity(p) for p in locked},
             "Métadonnées Cargo et verrou de versions différentes")
    selected = {}
    done = exe = False
    with Path(artifacts_path).open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            _require(not done, "Journal de compilation concaténé")
            msg = json.loads(line)
            if msg["reason"] == "build-finished":
                _require(msg["success"] is True, "Compilation en échec")
                done = True
            if msg["reason"] != "compiler-artifact":
                continue
            key = msg["package_id"]
            _require(key in packages and not msg["profile"]["test"], "Artefact Cargo inattendu")
            p = packages[key]
            target = msg["target"]
            prefix = f"/{TARGET}/release/"
            if key == root and "bin" in target["kind"]:
                exe = target["name"] == "RustIfy" and str(msg.get("executable")).replace(
                    "\\", "/").endswith(prefix + "RustIfy.exe")
            if not re.search(r"\bMPL-\d", p.get("license") or ""):
                continue
            name = p["name"]
            _require(name in PINS and PINS[name][0] == p["version"] and p["source"] == REGISTRY
                     and p["license"] == _license(name), "Nouveau composant MPL à examiner")
            if "custom-build" in target["kind"]:
                continue
            _require("lib" in target["kind"] and Path(msg["manifest_path"]) == Path(p["manifest_path"])
                     and any(t["src_path"] == target["src_path"] for t in p["targets"])
                     and any(prefix in f.replace("\\", "/") and f.endswith(".rlib") for f in msg["filenames"]),
                     "Artefact MPL hors de la cible attendue")
            selected[name] = Path(p["manifest_path"]).parent
    _require(done and exe and selected.keys() == PINS.keys(), "Compilation Windows ou inventaire MPL incomplet")
    return selected


def collect(metadata_path, artifacts_path, dest):
    """Generate an empty destination's 13 files from the local cache and return the inventory."""
    dest = Path(dest)
    if dest.exists() or dest.is_symlink():
        _plain(dest)
        _require(dest.is_dir() and not any(dest.iterdir()), "Dossier de sortie vide requis")
    meta = json.loads(Path(metadata_path).read_text(encoding="utf-8-sig"))
    lock_path = Path(meta["workspace_root"]) / "Cargo.lock"
    lock_bytes = _read(lock_path)
    cache = _compiled(meta, artifacts_path, lock_bytes)
    payload = {}
    for name, folder in cache.items():
        _require(folder.parents[1].name == "src" and folder.parents[2].name == "registry"
                 and folder.name == f"{name}-{PINS[name][0]}", "Disposition de cache Cargo inattendue")
        path = folder.parents[2] / "cache" / folder.parent.name / (folder.name + ".crate")
        payload[ARCHIVES[name]] = _read(path)
    info, license_text = _inventory(payload, lock_bytes, cache)
    payload.update(_documents(info, license_text))
    (dest / "sources").mkdir(parents=True)
    for rel, data in payload.items():
        with (dest / rel).open("xb") as file:
            file.write(data)
    return validate(dest, lock_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--lock", required=True, type=Path)
    args = parser.parse_args()
    try:
        inventory = validate(args.directory, args.lock)
        print(f"{len(inventory['packages'])} archives MPL vérifiées.")
    except (OSError, KeyError, ValueError, tarfile.TarError):
        parser.exit(1, "Contrôle MPL interrompu. Vérifier les sources et le verrou Cargo.\n")
