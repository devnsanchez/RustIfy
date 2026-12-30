"""Build and audit the per-user MSI with the exact native dependencies reviewed for 0.19.2."""
import argparse
import collections
import io
import json
import os
import re
from pathlib import Path, PurePosixPath
import subprocess
import uuid
import xml.etree.ElementTree as ET
import zipfile

from check_distribution import ROOT, VERSION, BINARY, SUMS, require, privacy, sha, read_safe
from relink_rustify import write_file
from share_package import DLL, read_archive, native_check, verify_pair, sums
from check_distribution import check_binary, check_notices
from source_bundle import validate_expanded
from audit_msi import audit

STEM = f"RustIfy-v{VERSION}-x86_64-pc-windows-msvc"
WIX_SHA = "f30ef0c74e2a986126539c5780be93ac24e8136eaf723b1937b26272703ae173"
ICON_SHA = "ec58507002a17bc413afe02108d2d7c6b5b6711e9157b796a2fdbf2432cf3433"
NS = "http://wixtoolset.org/schemas/v4/wxs"
UPGRADE = uuid.UUID("ce765f48-fcf6-45f2-9634-d551586f0472")
PORTABLE = "spotifast-portable.txt"
INSTALLER = "spotifast-installer.txt"
TEMPLATE = ROOT / "packaging/windows/RustIfy.wxs"
PRIVACY = "CONFIDENTIALITE.md"


def icon_bytes():
    icon = read_safe(ROOT / "packaging/windows/RustIfy.ico")
    require(sha(icon) == ICON_SHA, "icône différente de la compilation")
    return icon


def unpack_wix(package, work):
    data = read_safe(package)
    require(sha(data) == WIX_SHA, "paquet local WiX 5.0.2 inattendu")
    prefix = "tools/net6.0/any/"
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for f in archive.infolist():
            if f.filename.startswith(prefix) and not f.is_dir():
                write_file(work, f.filename[len(prefix):], archive.read(f))
    return work / "wix.exe"


def wxs(files):
    """Emit one HKCU-keyed component for each directory under INSTALLFOLDER."""
    tree = ET.Element("Wix", xmlns=NS)
    fragment = ET.SubElement(tree, "Fragment")
    root = ET.SubElement(fragment, "DirectoryRef", Id="INSTALLFOLDER")
    group = ET.SubElement(fragment, "ComponentGroup", Id="Payload")
    dirs = {".": root}
    by_dir = collections.defaultdict(list)
    for name in sorted(files):
        path = PurePosixPath(name)
        by_dir[str(path.parent)].append(path)
        for folder in reversed(path.parents):
            if str(folder) not in dirs:
                ident = "Dir_" + sha(str(folder).encode())[:24]
                dirs[str(folder)] = ET.SubElement(dirs[str(folder.parent)], "Directory",
                                                  Id=ident, Name=folder.name)
    for name, node in dirs.items():
        ident = "C_" + sha(name.encode())[:24]
        guid = "{" + str(uuid.uuid5(UPGRADE, name)).upper() + "}"
        comp = ET.SubElement(node, "Component", Id=ident, Guid=guid)
        ET.SubElement(group, "ComponentRef", Id=ident)
        ET.SubElement(comp, "RegistryValue", Root="HKCU", Key=r"Software\RustIfy\WindowsX64\Payload",
                      Name=ident, Value="1", Type="integer", KeyPath="yes")
        ET.SubElement(comp, "RemoveFolder", Id="Remove_" + ident, On="uninstall")
        for path in by_dir[name]:
            file_id = "RustIfyExe" if str(path) == BINARY else "F_" + sha(str(path).encode())[:24]
            ET.SubElement(comp, "File", Id=file_id, Name=path.name, KeyPath="no", DiskId="1",
                          Source="payload\\" + str(path).replace("/", "\\"))
    ET.indent(tree)
    return ET.tostring(tree, encoding="utf-8", xml_declaration=True)


def build_msi(files, package, folder):
    require(not folder.exists() and folder.parent.resolve() == folder.parent
            and folder.is_relative_to(ROOT / "target"), "dossier MSI neuf requis sous target")
    folder.mkdir(parents=True)
    tool = unpack_wix(package, folder / "wix")
    for name, data in files.items():
        write_file(folder / "payload", name, data)
    write_file(folder, "RustIfy.ico", icon_bytes())
    write_file(folder, "RustIfy.wxs", read_safe(TEMPLATE))
    write_file(folder, "Payload.wxs", wxs(files))
    msi = STEM + ".msi"
    # Compile tables and CAB only. No installation, administrative extraction,
    # MSI session or execution of the ICE custom actions on the user's machine.
    subprocess.run([tool, "build", "RustIfy.wxs", "Payload.wxs", "-arch", "x64",
                    "-d", "Version=" + VERSION, "-d", "Icon=RustIfy.ico", "-pdbtype", "none",
                    "-intermediateFolder", "obj", "-o", msi],
                   check=True, cwd=folder, env=dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1",
                                                   DOTNET_NOLOGO="1", WIX_TELEMETRY_OPTOUT="1"))
    result = folder / msi
    privacy(read_safe(result))
    return result


