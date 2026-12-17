#!/usr/bin/env bash
# Combined tuning per card: shader clock cap (or 'stock'), voltage offset per card, power cap (W).
# Per config: greedy output hash on each card (must equal the known-good stock hash), then both
# cards under heavier load together (heat soak) with sensor logging; stop on mismatch or errors.
# Usage: combo_sweep.sh "LABEL SCLK OFF_0c OFF_0f PCAP_W" ...
cd ~/src/llama.cpp
M=/srv/models/gguf/gemma-4-26B-A4B-it-QAT-Q4_0.gguf
GOOD=788f1aeca0222333            # stock output hash, both cards (uv_sweep, 2026-12-16)
declare -A DEV=([0c]=Vulkan0 [0f]=Vulkan1)
dpath(){ echo /sys/bus/pci/devices/0000:$1:00.0; }
setcard(){ local d=$(dpath $1) h; h=$(ls -d $d/hwmon/hwmon*)
  echo r | sudo tee $d/pp_od_clk_voltage >/dev/null; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null
  echo manual | sudo tee $d/power_dpm_force_performance_level >/dev/null
  [ "$2" != stock ] && { echo "s 1 $2" | sudo tee $d/pp_od_clk_voltage >/dev/null || echo "rejected s $2"; }
  echo "vo $3" | sudo tee $d/pp_od_clk_voltage >/dev/null || echo "rejected vo $3"
  echo c | sudo tee $d/pp_od_clk_voltage >/dev/null
  echo $(( $4 * 1000000 )) | sudo tee $h/power1_cap >/dev/null; }
reset(){ for c in 0c 0f; do local d=$(dpath $c) h; h=$(ls -d $d/hwmon/hwmon*)
  echo r | sudo tee $d/pp_od_clk_voltage >/dev/null; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null
  echo auto | sudo tee $d/power_dpm_force_performance_level >/dev/null; cat $h/power1_cap_default | sudo tee $h/power1_cap >/dev/null; done; }
P="Write a long, detailed story about a lighthouse keeper who discovers a message in a bottle. Include dialogue, the weather, and the keeper's memories of the sea."
gen(){ build-vulkan/bin/llama-completion -m $M -dev $1 -ngl 99 -fa on -p "$P" -n 400 --temp 0 -s 1 -no-cnv 2>/dev/null | sha256sum | cut -c1-16; }
B="build-vulkan/bin/llama-bench -m $M -ngl 99 -fa 1 -p 2048 -n 512 -r 20 -o md"
for cfg in "$@"; do
  set -- $cfg; L=combo_$1
  T0=$(date +%s); setcard 0c $2 $3 $5; setcard 0f $2 $4 $5; sleep 5
  hs=""; bad=0; for c in 0c 0f; do h=$(gen ${DEV[$c]}); [ "$h" = $GOOD ] || bad=1; hs="$hs $c:$h"; done
  ~/bench_run.sh $L bash -c "$B -dev Vulkan0 > ~/bench/${L}_v0.out 2>&1 & $B -dev Vulkan1 > ~/bench/${L}_v1.out 2>&1; wait" >/dev/null 2>&1
  e=$(sudo journalctl -k --since=@$T0 --no-pager | grep -ciE "amdgpu.*(timeout|reset|error|fail|fault)|gpu hang")
  echo "== $1: sclk $2, offset 0c $3 / 0f $4 mV, power cap $5 W | hashes$hs $([ $bad = 1 ] && echo MISMATCH || echo ok) | errors $e"
  for x in v0 v1; do grep -E "^\| gemma" ~/bench/${L}_$x.out | sed -E 's/.*\| *(pp2048|tg512) *\| *([0-9.]+).*/  \1 \2/' | tr "\n" " "; done; echo
  python3 -I ~/bench_summary.py ~/bench/$L.csv | grep gpu_ | sed 's/^/  /'
  [ $bad = 1 ] || [ "$e" != 0 ] && { echo STOP; break; }
  sleep 30
done
reset; echo "reset to stock"
