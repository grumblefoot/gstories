#!/usr/bin/env bash
# Undervolt sweep, both cards: shader clock capped at CAP MHz plus a voltage offset per step.
# Per step: greedy output hash on each card (must match the step-0 hash), then both cards under
# load together with sensor logging; abort on any amdgpu error in the kernel log.
# Usage: uv_sweep.sh [CAP|stock] [offsets...]   default: 2000  0 -50 -75 -100 -125 -150
CAP=${1:-2000}; shift || true; OFFS=${*:-0 -50 -75 -100 -125 -150}
cd ~/src/llama.cpp
M=/srv/models/gguf/gemma-4-26B-A4B-it-QAT-Q4_0.gguf
CARDS="0c 0f"; declare -A DEV=([0c]=Vulkan0 [0f]=Vulkan1)
dpath(){ echo /sys/bus/pci/devices/0000:$1:00.0; }
od(){ for c in $CARDS; do d=$(dpath $c); echo manual | sudo tee $d/power_dpm_force_performance_level >/dev/null
        for x in $([ "$CAP" != stock ] && echo "s_1_$CAP") "vo_$1"; do x=${x//_/ }; echo "$x" | sudo tee $d/pp_od_clk_voltage >/dev/null || echo "rejected on $c: $x"; done
        echo c | sudo tee $d/pp_od_clk_voltage >/dev/null; done; }
reset(){ for c in $CARDS; do d=$(dpath $c); echo r | sudo tee $d/pp_od_clk_voltage >/dev/null; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null
        echo auto | sudo tee $d/power_dpm_force_performance_level >/dev/null; done; }
P="Write a long, detailed story about a lighthouse keeper who discovers a message in a bottle. Include dialogue, the weather, and the keeper's memories of the sea."
gen(){ build-vulkan/bin/llama-completion -m $M -dev $1 -ngl 99 -fa on -p "$P" -n 400 --temp 0 -s 1 -no-cnv 2>/dev/null | sha256sum | cut -c1-16; }
errs(){ sudo journalctl -k --since=@$1 --no-pager | grep -ciE "amdgpu.*(timeout|reset|error|fail|fault)|gpu hang"; }
B="build-vulkan/bin/llama-bench -m $M -ngl 99 -fa 1 -p 2048 -n 512 -r 12 -o md"
declare -A REF
for off in $OFFS; do
  T0=$(date +%s); od $off; sleep 5
  v="$(sed -n '/OD_VDDGFX_OFFSET/{n;p}' $(dpath 0c)/pp_od_clk_voltage)/$(sed -n '/OD_VDDGFX_OFFSET/{n;p}' $(dpath 0f)/pp_od_clk_voltage)"
  hs=""; bad=0
  for c in $CARDS; do h=$(gen ${DEV[$c]}); [ -z "${REF[$c]:-}" ] && REF[$c]=$h; [ "$h" = "${REF[$c]}" ] || bad=1; hs="$hs $c:$h"; done
  L=uv_s${CAP}_${off#-}
  ~/bench_run.sh $L bash -c "$B -dev Vulkan0 > ~/bench/${L}_v0.out 2>&1 & $B -dev Vulkan1 > ~/bench/${L}_v1.out 2>&1; wait" >/dev/null 2>&1
  e=$(errs $T0)
  printf "offset %4s mV (set %s) hashes%s %s | errors %s\n" $off "$v" "$hs" "$([ $bad = 1 ] && echo MISMATCH || echo same)" $e
  for x in v0 v1; do grep -E "^\| gemma" ~/bench/${L}_$x.out | sed -E 's/.*\| *(pp2048|tg512) *\| *([0-9.]+).*/  \1 \2/' | tr "\n" " "; done; echo
  python3 -I ~/bench_summary.py ~/bench/$L.csv | grep gpu_ | sed 's/^/  /'
  if [ $bad = 1 ] || [ "$e" != 0 ]; then echo "STOP at $off mV"; sudo journalctl -k --since=@$T0 --no-pager | grep -iE "amdgpu" | tail -5; break; fi
  sleep 20
done
reset; echo "reset to stock: $(sed -n 2,3p $(dpath 0c)/pp_od_clk_voltage | tr '\n' ' ') / $(sed -n 2,3p $(dpath 0f)/pp_od_clk_voltage | tr '\n' ' ')"
