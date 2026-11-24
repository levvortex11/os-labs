#define _POSIX_C_SOURCE 200809L
#include "api.h"
#include <errno.h>
#include <limits.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int natural(const char *s)
{
    char *end;
    errno = 0;
    long n = strtol(s, &end, 10);
    if (errno || *end || n < 1 || n > INT_MAX) return 0;
    return (int)n;
}

static float real_number(const char *s)
{
    char *end;
    errno = 0;
    float x = strtof(s, &end);
    if (errno || *end || !isfinite(x)) return NAN;
    return x;
}

int run(struct api *api, int (*change)(struct api *))
{
    char *line = NULL;
    size_t size = 0;
    const char *space = " \t\r\n";
    if (change) puts("0: switch library");
    puts("1 a b step: integral | 2 a b: gcd | Ctrl+D: exit");
    while (getline(&line, &size, stdin) >= 0) {
        char *word[5];
        int n = 0;
        for (char *s = strtok(line, space); s && n < 5; s = strtok(NULL, space))
            word[n++] = s;
        if (!n) continue;
        if (n == 1 && !strcmp(word[0], "0") && change) {
            change(api);
            continue;
        }
        if (n == 4 && !strcmp(word[0], "1")) {
            float a = real_number(word[1]);
            float b = real_number(word[2]);
            float e = real_number(word[3]);
            if (isfinite(a) && isfinite(b) && e > 0) {
                float value = api->integral(a, b, e);
                if (isfinite(value)) {
                    printf("%.8f\n", value);
                    continue;
                }
            }
        }
        if (n == 3 && !strcmp(word[0], "2")) {
            int a = natural(word[1]);
            int b = natural(word[2]);
            if (a && b) {
                printf("%d\n", api->divisor(a, b));
                continue;
            }
        }
        fputs("Invalid command or arguments\n", stderr);
    }
    free(line);
    return feof(stdin) ? 0 : 1;
}
