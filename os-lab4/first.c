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
        sum += sin((x + right) / 2) * (right - x);
        x = right;
    }
    return (float)sum;
}

int gcd(int a, int b)
{
    while (b != 0) {
        int remainder = a % b;
        a = b;
        b = remainder;
    }
    return a;
}
