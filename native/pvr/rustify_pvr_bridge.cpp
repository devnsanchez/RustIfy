// SPDX-License-Identifier: MIT
// RustIfy, 2026-12-28. Keep the SDK and its exceptions behind a C entry point.
#include "powervr/PVRTDecompress.h"

extern "C" int rustify_pvrtc_decode(const void* blocks, unsigned bytes, unsigned bpp,
                                    unsigned width, unsigned height, unsigned char* pixels) noexcept
{
    try {
        return pvr::PVRTDecompressPVRTC(blocks, bpp == 2, width, height, pixels) == bytes;
    } catch (...) {
        // A failed allocation is an image load failure, not a C++ exception in C.
        return 0;
    }
}
