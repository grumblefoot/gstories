#!/usr/bin/env bash
# aiserver follow-up: Ideogram 4.0 timing, then one output per model with the owner's prompt.
S=/tmp/claude-1000/s/995931399753/scratchpad; R=$S/ig/res; B=/home/osmon/Desktop/Experiments/gstories/amdserver
until grep -q "ai_seq done" $S/ig/ai_seq.log; do sleep 60; done
until grep -q "all done" $S/ig/fetch_ideo.log 2>/dev/null; do sleep 30; done
run(){ tag=$1; shift; python3 $B/gpu_log.py $R/${tag}_gpu.csv 1 & L=$!
  python3 $B/imagegen/ig_bench.py --log $S/comfy_ai.log --tag $tag --out $R/ai.jsonl "$@"; kill $L; }
run ai_I3_ideogram4_fp8 --wf ideogram4
g="--warmup 0 --runs 1"
run gal_ai_sdxl      --wf sdxl $g
run gal_ai_flux      --wf flux $g
run gal_ai_qwenimage --wf qwenimage $g
run gal_ai_wan5b     --wf wan5b $g
run gal_ai_hunyuan15 --wf hunyuan15 $g
echo "$(date +%T) ai_seq2 done"
