// SPDX-License-Identifier: MIT
// Offline CPU tests. All textures are synthetic and kept in the test directory.
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "stb_image.h"
#include "powervr/PVRTDecompress.h"

using Bytes = std::vector<unsigned char>;
static int checks;
#define CHECK(expr) do { ++checks; if (!(expr)) { std::fprintf(stderr, "PVR check failed at %d\n", __LINE__); std::exit(1); } } while (0)

static void put(Bytes& image, int pos, unsigned n)
{
    for (int i = 0; i != 4; ++i) image[pos+i] = static_cast<unsigned char>(n >> (8*i));
}

static Bytes texture(int kind, int w, int h, int bits)
{
    int total = (bits < 8 ? std::max(w, bits == 2 ? 16 : 8) * std::max(h, 8) : w*h) * bits / 8;
    Bytes image(52 + total);
    put(image, 0, 52);
    put(image, 4, h);
    put(image, 8, w);
    put(image, 16, kind | 0x8000);
    put(image, 20, total);
    put(image, 24, bits);
    put(image, 44, 0x21525650);
    put(image, 48, 1);
    for (int i = 0; i < total; ++i) image[52+i] = static_cast<unsigned char>((i * 109 + 73) ^ (i >> 2));
    return image;
}

struct Reader {
    const Bytes &input;
    int pos;
};

static int read_bytes(void *ptr, char *out, int length)
{
    auto& r = *static_cast<Reader *>(ptr);
    int count = std::min(length, int(r.input.size()) - r.pos);
    std::memcpy(out, r.input.data()+r.pos, count);
    r.pos += count;
    return count;
}
static void skip_bytes(void *ptr, int n) { static_cast<Reader *>(ptr)->pos += n; }
static int end_bytes(void *ptr)
{
    auto& r = *static_cast<Reader *>(ptr);
    return r.pos >= int(r.input.size());
}

static void verify(const Bytes& file, int w, int h, int channels, int bits)
{
    const unsigned char *src = file.data();
    int len = int(file.size()), x = 0, y = 0, n = 0, compressed = -1;
    CHECK(stbi_test_from_memory(src, len) == STBI_pvr);
    CHECK(stbi__pvr_test_memory(src, len));
    CHECK(stbi__pvr_info_from_memory(src, len, &x, &y, &n, &compressed));
    CHECK(w == x && h == y && n == channels && compressed == (bits < 8));
    CHECK(stbi_info_from_memory(src, len, &x, &y, &n));
    CHECK(w == x && h == y && n == channels);
    Bytes expected(w*h*channels);
    if (bits < 8) {
        CHECK(pvr::PVRTDecompressPVRTC(src + 52, bits == 2, w, h, expected.data()) > 0);
    } else {
        std::memcpy(expected.data(), src + 52, expected.size());
    }
    for (int req = 0; req <= 4; ++req) {
        int out = req ? req : channels;
        auto *decoded = stbi_load_from_memory(src, len, &x, &y, &n, req);
        CHECK(decoded && w == x && h == y && n == out);
        void *direct = stbi__pvr_load_from_memory(src, len, &x, &y, &n, req);
        CHECK(direct && n == out && !std::memcmp(decoded, direct, w*h*out));
        if (out == channels) CHECK(!std::memcmp(decoded, expected.data(), expected.size()));
        if (out == 4 && channels < 4) {
            for (int i = 0; i < w*h; ++i) {
                const unsigned char *in = &expected[channels*i], *px = decoded + 4*i;
                CHECK(px[0] == in[0] && px[1] == in[channels == 3] && px[2] == in[channels == 3 ? 2 : 0]);
                CHECK(px[3] == (channels == 2 ? in[1] : 255));
            }
        }
        stbi_image_free(decoded);
        stbi_image_free(direct);
    }
    stbi_io_callbacks io = {read_bytes, skip_bytes, end_bytes};
    Reader reader = {file, 0};
    CHECK(stbi__pvr_test_callbacks(&io, &reader));
    reader.pos = 0;
    CHECK(stbi__pvr_info_from_callbacks(&io, &reader, &x, &y, &n, &compressed));
    CHECK(n == channels && compressed == (bits < 8));
    reader.pos = 0;
    auto *result = stbi__pvr_load_from_callbacks(&io, &reader, &x, &y, &n, 0);
    CHECK(result && !std::memcmp(result, expected.data(), expected.size()));
    stbi_image_free(result);
    reader.pos = 0;
    result = stbi_load_from_callbacks(&io, &reader, &x, &y, &n, 0);
    CHECK(result && !std::memcmp(result, expected.data(), expected.size()));
    stbi_image_free(result);
}

