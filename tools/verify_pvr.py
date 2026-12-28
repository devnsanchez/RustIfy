"""Match MSVC x64 PVR functions and their direct calls in the actual DLL."""
import argparse
from pathlib import Path
import struct

from check_distribution import require, sha
from review_native import u16, u32, unrelocated


def locate(obj, name, image, code):
    require(u16(obj, 0) == 0x8664 and u16(obj, 16) == 0, "objet x64 attendu")
    table, count = u32(obj, 8), u32(obj, 12)
    index, hits = 0, []
    while index < count:
        pos = table + 18 * index
        value, section, kind, _, aux = struct.unpack_from("<IhHBB", obj, pos+8)
        index += aux+1
        if section <= 0 or kind != 32:
            continue
        if u32(obj, pos):
            label = obj[pos:pos+8].rstrip(b"\0")
        else:
            start = table + count*18 + u32(obj, pos+4)
            label = obj[start:obj.index(b"\0", start)]
        if label != name:
            continue
        h = 20 + 40*(section-1)
        size, raw, rel, _, n = struct.unpack_from("<IIIIH", obj, h+16)
        require(not value and section <= u16(obj, 2) and u32(obj, h+36) & 0x20
                and size > 4*n+32 and raw+size <= len(obj), "section COFF inattendue")
        require(all(u16(obj, rel+10*i+8) == 4 for i in range(n)), "REL32 attendu")
        offsets = sorted(u32(obj, rel+10*i) for i in range(n))
        expected = unrelocated(obj[raw:raw+size], offsets)
        a, b = max(zip([0]+[x+4 for x in offsets], offsets+[size]), key=lambda p: p[1]-p[0])
        pos = image.find(expected[a:b], code[0], code[1])
        while pos >= 0:
            p = pos-a
            if (code[0] <= p and p+size <= code[1]
                    and unrelocated(image[p:p+size], offsets) == expected):
                calls = {p+x+4 + struct.unpack_from("<i", image, p+x)[0]
                         for x in offsets if x and image[p+x-1] in (0xE8, 0xE9)}
                hits.append((p, calls, size-4*n, sha(expected)))
            pos = image.find(expected[a:b], pos+1, code[1])
    require(len(hits) == 1, "fonction PVR absente ou ambiguë")
    return hits[0]


def verify_pvr(build, dll):
    pe = u32(dll, 60)
    start = pe+24+u16(dll, pe+20)
    text = [i for i in range(start, start+40*u16(dll, pe+6), 40)
            if dll[i:i+8] == b".text\0\0\0" and u32(dll, i+36) & 0x20000000]
    require(len(text) == 1, "section de code non vérifiée")
    length, off = struct.unpack_from("<II", dll, text[0]+16)
    root = build / "vendor/stb_image/CMakeFiles/stb_image.dir"
    hits = {}
    for symbol, filename in [
        (b"stbi__pvr_load", "stb_image.c.obj"),
        (b"rustify_pvr_header", "stb_image.c.obj"),
        (b"rustify_pvrtc_decode", "rustify_pvr_bridge.cpp.obj"),
        (b"?PVRTDecompressPVRTC@pvr@@YAIPEBXIIIPEAE@Z", "powervr/PVRTDecompress.cpp.obj"),
    ]:
        hits[symbol] = locate((root / filename).read_bytes(), symbol, dll, (off, off+length))
    reader, header, bridge, sdk = hits.values()
    require({bridge[0], header[0]} <= reader[1] and sdk[0] in bridge[1],
            "liaison du décodeur MIT non confirmée")
    return hits


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("build", type=Path)
    folder = cli.parse_args().build
    image = (folder / "src/libprojectM/projectM-4.dll").read_bytes()
    for symbol, (offset, _, n, digest) in verify_pvr(folder, image).items():
        print(symbol.decode(), offset, n, digest)
    print("Appels vérifiés, SHA-256 de la DLL", sha(image))
