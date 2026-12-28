// SPDX-License-Identifier: MIT
// RustIfy, 2026-12-28. PVR extension API for projectM's stb_image.
#ifndef RUSTIFY_PVR_H
#define RUSTIFY_PVR_H

int stbi__pvr_test_memory(const stbi_uc *, int);
int stbi__pvr_test_callbacks(const stbi_io_callbacks *, void *);
int stbi__pvr_info_from_memory(const stbi_uc *, int, int *, int *, int *, int *);
int stbi__pvr_info_from_callbacks(const stbi_io_callbacks *, void *, int *, int *, int *, int *);
void *stbi__pvr_load_from_memory(const stbi_uc *, int, int *, int *, int *, int);
void *stbi__pvr_load_from_callbacks(const stbi_io_callbacks *, void *, int *, int *, int *, int);
#ifndef STBI_NO_STDIO
int stbi__pvr_test_file(FILE *);
int stbi__pvr_test_filename(const char *);
int stbi__pvr_info_from_file(FILE *, int *, int *, int *, int *);
int stbi__pvr_info_from_path(const char *, int *, int *, int *, int *);
void *stbi__pvr_load_from_file(FILE *, int *, int *, int *, int);
void *stbi__pvr_load_from_path(const char *, int *, int *, int *, int);
#endif

#endif
