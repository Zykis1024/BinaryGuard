# Batch resource limits

`binaryguard scan --policy policies/standalone.json --max-bytes 67108864 app worker`
sets a 64 MiB total ELF byte budget. Positive decimal bytes only. The default
and hard ceiling are 512 MiB. This deliberately tightens the previous implicit
8 GiB maximum. Existing per-file 128 MiB and 64 target limits still apply.
Every read counts, including a baseline ELF or a second name for the same
inode. Policy documents have their own independent limits. This is an I/O
budget, not an RSS or time guarantee.

The snapshot reader checks the remaining budget on the pinned descriptor
before allocating the next buffer. An exhausted budget yields input error 2,
no JSON and no SARIF publication. A valid policy rejection remains exit 1
with complete evidence. Split larger jobs explicitly and keep baselines
with their targets.

## Reproduce

```sh
cmake --preset release
cmake --build --preset release
ctest --preset release -R scan.budget
python3 -I tests/budget.py build/release/binaryguard build/measure.json
```

The [recorded run](../experiments/budget/mac-arm64.json) uses 8192-byte
synthetic metadata files without executable instructions. Each of 12 rounds
rotates the four batch sizes and alternates input order. The harness checks
byte-identical output for each size and includes process startup, snapshot,
hashing, policy evaluation and JSON transfer. Median elapsed times on this
ARM64 Mac were 4.314, 4.573, 5.643 and 7.105 ms for 1, 8, 32 and 64 inputs.
These small fixtures measure fixed overhead. Use the existing Linux
`tools/scan_benchmark.py` for linked programs and process RSS.
