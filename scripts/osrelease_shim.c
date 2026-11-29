/*
 * Minimal LD_PRELOAD shim for NVIDIA Maxine AR SDK on Ubuntu >= 26.04.
 *
 * libnvARGazeRedirection.so / libnvARFaceBoxDetection.so v1.2.0 inspect
 * /etc/os-release during NvAR_Load() and reject newer Ubuntu VERSION_IDs
 * (such as 26.04) with NVCV_ERR_MODEL (-30). Intercepting fopen/fopen64
 * strictly for "/etc/os-release" and returning an in-memory 24.04 descriptor
 * allows native host execution without modifying any system files or root.
 *
 * Build:
 *   gcc -shared -fPIC -O2 scripts/osrelease_shim.c -o local/nvidia/arsdk/libosrelease_shim.so -ldl
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>

static const char FAKE_OS_RELEASE[] =
    "NAME=\"Ubuntu\"\n"
    "ID=ubuntu\n"
    "VERSION_ID=\"24.04\"\n";

typedef FILE *(*fopen_fn)(const char *, const char *);

FILE *fopen(const char *pathname, const char *mode) {
    static fopen_fn real_fopen = NULL;
    if (!real_fopen) {
        real_fopen = (fopen_fn)dlsym(RTLD_NEXT, "fopen");
    }
    if (pathname && strcmp(pathname, "/etc/os-release") == 0) {
        return fmemopen((void *)FAKE_OS_RELEASE, sizeof(FAKE_OS_RELEASE) - 1, "r");
    }
    return real_fopen(pathname, mode);
}

FILE *fopen64(const char *pathname, const char *mode) {
    static fopen_fn real_fopen64 = NULL;
    if (!real_fopen64) {
        real_fopen64 = (fopen_fn)dlsym(RTLD_NEXT, "fopen64");
    }
    if (pathname && strcmp(pathname, "/etc/os-release") == 0) {
        return fmemopen((void *)FAKE_OS_RELEASE, sizeof(FAKE_OS_RELEASE) - 1, "r");
    }
    return real_fopen64(pathname, mode);
}
