"""Static release checks. No execution of the target or extraction of archives."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "Cargo.toml").read_text(encoding="utf-8"))["package"]["version"]
BINARY = "RustIfy.exe"
PAYLOAD = (BINARY, "LICENSE", "NOTICE.txt", "LICENSES.txt", "components.json", "LIRE-MOI.txt")
SUMS = "SHA256SUMS.txt"
FILES = (*PAYLOAD, SUMS)
LIMIT = 160 * 1024**2
PRIVATE = re.compile(
    rb"(?:[a-z]:|file:)/+users/+|/(?:home|users)/[^/\s]{1,128}/|"
    rb"-----begin (?:encrypted |rsa |ec |openssh )?private key-----|"
    rb"github_pat_[a-z0-9_]{35,}|gh[pousr]_[a-z0-9]{32,}|"
    rb"(?:refresh_token|access_token|client_secret|authorization)[\"']?\s*[:=]\s*"
    rb"[\"']?(?:bearer )?[a-z0-9_.-]{32,}"
)


class Blocked(ValueError):
    """Only non-sensitive labels are allowed in messages."""


def require(condition, reason):
    if not condition:
        raise Blocked(reason)


def normal(data):
    return data.replace(b"\0", b"").lower().replace(b"\\", b"/").replace(b"//", b"/")


def privacy(data, profile=None):
    require(0 < len(data) <= LIMIT, "taille de fichier invalide")
    profile = profile if profile is not None else os.environ.get("USERPROFILE", "")
    require(bool(profile), "profil de référence indéterminé")
    values = [profile.rstrip("\\/"), str(ROOT), str(ROOT.resolve())]
    patterns = {normal(form.encode(enc)) for value in values if len(value) > 3
                for form in (value, value.upper(), value.casefold())
                for enc in ("utf-8", "utf-16le")}
    name = re.split(r"[/\\]", values[0])[-1].casefold()
    if len(name) >= 5 and name not in ("admin", "default", "public", "administrator", "runner"):
        patterns.update(normal(name.encode(enc)) for enc in ("utf-8", "utf-16le"))
    machine = os.environ.get("COMPUTERNAME", "").casefold()
    if len(machine) >= 5 and machine not in ("desktop", "localhost", "windows"):
        patterns.update(normal(machine.encode(enc)) for enc in ("utf-8", "utf-16le"))
    previous = b""
    for start in range(0, len(data), 512 * 1024):
        block = previous + data[start:start + 512 * 1024]
        text = normal(block)
        require(not PRIVATE.search(text) and not any(p in text for p in patterns),
                "indice privé détecté")
        previous = block[-max(4096, 8 * len(profile)):]


def pe_resources(data):
    """Return all native resources by type and the imported DLL names."""
    def u32(i):
        return struct.unpack_from("<I", data, i)[0]

    def u16(i):
        return struct.unpack_from("<H", data, i)[0]

    pe = u32(60)
    opt = pe + 24
    require(data[:2] == b"MZ" and data[pe:pe+4] == b"PE\0\0"
            and u16(pe+4) == 0x8664 and u16(opt) == 0x20B and u16(opt+68) == 2,
            "exécutable Windows x64 graphique invalide")
    count = u16(pe + 6)
    require(0 < count <= 96 and u32(opt+108) >= 3, "sections PE invalides")
    sections = [struct.unpack_from("<IIII", data, opt + u16(pe+20) + i*40 + 8)
                for i in range(count)]

    def offset(rva, size=1):
        for _, va, length, start in sections:
            if va <= rva and rva + size <= va + length:
                pos = start + rva - va
                require(pos + size <= len(data), "ressource tronquée")
                return pos
        raise Blocked("ressource PE hors limites")

    require(u32(opt + 108) >= 14 and u32(opt + 112 + 13*8) == 0,
            "imports différés à vérifier")
    imports = []
    pos = offset(u32(opt + 120))
    for _ in range(256):
        name = u32(pos + 12)
        if not name:
            break
        begin = offset(name)
        end = data.find(b"\0", begin, begin + 256)
        require(end > begin, "nom de bibliothèque invalide")
        imports.append(data[begin:end].decode("ascii").lower())
        pos += 20
    require(imports and len(imports) < 256, "table des imports invalide")
    require(not any(re.match(r"^(?:msvcp\d|vcruntime|libclang|glew|libprojectm)", n)
                    for n in imports), "bibliothèque externe à fournir")
    require(all(re.fullmatch(r"[a-z0-9_.-]+\.dll", n) for n in imports),
            "chemin inattendu dans les imports")
    base = offset(u32(opt + 128))
    resources = {}
    seen = set()

    def walk(start, level, kind):
        require(level < 3 and start not in seen, "arbre de ressources invalide")
        seen.add(start)
        entries = u16(start+12) + u16(start+14)
        require(entries <= 1024, "trop de ressources")
        for i in range(entries):
            entry = start + 16 + 8*i
            item, target = u32(entry), u32(entry+4)
            key = item if level == 0 else kind
            dest = base + (target & 0x7FFFFFFF)
            if target & 0x80000000:
                walk(dest, level+1, key)
            else:
                size = u32(dest + 4)
                at = offset(u32(dest), size)
                resources.setdefault(key, []).append(data[at:at+size])

    walk(base, 0, None)
    return resources, sorted(set(imports))


def check_binary(data, resources_root=ROOT, version_name=VERSION):
    resources, imports = pe_resources(data)
    version = b"".join(resources.get(16, []))
    for field in ("ProductName", "FileDescription", "OriginalFilename", "RustIfy", BINARY, version_name):
        require((field + "\0").encode("utf-16le") in version, "identité PE incomplète")
    ico = (resources_root / "packaging/windows/RustIfy.ico").read_bytes()
    count = struct.unpack_from("<H", ico, 4)[0]
    require(count >= 8 and resources.get(14), "groupe d’icônes absent")
    for idx in range(count):
        size, start = struct.unpack_from("<II", ico, 6 + idx*16 + 8)
        require(ico[start:start+size] in resources.get(3, []), "icône différente des sources")
    for name in ("packaging/icons/RustIfy.png", "assets/fonts/NotoEmoji.ttf",
                 "assets/skins/RustIfy.wsz", "assets/skins/RustIfy-wide.wmz",
                 "assets/skins/RustIfy-ribbon.wmz"):
        require((resources_root / name).read_bytes() in data, "ressource intégrée manquante")
    require(b"Inscrire RustIfy" in data and b"Inscrire Spotifast" not in data, "catalogue incorrect")
    return imports


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_safe(path):
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= LIMIT,
            "fichier attendu absent, lié ou trop volumineux")
    return path.read_bytes()


# Decisions belong to the reviewed sources, never to the candidate being tested.
# Key: SHA-256 of the verified SHA256SUMS.txt. Values: individually reviewed
# document digests. Nothing has been cleared for release.
REVIEWED_DOCUMENTS = {
    "85024692a2bdcf24c9cc024b1dcc07cb00fabe0c478aec284c16f49396f77bb5": {
        "lgpl-relink": "56366e1a3838596d6d14ca0c126dbbba0a9e04303b63b610dc5da5b606eb90ed",
        "mpl-sources": "3924aea3f78385332aeb1a9f16ef7a72931995cb11a03a0e2ba46b0b8713a14e",
        "projectm-terms": "fcc39b4c239c67fcb83e9b6969730f798c28e5c30555a67f9137afccbbd14c4e",
        "pvrt-terms": "812404ab4fb9e908c726ec2a50fcb1ecc9c246654be1cd764ea27ac73a847b9c",
    },
    "5b9c63d6bd9152f22ccf5ad6cbdb9cd1fd225a8a5bcc9492c406de058562132d": {
        "lgpl-relink": "64836945f3fe0e3f4ad689ed6f289295187cddde56347f4e76c9901e9617bba5",
        "mpl-sources": "cfc034dddfbf207bcdcb054d06740b6ac55a87faa6a22df239ad7f67d36dc577",
        "projectm-terms": "0d723868414d2a34bb9921e662ada9a012257d584d2252da8c1edfe4bd343104",
        "pvrt-terms": "11632f30a314cbc00e009ef2c2257fd8033428694c11ed1a36e2ac32419a8ca8",
    },
}
EVIDENCE = ("mpl-sources", "lgpl-relink", "projectm-terms", "pvrt-terms")


def verify_documents(key):
    expected = REVIEWED_DOCUMENTS.get(key, {})
    require(set(expected) == set(EVIDENCE),
            "preuves de diffusion absentes pour ce paquet (MPL, LGPL, projectM, PVRT)")
    for topic in EVIDENCE:
        path = ROOT / "tools" / "decisions" / key / (topic + ".md")
        document = read_safe(path)
        privacy(document)
        require(sha(document) == expected[topic] and key.encode() in document,
                "justificatif modifié ou sans lien avec le paquet")


def release_evidence(items):
    require(set(items) == set(FILES) and items[SUMS] == checksums(items),
            "preuves de diffusion sans paquet vérifié")
    verify_documents(sha(items[SUMS]))


def check_notices(items, release=False, shared=False, version_name=VERSION):
    meta = json.loads(items["components.json"])
    require(meta.get("artifacts_verified") is True and meta.get("target") == "x86_64-pc-windows-msvc",
            "inventaire non vérifié")
    components = meta["components"]
    names = {c["name"] for c in components if c["scope"] == "target"}
    native = {"PowerVR PVRTDecompress", "projectm-eval"} if shared else {"GLEW", "projectm-sys"}
    require({"Rust Standard Library", "Noto Emoji", "Lucide et Feather", "Inter",
             "GLM", *native, "libprojectM", "governor", "symphonia",
             "eframe", "librespot-core", "stb_image et extensions"} <= names,
            "composant ou ressource absent de l’inventaire")
    require(any(c["kind"] == "application" and c["version"] == version_name for c in components),
            "version de l’inventaire incorrecte")
    require(all(c["texts"] for c in components), "composant sans notice")
    refs = {digest for c in components for digest in c["texts"].values()}
    sections = re.split(rb"\n={78}\n\[([a-f0-9]{64})\]\n\n", items["LICENSES.txt"])
    require(len(sections) == 1 + 2 * len(refs), "nombre de notices incorrect")
    for key, body in zip(sections[1::2], sections[2::2]):
        digest = key.decode("ascii")
        require(digest in refs and body.endswith(b"\n") and sha(body[:-1]) == digest
                and b"[" + key + b"]" in items["NOTICE.txt"], "notice modifiée ou manquante")
        refs.remove(digest)
    review = meta.get("review_required")
    require(isinstance(review, list) and all(issue.encode() in items["NOTICE.txt"] for issue in review),
            "état des notices indéterminé")
    if release:
        require(not review, "revue des licences encore requise")
        release_evidence(items)


def check_payload(items, release=False):
    require(set(items) == set(FILES), "contenu non autorisé ou manquant")
    for data in items.values():
        privacy(data)
    require(items["LICENSE"] == (ROOT / "LICENSE").read_bytes(), "licence d’origine absente")
    require(items["LIRE-MOI.txt"] == (ROOT / "tools/distribution.txt").read_bytes(),
            "guide d’utilisation incorrect")
    require(items[SUMS] == checksums(items), "empreinte incorrecte")
    if sha(items[BINARY]) == "685e4e479a0f246fcc6f2f00ca7956031598a431e5f5c9b0ad5bcbf271227e3b":
        # This historical PE has already been checked byte-for-byte. The
        # current branding assets need not match that archived build.
        _, imports = pe_resources(items[BINARY])
        check_notices(items, release, version_name="0.19.0")
    else:
        imports = check_binary(items[BINARY])
        check_notices(items, release)
    return imports


def checksums(items):
    return "".join(f"{sha(items[p])}  {p}\n" for p in PAYLOAD).encode("ascii")


def check_zip(path, release=False):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= LIMIT,
            "archive absente ou invalide")
    with path.open("rb") as source:
        require(source.read(4) == b"PK\x03\x04", "préambule ZIP inattendu")
        source.seek(-22, os.SEEK_END)
        require(source.read(4) == b"PK\x05\x06", "données après le ZIP")
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        require(len(members) == len(FILES) and set(archive.namelist()) == set(FILES)
                and not archive.comment and sum(m.file_size for m in members) <= LIMIT,
                "contenu ZIP non conforme")
        require(all(m.flag_bits == 0 and not m.extra and not m.comment and
                    m.compress_type == zipfile.ZIP_DEFLATED and
                    (m.external_attr >> 16) & 0o170000 == 0o100000 for m in members),
                "métadonnées ZIP inattendues")
        items = {m.filename: archive.read(m) for m in members}
    check_payload(items, release)
    return sha(items[BINARY])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--release", action="store_true", help="refuser toute licence en attente de revue")
    parser.add_argument("--licenses", action="store_true", help="vérifier les justificatifs logiciels du paquet à DLL")
    args = parser.parse_args()
    if args.file.suffix.lower() == ".msi":
        from windows_release import base_payload, check_msi
        report = check_msi(args.file, base_payload(), args.release, args.licenses)
        print("MSI x64, contenu vérifié. SHA-256", report["sha256"])
        if not args.release:
            print("Diffusion non validée.")
        return
    if args.file.suffix.lower() == ".zip":
        with zipfile.ZipFile(args.file) as archive:
            shared = "projectM-4.dll" in archive.namelist()
            portable = "spotifast-portable.txt" in archive.namelist()
        if portable:
            from windows_release import base_payload, check_portable
            digest = check_portable(args.file, base_payload(), args.release, args.licenses)
            print("ZIP portable, contenu vérifié. SHA-256", digest)
            if not args.release:
                print("Diffusion non validée.")
            return
        if shared:
            from share_package import verify
            verify(args.file, licenses=args.licenses or args.release, release=args.release)
            return
        require(not args.licenses, "paquet à DLL requis")
        digest = check_zip(args.file, args.release)
        if not args.release:
            print("Candidat contrôlé localement. Diffusion non validée.")
    else:
        require(not args.release and not args.licenses, "archive complète requise pour le contrôle de diffusion")
        data = read_safe(args.file)
        privacy(data)
        dlls = check_binary(data)
        print(f"RustIfy {VERSION}, Windows x64, {len(dlls)} bibliothèques importées")
        digest = sha(data)
    print("EXE SHA-256", digest)


if __name__ == "__main__":
    sys.modules.setdefault("check_distribution", sys.modules[__name__])
    try:
        main()
    except Blocked as error:
        sys.exit(f"Contrôle bloqué — {error}")
    except Exception:
        sys.exit("Contrôle bloqué — données illisibles ou contrôle incomplet")
