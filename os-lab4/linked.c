#include "api.h"
#include <stddef.h>

int main(void)
{
    struct api api = {sin_integral, gcd};
    return run(&api, NULL);
}
