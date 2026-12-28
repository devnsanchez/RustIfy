"""Recreate the reviewed sources from exact Git blobs and the local crate archive."""
import argparse
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import tarfile
import tomllib

from check_distribution import ROOT, sha, require

APP = "24116f48234c425e5e3a0a01bde705b9bd3c36ef"
CANDIDATE = "685e4e479a0f246fcc6f2f00ca7956031598a431e5f5c9b0ad5bcbf271227e3b"
PM_SYS = "93852ff7299e5a63ed1315437593fc70915c0863"
PM = "ffb109857b9d31d71eef7df44f6e34b5a788e556"
EVAL = "7cefc94eb2583c5106e022850cfba70d76391015"
QUEUE = "93980406f12d9f8140ed5abe7155acb10bb1e69ea55c88960b9c2f117445ef96"
LIB = "projectm-sys/libprojectM"
EVAL_DIR = "vendor/projectm-eval"
TARGET = "x86_64-pc-windows-msvc"
PROOF = ROOT / "target/distribution"
SOURCE_DIRS = ["Cargo.toml", "Cargo.lock", "LICENSE", ".cargo", "build.rs", "src",
               "assets", "packaging", "examples", "tests", "contrib/omarchy"]


def git(repo, *args, data=b""):
    return subprocess.run(["git", "--no-lazy-fetch", "--no-replace-objects", "-C", repo, *args], input=data,
                          stdout=subprocess.PIPE, check=True).stdout


def write_file(folder, name, data):
    parts = PurePosixPath(name).parts
    require(parts and not name.startswith("/") and ".." not in parts
            and not any("\\" in p or ":" in p or p.lower() == ".git" for p in parts),
            "chemin de source incorrect")
    path = folder.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as file:
        file.write(data)


def export(repo, revision, dest, links, include=(), exclude=()):
    entries = git(repo, "ls-tree", "-rz", revision, "--", *include).split(b"\0")
    blobs, submodules = [], {}
    for entry in filter(None, entries):
        attr, name = entry.decode().split("\t", 1)
        if name in exclude:
            continue
        mode, kind, oid = attr.split()
        if kind == "commit":
            submodules[name] = oid
        else:
            require(mode in ("100644", "100755") and kind == "blob", "entrée Git inattendue")
            blobs.append((name, oid))
    require(blobs and submodules == links, "révisions des sous-modules différentes")
    batch = "".join(oid + "\n" for _, oid in blobs).encode()
    stream = io.BytesIO(git(repo, "cat-file", "--batch", data=batch))
    for name, oid in blobs:
        actual, kind, length = stream.readline().decode().split()
        require(actual == oid and kind == "blob", "objet source absent")
        data = stream.read(int(length))
        require(stream.read(1) == b"\n", "objet tronqué")
        write_file(dest, name, data)


def local_overrides(app):
    manifest = app / "Cargo.toml"
    before = manifest.read_text(encoding="utf-8")
    original = 'projectm-sys = { git = "https://github.com/crmne/projectm-rs", rev = "' + PM_SYS + '" }'
    require(before.count(original) == 1, "révision de projectm-sys inattendue")
    new = ('projectm-sys = { path = "../projectm-rs/projectm-sys" }\n'
           'priority-queue = { path = "../priority-queue" }')
    manifest.write_text(before.replace(original, new), encoding="utf-8", newline="\n")
    lock = app / "Cargo.lock"
    raw = lock.read_text(encoding="utf-8")
    expected = tomllib.loads(raw)
    replacements = set()
    for package in expected["package"]:
        if package["name"] == "projectm-sys":
            require(package.pop("source").endswith("#" + PM_SYS), "version projectm-sys incorrecte")
        elif package["name"] == "priority-queue":
            require(package.pop("checksum") == QUEUE and package.pop("source").startswith("registry+"),
                    "archive priority-queue différente")
        else:
            continue
        replacements.add(package["name"])
    require(replacements == {"priority-queue", "projectm-sys"}, "paquets locaux manquants")
    blocks = raw.split("[[package]]")
    for idx, part in enumerate(blocks):
        if any(part.startswith(f'\nname = "{p}"\n') for p in replacements):
            blocks[idx] = re.sub(r"^(?:source|checksum) = .*\n", "", part, flags=re.MULTILINE)
    modified = "[[package]]".join(blocks)
    require(tomllib.loads(modified) == expected, "graphe Cargo modifié")
    lock.write_text(modified, encoding="utf-8", newline="\n")


