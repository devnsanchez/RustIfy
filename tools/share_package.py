"""Build and validate the Windows shared-library edition. No client execution or upload."""
from pathlib import Path, PurePosixPath
import argparse
import io
import json
import os
import re
import struct
import sys
import tempfile
import zipfile

from assemble_distribution import artifact_matches, check_skins
from check_distribution import (
    BINARY, SUMS, LIMIT, ROOT, VERSION, Blocked, check_binary, check_notices,
    pe_resources, privacy, read_safe, require, sha, verify_documents,
)
from relink_rustify import TARGET, fingerprint, snapshot
from source_bundle import collect, expanded_payload, validate_expanded
from verify_pvr import verify_pvr

DLL = "projectM-4.dll"
PRODUCT = f"RustIfy-{VERSION}-windows-x64"
ROOT_FILES = {BINARY, DLL, "LICENSE", "NOTICE.txt", "LICENSES.txt", "LIRE-MOI.txt",
              "LGPL-2.1.txt", "components.json", SUMS, "Sources/Cargo.lock",
              "Sources/LISEZ-MOI.txt", "Sources/PowerVR.json"}
NATIVE_TREE = "90a821e15fc7876f0e16275a5383a298452acaf7aca4b6d12aeae396919c2d61"
API = {"projectm_" + suffix for suffix in (
    "create", "destroy", "set_preset_switch_failed_event_callback", "set_texture_search_paths",
    "set_preset_duration", "set_easter_egg", "set_soft_cut_duration", "set_hard_cut_enabled",
    "set_aspect_correction", "set_mesh_size", "set_fps", "load_preset_file", "pcm_add_float",
    "opengl_render_frame", "opengl_render_frame_fbo", "set_window_size",
)}
SDK = "eadb2b7a7a5fc2432ead5ee64c6155e11764370c"
REVIEWED_ARCHIVES = {
    "85024692a2bdcf24c9cc024b1dcc07cb00fabe0c478aec284c16f49396f77bb5":
        "1ade06609e3c4df84b92d146de53488ff298bd86248b72cfb2603bc1b4c6a010",
    "5b9c63d6bd9152f22ccf5ad6cbdb9cd1fd225a8a5bcc9492c406de058562132d":
        "2cd8c32d3494e62632ebcd45c502c7a47bf5e9c219adc1509c3f7cbb12466ad2",
}


def symbols(data, dll):
    """Read the real Windows x64 import/export name tables without loading the libraries."""
    def number(pos):
        return struct.unpack_from("<I", data, pos)[0]

    pe = number(60)
    opt = pe + 24
    count, _, _, _, size, flags = struct.unpack_from("<HIIIHH", data, pe+6)
    require(data[:2] == b"MZ" and data[pe:pe+4] == b"PE\0\0"
            and data[pe+4:pe+6] == b"\x64\x86" and data[opt:opt+2] == b"\x0b\x02"
            and 0 < count <= 96 and bool(flags & 0x2000) == dll, "type de PE inattendu")
    sections = [struct.unpack_from("<IIII", data, opt + size + 8 + n*40) for n in range(count)]

    def offset(rva):
        for _, va, length, start in sections:
            if va <= rva < va + length and start + length <= len(data):
                return start + rva - va
        raise Blocked("adresse hors du PE")

    def cstring(rva, skip=0):
        pos = offset(rva) + skip
        return data[pos:data.index(b"\0", pos, pos+512)].decode("ascii")

    if dll:
        table = offset(number(opt+112))
        names, count = offset(number(table+32)), number(table+24)
        require(0 < count < 2048, "exports projectM incomplets")
        return {cstring(number(names+i*4)) for i in range(count)}
    pos = offset(number(opt+120))
    found = set()
    for _ in range(256):
        name = number(pos+12)
        if not name:
            break
        if cstring(name).lower() == DLL.lower():
            ptr = offset(number(pos) or number(pos+16))
            for n in range(128):
                value = struct.unpack_from("<Q", data, ptr+8*n)[0]
                if not value:
                    break
                found.add(cstring(value, 2))
        pos += 20
    return found


def verify_pair(exe, dll):
    require(symbols(exe, False) == API and API <= symbols(dll, True),
            "la DLL et les 16 appels du lecteur ne correspondent pas")
    resources, imports = pe_resources(exe)
    require(DLL.lower() in imports and len(resources.get(3, [])) == 10 and
            "projectM © 2003–2024 projectM Team".encode() in exe,
            "import de projectM, icônes ou crédits absents")
    require(b"Inscrire RustIfy" in exe and (VERSION + "\0").encode("utf-16le")
            in b"".join(resources.get(16, [])), "identité de la version incomplète")
    require(not re.search(rb"(?i)(?:vcruntime|msvcp\d|glew|libclang)[\w.-]*\.dll", dll),
            "dépendance native supplémentaire")


