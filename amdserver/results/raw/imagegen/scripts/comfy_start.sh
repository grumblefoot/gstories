#!/usr/bin/env bash
# comfy_start.sh NAME PORT DEVICES [extra ComfyUI args]   (AMDServer, image/video tests)
# Starts ComfyUI on 127.0.0.1:PORT with HIP_VISIBLE_DEVICES=DEVICES (e.g. 0, 1 or 0,1).
# Log ~/comfyui/logs/NAME.log, pid ~/comfyui/logs/NAME.pid. Waits until the API answers.
set -eu
name=$1 port=$2 dev=$3; shift 3
cd ~/comfyui/app; mkdir -p ~/comfyui/logs ~/comfyui/out
HIP_VISIBLE_DEVICES=$dev nohup ~/comfyui/venv/bin/python main.py --listen 127.0.0.1 --port "$port" \
  --disable-api-nodes --output-directory ~/comfyui/out "$@" > ~/comfyui/logs/$name.log 2>&1 &
echo $! > ~/comfyui/logs/$name.pid
for i in $(seq 1 90); do curl -sf 127.0.0.1:$port/system_stats >/dev/null && { echo "$name up on $port (dev $dev, pid $(cat ~/comfyui/logs/$name.pid))"; exit 0; }; sleep 2; done
echo "$name did not start"; tail -20 ~/comfyui/logs/$name.log; exit 1
