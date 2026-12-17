#!/usr/bin/env bash
# DRAFT (E6, not installed). Applies the AMDServer GPU tuning at boot; runs as root from
# gpu-tune.service. Settings from results/E5_dual_gpu_2026-12-17.md, sections 5 and 6:
#   both cards: max shader clock 2100 MHz, no voltage offset, power cap 239 W, power mode auto;
#   AMD reference card (subsystem 1002:0e3a): fan fixed at 50% (pwm 127).
# Cards are found by vendor/device and subsystem ID, not by bus number, so a slot or M.2 change
# does not apply the fan setting to the wrong card. Needs amdgpu.ppfeaturemask=0xfff7ffff.
# Usage: gpu-tune.sh [apply|reset]
set -u
SCLK=2100; PCAP_W=239; REF_SUBSYS=0x1002:0x0e3a; REF_PWM=127
MODE=${1:-apply}; rc=0; found=0
for d in /sys/bus/pci/devices/*; do
  [ "$(cat $d/vendor 2>/dev/null):$(cat $d/device 2>/dev/null)" = "0x1002:0x73bf" ] || continue
  [ -e $d/pp_od_clk_voltage ] || { echo "$d: no overdrive interface (ppfeaturemask?)"; rc=1; continue; }
  found=$((found+1)); h=$(ls -d $d/hwmon/hwmon* | head -1)
  sub="$(cat $d/subsystem_vendor):$(cat $d/subsystem_device)"
  echo r > $d/pp_od_clk_voltage && echo c > $d/pp_od_clk_voltage || rc=1
  if [ "$MODE" = apply ]; then
    { echo manual > $d/power_dpm_force_performance_level &&
      echo "s 1 $SCLK" > $d/pp_od_clk_voltage && echo "vo 0" > $d/pp_od_clk_voltage &&
      echo c > $d/pp_od_clk_voltage && echo $((PCAP_W * 1000000)) > $h/power1_cap; } || rc=1
    # auto keeps the committed cap; 'manual' halved ROCm split decode (E5 dual report).
    echo auto > $d/power_dpm_force_performance_level || rc=1
    if [ "$sub" = "$REF_SUBSYS" ]; then echo 1 > $h/pwm1_enable && echo $REF_PWM > $h/pwm1 || rc=1; fi
  else
    echo auto > $d/power_dpm_force_performance_level
    cat $h/power1_cap_default > $h/power1_cap; echo 2 > $h/pwm1_enable
  fi
  echo "$(basename $d) $sub: level $(cat $d/power_dpm_force_performance_level)," \
       "sclk max $(sed -n 3p $d/pp_od_clk_voltage | awk '{print $2}'), cap $(( $(cat $h/power1_cap) / 1000000 )) W," \
       "fan mode $(cat $h/pwm1_enable) pwm $(cat $h/pwm1)"
done
[ $found -eq 2 ] || { echo "expected 2 RX 6800 XT, found $found"; rc=1; }
exit $rc