def prepare(kit):
    require(not kit.exists() and kit.resolve().is_relative_to((ROOT / "target").resolve()),
            "nouveau dossier sous target requis")
    metadata = json.loads((PROOF / "metadata.json").read_text(encoding="utf-8-sig"))
    packages = {p["name"]: p for p in metadata["packages"]}
    pm = Path(packages["projectm-sys"]["manifest_path"]).parent.parent
    queue = Path(packages["priority-queue"]["manifest_path"]).parent
    crate = queue.parents[2] / "cache" / queue.parent.name / (queue.name + ".crate")
    data = crate.read_bytes()
    require(sha(data) == QUEUE, "archive de priority-queue non conforme")
    kit.mkdir(parents=True)
    export(ROOT, APP, kit / "app", {}, SOURCE_DIRS)
    export(pm, PM_SYS, kit / "projectm-rs", {LIB: PM})
    export(pm / LIB, PM, kit / "projectm-rs" / LIB, {EVAL_DIR: EVAL})
    export(pm / LIB / EVAL_DIR, EVAL, kit / "projectm-rs" / LIB / EVAL_DIR, {})
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            require(member.isfile() and member.name.startswith("priority-queue-2.7.0/"),
                    "membre priority-queue inattendu")
            write_file(kit / "priority-queue", member.name.split("/", 1)[1],
                       archive.extractfile(member).read())
    for name in ("Cargo.toml", "Cargo.lock"):
        shutil.copyfile(kit / "app" / name, kit / (name + ".original"))
    local_overrides(kit / "app")
    shutil.copyfile(ROOT / "tools/Rebuild-RustIfy.ps1", kit / "Rebuild-RustIfy.ps1")


def collect(folder):
    import review_mpl
    import review_native
    require(folder.is_dir() and not (folder / "mpl").exists() and not (folder / "native").exists(),
            "dossiers de preuves déjà présents ou racine absente")
    for subdir, collector in (("mpl", review_mpl), ("native", review_native)):
        dest = folder / subdir
        dest.mkdir()
        report = collector.collect(PROOF / "metadata.json", PROOF / "artifacts.jsonl", dest)
        digest = report["candidate_sha256"] if subdir == "mpl" else report["binary"]["sha256"]
        require(digest == CANDIDATE, "candidat différent")
    print("Inventaire MPL et rapport natif établis. Diffusion non validée.")


PROBES = {"native": b"RUSTIFY-LINK-CXX-24116f4", "bindings": b"RUSTIFY-LINK-SYS-24116f4",
          "queue": b"RUSTIFY-LINK-QUEUE-24116f4"}


def probe_changes():
    """Only for a private test tree. The pristine source kit is never instrumented."""
    pm = "projectm-rs/projectm-sys/"
    entry = b"projectm_handle projectm_create()\n{"
    native = (entry + b'\n    static const volatile char marker[] = "' + PROBES["native"] +
              b'";\n    volatile int offset = 0;\n    (void)marker[offset];')
    bindings = b'include!(concat!(env!("OUT_DIR"), "/bindings.rs"));'
    wrapper = (bindings + b'\nextern "C" { #[link_name="projectm_create"] fn c_create() -> projectm_handle; }\n'
               b'pub unsafe fn projectm_create() -> projectm_handle {\n'
               b'    std::hint::black_box(b"' + PROBES["bindings"] + b'");\n    c_create()\n}\n')
    queue = b"pub fn new() -> Self {"
    return {
        pm + "libprojectM/src/libprojectM/ProjectMCWrapper.cpp": (entry, native),
        pm + "src/lib.rs": (bindings, wrapper),
        pm + "build_bindgen.rs": (b"bindgen::Builder::default()",
                                 b'bindgen::Builder::default().blocklist_function("^projectm_create$")'),
        "priority-queue/src/priority_queue/mod.rs": (
            queue, queue + b'\n        core::hint::black_box(b"' + PROBES["queue"] + b'");'),
    }


