#!/usr/bin/env bash
# Qwen4-35B-A3B tests, run the same way on AMDServer (2 x RX 6800 XT, ROCm, layer split) and
# aiserver (Strix Halo, Vulkan, Lemonade's llama.cpp build). Engram table in system RAM
# (-ot per_layer_token_embd=CPU); the Unsloth quants use the Q8_0 engram, linked in as their
# second split file. Thinking is off (chat_bench sends enable_thinking=false).
# Usage: qwen4_bench.sh amd|ai STEP...   steps: srv ctx depth kld
set -u
M=$1; shift
if [ "$M" = amd ]; then
  BIN=~/src/llama.cpp/build-rocm/bin; MD=/srv/models/gguf/qwen4; OUT=~/bench/qwen4
  CB=~/chat_bench.py; PROMPT=~/bench/story.txt; XS=(--fit off)
else
  BIN=${BIN:-~/.cache/lemonade/bin/llamacpp/vulkan}; MD=~/models/qwen4; OUT=~/models/qwen4/bench
  R=~/Desktop/Experiments/gstories/amdserver; CB=$R/chat_bench.py; PROMPT=$R/story_prompt.txt; XS=()
fi
mkdir -p $OUT
declare -A F=([q4]=Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf [q5]=Qwen4-35B-A3B-UD-Q5_K_XL-00001-of-00002.gguf
              [q8]=Qwen4-35B-A3B-UD-Q8_K_XL-00001-of-00002.gguf [rp]=Qwen4-35B-A3B-RP-Uncensored-Q5_K_M.gguf)
COMMON=(-ngl 99 -fa on -np 1 -ot per_layer_token_embd=CPU "${XS[@]}" --host 127.0.0.1 --port 8099)
MTP=(--spec-type draft-mtp)

vram(){ if [ $M = amd ]; then for c in 0c 0f; do printf " %s:%sMiB" $c $(( $(cat /sys/bus/pci/devices/0000:$c:00.0/mem_info_vram_used) / 1048576 )); done
        else printf " gtt:%sMiB rss:%sMiB" $(( $(cat /sys/class/drm/card*/device/mem_info_gtt_used 2>/dev/null | sort -n | tail -1) / 1048576 )) $(( $(ps -o rss= -p $1) / 1024 )); fi; }

# serve LABEL MODELKEY [args]: start llama-server, wait for health. Sets SPID; returns 1 if it failed.
serve(){ local L=$1 k=$2; shift 2
  $BIN/llama-server -m $MD/${F[$k]} "${COMMON[@]}" "$@" > $OUT/$L.server.log 2>&1 & SPID=$!
  for i in $(seq 1 300); do sleep 1; curl -fs 127.0.0.1:8099/health >/dev/null 2>&1 && { echo "== $L loaded in ${i}s,$(vram $SPID)"; return 0; }
    kill -0 $SPID 2>/dev/null || break; done
  echo "== $L FAILED: $(grep -iE "out of memory|failed|error" $OUT/$L.server.log | head -2 | cut -c1-160 | tr '\n' ' ')"; kill $SPID 2>/dev/null; wait $SPID 2>/dev/null; return 1; }
stop(){ kill $SPID 2>/dev/null; wait $SPID 2>/dev/null; sleep 3; }

for step in "$@"; do case $step in
  srv)  # SPM-shaped request: 1,050-token roleplay prompt, 300-token reply, 3 runs (1 cold), 131k context
    for k in ${KEYS:-q4 q5 rp}; do for v in base mtp2 mtp3; do
      L=${M}_srv_${k}_$v; a=(-c 131072 -ctk q8_0 -ctv q8_0)
      [ $v = mtp2 ] && a+=("${MTP[@]}" --spec-draft-n-max 2); [ $v = mtp3 ] && a+=("${MTP[@]}" --spec-draft-n-max 3)
      serve $L $k "${a[@]}" || continue
      if [ $M = amd ]; then ~/bench_run.sh $L python3 -I $CB $PROMPT --runs 3 --n 300 >/dev/null; mv ~/bench/$L.{out,csv,err} $OUT/ 2>/dev/null
      else python3 -I $CB $PROMPT --runs 3 --n 300 > $OUT/$L.out 2>$OUT/$L.err; fi
      grep -E "decode" $OUT/$L.out; [ $M = amd ] && python3 -I ~/bench_summary.py $OUT/$L.csv | grep gpu_
      stop; done; done ;;
  ctx)  # largest context that loads (VRAM per card), q8_0 KV
    for k in ${KEYS:-q4 q5 rp}; do for c in 262144 524288 1048576; do
      serve ${M}_ctx_${k}_$c $k -c $c -ctk q8_0 -ctv q8_0 || break; stop; done; done ;;
  depth)  # llama-bench: prompt 1024 / decode 128 at depth 0, 32k, 131k
    for k in ${KEYS:-q4 q5 rp}; do echo "== ${M}_depth_$k"
      $BIN/llama-bench -m $MD/${F[$k]} -ngl 99 -fa 1 -ctk q8_0 -ctv q8_0 -ot "per_layer_token_embd=CPU" \
        -p 1024 -n 128 -d 0,32768,131072 -r 1 2>&1 | tee $OUT/${M}_depth_$k.out | grep -E "^\| (qwen|model)"; done ;;
  kld)  # quantization error vs UD-Q8_K_XL (same Q8_0 engram for all), public-domain text
    T=$OUT/corpus.txt; KB=$OUT/q8.kld
    [ -f $KB ] || $BIN/llama-perplexity -m $MD/${F[q8]} -ngl 99 -fa on -ot per_layer_token_embd=CPU -f $T -c 2048 --chunks 60 \
      --kl-divergence-base $KB > $OUT/${M}_kld_q8base.out 2>&1
    for k in ${KEYS:-q4 q5}; do echo "== ${M}_kld_$k"
      $BIN/llama-perplexity -m $MD/${F[$k]} -ngl 99 -fa on -ot per_layer_token_embd=CPU -c 2048 --chunks 60 \
        --kl-divergence-base $KB --kl-divergence > $OUT/${M}_kld_$k.out 2>&1
      grep -E "Mean PPL|Mean    KLD|Maximum KLD|99.0%   KLD|Same top p|RMS Δp" $OUT/${M}_kld_$k.out; done ;;
esac; done
