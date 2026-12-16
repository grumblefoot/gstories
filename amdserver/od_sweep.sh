#!/usr/bin/env bash
# Overdrive sweep on AMDServer: sets clocks/voltage, runs a sustained bench, resets.
d=/sys/class/drm/card1/device; h=$(ls -d $d/hwmon/hwmon*)
cd ~/src/llama.cpp
od(){ echo manual | sudo tee $d/power_dpm_force_performance_level >/dev/null; for c in "$@"; do echo "$c" | sudo tee $d/pp_od_clk_voltage >/dev/null || echo "rejected: $c"; done; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null; }
reset(){ echo r | sudo tee $d/pp_od_clk_voltage >/dev/null; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null; echo auto | sudo tee $d/power_dpm_force_performance_level >/dev/null; }
run(){ sleep 20; ~/bench_run.sh $1 build-vulkan/bin/llama-bench -m /srv/models/gguf/gemma-4-26B-A4B-it-QAT-Q4_0.gguf -ngl 99 -fa 1 -ub 1024 -p 4096 -n 512 -r 4 >/dev/null; printf "%-14s " $1; grep gemma ~/bench/$1.out | sed "s/.*|  *\(pp4096\|tg512\) *| *\([0-9.]*\).*/\1 \2/" | tr "\n" " "; python3 -I ~/bench_summary.py ~/bench/$1.csv | head -1 | sed "s/gpu_[^:]*://"; }
echo 239000000 | sudo tee $h/power1_cap >/dev/null
reset; run od_stock239
for s in 2000 1700 1400; do od "s 1 $s"; run od_sclk$s; reset; done
od "vo -50"; run od_uv50; reset
od "s 1 1700" "vo -50"; run od_s1700_uv50; reset