def native_files(source):
    inputs = [source / "Rebuild-projectM.ps1", *(source / "projectM").rglob("*")]
    require(all(p.resolve() == p.absolute() for p in inputs), "lien dans les sources de la DLL")
    files = {f.relative_to(source).as_posix(): f.read_bytes() for f in inputs if f.is_file()}
    native_check(files)
    return files


def native_check(files):
    require(fingerprint({k: sha(v) for k, v in files.items()}) == NATIVE_TREE,
            "sources de la DLL ou script de reconstruction différents de la revue")
    prefix = "projectM/vendor/stb_image/"
    require(not any(prefix + n in files for n in ("pvr_helper.h", "stbi_pvr.h", "stbi_pvr_c.h")),
            "ancien lecteur PVR présent")
    for name in ("stb_image.h", "CMakeLists.txt"):
        require(b"RustIfy modified 2026-12-28" in files[prefix+name], "date de modification manquante")


def sums(items):
    return "".join(f"{sha(items[name])}  {name}\n" for name in sorted(set(items)-{SUMS})).encode()


def validate(items, licenses=False, release=False):
    require(ROOT_FILES <= items.keys(), "paquet incomplet")
    require(items[SUMS] == sums(items), "sommes du paquet incorrectes")
    mpl, native = {}, {}
    for name, body in items.items():
        privacy(name.encode())
        if body:
            privacy(body)
        if name.startswith("Sources/MPL/"):
            mpl[name.removeprefix("Sources/MPL/")] = body
        elif name not in ROOT_FILES:
            require(name.startswith("Sources/"), "fichier supplémentaire")
            native[name.removeprefix("Sources/")] = body
    native_check(native)
    lock = items["Sources/Cargo.lock"]
    require(b"projectm-sys" not in lock and b"projectm-rs" not in lock,
            "ancien adaptateur dans le verrou Cargo")
    package = validate_expanded(mpl, lock)
    require(len(package["packages"]) == 10 and sum(len(p["files"]) for p in package["packages"]) == 153,
            "inventaire MPL incomplet")
    require(items["LGPL-2.1.txt"] == native["projectM/LICENSE.txt"] and
            items["LICENSE"] == (ROOT / "LICENSE").read_bytes(), "licence absente")
    for filename, original in [("LIRE-MOI.txt", "share.txt"), ("Sources/LISEZ-MOI.txt", "rebuild.txt")]:
        require(items[filename] == (ROOT / "tools" / original).read_bytes(), "instructions modifiées")
    provenance = json.loads(items["Sources/PowerVR.json"])
    require(provenance["commit"] == SDK and provenance["license"] == "MIT" and
            items["Sources/PowerVR.json"] == (ROOT / "native/pvr/PROVENANCE.json").read_bytes(),
            "référence du SDK incorrecte")
    for name, entry in provenance["files"].items():
        require(sha(native["projectM/vendor/stb_image/"+name]) == entry["sha256"],
                "source du SDK différente")
    verify_pair(items[BINARY], items[DLL])
    check_notices(items, shared=True)
    manifest = json.loads(items["components.json"])
    names = {c["name"] for c in manifest["components"]}
    require(not names.intersection({"projectm-sys", "GLEW"}) and not manifest["review_required"],
            "revue logicielle incomplète")
    for name in ("projectM/vendor/stb_image/powervr/LICENSE.md", "projectM/LICENSE.txt"):
        require(native[name].replace(b"\r\n", b"\n") in items["LICENSES.txt"], "texte de licence absent")
    key = sha(items[SUMS])
    if licenses or release:
        verify_documents(key)
    if release:
        # The Spotify terms are independent of the licences of the software.
        verify_services(key)
    return key


# Only add a digest after independent review of the agreements. Keep the
# agreements themselves private. An assertion in the ZIP is never evidence.
SERVICE_DECISIONS = {}


def verify_services(key):
    digest = SERVICE_DECISIONS.get(key)
    require(digest, "accord Spotify et conditions des services non vérifiés pour le client complet")
    decision = read_safe(ROOT / "tools/decisions" / key / "services.md")
    privacy(decision)
    require(sha(decision) == digest and key.encode() in decision,
            "décision relative aux services modifiée ou sans lien avec le paquet")


