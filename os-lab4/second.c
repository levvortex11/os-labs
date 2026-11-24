#include "api.h"
#include <math.h>

float sin_integral(float a, float b, float e)
{
    if (!(e > 0) || !isfinite(e) || !isfinite(a) || !isfinite(b))
        return NAN;
    if (a > b) return -sin_integral(b, a, e);

    double sum = 0;
    for (double x = a; x < b; ) {
        double right = fmin(x + e, b);
        if (right <= x) return NAN;
        sum += (sin(x) + sin(right)) / 2 * (right - x);
        x = right;
    }
    return (float)sum;
}

int gcd(int a, int b)
{
    int d = a < b ? a : b;
    while (d > 1) {
        if (a % d == 0 && b % d == 0) return d;
        --d;
    }
    return 1;
}
