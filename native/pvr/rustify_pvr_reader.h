// SPDX-License-Identifier: MIT
// RustIfy, 2026-12-28. PVR v2 reader for the projectM stb_image extension.
// Layout and OpenGL format numbers: Imagination Native SDK, FileDefinesPVR.h.
// Read little-endian fields explicitly, independently of structure packing.
#ifdef __cplusplus
extern "C"
#endif
int rustify_pvrtc_decode(const void *, unsigned, unsigned, unsigned, unsigned, unsigned char *);

typedef struct {
    int width, height, channels, length;
    unsigned pvrtc_bits;
} rustify_pvr_level;

static unsigned rustify_le32(const stbi_uc *p)
{
    return (unsigned)p[0] | ((unsigned)p[1] << 8) | ((unsigned)p[2] << 16) | ((unsigned)p[3] << 24);
}

static int rustify_pvr_magic(const stbi_uc *p)
{
    return rustify_le32(p) == 52 && memcmp(p + 44, "PVR!", 4) == 0;
}

static int stbi__pvr_test(stbi__context *s)
{
    stbi_uc prefix[48];
    int recognized = stbi__getn(s, prefix, sizeof prefix) && rustify_pvr_magic(prefix);
    stbi__rewind(s);
    return recognized;
}

static int rustify_pvr_header(stbi__context *s, rustify_pvr_level *level)
{
    // Bytes per pixel for the seven uncompressed OpenGL formats.
    // Packed 4444, 5551 and 565 remain two raw bytes as in projectM's API.
    static const unsigned char sizes[] = { 2, 2, 4, 2, 0, 3, 1, 2 };
    stbi_uc header[52];
    unsigned w, h, kind, bits, declared;
    if (!stbi__getn(s, header, sizeof header) || !rustify_pvr_magic(header)) return 0;
    h = rustify_le32(header + 4);
    w = rustify_le32(header + 8);
    kind = header[16];
    declared = rustify_le32(header + 20);
    bits = rustify_le32(header + 24);
    if (!w || !h || w > STBI_MAX_DIMENSIONS || h > STBI_MAX_DIMENSIONS ||
        !stbi__mad3sizes_valid((int)w, (int)h, 4, 0)) return 0;
    level->width = (int)w;
    level->height = (int)h;
    if (kind == 0x18 || kind == 0x19) {
        // PVRTC1 stores a minimum of two words in each dimension, including tiny mips.
        unsigned bpp = kind == 0x18 ? 2 : 4;
        unsigned min_width = bpp == 2 ? 16 : 8;
        if (bits != bpp || (w & (w - 1)) || (h & (h - 1))) return 0;
        if (w < min_width) w = min_width;
        if (h < 8) h = 8;
        if (!stbi__mad3sizes_valid((int)w, (int)h, 4, 0)) return 0;
        level->pvrtc_bits = bpp;
        level->channels = 4;
        level->length = (int)(w * h / (8 / bpp));
    } else {
        if (kind < 0x10 || kind >= 0x18 || !sizes[kind - 0x10]) return 0;
        level->channels = sizes[kind - 0x10];
        if (bits != 8u * level->channels) return 0;
        level->pvrtc_bits = 0;
        level->length = level->width * level->height * level->channels;
    }
    return !declared || declared >= (unsigned)level->length;
}

static void rustify_pvr_describe(const rustify_pvr_level *level, int *x, int *y, int *n, int *compressed)
{
    if (x) *x = level->width;
    if (y) *y = level->height;
    if (n) *n = level->channels;
    if (compressed) *compressed = level->pvrtc_bits != 0;
}

static int stbi__pvr_info(stbi__context *s, int *x, int *y, int *n, int *compressed)
{
    rustify_pvr_level level;
    if (!rustify_pvr_header(s, &level)) {
        stbi__rewind(s);
        return 0;
    }
    rustify_pvr_describe(&level, x, y, n, compressed);
    return 1;
}

