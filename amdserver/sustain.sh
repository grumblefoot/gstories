#!/usr/bin/env bash
d=/sys/class/drm/card1/device
od(){ echo manual | sudo tee $d/power_dpm_force_performance_level >/dev/null; for c in "$@"; do echo "$c" | sudo tee $d/pp_od_clk_voltage >/dev/null; done; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null; }
reset(){ echo r | sudo tee $d/pp_od_clk_voltage >/dev/null; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null; echo auto | sudo tee $d/power_dpm_force_performance_level >/dev/null; }
summ(){ python3 -I -c 'import re,sys
t=open(sys.argv[1]).read(); d=[float(x) for x in re.findall(r"decode \d+ tok @ ([0-9.]+) t/s",t)]; tot=[float(x) for x in re.findall(r"= ([0-9.]+) t/s total",t)]
print("requests",len(d),"per-request decode mean %.1f | total %.1f t/s" % (sum(d)/len(d), sum(tot)/max(len(tot),1)))' ~/bench/$1.out; python3 -I ~/bench_summary.py ~/bench/$1.csv | head -1; }
Q=gemma-4-26B-A4B-it-QAT-Q4_0.gguf
reset; bash ~/srv_bench.sh warm vulkan $Q -c 131072 -ctk q8_0 -ctv q8_0 -ub 1024 >/dev/null
reset; RUNS=60 PAR=2 bash ~/srv_bench.sh sustain_stock vulkan $Q -c 131072 -ctk q8_0 -ctv q8_0 -ub 1024 -np 2 >/dev/null; echo "stock:"; summ sustain_stock
od "s 1 2000"; sleep 30; RUNS=60 PAR=2 bash ~/srv_bench.sh sustain_s2000 vulkan $Q -c 131072 -ctk q8_0 -ctv q8_0 -ub 1024 -np 2 >/dev/null; echo "max 2000 MHz:"; summ sustain_s2000; reset
journalctl -k -b --no-pager | grep -iE "0b:00.0.*(error|fault|timeout|reset|hang)" | tail -3
