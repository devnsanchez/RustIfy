"""Local evidence for RustIfy's Windows projectM build. Does not run the PE.

The checks are deliberately specific to the locked dependency and MSVC x64.
No object, debug file, machine path or source excerpt is exported.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tomllib


ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "target"
RELEASE = TARGET / "public/x86_64-pc-windows-msvc/release"
REVISION = "24116f48234c425e5e3a0a01bde705b9bd3c36ef"
MANIFEST_SHA = "71f781e62377eb35ac34f36252f1207053128a9f408860d46cedfd53e1a2cf35"
LOCK_SHA = "91cdfebab478ce569504dd155422726818fe212131e4be5db4ffdc15ce4b7adb"
REPO = "https://github.com/crmne/projectm-rs"
SYS = "93852ff7299e5a63ed1315437593fc70915c0863"
PM = "ffb109857b9d31d71eef7df44f6e34b5a788e556"
EVAL = "7cefc94eb2583c5106e022850cfba70d76391015"
DECLARATIONS = "aa9803949910ee71cada540830e0b76906f4b40a"
SOIL = [
    ("8d041fcfd1eaf85f1da0ca9e86a18b0fa8537eee", "src/libprojectM/Renderer/SOIL2"),
    ("b9f1c16f583283da046d89d956baa34c4b69366d", "vendor/SOIL2"),
    ("3e67f6e477b1461ac904a645b7cd88c046987874", "vendor/SOIL2/src/SOIL2"),
    ("a98d21dc0ac99386080ccc1527350e46a05a39f6", "vendor/stb_image"),
]
SYMBOLS = ("stbi_load", "stbi_load_from_memory", "stbi__load_main", "stbi__pvr_test",
           "stbi__pvr_load", "Decompress", "UnpackModulations", "Unpack5554Colour",
           "InterpolateColours")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def beneath(filename, base):
    p = Path(filename).absolute()
    require(p == p.resolve() and p.is_relative_to(base) and p.is_file(),
            "Fichier hors du périmètre contrôlé")
    return p


def git(repo, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="",
               GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    proc = subprocess.run(["git", "--no-replace-objects", "-C", str(repo), *args],
                          capture_output=True, env=env, timeout=30)
    require(proc.returncode == 0, "Objet Git local absent ou illisible")
    return proc.stdout


def blob(repo, rev, filename):
    return git(repo, "cat-file", "blob", f"{rev}:{filename}").replace(b"\r\n", b"\n")


def candidate_manifests():
    """Read the historical candidate directly from Git, independent of HEAD and the index."""
    manifest = blob(ROOT, REVISION, "Cargo.toml")
    lock = blob(ROOT, REVISION, "Cargo.lock")
    require(sha(manifest) == MANIFEST_SHA and sha(lock) == LOCK_SHA,
            "Manifestes du candidat RustIfy 0.19.0 différents de la révision auditée")
    return tomllib.loads(manifest.decode()), tomllib.loads(lock.decode())


def source_evidence(package):
    wrapper = Path(package["manifest_path"]).resolve().parent
    root = wrapper.parent
    pm = wrapper / "libprojectM"
    ev = pm / "vendor/projectm-eval"
    manifest, locked = candidate_manifests()
    patch = manifest["patch"]["crates-io"]["projectm-sys"]
    expected = f"git+{REPO}?rev={SYS}#{SYS}"
    require(patch["rev"] == SYS and patch["git"] == REPO and
            package["source"] == expected and package["version"] == "1.2.3" and
            package["license"] == "LGPL-3.0-or-later" and
            [(p["version"], p.get("source")) for p in locked["package"]
             if p["name"] == "projectm-sys"] == [("1.2.3", expected)],
            "Verrouillage de projectm-sys différent")
    for repo, rev in [(root, SYS), (pm, PM), (ev, EVAL)]:
        require(git(repo, "rev-parse", "HEAD").strip() == rev.encode(), "Révision Git différente")
    for repo, name, rev in [(root, "projectm-sys/libprojectM", PM), (pm, "vendor/projectm-eval", EVAL)]:
        require(git(repo, "ls-tree", "HEAD", name).strip() ==
                f"160000 commit {rev}\t{name}".encode(), "Pointeur Git différent")
    files = {}
    checked = {}
    for repo, rev, names in [
        (root, SYS, [".gitmodules", "projectm-sys/Cargo.toml", "projectm-sys/README.md",
                     "projectm-sys/LICENSE", "projectm-sys/build.rs"]),
        (pm, PM, [".gitmodules", "COPYING", "LICENSE.txt", "src/libprojectM/COPYING",
                  "src/libprojectM/CMakeLists.txt", "vendor/stb_image/CMakeLists.txt",
                  "vendor/stb_image/stb_image.c", "vendor/stb_image/stb_image.h",
                  "vendor/stb_image/pvr_helper.h", "vendor/stb_image/stbi_pvr.h",
                  "vendor/stb_image/stbi_pvr_c.h"]),
        (ev, EVAL, ["LICENSE.md"]),
    ]:
        files[rev] = {}
        for name in names:
            data = blob(repo, rev, name)
            require(data == beneath(repo / name, repo).read_bytes().replace(b"\r\n", b"\n"),
                    "Source différente de la révision Git")
            files[rev][name] = sha(data)
            checked[rev, name] = data
    for rev, url in [(SYS, "https://github.com/crmne/projectm.git"),
                     (PM, "https://github.com/projectM-visualizer/projectm-eval.git")]:
        require(url.encode() in checked[rev, ".gitmodules"], "Origine de sous-module différente")
    for name, marker in [("Cargo.toml", b'license = "LGPL-3.0-or-later"'),
                         ("README.md", b"Distributed under the LGPL-2.1 license"),
                         ("README.md", b"[![MIT License]"),
                         ("LICENSE", b"Version 2.1, February 1999")]:
        path = "projectm-sys/" + name
        require(marker in checked[SYS, path] and marker in blob(root, DECLARATIONS, path),
                "Déclaration de licence modifiée")
    evidence = {}
    for rev, folder in SOIL:
        evidence[rev] = {folder + "/" + name: sha(blob(pm, rev, folder + "/" + name))
                         for name in ("stbi_pvr_c.h", "pvr_helper.h")}
    require(b"Public Domain" in blob(pm, SOIL[0][0], SOIL[0][1] + "/SOIL2.c"),
            "Mention SOIL2 différente")
    stbi = checked[PM, "vendor/stb_image/stb_image.h"]
    pvr = checked[PM, "vendor/stb_image/stbi_pvr_c.h"]
    helper = checked[PM, "vendor/stb_image/pvr_helper.h"]
    require(b"Imagination Technologies Limited" in pvr and b"PVRTDecompress.cpp" in pvr and
            b"Taken from PowerVR SDK" in helper and b"static void Decompress(" in pvr and
            b"Decompress( (AMTC_BLOCK_STRUCT*)pvr_data" in pvr and
            b"#ifndef STBI_NO_PVR\n#include \"stbi_pvr_c.h\"" in stbi and
            b"return stbi__pvr_load(s,x,y,comp,req_comp)" in stbi and
            b"ALTERNATIVE A - MIT License" in stbi and b"ALTERNATIVE B - Public Domain" in stbi and
            not re.search(rb"licen[cs]e|permission is hereby|public domain", pvr + helper, re.I) and
            b"version 2.1 of the License, or (at your option) any later version" in checked[PM, "COPYING"],
            "Revoir les mentions des sources PVR et projectM")
    provenance = {
        "projectm-sys": {"version": "1.2.3", "repository": REPO, "rev": SYS},
        "libprojectM": {"version": "4.1.0", "repository": "https://github.com/crmne/projectm",
                        "rev": PM, "gitlink_verified": True},
        "projectm-eval": {"repository": "https://github.com/projectM-visualizer/projectm-eval",
                          "rev": EVAL, "gitlink_verified": True},
        "source_sha256_lf": files, "historical_pvr_sha256_lf": evidence,
    }
    return pm, provenance


def u16(b, i):
    return struct.unpack_from("<H", b, i)[0]


def u32(b, i):
    return struct.unpack_from("<I", b, i)[0]


def pdb_evidence(pdb, image):
    """Read MSF 7, DBI section contributions and public records. Return only module-local ranges."""
    require(pdb.startswith(b"Microsoft C/C++ MSF 7.00") and image[:2] == b"MZ", "Format PE ou PDB")
    page, size = u32(pdb, 32), u32(pdb, 44)
    require(page in (1024, 2048, 4096, 8192) and 4 <= size <= len(pdb), "Répertoire MSF")

    def pages(n):
        return (n + page - 1) // page

    def blocks(index, offset, n):
        require(n <= len(pdb) and offset + pages(n)*4 <= len(index), "Flux MSF invalide")
        chunks = struct.unpack_from(f"<{pages(n)}I", index, offset)
        require(all((k+1)*page <= len(pdb) for k in chunks), "Bloc MSF hors limites")
        return b"".join(pdb[k*page:(k+1)*page] for k in chunks)[:n]

    directory = blocks(pdb, u32(pdb, 52)*page, size)
    n = u32(directory, 0)
    require(4 <= n <= size//4, "Nombre de flux MSF")
    sizes = struct.unpack_from(f"<{n}I", directory, 4)

    def stream(i):
        require(i < n, "Flux PDB inconnu")
        skip = sum(pages(s) for s in sizes[:i] if s != 0xffffffff)
        return blocks(directory, (1+n+skip)*4, sizes[i])

    info, dbi = stream(1), stream(3)
    pe = u32(image, 60)
    opt = pe + 24
    require(image[pe:pe+4] == b"PE\0\0" and u16(image, pe+4) == 0x8664 and
            u16(image, opt) == 0x20b and len(info) >= 28, "Cible autre que Windows x64")
    table = opt + u16(image, pe+20)
    sections = [struct.unpack_from("<III", image, table+i*40+12) for i in range(u16(image, pe+6))]
    debug, length = struct.unpack_from("<II", image, opt+112+6*8)
    starts = [off + debug - va for va, sz, off in sections if va <= debug and debug+length <= va+sz]
    require(len(starts) == 1 and length % 28 == 0, "Répertoire de débogage absent")
    records = [u32(image, pos+24) for pos in range(starts[0], starts[0]+length, 28)
               if u32(image, pos+12) == 2]
    require(len(records) == 1 and image[records[0]:records[0]+24] ==
            b"RSDS" + info[12:28] + info[8:12], "PDB différent du binaire")
    mods = dbi[64:64+u32(dbi, 24)]
    pos = count = 0
    found = []
    while pos < len(mods):
        end = mods.index(b"\0", pos+64)
        end2 = mods.index(b"\0", end+1)
        if any(s.replace(b"\\", b"/").split(b"/")[-1] == b"stb_image.c.obj"
               for s in (mods[pos+64:end], mods[end+1:end2])):
            found.append(count)
        count += 1
        pos = (end2+4) & ~3
    require(len(found) == 1, "Module stb_image non univoque")
    off = 64 + len(mods)
    entries = dbi[off:off+u32(dbi, 28)]
    stride = {0xf12eba2d: 28, 0xf13151e4: 32}.get(u32(entries, 0))
    require(stride and (len(entries)-4) % stride == 0, "Format des contributions PDB")
    candidates = {}
    for j in range(4, len(entries), stride):
        seg, rel, sz, flags, mod = struct.unpack_from("<H2xIIIH", entries, j)
        if mod != found[0] or not flags & 0x20 or not sz:
            continue
        require(0 < seg <= len(sections), "Section PDB manquante")
        va, size, offset = sections[seg-1]
        require(rel+sz <= size and offset+rel+sz <= len(image) and
                u32(image, table+(seg-1)*40+36) & 0x20000000, "Code PDB hors section exécutable")
        candidates.setdefault(sz, []).append((offset+rel, va+rel))
    public = {}
    symbols = stream(u16(dbi, 20))
    pos = 0
    while pos < len(symbols):
        end = pos+2+u16(symbols, pos)
        require(pos+4 <= end <= len(symbols), "Symbole PDB invalide")
        if u16(symbols, pos+2) == 0x110e:
            name = symbols[pos+14:end].split(b"\0", 1)[0]
            if name in (b"stbi_load", b"stbi_load_from_memory"):
                section = u16(symbols, pos+12)
                public[name.decode()] = sections[section-1][0] + u32(symbols, pos+8)
        pos = end
    require(len(public) == 2, "Points d’entrée stb_image absents")
    return found[0], candidates, public


def unrelocated(data, offsets):
    """Keep every byte except the precise four-byte x64 COFF relocation fields."""
    masked = bytearray(data)
    last = -4
    for pos in sorted(offsets):
        require(last+4 <= pos <= len(masked)-4, "Relocalisation COFF hors limites")
        masked[pos:pos+4] = bytes(4)
        last = pos
    return bytes(masked)


def function_evidence(obj, image, candidates, public):
    require(u16(obj, 0) == 0x8664 and u16(obj, 16) == 0, "Objet COFF incorrect")
    start, count = u32(obj, 8), u32(obj, 12)
    strings = start + count*18
    result = {}
    idx = 0
    while idx < count:
        sym = start + 18*idx
        value, section, kind, _, aux = struct.unpack_from("<IhHBB", obj, sym+8)
        idx += 1+aux
        if section <= 0 or kind != 32:
            continue
        if u32(obj, sym):
            name = obj[sym:sym+8].rstrip(b"\0")
        else:
            k = strings+u32(obj, sym+4)
            name = obj[k:obj.index(b"\0", k)]
        if name not in {s.encode() for s in SYMBOLS}:
            continue
        name = name.decode()
        header = 20 + 40*(section-1)
        size, raw, rel, _, n = struct.unpack_from("<IIIIH", obj, header+16)
        require(value == 0 and section <= u16(obj, 2) and u32(obj, header+36) & 0x20 and
                size > 4*n+32 and raw+size <= len(obj) and name not in result, "Section COFF inattendue")
        offsets = []
        for i in range(n):
            pos, _, typ = struct.unpack_from("<IIH", obj, rel+i*10)
            require(typ in (3, 4, 5, 6, 7, 8, 9, 11), "Relocalisation COFF non prise en charge")
            offsets.append(pos)
        expected = unrelocated(obj[raw:raw+size], offsets)
        hits = [rva for pos, rva in candidates.get(size, ())
                if unrelocated(image[pos:pos+size], offsets) == expected]
        require(len(hits) == 1 and (name not in public or hits[0] == public[name]),
                "Correspondance objet, PDB et exécutable absente ou ambiguë")
        result[name] = {"rva": hits[0], "size": size, "matched_bytes": size-4*n,
                        "relocation_fields": n, "normalized_sha256": sha(expected)}
    require(set(result) == set(SYMBOLS), "Symboles COFF attendus absents")
    return result


def build_evidence(pkg, artifacts_path, pm):
    records = [json.loads(s) for s in artifacts_path.read_text(encoding="utf-8-sig").splitlines() if s]
    require(records[-1].get("reason") == "build-finished" and records[-1].get("success") is True,
            "Compilation non attestée")
    lib, = [r for r in records if r.get("package_id") == pkg["id"] and
            r["reason"] == "compiler-artifact" and r["target"]["kind"] == ["lib"]]
    script, = [r for r in records if r.get("package_id") == pkg["id"] and
               r["reason"] == "build-script-executed"]
    binary, = [r for r in records if r["reason"] == "compiler-artifact" and
               r["target"]["name"] == "RustIfy" and "bin" in r["target"]["kind"]]
    require(lib["features"] == ["static"] and not lib["profile"]["test"] and
            "static=libprojectM-4" in script["linked_libs"] and "milkdrop" in binary["features"] and
            not binary["profile"]["test"] and Path(binary["executable"]) == RELEASE / "RustIfy.exe" and
            RELEASE / "RustIfy.pdb" in map(Path, binary["filenames"]), "Cible Cargo différente")
    out = Path(script["out_dir"])
    build = out / "build"
    cache = beneath(build / "CMakeCache.txt", RELEASE).read_text(encoding="utf-8")
    ninja = beneath(build / "build.ninja", RELEASE).read_text(encoding="utf-8")
    options = dict(re.findall(r"^([A-Z_]+):[^=\n]+=(.*)$", cache, re.M))
    expected = {"BUILD_SHARED_LIBS": "OFF", "CMAKE_BUILD_TYPE": "Release",
                "ENABLE_PLAYLIST": "OFF", "CMAKE_PROJECT_VERSION": "4.1.0",
                "VCPKG_TARGET_TRIPLET": "x64-windows-static"}
    require(all(options[k] == v for k, v in expected.items()) and
            Path(options["CMAKE_HOME_DIRECTORY"]).resolve() == pm, "Configuration CMake différente")
    block, = re.findall(r"^build [^\n:]*stb_image\.c\.obj: [^\n]+\n(?: +[^\n]*\n)*", ninja, re.M)
    require("STBI_NO_PVR" not in block and "-MT" in block and "/O2" in block, "Options stb_image")
    obj_path, = build.rglob("stb_image.c.obj")
    obj = beneath(obj_path, RELEASE).read_bytes()
    native = beneath(out / "lib/libprojectM-4.lib", RELEASE).read_bytes()
    rlib_path, = [f for f in lib["filenames"] if f.endswith(".rlib")]
    rlib = beneath(rlib_path, RELEASE).read_bytes()
    require(native.count(obj) == rlib.count(obj) == 1, "Objet absent d’une bibliothèque")
    return obj, {**expected, "projectm_sys_features": ["static"], "link": "static=libprojectM-4",
                 "stb_image": {"STBI_NO_PVR_in_rule": False, "flags": ["-MT", "/O2"]},
                 "object_identical_in_lib_and_rlib": True,
                 "object_sha256": sha(obj), "lib_sha256": sha(native), "rlib_sha256": sha(rlib)}


def collect(metadata_path, artifacts_path, out_dir):
    """Write a private, path-free report under target. Fail closed for other builds."""
    folder = Path(out_dir).absolute()
    require(folder == folder.resolve() and folder.is_relative_to(TARGET) and folder != TARGET and
            folder.is_dir() and not any(folder.iterdir()), "Dossier de rapport non conforme")
    meta = json.loads(beneath(metadata_path, TARGET).read_text(encoding="utf-8-sig"))
    package, = [p for p in meta["packages"] if p["name"] == "projectm-sys"]
    pm, provenance = source_evidence(package)
    obj, build = build_evidence(package, beneath(artifacts_path, TARGET), pm)
    image = beneath(RELEASE / "RustIfy.exe", RELEASE).read_bytes()
    pdb = beneath(RELEASE / "RustIfy.pdb", RELEASE).read_bytes()
    module, ranges, public = pdb_evidence(pdb, image)
    functions = function_evidence(obj, image, ranges, public)
    report = {
        "schema_version": 1, "status": "review_required",
        "binary": {"name": "RustIfy.exe", "target": "x86_64-pc-windows-msvc",
                   "sha256": sha(image), "pdb_sha256": sha(pdb), "pdb_guid_and_age_match": True},
        "provenance": provenance, "build": build,
        "evidence": {"pvrt_decompress_in_exe": True, "module": "stb_image.c.obj",
                     "pdb_module_index": module, "public_symbol_rvas": public, "functions": functions,
                     "method": "Each COFF function matches one executable contribution of the same "
                               "PDB module and size. Only four-byte relocation fields are masked.",
                     "scope": "Code presence only. Execution of these paths was not tested."},
        "licenses": {
            "projectm-sys": {"Cargo.toml:8": "LGPL-3.0-or-later", "README.md:137": "LGPL-2.1",
                             "LICENSE:2": "LGPL 2.1", "README.md:9": "MIT badge label only",
                             "same_declarations_at": DECLARATIONS},
            "libprojectM": {"COPYING:6-8": "LGPL-2.1-or-later"},
            "stb_image.h:8072-8093": "MIT OR Unlicense (stb)",
            "stbi_pvr_c.h:171-175": "PVRTDecompress.cpp, Copyright (C) Imagination Technologies Limited.",
            "stbi_pvr_c.h:695,952": "Decompress defined and called from the PVR reader.",
            "pvr_helper.h:4": "Taken from PowerVR SDK",
            "historical_SOIL2.c": "Public Domain is stated in a separate file.",
        },
        "review_required": [
            "Confirmer la licence de projectm-sys au vu des mentions LGPL divergentes.",
            "Vérifier les droits de redistribution de PVRTDecompress et pvr_helper.h. "
            "Aucune autorisation explicite identifiée dans ces deux fichiers.",
        ],
    }
    data = json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    require(not re.search(r"(?i)(?:\b[a-z]:[\\/]|/(?:home|users)/)", data),
            "Chemin inattendu dans le rapport")
    with (folder / "native-review.json").open("x", encoding="utf-8", newline="\n") as fp:
        fp.write(data)
    return report