def read_archive(path, reviewed=False):
    require(path.is_file() and not path.is_symlink() and 22 < path.stat().st_size <= LIMIT,
            "taille de ZIP incorrecte")
    raw = path.read_bytes()
    require(raw[:4] == b"PK\x03\x04" and raw[-22:-18] == b"PK\x05\x06", "enveloppe ZIP incorrecte")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries = z.infolist()
        require(not z.comment and len(entries) <= 1024 and sum(e.file_size for e in entries) <= LIMIT,
                "enveloppe ou taille décompressée incorrecte")
        seen, result, next_offset = set(), {}, 0
        for e in entries:
            name = e.filename
            parts = PurePosixPath(name).parts
            require(name == "/".join(parts) and not name.startswith("/") and not e.is_dir()
                    and "\\" not in name and ":" not in name and ".." not in parts
                    and name.casefold() not in seen and not e.comment and not e.extra
                    and (e.external_attr >> 16) & 0o170000 == 0o100000
                    and e.flag_bits == 0 and e.compress_type == zipfile.ZIP_DEFLATED
                    and e.header_offset == next_offset and e.date_time == (2026, 12, 28, 0, 0, 0)
                    and e.create_system == 3 and e.external_attr == 0o100644 << 16
                    and raw[next_offset:next_offset+30+len(name)] == e.FileHeader(False),
                    "entrée ZIP inattendue")
            seen.add(name.casefold())
            result[name] = z.read(e)
            next_offset += 30 + len(name) + e.compress_size
        require(next_offset == z.start_dir and
                next_offset + sum(46 + len(e.filename) for e in entries) + 22 == len(raw),
                "données étrangères dans le ZIP")
    if reviewed:
        require(SUMS in result and REVIEWED_ARCHIVES.get(sha(result[SUMS])) == sha(raw),
                "enveloppe ZIP différente du candidat vérifié")
    return result


def verify(path, licenses=False, release=False):
    files = read_archive(path, reviewed=licenses or release)
    key = validate(files, licenses, release)
    print("Paquet vérifié", len(files), "fichiers. SHA-256 du manifeste", key)
    print("EXE SHA-256", sha(files[BINARY]))
    print("DLL SHA-256", sha(files[DLL]))
    print("ZIP SHA-256", sha(path.read_bytes()))
    if licenses:
        print("Quatre justificatifs logiciels vérifiés.")
    if not release:
        print("Diffusion du client complet non validée.")
    return key


def assemble(work, notice_dir, expected):
    work = work.resolve()
    frozen = work / "frozen"
    inputs = json.loads((work / "inputs.json").read_bytes())
    require(snapshot(frozen) == inputs, "les sources figées ont changé")
    exe = work / "cargo" / TARGET / "release" / BINARY
    artifact_matches(exe, work / "artifacts.jsonl")
    software = read_safe(exe)
    require(sha(software) == expected.lower(), "exécutable remplacé depuis la compilation")
    check_binary(software, frozen)
    check_skins(frozen)
    dll = read_safe(work / "source/build/src/libprojectM" / DLL)
    verify_pvr(work / "source/build", dll)
    require(dll == read_safe(exe.parent / DLL), "copie de la DLL différente du résultat de compilation")
    sources = native_files(work / "source")
    lock = read_safe(frozen / "Cargo.lock")
    with tempfile.TemporaryDirectory(dir=work, prefix="mpl-") as tmp:
        collect(work / "metadata.json", work / "artifacts.jsonl", Path(tmp))
        archives = {p.relative_to(tmp).as_posix(): read_safe(p) for p in Path(tmp).rglob("*") if p.is_file()}
        mpl = expanded_payload(archives, lock)
    items = {
        BINARY: software, DLL: dll, "LICENSE": read_safe(frozen / "LICENSE"),
        "LIRE-MOI.txt": read_safe(ROOT / "tools/share.txt"),
        "LGPL-2.1.txt": sources["projectM/LICENSE.txt"],
        "Sources/LISEZ-MOI.txt": read_safe(ROOT / "tools/rebuild.txt"),
        "Sources/PowerVR.json": read_safe(ROOT / "native/pvr/PROVENANCE.json"),
        "Sources/Cargo.lock": lock,
        **{n: read_safe(notice_dir / n) for n in ("NOTICE.txt", "LICENSES.txt", "components.json")},
        **{"Sources/"+k: v for k, v in sources.items()},
        **{"Sources/MPL/"+k: v for k, v in mpl.items()},
    }
    items[SUMS] = sums(items)
    archive_name = PRODUCT + ".zip"
    with tempfile.TemporaryDirectory(dir=work, prefix="stage-") as tmp:
        archive = Path(tmp) / archive_name
        with zipfile.ZipFile(archive, "x") as z:
            for name in sorted(items):
                entry = zipfile.ZipInfo(name, date_time=(2026, 12, 28, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                z.writestr(entry, items[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
        verify(archive)
        require(snapshot(frozen) == inputs and native_files(work / "source") == sources,
                "les sources ont changé pendant la création du paquet")
        folder = ROOT / "dist" / (PRODUCT + "-" + sha(archive.read_bytes())[:12])
        require(folder.resolve() == folder, "lien inattendu dans dist")
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / archive_name
        if dst.exists():
            require(read_safe(dst) == archive.read_bytes(), "autre ZIP déjà présent")
        else:
            os.rename(archive, dst)
        print("Candidat local", folder.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("notices", type=Path)
    parser.add_argument("expected_hash")
    args = parser.parse_args()
    try:
        assemble(args.work, args.notices, args.expected_hash)
    except (Blocked, ValueError) as err:
        sys.exit(f"Contrôle bloqué — {err}")
