"""Assemble a local candidate from a fixed allowlist. No network or publication."""
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

from check_distribution import (
    BINARY, FILES, ROOT, SUMS, VERSION, Blocked, check_payload, check_zip, checksums,
    read_safe, require, sha,
)

BUILD = ROOT / "target" / "distribution"
EXE = ROOT / "target" / "public" / "x86_64-pc-windows-msvc" / "release" / BINARY
NAME = f"RustIfy-{VERSION}-windows-x64"


def artifact_matches(exe, report):
    found = False
    success = False
    for line in report.read_text(encoding="utf-8-sig").splitlines():
        item = json.loads(line)
        if item.get("reason") == "build-finished":
            success = item.get("success") is True
        if item.get("reason") == "compiler-artifact" and item.get("executable"):
            target = item["target"]
            if target["name"] == "RustIfy" and "bin" in target["kind"]:
                found = (Path(item["executable"]).resolve() == exe.resolve()
                         and not item["profile"]["test"]
                         and {"milkdrop", "soloist-native-audio"} <= set(item["features"]))
    require(found and success, "construction de production non attestée")


def check_skins(root=ROOT):
    for name in ("RustIfy.wsz", "RustIfy-ribbon.wmz", "RustIfy-wide.wmz"):
        from check_distribution import privacy
        with zipfile.ZipFile(root / "assets" / "skins" / name) as skin:
            require(not skin.comment and len(skin.infolist()) <= 100 and
                    sum(m.file_size for m in skin.infolist()) < 50_000_000, "habillage invalide")
            for m in skin.infolist():
                require(not m.extra and not m.comment and "/" not in m.filename
                        and "\\" not in m.filename and not m.is_dir(), "entrée d’habillage invalide")
                privacy(m.filename.encode())
                privacy(skin.read(m))


def archive_bytes(items):
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w") as archive:
        for name in FILES:
            entry = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, items[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    return result.getvalue()


def assemble(notices, expected_hash):
    require(notices.is_dir() and not notices.is_symlink() and
            {p.name for p in notices.iterdir()} == {"NOTICE.txt", "LICENSES.txt", "components.json"},
            "inventaire des notices incorrect")
    artifact_matches(EXE, BUILD / "artifacts.jsonl")
    check_skins()
    items = {
        BINARY: read_safe(EXE),
        "LICENSE": read_safe(ROOT / "LICENSE"),
        "LIRE-MOI.txt": read_safe(ROOT / "tools" / "distribution.txt"),
    }
    require(sha(items[BINARY]) == expected_hash.lower(), "exécutable modifié depuis la compilation")
    for path in notices.iterdir():
        items[path.name] = read_safe(path)
    items[SUMS] = checksums(items)
    check_payload(items)
    payload = archive_bytes(items)
    digest = sha(payload)
    folder = Path(tempfile.mkdtemp(prefix="candidate-", dir=BUILD))
    try:
        for name in FILES:
            (folder / name).write_bytes(items[name])
        archive = folder / f"{NAME}.zip"
        archive.write_bytes(payload)
        require(check_zip(archive) == sha(items[BINARY]), "archive modifiée")
        output = ROOT / "dist"
        output.mkdir(exist_ok=True)
        require(output.resolve() == ROOT.resolve() / "dist", "dossier de sortie inattendu")
        dest = output / f"{NAME}-{digest[:12]}"
        if dest.exists():
            require(not dest.is_symlink() and dest.resolve() == dest
                    and {p.name for p in dest.iterdir()} == {archive.name, *FILES}
                    and all(read_safe(dest / name) == items[name] for name in FILES)
                    and read_safe(dest / archive.name) == payload, "candidat existant différent")
        else:
            os.rename(folder, dest)
        print("Candidat local", dest.name)
        print("SHA-256 EXE", sha(items[BINARY]))
        print("SHA-256 ZIP", digest)
        count = len(json.loads(items["components.json"])["review_required"])
        print("Points de licence à vérifier avant diffusion", count)
    finally:
        if folder.is_dir() and folder.parent == BUILD and not folder.is_symlink():
            shutil.rmtree(folder)


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 3, "dossier de notices et empreinte de production requis")
        assemble(Path(sys.argv[1]), sys.argv[2])
    except Blocked as error:
        sys.exit(f"Paquet bloqué — {error}")
    except Exception:
        sys.exit("Paquet bloqué — contrôle incomplet")