def snapshot(path):
    files = {}
    for p in path.rglob("*"):
        require(not p.is_symlink() and not getattr(p.lstat(), "st_file_attributes", 0) & 0x400,
                "lien interdit dans les sources")
        if p.is_file():
            files[p.relative_to(path).as_posix()] = sha(p.read_bytes())
    return files


def fingerprint(files):
    return sha(json.dumps(files, sort_keys=True, separators=(",", ":")).encode())


def check_tree(folder, modified):
    kit, trial = folder / "kit", folder / "trial"
    require(all(p.resolve() == p for p in (kit, trial, trial / "work")), "arborescence liée")
    expected = snapshot(kit)
    actual = {}
    require({p.name for p in trial.iterdir()} == {p.name for p in kit.iterdir()} | {"work"},
            "fichiers imprévus dans la copie de test")
    for entry in kit.iterdir():
        other = trial / entry.name
        require(not getattr(other.lstat(), "st_file_attributes", 0) & 0x400, "copie liée")
        if entry.is_file():
            actual[entry.name] = sha(other.read_bytes())
        else:
            actual.update({entry.name + "/" + k: v for k, v in snapshot(other).items()})
    if modified:
        for name, (old, new) in probe_changes().items():
            data = (kit / name).read_bytes()
            require(data.count(old) == 1, "source de la sonde différente")
            expected[name] = sha(data.replace(old, new))
    require(expected == actual, "la copie diffère des sources prévues")
    return fingerprint(expected)


def outputs(work):
    from assemble_distribution import artifact_matches
    workspace = work.parent / "trial" if work.name == "witness" else work.parent
    meta = json.loads((work / "metadata.json").read_text(encoding="utf-8-sig"))
    packages = {p["id"]: p for p in meta["packages"]}
    entries = [json.loads(line) for line in (work / "artifacts.jsonl").read_text(
        encoding="utf-8-sig").splitlines() if line.strip()]
    result, graph = {}, set()
    for entry in entries:
        if entry.get("reason") not in {"compiler-artifact", "build-script-executed"}:
            continue
        p = packages[entry["package_id"]]
        name = p["name"]
        if entry["reason"] == "build-script-executed":
            if name == "projectm-sys":
                require("static=libprojectM-4" in entry["linked_libs"], "liaison statique absente")
                result["native"] = Path(entry["out_dir"]) / "lib/libprojectM-4.lib"
            continue
        role = tuple(entry["target"]["kind"])
        origin = p["source"] or "local"
        if name in ("projectm-sys", "priority-queue", "rustify"):
            if work != PROOF:
                roots = {"projectm-sys": "projectm-rs/projectm-sys", "priority-queue": "priority-queue",
                         "rustify": "app"}
                require(Path(p["manifest_path"]) == workspace / roots[name] / "Cargo.toml"
                        and origin == "local", "la dépendance n’est pas remplaçable localement")
            origin = "editable"
        graph.add((name, p["version"], origin, role, tuple(sorted(entry["features"]))))
        if "lib" in role and name in ("projectm-sys", "priority-queue"):
            key = "bindings" if name == "projectm-sys" else "queue"
            result[key] = next(Path(f) for f in entry["filenames"] if f.endswith(".rlib"))
        if "bin" in role and name == "rustify":
            result["exe"] = Path(entry["executable"])
    require(result.keys() == {"exe", *PROBES}, "sorties manquantes")
    artifact_matches(result["exe"], work / "artifacts.jsonl")
    base = ROOT / "target/public" if work == PROOF else workspace / "work/cargo"
    require(all(p.resolve().is_relative_to(base.resolve()) for p in result.values())
            and result["exe"] == base / TARGET / "release/RustIfy.exe", "sortie hors cible")
    return result, graph


def in_loaded_data(binary, token):
    """Ignore debug records, the PE header and trailing data outside loaded sections."""
    header = struct.unpack_from("<I", binary, 60)[0]
    count = struct.unpack_from("<H", binary, header + 6)[0]
    table = header + 24 + struct.unpack_from("<H", binary, header + 20)[0]
    for i in range(count):
        pos = table + 40*i
        virtual, _, size, offset = struct.unpack_from("<IIII", binary, pos + 8)
        flags = struct.unpack_from("<I", binary, pos + 36)[0]
        if flags & 0x40000040 == 0x40000040 and not flags & 0x02000000:
            if token in binary[offset:offset+min(virtual, size)]:
                return True
    return False


