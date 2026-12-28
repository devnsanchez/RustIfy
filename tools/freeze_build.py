"""Make one isolated build snapshot or check it before reusing a work directory."""
import argparse
import json
from pathlib import Path
import re

from check_distribution import ROOT, require, read_safe
from prepare_projectm import prepare, default_checkout
from relink_rustify import SOURCE_DIRS, export, fingerprint, git, snapshot, write_file
from share_package import native_files


def freeze(work, revision=None, checkout=None, local=False):
    require(not work.exists(), "répertoire de compilation déjà utilisé")
    frozen = work / "frozen"
    if revision:
        require(re.fullmatch(r"[a-f0-9]{40}", revision), "révision Git complète requise")
        export(ROOT, revision, frozen, {}, SOURCE_DIRS)
    else:
        tracked = git(ROOT, "ls-files", "-z", "--", *SOURCE_DIRS)
        if local:
            tracked += git(ROOT, "ls-files", "-z", "--others", "--exclude-standard",
                           "--", "src/*.rs", "assets/icons/*.svg")
        for raw in filter(None, tracked.split(b"\0")):
            name = raw.decode("utf-8")
            path = ROOT / name
            require(path.resolve() == path, "lien interdit dans les sources")
            write_file(frozen, name, path.read_bytes())
        require(all((ROOT / n).read_bytes() == (frozen / n).read_bytes()
                    for n in snapshot(frozen)), "source modifiée pendant la copie")
    require((frozen / "src/milkdrop/engine/api.rs").is_file(), "interface C non enregistrée")
    write_file(work, "inputs.json", json.dumps(snapshot(frozen), sort_keys=True).encode())
    prepare(checkout or default_checkout(), work / "source")


def check(work):
    files = snapshot(work / "frozen")
    require(bool(files) and files == json.loads(read_safe(work / "inputs.json")),
            "instantané de compilation modifié")
    native_files(work / "source")
    print("Sources et ressources figées", len(files), fingerprint(files))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("work", type=Path)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--local", action="store_true")
    cli.add_argument("--revision")
    cli.add_argument("--checkout", type=Path)
    args = cli.parse_args()
    base = args.work.absolute()
    require(base.parent == ROOT / "target" and base.resolve() == base
            and re.fullmatch(r"share(?:-[a-zA-Z0-9_-]+)?", base.name), "dossier de travail incorrect")
    if not args.check:
        freeze(base, args.revision, args.checkout, args.local)
    check(base)
