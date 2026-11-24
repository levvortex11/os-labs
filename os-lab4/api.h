#ifndef API_H
#define API_H

float sin_integral(float a, float b, float e);
int gcd(int a, int b);

typedef float integral_fn(float, float, float);
typedef int gcd_fn(int, int);

struct api {
    integral_fn *integral;
    gcd_fn *divisor;
};

int run(struct api *api, int (*change)(struct api *));

#endif
