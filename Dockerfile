# Development toolchain only. No application source or audited inputs in the image.
FROM ubuntu:24.04@sha256:b70dd3c4c01054b2d52f59986b17a9b070612a0a8eee1bc8a8dde885bd120e18
# Cache verified packages across interrupted builds, outside the image layers.
RUN --mount=type=cache,id=binaryguard-apt,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,id=binaryguard-lists,target=/var/lib/apt/lists,sharing=locked \
    set -eu; \
    export DEBIAN_FRONTEND=noninteractive; \
    for attempt in 1 2 3; do \
      if apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update; then break; fi; \
      test "$attempt" -lt 3; sleep 5; \
    done; \
    for attempt in 1 2 3; do \
      if apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
        binutils cmake g++ libssl-dev llvm-18-dev ninja-build nlohmann-json3-dev; then break; fi; \
      test "$attempt" -lt 3; sleep 5; \
    done
# LLVMSupport exports these link targets even with --no-install-recommends.
RUN --mount=type=cache,id=binaryguard-apt,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,id=binaryguard-lists,target=/var/lib/apt/lists,sharing=locked \
    apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update \
 && apt-get -o Acquire::Retries=3 install -y --no-install-recommends libzstd-dev zlib1g-dev
WORKDIR /workspace
USER 10001:10001
