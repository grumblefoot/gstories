#!/usr/bin/env bash
# AMDServer follow-up (1800 MHz): Ideogram 4.0 timing, then one output per model with the owner's prompt.
cd ~/comfyui
until grep -q "== .* done" res/amd_seq.log; do sleep 60; done
until [ -f /srv/models/comfy/vae/flux2-vae.safetensors ]; do sleep 30; done
run(){ tag=$1; shift
  GPU_LOG_LIMIT_C=100 GPU_LOG_INTERRUPT=http://127.0.0.1:8188 python3 gpu_log.py res/${tag}_gpu.csv 1 2>> res/gpu_log.err & L=$!
  python3 ig_bench.py --log logs/cb.log --tag $tag --out res/amd.jsonl "$@" 2>&1 | cut -c1-200
  kill $L; sleep 1; python3 peak.py res/${tag}_gpu.csv; echo; }
echo "== $(date +%T) start"
for c in c0 c1; do [ -f logs/$c.pid ] && kill $(cat logs/$c.pid) 2>/dev/null; done; sleep 5
./comfy_start.sh cb 8188 0,1 || exit 1
run amd_I3_ideogram4_fp8 --wf ideogram4
g="--warmup 0 --runs 1"
run gal_amd_sdxl      --wf sdxl $g
run gal_amd_flux      --wf flux $g --set loader=gguf
run gal_amd_qwenimage --wf qwenimage $g --set loader=gguf unet=qwen-image-2512-Q4_K_M.gguf tiled=1
run gal_amd_wan5b     --wf wan5b $g --set tiled=1
run gal_amd_hunyuan15 --wf hunyuan15 $g --set tiled=1
kill $(cat logs/cb.pid)
echo "== $(date +%T) done"
