#!/usr/bin/env bash
# Long stability soak of the tuned settings, both cards, Vulkan and ROCm alternating.
# 1. At stock: record the greedy-output hash for each card on each backend (the reference).
# 2. Apply the tuning; for MINUTES: heavy load on both cards (10-minute blocks, backend alternates),
#    then an output-hash check on every card/backend; stop at the first mismatch or amdgpu error.
# Usage: soak.sh [MINUTES] [apply_tune args...]     e.g. soak.sh 60 tune 2100 -125 -100
MIN=${1:-60}; shift || true; TUNE=${*:-tune}
cd ~/src/llama.cpp
M=/srv/models/gguf/gemma-4-26B-A4B-it-QAT-Q4_0.gguf
P="Write a long, detailed story about a lighthouse keeper who discovers a message in a bottle. Include dialogue, the weather, and the keeper's memories of the sea."
gen(){ build-$1/bin/llama-completion -m $M -dev $2 -ngl 99 -fa on -p "$P" -n 400 --temp 0 -s 1 -no-cnv 2>/dev/null | sha256sum | cut -c1-16; }
# device names per card per backend (llama.cpp orders both by PCI bus here: 0 = bus 0c, 1 = bus 0f)
declare -A REF
CHK=""   # checks() sets CHK (no subshell, so REF persists); returns 1 on mismatch
checks(){ local out="" bad=0 k h
  for be in vulkan rocm; do for i in 0 1; do
    dev=$([ $be = vulkan ] && echo Vulkan$i || echo ROCm$i); k=$be$i; h=$(gen $be $dev)
    [ -z "${REF[$k]:-}" ] && REF[$k]=$h
    [ "$h" = "${REF[$k]}" ] || bad=1; out="$out $k:$h"; done; done
  CHK=$out; return $bad; }
errs(){ sudo journalctl -k --since=@$1 --no-pager | grep -ciE "amdgpu.*(timeout|reset|error|fail|fault)|gpu hang"; }
echo "== $(date +%T) reference hashes at stock"; bash ~/apply_tune.sh stock >/dev/null; checks; echo " $CHK"
echo "== $(date +%T) applying: $TUNE"; bash ~/apply_tune.sh $TUNE
T0=$(date +%s); END=$((T0 + MIN*60)); n=0
sudo python3 -I ~/gpu_log.py ~/bench/soak.csv 1 >/dev/null 2>&1 & LOGGER=$!
while [ $(date +%s) -lt $END ]; do
  be=$([ $((n % 2)) = 0 ] && echo vulkan || echo rocm); n=$((n+1))
  d0=$([ $be = vulkan ] && echo Vulkan0 || echo ROCm0); d1=$([ $be = vulkan ] && echo Vulkan1 || echo ROCm1)
  B="build-$be/bin/llama-bench -m $M -ngl 99 -fa 1 -p 2048 -n 512 -o md"
  S=$(date +%s)
  # about 10 minutes of load per block
  timeout 600 bash -c "while true; do $B -dev $d0 -r 3 >> ~/bench/soak_${be}_0.out 2>&1; done" & p0=$!
  timeout 600 bash -c "while true; do $B -dev $d1 -r 3 >> ~/bench/soak_${be}_1.out 2>&1; done" & p1=$!
  wait $p0 $p1
  checks; ok=$?; h=$CHK; e=$(errs $S)
  echo "$(date +%T) block $n ($be load, $(( ($(date +%s)-T0)/60 )) min): hashes$h $([ $ok = 0 ] && echo ok || echo MISMATCH) | amdgpu errors $e"
  if [ $ok != 0 ] || [ "$e" != 0 ]; then echo STOP; break; fi
done
sudo kill -TERM $LOGGER 2>/dev/null; sleep 2
bash ~/apply_tune.sh stock
python3 -I ~/bench_summary.py ~/bench/soak.csv | grep gpu_
