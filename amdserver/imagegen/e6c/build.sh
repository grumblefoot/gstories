#!/usr/bin/env bash
# Build localhost/comfyui-gfx1151:<date> (PLAN_2.md section 5). Network is used only for apt,
# PyPI (hash-locked) and the ComfyUI git checkout; the AMD wheels come from the local wheelhouse.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
WH=$HOME/comfy-e6/wheelhouse
(cd "$WH" && sha256sum -c --quiet "$HERE/amd_wheelhouse.sha256")
cp "$HERE/../ig_bench.py" "$HERE/ig_bench.py"
TAG=localhost/comfyui-gfx1151:$(date +%Y%m%d)
podman build --pull=never --build-context wheels="$WH" -t "$TAG" -f "$HERE/Containerfile" "$HERE"
rm -f "$HERE/ig_bench.py"
podman image inspect "$TAG" --format 'image {{.Id}} {{.Created}}' | tee "$HERE/image_id.txt"
