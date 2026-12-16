#!/usr/bin/env bash
d=/sys/class/drm/card1/device
cd ~/src/llama.cpp
od(){ echo manual | sudo tee $d/power_dpm_force_performance_level >/dev/null; for c in "$@"; do echo "$c" | sudo tee $d/pp_od_clk_voltage >/dev/null || echo "rejected: $c"; done; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null; }
reset(){ echo r | sudo tee $d/pp_od_clk_voltage >/dev/null; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null; echo auto | sudo tee $d/power_dpm_force_performance_level >/dev/null; }
P="Write a long, detailed story about a lighthouse keeper who discovers a message in a bottle. Include dialogue, the weather, and the keeper's memories of the sea."
gen(){ for i in 1 2; do build-vulkan/bin/llama-completion -m /srv/models/gguf/gemma-4-26B-A4B-it-QAT-Q4_0.gguf -ngl 99 -fa on -p "$P" -n 400 --temp 0 -s 1 -no-cnv 2>/dev/null | sha256sum | cut -c1-16; done | tr "\n" " "; }
run(){ sleep 15; ~/bench_run.sh $1 build-vulkan/bin/llama-bench -m /srv/models/gguf/gemma-4-26B-A4B-it-QAT-Q4_0.gguf -ngl 99 -fa 1 -ub 1024 -p 4096 -n 512 -r 4 >/dev/null; printf "%-14s " $1; grep gemma ~/bench/$1.out | sed "s/.*|  *\(pp4096\|tg512\) *| *\([0-9.]*\).*/\1 \2/" | tr "\n" " "; python3 -I ~/bench_summary.py ~/bench/$1.csv | head -1 | sed "s/gpu_[^:]*://"; printf "   output hashes: "; gen; echo; }
reset; printf "stock         output hashes: "; gen; echo
for m in 1040 1075; do od "s 1 2000" "m 1 $m"; cat $d/pp_od_clk_voltage | sed -n 2,6p | tr "\n" " "; echo; run od_s2000_m$m; reset; done
od "s 1 1700" "m 1 1075"; run od_s1700_m1075; reset
