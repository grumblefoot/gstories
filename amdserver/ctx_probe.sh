#!/usr/bin/env bash
# Start llama-server at several context sizes; report whether it loads and VRAM use.
cd ~/src/llama.cpp
be=$1; model=$2; shift 2; extra="$*"
for c in 32768 65536 131072 262144; do
  build-$be/bin/llama-server -m /srv/models/gguf/$model -ngl 99 -fa on -c $c -np 1 --fit off --host 127.0.0.1 --port 8099 $extra > /tmp/probe.log 2>&1 &
  pid=$!; ok=no
  for i in $(seq 1 90); do sleep 1; curl -fs 127.0.0.1:8099/health >/dev/null 2>&1 && { ok=yes; break; }; kill -0 $pid 2>/dev/null || break; done
  vram=$(( $(cat /sys/class/drm/card1/device/mem_info_vram_used) / 1048576 ))
  gtt=$(( $(cat /sys/class/drm/card1/device/mem_info_gtt_used) / 1048576 ))
  echo "$be c=$c loaded=$ok vram=${vram}MiB gtt=${gtt}MiB $(grep -oE "(KV|kv)[^:]*buffer size *= *[0-9.]+ MiB" /tmp/probe.log | tr '\n' ' ' | cut -c1-160)"
  grep -iE "out of memory|failed to allocate" /tmp/probe.log | head -1
  kill $pid 2>/dev/null; wait $pid 2>/dev/null; sleep 2
done
