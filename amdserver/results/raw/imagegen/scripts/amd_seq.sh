#!/usr/bin/env bash
# AMDServer image/video sequence at 1800 MHz (heat), one ComfyUI instance seeing both cards.
cd ~/comfyui
run(){ tag=$1; shift
  GPU_LOG_LIMIT_C=100 GPU_LOG_INTERRUPT=http://127.0.0.1:8188 python3 gpu_log.py res/${tag}_gpu.csv 1 2>> res/gpu_log.err & L=$!
  python3 ig_bench.py --log logs/cb.log --tag $tag --out res/amd.jsonl "$@" 2>&1 | cut -c1-200
  kill $L; sleep 1; python3 peak.py res/${tag}_gpu.csv; echo; }
echo "== $(date +%T) start"; ./gpuset.sh show
for c in c0 c1; do [ -f logs/$c.pid ] && kill $(cat logs/$c.pid) 2>/dev/null; done; sleep 5
./comfy_start.sh cb 8188 0,1 || exit 1
run amd_I1_sdxl_1card    --wf sdxl
run amd_I1_sdxl_wu2      --wf sdxl --set workunits=2
run amd_I2_flux_fp8      --wf flux
run amd_I2_flux_q8       --wf flux --set loader=gguf
run amd_I2_flux_q8_dist6 --wf flux --set loader=gguf_distorch vvram=6
run amd_I4_qwen_q4       --wf qwenimage --runs 2 --set loader=gguf unet=qwen-image-2512-Q4_K_M.gguf tiled=1
run amd_I4_qwen_q4_dist8 --wf qwenimage --runs 2 --set loader=gguf_distorch vvram=8 unet=qwen-image-2512-Q4_K_M.gguf tiled=1
run amd_I4_qwen_q4_wu2   --wf qwenimage --runs 2 --set loader=gguf workunits=2 unet=qwen-image-2512-Q4_K_M.gguf tiled=1
run amd_V1_wan5b_wu2     --wf wan5b --runs 2 --set workunits=2 tiled=1
run amd_V3_hunyuan15     --wf hunyuan15 --runs 2 --set tiled=1
W="unet_high=Wan2.2-T2V-A14B-HighNoise-Q4_K_M.gguf unet_low=Wan2.2-T2V-A14B-LowNoise-Q4_K_M.gguf tiled=1"
run amd_V2_wan14b_q4_lora4       --wf wan14b --runs 2 --set loader=gguf lora=1 steps=4 cfg=1 $W
run amd_V2_wan14b_q4_lora4_dist6 --wf wan14b --runs 2 --set loader=gguf_distorch vvram=6 lora=1 steps=4 cfg=1 $W
run amd_V2_wan14b_q4_20st        --wf wan14b --runs 1 --set loader=gguf $W
kill $(cat logs/cb.pid); sleep 5
./comfy_start.sh c0 8188 0 && ./comfy_start.sh c1 8189 1 && ./par.sh amd_V1_wan5b_par wan5b --runs 2 --set tiled=1
echo "== $(date +%T) done"