static void *stbi__pvr_load(stbi__context *s, int *x, int *y, int *n, int requested)
{
    rustify_pvr_level level;
    stbi_uc *pixels;
    if (requested < 0 || requested > 4 || !rustify_pvr_header(s, &level)) return NULL;
    if (!s->io.read && s->img_buffer_end - s->img_buffer < level.length) return NULL;
    pixels = (stbi_uc *)stbi__malloc(level.length);
    if (!pixels) return NULL;
    if (!stbi__getn(s, pixels, level.length)) {
        STBI_FREE(pixels);
        return NULL;
    }
    if (level.pvrtc_bits) {
        stbi_uc *rgba = (stbi_uc *)stbi__malloc_mad3(level.width, level.height, 4, 0);
        int ok = rgba && rustify_pvrtc_decode(pixels, level.length, level.pvrtc_bits,
                                              level.width, level.height, rgba);
        STBI_FREE(pixels);
        if (!ok) {
            STBI_FREE(rgba);
            return NULL;
        }
        pixels = rgba;
    }
    s->img_x = level.width;
    s->img_y = level.height;
    s->img_n = level.channels;
    if (requested && requested != level.channels) {
        pixels = stbi__convert_format(pixels, level.channels, requested, level.width, level.height);
        if (!pixels) return NULL;
        level.channels = requested;
    }
    rustify_pvr_describe(&level, x, y, n, NULL);
    return pixels;
}

int stbi__pvr_test_memory(const stbi_uc *bytes, int len)
{
    return bytes && len >= 48 && rustify_pvr_magic(bytes);
}

int stbi__pvr_info_from_memory(const stbi_uc *bytes, int len, int *x, int *y, int *n, int *compressed)
{
    stbi__context input;
    if (!bytes || len < 52) return 0;
    stbi__start_mem(&input, bytes, len);
    return stbi__pvr_info(&input, x, y, n, compressed);
}

void *stbi__pvr_load_from_memory(const stbi_uc *bytes, int len, int *x, int *y, int *n, int requested)
{
    stbi__context input;
    if (!bytes || len < 52) return NULL;
    stbi__start_mem(&input, bytes, len);
    return stbi__pvr_load(&input, x, y, n, requested);
}

int stbi__pvr_test_callbacks(const stbi_io_callbacks *io, void *user)
{
    stbi__context input;
    stbi__start_callbacks(&input, (stbi_io_callbacks *)io, user);
    return stbi__pvr_test(&input);
}

int stbi__pvr_info_from_callbacks(const stbi_io_callbacks *io, void *user,
                                  int *x, int *y, int *n, int *compressed)
{
    stbi__context input;
    stbi__start_callbacks(&input, (stbi_io_callbacks *)io, user);
    return stbi__pvr_info(&input, x, y, n, compressed);
}

void *stbi__pvr_load_from_callbacks(const stbi_io_callbacks *io, void *user,
                                    int *x, int *y, int *n, int requested)
{
    stbi__context input;
    stbi__start_callbacks(&input, (stbi_io_callbacks *)io, user);
    return stbi__pvr_load(&input, x, y, n, requested);
}

#ifndef STBI_NO_STDIO
int stbi__pvr_test_file(FILE *file)
{
    stbi_uc prefix[48];
    fpos_t pos;
    int result;
    if (!file || fgetpos(file, &pos)) return 0;
    result = fread(prefix, 1, sizeof prefix, file) == sizeof prefix && rustify_pvr_magic(prefix);
    return !fsetpos(file, &pos) && result;
}

int stbi__pvr_test_filename(const char *path)
{
    FILE *file = stbi__fopen(path, "rb");
    int result = stbi__pvr_test_file(file);
    if (file) fclose(file);
    return result;
}

int stbi__pvr_info_from_file(FILE *file, int *x, int *y, int *n, int *compressed)
{
    stbi_uc header[52];
    fpos_t pos;
    int ok;
    if (!file || fgetpos(file, &pos)) return 0;
    ok = fread(header, 1, sizeof header, file) == sizeof header;
    return !fsetpos(file, &pos) && ok &&
        stbi__pvr_info_from_memory(header, sizeof header, x, y, n, compressed);
}

int stbi__pvr_info_from_path(const char *path, int *x, int *y, int *n, int *compressed)
{
    FILE *file = stbi__fopen(path, "rb");
    int ok = stbi__pvr_info_from_file(file, x, y, n, compressed);
    if (file) fclose(file);
    return ok;
}

void *stbi__pvr_load_from_file(FILE *file, int *x, int *y, int *n, int requested)
{
    stbi__context input;
    if (!file) return NULL;
    stbi__start_file(&input, file);
    return stbi__pvr_load(&input, x, y, n, requested);
}

void *stbi__pvr_load_from_path(const char *path, int *x, int *y, int *n, int requested)
{
    FILE *file = stbi__fopen(path, "rb");
    void *result = stbi__pvr_load_from_file(file, x, y, n, requested);
    if (file) fclose(file);
    return result;
}
#endif