static void disk(const Bytes& input)
{
    const char *path = "pvr-fixture-local.pvr";
    FILE *f = std::fopen(path, "wbx");
    CHECK(f && std::fwrite(input.data(), 1, input.size(), f) == input.size());
    std::fclose(f);
    int x, y, n, compressed;
    CHECK(stbi__pvr_test_filename(path));
    CHECK(stbi__pvr_info_from_path(path, &x, &y, &n, &compressed));
    CHECK(x == 16 && y == 16 && n == 4 && compressed);
    void *result = stbi__pvr_load_from_path(path, &x, &y, &n, 4);
    CHECK(result);
    stbi_image_free(result);
    f = std::fopen(path, "rb");
    CHECK(f && stbi__pvr_test_file(f) && std::ftell(f) == 0);
    CHECK(stbi__pvr_info_from_file(f, &x, &y, &n, &compressed) && std::ftell(f) == 0);
    result = stbi__pvr_load_from_file(f, &x, &y, &n, 0);
    CHECK(result);
    stbi_image_free(result);
    std::fclose(f);
    CHECK(!std::remove(path));
}

int main()
{
    const int raw[] = {2, 2, 4, 2, 0, 3, 1, 2};
    for (int i = 0; i < 8; ++i) {
        if (!raw[i]) continue;
        Bytes image = texture(0x10+i, 7, 5, 8*raw[i]);
        put(image, 12, 1);
        image.insert(image.end(), 8, 0xff);
        put(image, 20, unsigned(image.size()) - 52);
        verify(image, 7, 5, raw[i], 8*raw[i]);
    }
    for (int bits : {2, 4}) {
        const int kind = bits == 2 ? 0x18 : 0x19;
        for (int width : {1, 4, 8, 16, 32, 64}) {
            for (int height : {1, 8, 16, 32}) {
                Bytes image = texture(kind, width, height, bits);
                verify(image, width, height, 4, bits);
                int x, y, n;
                CHECK(!stbi__pvr_load_from_memory(image.data(), int(image.size())-1, &x, &y, &n, 4));
            }
        }
        Bytes red = texture(kind, 16, 16, bits);
        for (int i = 52; i < int(red.size()); i += 8) {
            put(red, i, 0);
            put(red, i+4, 0xfc00fc00u);
        }
        int x, y, n;
        auto *pixels = stbi_load_from_memory(red.data(), int(red.size()), &x, &y, &n, 4);
        CHECK(pixels && x == 16 && y == 16 && n == 4);
        for (int i = 0; i < 256; ++i) CHECK(!std::memcmp(pixels + i*4, "\xff\0\0\xff", 4));
        stbi_image_free(pixels);
        disk(red);
        for (int pos : {0, 4, 8, 16, 20, 24, 44}) {
            Bytes bad = red;
            put(bad, pos, pos == 20 ? 2 : 0x7fffffffu);
            CHECK(!stbi__pvr_load_from_memory(bad.data(), int(bad.size()), &x, &y, &n, 0));
        }
    }
    std::printf("PVR: 7 raw formats, 2 PVRTC formats, 48 compressed sizes, %d checks passed\n", checks);
}
