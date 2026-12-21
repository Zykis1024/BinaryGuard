#include "evidence.c"

int main(int argc, char **argv) {
    (void)argv;
    const unsigned short samples[] = {3, 5, (unsigned short)argc};
    return reading(samples, 3) == 9 ? 0 : 1;
}
