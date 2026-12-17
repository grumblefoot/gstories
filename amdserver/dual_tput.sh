#!/usr/bin/env bash
# Many-user throughput, two cards: (a) one model split across both cards vs (b) one copy per card
# running at the same time. llama-batched-bench with SPM-shaped sequences: 1,050-token prompt,
# 300-token reply, N parallel sequences. Usage: dual_tput.sh MODEL [backends]
M=/srv/models/gguf/${1:-gemma-4-26B-A4B-it-QAT-Q4_0}.gguf; BES=${2:-vulkan rocm}
short=$(basename $M .gguf | cut -d- -f1-3 | tr -c 'A-Za-z0-9\n' _)
cd ~/src/llama.cpp
for be in $BES; do
  BB="build-$be/bin/llama-batched-bench -m $M -ngl 99 -fa on -ctk q8_0 -ctv q8_0 -npp 1050 -ntg 300"
  D0=$([ $be = vulkan ] && echo Vulkan0 || echo ROCm0); D1=$([ $be = vulkan ] && echo Vulkan1 || echo ROCm1)
  L=tput_${be}_${short}_split
  ~/bench_run.sh $L $BB -c 32768 -npl 1,2,4,8,16 >/dev/null 2>&1
  echo "== $L (one model across both cards)"; grep -E "^\|" ~/bench/$L.out | tail -6
  python3 -I ~/bench_summary.py ~/bench/$L.csv | grep gpu_
  L=tput_${be}_${short}_percard
  ~/bench_run.sh $L bash -c "$BB -dev $D0 -c 16384 -npl 1,2,4,8 > ~/bench/${L}_0.out 2>&1 & $BB -dev $D1 -c 16384 -npl 1,2,4,8 > ~/bench/${L}_1.out 2>&1; wait" >/dev/null 2>&1
  for i in 0 1; do echo "== $L card $i (both running at once)"; grep -E "^\|" ~/bench/${L}_$i.out | tail -5; done
  python3 -I ~/bench_summary.py ~/bench/$L.csv | grep gpu_
done
