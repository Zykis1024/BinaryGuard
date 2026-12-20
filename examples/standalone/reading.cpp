#include <cmath>
#include <cstdio>
#include <cstdlib>

int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    double reading = std::strtod(argv[1], nullptr);
#ifdef USE_CALIBRATION
    reading = std::sin(reading);
#endif
    std::printf("%.3f\n", reading);
}
