#!/usr/bin/env bash
# par.sh TAG WF [ig_bench args...] : same workflow on both cards at once (instances c0:8188, c1:8189),
# with the GPU logger and the 100 C heat stop. Results res/TAG_c{0,1}.out, res/TAG_gpu.csv.
cd ~/comfyui; tag=$1 wf=$2; shift 2
GPU_LOG_LIMIT_C=100 GPU_LOG_INTERRUPT=http://127.0.0.1:8188,http://127.0.0.1:8189 \
  python3 gpu_log.py res/${tag}_gpu.csv 1 2>> res/gpu_log.err & L=$!
P=()
for c in 0 1; do
  python3 ig_bench.py --url http://127.0.0.1:818$((8+c)) --log logs/c$c.log --wf $wf \
    --tag ${tag}_c$c --out res/amd.jsonl "$@" > res/${tag}_c$c.out 2>&1 & P+=($!)
done
wait "${P[@]}"; kill $L; sleep 1
for c in 0 1; do echo "card $c"; python3 -c "import sys,json
for l in open('res/${tag}_c$c.out'):
  try: r=json.loads(l); print(' ',r['run'],r['wall_s'],r['s_per_it'],r['ok'],r['err'])
  except Exception: print(' ',l.rstrip()[:200])"; done
python3 peak.py res/${tag}_gpu.csv; tail -1 res/gpu_log.err
