#!/usr/bin/env bash
# E6 step C follow-up: klein and Qwen-Image on the gcc rebuild (they failed in the sweep: no C compiler for Triton) on localhost/comfyui-gfx1151:<tag>.
# Container: no network, models read-only, one outputs folder, GPU devices only, no capabilities.
# SELinux labels are off for this container: with them on, SELinux blocks /dev/kfd and every GPU call
# fails ("Memory critical error"), for the kyuz0 image too. Restoring them needs root (container_use_devices).
# The benchmark runs inside it via podman exec. At the end: stop the container, check ports,
# start lemond. SillyTavern and Hermes are left for the owner (N3, N10).
set -u
IMG=${IMG:?set IMG=localhost/comfyui-gfx1151:YYYYMMDD}
HERE=$(cd "$(dirname "$0")" && pwd)
RAW=$HERE/../../results/raw/imagegen/e6
OUT=$HOME/comfy-e6/out            # container's /out: images, ComfyUI logs (untrusted), jsonl
mkdir -p "$RAW" "$OUT/logs"
N=e6c

start() {  # variant-name, then extra ComfyUI flags / env as "ENV:K=V" items
    local name=$1; shift
    local envs=() flags=() mounts=()
    for a in "$@"; do case $a in ENV:*) envs+=(-e "${a#ENV:}");; MNT:*) mounts+=(-v "${a#MNT:}");; *) flags+=("$a");; esac; done
    : > "$OUT/logs/comfy.log"
    podman run -d --rm --name $N --network none \
        --device /dev/kfd --device /dev/dri --cap-drop=all --security-opt no-new-privileges \
        --security-opt label=disable \
        -v "$HOME/comfy-models:/models:ro" -v "$OUT:/out" "${mounts[@]}" "${envs[@]}" "$IMG" \
        sh -c "exec python main.py --listen 127.0.0.1 --port 8188 --disable-api-nodes \
               --output-directory /out --disable-mmap --gpu-only ${flags[*]} >> /out/logs/comfy.log 2>&1" \
        > /dev/null
    for _ in $(seq 120); do
        podman exec $N python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8188/system_stats')" \
            2>/dev/null && break
        sleep 2
    done
    echo "== up: $name ($(date +%T))"
    VARIANT=$name
}

stop() { podman stop -t 20 $N > /dev/null 2>&1; sleep 3; }

run() {  # id wf runs [key=value ...]
    local id=$1 wf=$2 runs=$3; shift 3
    local tag=e6c_${VARIANT}_$id
    python3 "$HERE/../../gpu_log.py" "$RAW/${tag}_gpu.csv" 1 > /dev/null 2>&1 &
    local glog=$!
    podman exec $N python /opt/bench/ig_bench.py --log /out/logs/comfy.log --wf "$wf" --tag "$tag" \
        --out /out/e6c.jsonl --subdir bench_e6c --runs "$runs" --set "$@" | python3 -c '
import json,sys
for l in sys.stdin:
    r=json.loads(l); print(r["tag"], r["run"], r["wall_s"], r["s_per_it"], "ok" if r["ok"] else "FAILED", flush=True)'
    kill $glog 2>/dev/null
}

WAN="steps=4 cfg=1 lora=1"
systemctl --user stop lemond     # the sweep's end step started it
sleep 3
start new --bf16-vae
run K1 klein 3
run K2 klein_base 3
run I4 qwenimage 2
stop
cp "$OUT/e6c.jsonl" "$RAW/e6c.jsonl"
echo "== follow-up done $(date +%T)"
podman ps --format '{{.Names}}' | grep -qx $N && echo "WARNING: container still running"
ss -ltnp | grep -E ':8188\b' && echo "WARNING: 8188 listening" || echo "8188 closed"
systemctl --user start lemond && echo "lemond: $(systemctl --user is-active lemond)"
echo "SillyTavern and Hermes (gufo-flash) are left for the owner to start."
