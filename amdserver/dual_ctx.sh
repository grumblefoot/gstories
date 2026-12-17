#!/usr/bin/env bash
# Two cards (ROCm, layer split): largest context that loads fully in VRAM, q8_0 KV, one slot.
# Reports VRAM and GTT per card (GTT growth means spill to system RAM). Usage: dual_ctx.sh MODEL...
cd ~/src/llama.cpp
for model in "$@"; do for c in 65536 131072 262144; do
  build-rocm/bin/llama-server -m /srv/models/gguf/$model.gguf -ngl 99 -fa on -c $c -np 1 --fit off -ctk q8_0 -ctv q8_0 --host 127.0.0.1 --port 8099 > ~/bench/ctxprobe.log 2>&1 &
  pid=$!; ok=no
  for i in $(seq 1 120); do sleep 1; curl -fs 127.0.0.1:8099/health >/dev/null 2>&1 && { ok=yes; break; }; kill -0 $pid 2>/dev/null || break; done
  m=""; for d in 0c 0f; do p=/sys/bus/pci/devices/0000:$d:00.0; m="$m $d:vram=$(( $(cat $p/mem_info_vram_used)/1048576 )),gtt=$(( $(cat $p/mem_info_gtt_used)/1048576 ))"; done
  echo "$model c=$c loaded=$ok$m $(grep -iE "out of memory|failed to allocate|exceeds" ~/bench/ctxprobe.log | head -1 | cut -c1-100)"
  kill $pid 2>/dev/null; wait $pid 2>/dev/null; sleep 3
  [ $ok = no ] && break
done; done
