#!/usr/bin/env bash
# aiserver benchmark sequence; waits for each model file before its run.
S=/tmp/claude-1000/s/995931399753/scratchpad; R=$S/ig/res; B=/home/osmon/Desktop/Experiments/gstories/amdserver
M=~/comfy-models
waitf(){ for f in "$@"; do until [ -f "$M/$f" ]; do sleep 30; done; done; }
run(){ tag=$1; shift; python3 $B/gpu_log.py $R/${tag}_gpu.csv 1 & L=$!
  python3 $B/imagegen/ig_bench.py --log $S/comfy_ai.log --tag $tag --out $R/ai.jsonl "$@"; kill $L; }
waitf checkpoints/flux1-dev-fp8.safetensors
run ai_I2_flux_fp8 --wf flux
waitf diffusion_models/hunyuanvideo1.5_480p_t2v_cfg_distilled_fp8_scaled.safetensors text_encoders/byt5_small_glyphxl_fp16.safetensors vae/hunyuanvideo15_vae_fp16.safetensors
run ai_V3_hunyuan15 --wf hunyuan15 --runs 2
waitf diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors vae/wan_2.1_vae.safetensors loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors
run ai_V2_wan14b_fp8_20st --wf wan14b --runs 2
run ai_V2_wan14b_fp8_lora4 --wf wan14b --set lora=1 steps=4 cfg=1
run ai_V5_wan14b_720p_lora4 --wf wan14b --runs 2 --set lora=1 steps=4 cfg=1 w=1280 h=720 frames=81
echo "$(date +%T) ai_seq done"
