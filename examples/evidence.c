/* A self-contained compiler input. Also included in the non-executed chain fixture. */
unsigned reading(const unsigned short *samples, unsigned n) {
    unsigned total = 0;
    for (unsigned i = 0; i < n; ++i)
        total += samples[i];
    return total;
}
