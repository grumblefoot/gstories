#!/usr/bin/env bash
# E6 step A (PLAN_2.md section 3): unpatched baseline, then the attention patch, on aiserver.
# Runs ComfyUI in the existing kyuz0 toolbox on 127.0.0.1:8188. Restarts nothing at the end:
# lemond, Hermes and SillyTavern are started by hand (PLAN_2.md section 2).
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
RAW=$HERE/../results/raw/imagegen/e6
LOGS=$HOME/comfy-e6/logs          # ComfyUI logs: untrusted text, kept out of git
OUT=$RAW/e6a.jsonl
C=comfyui-strix-halo
F=/opt/ComfyUI/comfy/ldm/modules/attention.py
mkdir -p "$RAW" "$LOGS"

start_comfy() {  # $1 = orig | patched
    podman exec $C cp "$F.$1" "$F"
    LOG=$LOGS/comfy_$1_$(date +%H%M%S).log
    # The image also sets these in /etc/profile.d; set here too so the check below is explicit.
    toolbox run -c $C bash -c 'export TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1 TORCH_BLAS_PREFER_HIPBLASLT=1
      cd /opt/ComfyUI && exec python main.py --listen 127.0.0.1 --port 8188 \
      --disable-api-nodes --output-directory $HOME/comfy-outputs --disable-mmap --gpu-only --bf16-vae' \
      > "$LOG" 2>&1 &
    for _ in $(seq 120); do
        curl -s -o /dev/null http://127.0.0.1:8188/system_stats && break
        sleep 2
    done
    local pid; pid=$(pgrep -f "^python main.py --listen 127.0.0.1 --port 8188" | head -1)
    echo "== ComfyUI up ($1): flags in process: $(tr '\0' '\n' < /proc/$pid/environ | grep -c -E 'AOTRITON|HIPBLASLT')/2"
}

stop_comfy() {
    pkill -f "[m]ain.py --listen 127.0.0.1 --port 8188"
    sleep 5
}

run() {  # tag wf runs [key=value ...]
    local tag=$1 wf=$2 runs=$3; shift 3
    python3 "$HERE/../gpu_log.py" "$RAW/${tag}_gpu.csv" 1 > /dev/null 2>&1 &
    local glog=$!
    echo "== $tag $(date +%T)"
    python3 "$HERE/ig_bench.py" --log "$LOG" --wf "$wf" --tag "$tag" --out "$OUT" \
        --subdir bench_e6 --runs "$runs" --set "$@" | python3 -c '
import json,sys
for l in sys.stdin:
    r=json.loads(l); print(r["tag"], r["run"], r["wall_s"], r["s_per_it"], "ok" if r["ok"] else "FAILED", flush=True)'
    kill $glog 2>/dev/null
}

# Keep the patched copy beside the original.
podman exec $C bash -c "test -f $F.patched || cp $F $F.patched"

# First pass 01:29-02:10 (tags e6a_*): baseline and patched images and Wan 5B. It was stopped
# before the patched Wan 14B and Hunyuan runs, after a wrong reading of the process environment.
# The ROCm flags were set throughout. This pass runs the remaining patched videos.
start_comfy patched
run e6a_V2_wan14b_lora4 wan14b 2 steps=4 cfg=1 lora=1
run e6a_V5_wan14b_720p_lora4 wan14b 1 w=1280 h=720 frames=81 steps=4 cfg=1 lora=1
run e6a_V3_hunyuan15 hunyuan15 2
stop_comfy

# Leave the patch in place; the .orig copy stays for undo.
podman exec $C cp "$F.patched" "$F"
echo "== done $(date +%T)"
ss -ltnp | grep -E ':8188\b' && echo "WARNING: 8188 still listening" || echo "8188 closed"
