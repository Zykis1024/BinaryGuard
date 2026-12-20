/* A self-contained compiler input. Never linked or executed by the evaluator. */
unsigned reading(const unsigned short *samples, unsigned n) {
    unsigned total = 0;
    for (unsigned i = 0; i < n; ++i)
        total += samples[i];
    return total;
}
