#include "api.h"
#include <dlfcn.h>
#include <stdio.h>

static void *handle;
static int current;

static int change(struct api *api)
{
    int next = current == 1 ? 2 : 1;
    const char *path = next == 1 ? "./libfirst.so" : "./libsecond.so";
    void *lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!lib) {
        fprintf(stderr, "%s\n", dlerror());
        return -1;
    }

    struct api candidate;
    candidate.integral = dlsym(lib, "sin_integral");
    if (candidate.integral)
        candidate.divisor = dlsym(lib, "gcd");
    if (!candidate.integral || !candidate.divisor) {
        fprintf(stderr, "%s: missing sin_integral or gcd\n", path);
        dlclose(lib);
        return -1;
    }

    // Keep the old implementation until both new functions are available.
    if (handle) dlclose(handle);
    handle = lib;
    *api = candidate;
    current = next;
    printf("Library %d\n", current);
    return 0;
}

int main(void)
{
    struct api api;
    if (change(&api) < 0) return 1;
    int status = run(&api, change);
    if (dlclose(handle) != 0) return 1;
    return status;
}
