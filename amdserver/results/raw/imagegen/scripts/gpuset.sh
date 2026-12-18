#!/usr/bin/env bash
# gpuset.sh cap WATTS | sclk MHZ | fan auto|fixed | show   (test-time overrides; undo: systemctl restart gpu-tune)
for hw in /sys/class/drm/card*/device/hwmon/hwmon*; do
  [ "$(cat $hw/name)" = amdgpu ] || continue
  dev=$(readlink -f $hw/../..); sub=$(cat $dev/subsystem_device)
  case "$1" in
    sclk) od=$dev/pp_od_clk_voltage; lvl=$dev/power_dpm_force_performance_level
          echo manual | sudo tee $lvl >/dev/null; echo "s 1 $2" | sudo tee $od >/dev/null
          echo c | sudo tee $od >/dev/null; echo auto | sudo tee $lvl >/dev/null ;;
    cap) echo $(( $2 * 1000000 )) | sudo tee $hw/power1_cap >/dev/null ;;
    fan) [ "$sub" = 0x0e3a ] && { [ "$2" = auto ] && echo 2 | sudo tee $hw/pwm1_enable >/dev/null || { echo 1 | sudo tee $hw/pwm1_enable >/dev/null; echo 127 | sudo tee $hw/pwm1 >/dev/null; }; } ;;
  esac
  echo "$(basename $dev) sub $sub cap $(( $(cat $hw/power1_cap) / 1000000 ))W fan_mode $(cat $hw/pwm1_enable) pwm $(cat $hw/pwm1) sclk_max $(grep -A2 OD_SCLK $dev/pp_od_clk_voltage | tail -1 | tr -s " ")"
done
