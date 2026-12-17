#!/usr/bin/env bash
# Apply or reset the recommended two-card tuning (E5 section 8). Not persistent across reboot.
# Usage: apply_tune.sh [tune|stock|show] [SCLK] [OFF_0c] [OFF_0f]
#   default tune: max 2100 MHz, no undervolt, power cap 239 W. Undervolts passed the Vulkan output
#   checks and a 1-hour soak, but under ROCm they caused GPU memory faults at the first request on
#   both cards (reference at -50/-100 mV, PowerColor at -125 mV), 2026-12-17; the cap alone passed
#   17 of 17 runs. At a capped clock the undervolt saved only a few watts anyway.
MODE=${1:-tune}; SCLK=${2:-2100}; OFF0C=${3:-0}; OFF0F=${4:-0}; PCAP=239
declare -A OFF=([0c]=$OFF0C [0f]=$OFF0F)
for c in 0c 0f; do
  d=/sys/bus/pci/devices/0000:$c:00.0; h=$(ls -d $d/hwmon/hwmon*)
  if [ "$MODE" != show ]; then
    echo r | sudo tee $d/pp_od_clk_voltage >/dev/null; echo c | sudo tee $d/pp_od_clk_voltage >/dev/null
  fi
  case $MODE in
    tune)
      echo manual | sudo tee $d/power_dpm_force_performance_level >/dev/null
      [ "$SCLK" != stock ] && echo "s 1 $SCLK" | sudo tee $d/pp_od_clk_voltage >/dev/null
      echo "vo ${OFF[$c]}" | sudo tee $d/pp_od_clk_voltage >/dev/null
      echo c | sudo tee $d/pp_od_clk_voltage >/dev/null
      echo $((PCAP * 1000000)) | sudo tee $h/power1_cap >/dev/null
      # Back to automatic power management: the committed clock cap and offset stay in force, and
      # in 'manual' the card reacts badly to the stop-start load of a model split across two cards
      # (ROCm decode fell from 84 to 50 tok/s, 2026-12-17).
      echo auto | sudo tee $d/power_dpm_force_performance_level >/dev/null ;;
    stock)
      echo auto | sudo tee $d/power_dpm_force_performance_level >/dev/null
      cat $h/power1_cap_default | sudo tee $h/power1_cap >/dev/null ;;
  esac
  printf "%s: level %s, sclk max %s, offset %s, power cap %s W\n" $c "$(cat $d/power_dpm_force_performance_level)" \
    "$(sed -n 3p $d/pp_od_clk_voltage | awk '{print $2}')" "$(sed -n '/OD_VDDGFX_OFFSET/{n;p}' $d/pp_od_clk_voltage)" $(( $(cat $h/power1_cap) / 1000000 ))
done