BASE_SHA = "bd3b5a1566956202f17dc887eba5a416451b369e85f458adc1028a7a7f4f9ca5"
MANIFEST_SHA = "5744875326349c646bf957838bf683931c960fc229cfaeeea50d68b85fb9869a"


def read_kit(path):
    # Only the dependency kit is distributed alongside the build instructions.
    require(sha(read_safe(path)) == BASE_SHA, "kit projectM et notices non vérifiés")
    entries = read_archive(path)
    require(entries[SUMS] == sums(entries), "manifeste du kit invalide")
    require(BINARY not in entries and PORTABLE not in entries,
            "le kit de dépendances contient une ancienne application")
    entries.pop(SUMS)
    return entries


def payload(kit, executable):
    require(re.fullmatch(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", VERSION),
            "version MSI incorrecte")
    version = VERSION.encode("ascii")
    manifest = read_safe(ROOT / "Cargo.toml").replace(b"\r\n", b"\n")
    normalized = manifest.replace(b'version = "' + version + b'"', b'version = "0.19.2"', 1)
    require(sha(normalized) == MANIFEST_SHA, "Cargo.toml modifié, revoir les dépendances")
    files = read_kit(kit)
    old = files["Sources/Cargo.lock"]
    lock = read_safe(ROOT / "Cargo.lock").replace(b"\r\n", b"\n")
    require(old.replace(b'name = "rustify"\nversion = "0.19.2"',
                        b'name = "rustify"\nversion = "' + version + b'"') == lock,
            "dépendances modifiées, renouveler le kit de licences")
    files["Sources/Cargo.lock"] = lock
    inventory = "Sources/MPL/inventory.json"
    files[inventory] = files[inventory].replace(sha(old).encode(), sha(lock).encode())
    for name in ("NOTICE.txt", "components.json", PRIVACY, "Sources/LISEZ-MOI.txt"):
        require(files[name].count(b"0.19.2") == 1, "version du kit ambiguë")
        files[name] = files[name].replace(b"0.19.2", version)
    require(files["LICENSE"] == read_safe(ROOT / "LICENSE").replace(b"\r\n", b"\n"),
            "licence du logiciel modifiée")
    native_check({n.removeprefix("Sources/"): data for n, data in files.items()
                  if n.startswith(("Sources/projectM/", "Sources/Rebuild-projectM.ps1"))})
    validate_expanded({n.removeprefix("Sources/MPL/"): data for n, data in files.items()
                       if n.startswith("Sources/MPL/")}, lock)
    check_notices(files, shared=True)
    require(not json.loads(files["components.json"])["review_required"], "licences à examiner")
    files[BINARY] = read_safe(executable)
    check_binary(files[BINARY])
    verify_pair(files[BINARY], files[DLL])
    files[INSTALLER] = b"spotifast-installer-v1\n"
    guide = files["LIRE-MOI.txt"].split(b"\nLicences\n")
    require(len(guide) == 2, "notice des licences manquante")
    files["LIRE-MOI.txt"] = (read_safe(ROOT / "tools/installed.txt") + b"\n"
                            + read_safe(ROOT / "tools/connexion.txt") + b"\nLicences\n" + guide[1])
    # The reviewed kit predates opt-in lyrics and local profile erasure.
    # Include the same current instructions in the installed and published notice.
    files[PRIVACY] += (b"\n\n## " + read_safe(ROOT / "tools/connexion.txt"))
    for name, body in files.items():
        privacy(name.encode())
        if body:
            privacy(body)
    files[SUMS] = sums(files)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("wix", type=Path)
    parser.add_argument("exe", type=Path)
    args = parser.parse_args()
    files = payload(args.kit, args.exe)
    path = build_msi(files, args.wix, ROOT / "target" / "installer")
    report = audit(path, files, icon_bytes())
    digest = sha(read_safe(path))
    require(report["sha256"].lower() == digest, "MSI modifié pendant le contrôle")
    write_file(path.parent, PRIVACY, files[PRIVACY])
    text = f"{digest}  {path.name}\n{sha(files[PRIVACY])}  {PRIVACY}\n"
    write_file(path.parent, "checksums.txt", text.encode("ascii"))
    print(text)


if __name__ == "__main__":
    main()
