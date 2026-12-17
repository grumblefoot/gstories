#!/usr/bin/env bash
# srv_bench.sh LABEL BACKEND MODEL [server args...]: start llama-server, run chat_bench, stop.
cd ~/src/llama.cpp
label=$1; be=$2; model=$3; shift 3
build-$be/bin/llama-server -m /srv/models/gguf/$model ${NGL--ngl 99} -fa on ${FIT:---fit off} -np 1 --host 127.0.0.1 --port 8099 "$@" > ~/bench/$label.server.log 2>&1 &
pid=$!
for i in $(seq 1 120); do sleep 1; curl -fs 127.0.0.1:8099/health >/dev/null 2>&1 && break; kill -0 $pid 2>/dev/null || { echo "$label: server failed"; grep -iE "error|fail" ~/bench/$label.server.log | tail -3; exit 1; }; done
vr=""; for c in 0c 0f; do vr="$vr $c:$(( $(cat /sys/bus/pci/devices/0000:$c:00.0/mem_info_vram_used) / 1048576 ))"; done
echo "== $label (load ${i}s, vram MiB$vr)"
~/bench_run.sh $label python3 -I ~/chat_bench.py ~/bench/story.txt --runs ${RUNS:-3} --n 300 ${PAR:+--parallel $PAR} >/dev/null
cat ~/bench/$label.out; grep -iE "Traceback|Error" ~/bench/$label.err | tail -2
python3 -I ~/bench_summary.py ~/bench/$label.csv | grep gpu_
kill $pid; wait $pid 2>/dev/null; sleep 2
