"""Install the MIT PVR reader in a disposable copy of projectM, fully offline."""
import hashlib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SDK_COMMIT = "eadb2b7a7a5fc2432ead5ee64c6155e11764370c"
SDK = {
    "LICENSE.md": "b1aea79afab593649ede742eccbb7feb74d216d52d120b99c4d349133871ba9f",
    "PVRTDecompress.cpp": "74559c5a4b8161aafce1ebe984bf8060896feaa81276b614491dbee755d6e4c7",
    "PVRTDecompress.h": "67123a36b99df380af76a65f3dfa3a7f368a153f5401b36a9ff1ed233cee6f5f",
}
REMOVED = {
    "stbi_pvr_c.h": "dc149c5bec2aa7f0a1aa98d35a4e14d30c70a0e63eadcaa1991e7e3017441847",
    "stbi_pvr.h": "6cdf41e459841706a5de33af4b69b78e8e6a38da74e860f29e12d6437a9c7e12",
    "pvr_helper.h": "af692dfd7ce27eac515e070b82f79412f062fd13f23bad4c1afd4a552ca51ffe",
}
ORIGINAL = {
    "stb_image.h": "6b53283fe10a1565903bf94e3320898919c127c995f31c98a6656cbd36c15c09",
    "CMakeLists.txt": "c9509b49b404f03f58b27a3f829ae0601024fa0ada7a1023c882bf9e2801c3d2",
}
ADAPTER = ("rustify_pvr.h", "rustify_pvr_reader.h", "rustify_pvr_bridge.cpp")
STAMP = " RustIfy modified 2026-12-28: replace legacy PVR code with the MIT PowerVR SDK reader.\n"
SOURCE = "$" + "{CMAKE_CURRENT_SOURCE_DIR}/"
REPLACEMENTS = {
    "stb_image.h": [
        ('#include "stbi_pvr.h"', '#include "rustify_pvr.h"'),
        ('#include "stbi_pvr_c.h"', '#include "rustify_pvr_reader.h"'),
    ],
    "CMakeLists.txt": [
        (SOURCE + "pvr_helper.h", SOURCE + "rustify_pvr_bridge.cpp\n        " +
         SOURCE + "powervr/PVRTDecompress.cpp\n        " + SOURCE + "powervr/PVRTDecompress.h"),
        (SOURCE + "stbi_pvr.h", SOURCE + "rustify_pvr.h"),
        (SOURCE + "stbi_pvr_c.h", SOURCE + "rustify_pvr_reader.h"),
    ],
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    require(path.is_file() and path.absolute() == path.resolve() and path.stat().st_nlink == 1,
            "Expected a regular file in a private source copy")
    return path.read_bytes().replace(b"\r\n", b"\n")


def patch(name, data):
    stamp = (("#" if name == "CMakeLists.txt" else "//") + STAMP).encode()
    already = data.startswith(stamp)
    original = data[len(stamp):] if already else data
    for old, new in REPLACEMENTS[name]:
        if already:
            original = original.replace(new.encode(), old.encode())
    require(sha(original) == ORIGINAL[name], "Unknown projectM source revision or local edit")
    modified = original
    for old, new in REPLACEMENTS[name]:
        require(modified.count(old.encode()) == 1, "Ambiguous projectM patch")
        modified = modified.replace(old.encode(), new.encode())
    return stamp + modified


def apply(source):
    root = Path(source).absolute()
    dest = root / "vendor" / "stb_image"
    parts = {s.casefold() for s in root.parts}
    require(not parts.intersection({".git", ".cargo", "checkouts", "registry", "dist", "distribution"})
            and not (root / ".git").exists() and not (root.parent / ".git").exists()
            and dest.is_dir() and dest.resolve() == dest and not (dest / ".git").exists()
            and not root.is_relative_to(HERE.parent.parent / "target/public"),
            "Expected a clean copy of libprojectM outside Git and Cargo caches")
    require(sha(read(dest / "stb_image.c")) ==
            "40bcca3eb0e068d731e636dd0a5111e1fedccc46fdf76d360bea6c3ac31b4477",
            "Unexpected stb_image entry point")
    edits = {name: patch(name, read(dest / name)) for name in ORIGINAL}
    files = {name: read(HERE / name) for name in ADAPTER}
    for name, digest in SDK.items():
        payload = read(HERE / "powervr" / name)
        require(sha(payload) == digest, "PowerVR SDK integrity mismatch")
        files["powervr/" + name] = payload
    for name, digest in REMOVED.items():
        if (dest / name).exists():
            require(sha(read(dest / name)) == digest, "Unexpected legacy file")
    for name, data in files.items():
        if (dest / name).exists():
            require(read(dest / name) == data, "Conflicting PVR source")
    sdk = dest / "powervr"
    require(sdk.resolve() == sdk, "Unexpected SDK path")
    sdk.mkdir(exist_ok=True)
    for name, data in files.items():
        if not (dest / name).exists():
            with (dest / name).open("xb") as fp:
                fp.write(data)
    for name, data in edits.items():
        if read(dest / name) != data:
            (dest / name).write_bytes(data)
    for name in REMOVED:
        (dest / name).unlink(missing_ok=True)
    require(not any((dest / name).exists() for name in REMOVED), "Legacy PVR source present")
    for name, data in {**edits, **files}.items():
        require(read(dest / name) == data, "Patch validation failed")
    return {name: sha(data) for name, data in {**edits, **files}.items()}


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "Usage: python -B native/pvr/apply.py <libprojectM-copy>")
        installed = apply(sys.argv[1])
        print(f"PowerVR SDK {SDK_COMMIT}: {len(installed)} verified files")
    except ValueError as error:
        sys.exit(str(error))
    except OSError:
        sys.exit("Cannot read or write the isolated projectM source copy")
