#!/usr/bin/env bash
# Measure the real core voltage (hwmon in0_input, vddgfx) and power under load for
# clock-cap/offset combinations, one card at a time.  Usage: uv_volt.sh
cd ~/src/llama.cpp; M=/srv/models/gguf/gemma-4-26B-A4B-it-QAT-Q4_0.gguf
declare -A DEV=([0c]=Vulkan0 [0f]=Vulkan1)
for c in 0c 0f; do
  d=/sys/bus/pci/devices/0000:$c:00.0; h=$(ls -d $d/hwmon/hwmon*)
  for cfg in "stock 0" "stock -100" "2000 0" "2000 -50" "2000 -100" "2000 -150"; do
    set -- $cfg
    echo r | sudo tee $d/pp_od_clk_voltage >/dev/null; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null
    echo manual | sudo tee $d/power_dpm_force_performance_level >/dev/null
    [ $1 != stock ] && echo "s 1 $1" | sudo tee $d/pp_od_clk_voltage >/dev/null
    echo "vo $2" | sudo tee $d/pp_od_clk_voltage >/dev/null; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null
    build-vulkan/bin/llama-bench -m $M -dev ${DEV[$c]} -ngl 99 -fa 1 -p 0 -n 512 -r 3 >/dev/null 2>&1 & pid=$!
    sleep 8; mv=0; w=0; s=0; n=0
    while kill -0 $pid 2>/dev/null; do
      if [ $(cat $d/gpu_busy_percent) -ge 50 ]; then
        mv=$((mv+$(cat $h/in0_input))); w=$((w+$(cat $h/power1_average)/1000000)); s=$((s+$(cat $h/freq1_input)/1000000)); n=$((n+1)); fi
      sleep 0.5; done
    [ $n -gt 0 ] && echo "card $c cap $1 offset $2 mV: vddgfx $((mv/n)) mV, power $((w/n)) W, sclk $((s/n)) MHz ($n samples)"
  done
  echo r | sudo tee $d/pp_od_clk_voltage >/dev/null; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null
  echo auto | sudo tee $d/power_dpm_force_performance_level >/dev/null
done