def verify_link(folder, modified):
    from check_distribution import check_binary, privacy, read_safe
    tree = check_tree(folder, modified)
    ref, graph = outputs(PROOF)
    result, current = outputs(folder / "trial/work")
    require(current == graph and sha(read_safe(ref["exe"])) == CANDIDATE,
            "référence, composants ou options de compilation différents")
    data = {k: read_safe(path) for k, path in result.items()}
    binary = data["exe"]
    privacy(binary)
    imports = check_binary(binary)
    require(imports == check_binary(read_safe(ref["exe"])), "imports Windows modifiés")
    candidate = read_safe(ref["exe"])
    for key, token in PROBES.items():
        require((token in data[key]) == modified and in_loaded_data(binary, token) == modified
                and token not in read_safe(ref[key]) and token not in candidate,
                "sonde de réédition de liens incorrecte — " + key)
    if not modified:
        # Preserve the witness before the rebuild overwrites Cargo's outputs.
        witness = folder / "witness"
        witness.mkdir()
        for key, content in data.items():
            write_file(witness, key + ".bin", content)
        for filename in ("metadata.json", "artifacts.jsonl"):
            shutil.copyfile(folder / "trial/work" / filename, witness / filename)
    return dict(tree_sha256=tree, artifacts={k: sha(v) for k, v in data.items()},
                probes={k: token in binary for k, token in PROBES.items()},
                packages=len({row[:2] for row in graph}), graph_sha256=fingerprint(sorted(graph)),
                imports=len(imports))


def save(path, record):
    from check_distribution import privacy
    data = (json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
    privacy(data)
    with path.open("xb") as file:
        file.write(data)


def instrument(folder):
    record = verify_link(folder, False)
    updates = {}
    for name, (old, new) in probe_changes().items():
        path = folder / "trial" / name
        require(path.stat().st_nlink == 1, "copie de travail liée")
        source = path.read_bytes()
        require(source.count(old) == 1, "point de test introuvable")
        updates[path] = source.replace(old, new)
    save(folder / "baseline.json", record)
    for path, data in updates.items():
        path.write_bytes(data)
    check_tree(folder, True)


def finish(folder):
    original = json.loads((folder / "baseline.json").read_bytes())
    modified = verify_link(folder, True)
    witness = folder / "witness"
    saved, graph = outputs(witness)
    require(fingerprint(sorted(graph)) == original["graph_sha256"], "journal témoin différent")
    for key in saved:
        body = (witness / (key + ".bin")).read_bytes()
        require(sha(body) == original["artifacts"][key] and
                not any(token in body for token in PROBES.values()), "témoin modifié")
    require(original["graph_sha256"] == modified["graph_sha256"]
            and original["tree_sha256"] == fingerprint(snapshot(folder / "kit"))
            and all(original["probes"][k] is False for k in PROBES)
            and all(original["artifacts"][k] != v for k, v in modified["artifacts"].items()),
            "réédition de liens non démontrée")
    report = dict(candidate_revision=APP, candidate_sha256=CANDIDATE, target=TARGET,
                  projectm_rs=PM_SYS, libprojectm=PM, projectm_eval=EVAL, priority_queue_sha256=QUEUE,
                  baseline=original, modified=modified, changes=sorted(probe_changes()),
                  review_required=["Vérifier l’accès des destinataires aux sources et outils de reconstruction."])
    save(folder / "relink.json", report)
    print("Réédition de liens vérifiée, trois sondes présentes dans le binaire isolé.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "collect", "instrument", "finish"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    folder = args.directory.resolve()
    require(folder.is_relative_to(ROOT / "target") and folder != ROOT / "target",
            "espace privé requis sous target")
    if args.action == "prepare":
        require(not folder.exists(), "répertoire neuf requis")
        prepare(folder / "kit")
        shutil.copytree(folder / "kit", folder / "trial")
    elif args.action == "collect":
        collect(folder)
    elif args.action == "instrument":
        instrument(folder)
    else:
        finish(folder)


if __name__ == "__main__":
    main()
