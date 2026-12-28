"""Materialize the pinned, editable DLL sources. No installation or network."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

from check_distribution import ROOT, privacy, require
from relink_rustify import PM, EVAL, EVAL_DIR, export, snapshot, fingerprint

FILES = (
    "CMakeLists.txt", "LICENSE.txt", "COPYING", "AUTHORS.txt", "config.h.cmake.in",
    "features.cmake", "cmake", "src/CMakeLists.txt", "src/libprojectM", "src/api",
    "src/sdl-test-ui/CMakeLists.txt", "src/playlist/CMakeLists.txt", "presets/CMakeLists.txt",
    "vendor/CMakeLists.txt", "vendor/glm", "vendor/hlslparser", "vendor/glad",
    "vendor/stb_image", EVAL_DIR,
)
EXCLUDE = ("cmake/FindSphinx.cmake", "vendor/stb_image/stbi_pvr.h",
           "vendor/stb_image/stbi_pvr_c.h", "vendor/stb_image/pvr_helper.h")
EVAL_FILES = ("CMakeLists.txt", "LICENSE.md", "cmake", "projectm-eval")


def prepare(repo, dest):
    repo = repo.resolve()
    require(dest.resolve() == dest.absolute() and dest.absolute().is_relative_to(ROOT / "target")
            and (not dest.exists() or not any(dest.iterdir())), "répertoire vide requis sous target")
    dest.mkdir(parents=True, exist_ok=True)
    pm = dest / "projectM"
    export(repo, PM, pm, {EVAL_DIR: EVAL}, FILES, EXCLUDE)
    export(repo / EVAL_DIR, EVAL, pm / EVAL_DIR, {}, EVAL_FILES)
    subprocess.run([sys.executable, "-B", ROOT / "native/pvr/apply.py", pm], check=True)
    shutil.copyfile(ROOT / "tools/Rebuild-projectM.ps1", dest / "Rebuild-projectM.ps1")
    entries = snapshot(dest)
    for name in entries:
        data = (dest / name).read_bytes()
        if data:
            privacy(data)
    print("Sources de la DLL", len(entries), fingerprint(entries))


def default_checkout():
    home = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    matches = list(home.glob("git/checkouts/projectm-rs-*/93852ff/projectm-sys/libprojectM"))
    require(len(matches) == 1, "indiquer une copie locale de projectM et du sous-module projectm-eval")
    return matches[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--checkout", type=Path)
    args = parser.parse_args()
    prepare(args.checkout or default_checkout(), args.dest)
