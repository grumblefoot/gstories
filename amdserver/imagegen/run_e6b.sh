#!/usr/bin/env bash
# E6 step B (PLAN_2.md section 4): FLUX.2 klein 4B with the attention patch, on aiserver.
# Runs ComfyUI in the existing kyuz0 toolbox on 127.0.0.1:8188. Restarts nothing at the end:
# lemond, Hermes and SillyTavern are started by hand (PLAN_2.md section 2).
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
RAW=$HERE/../results/raw/imagegen/e6
LOGS=$HOME/comfy-e6/logs          # ComfyUI logs: untrusted text, kept out of git
OUT=$RAW/e6b.jsonl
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

start_comfy patched
run e6b_klein_distilled klein 3
run e6b_klein_base klein_base 3
stop_comfy
echo "== done $(date +%T)"
ss -ltnp | grep -E ':8188\b' && echo "WARNING: 8188 still listening" || echo "8188 closed"
