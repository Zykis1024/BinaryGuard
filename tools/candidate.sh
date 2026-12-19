#!/usr/bin/env bash
# Build a clean snapshot of the committed tree, not the developer's build cache.
set -euo pipefail
cd "$(dirname "$0")/.."
test -z "$(git status --porcelain)" || { echo 'Commit or isolate changes first' >&2; exit 2; }
revision=$(git rev-parse HEAD)
mkdir -p build/delivery
dest=$(mktemp -d "$PWD/build/delivery/${revision:0:12}.XXXXXXXX")
printf 'Delivery directory: %s\n' "$dest"
git archive --format=tar "$revision" | docker run -i --rm --network none --read-only \
  --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
  --tmpfs /tmp:rw,exec,nosuid,nodev,size=768m \
  --mount "type=bind,src=$dest,dst=/delivery" binaryguard-cross:llvm18 sh -ec '
    mkdir /tmp/src && cd /tmp/src
    tar -xf -
    ./tools/check.sh release
    python3 -I tests/identity.py build/release/binaryguard both --dest /delivery/samples
    python3 -I tools/package.py /delivery/package "$1" /delivery/samples
  ' build "$revision"
python3 -I tools/runtime.py "$dest/package" "$dest/samples"
printf 'Validated package: %s/package\n' "$dest"
