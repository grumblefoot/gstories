#!/usr/bin/env bash
# Fixed fan speed on the reference card (0f) under the ROCm per-card QAT load; restores auto fan on exit.
H=$(ls -d /sys/bus/pci/devices/0000:0f:00.0/hwmon/hwmon*)
restore(){ echo 2 | sudo tee $H/pwm1_enable >/dev/null; bash ~/apply_tune.sh stock >/dev/null 2>&1; }
trap restore EXIT
bash ~/apply_tune.sh tune >/dev/null 2>&1
for pct in ${*:-50 65}; do
  echo 1 | sudo tee $H/pwm1_enable >/dev/null
  echo $((pct*255/100)) | sudo tee $H/pwm1 >/dev/null
  sleep 60
  echo "#### reference fan ${pct}% (pwm $(cat $H/pwm1), $(cat $H/fan1_input) rpm before load)"
  bash ~/dual_tput.sh gemma-4-26B-A4B-it-QAT-Q4_0 rocm 2>&1 | grep -E "^==|gpu_"
  sudo cp ~/bench/tput_rocm_gemma_4_26B_percard.csv ~/bench/fan${pct}_percard.csv
done
restore; echo "restored: pwm1_enable=$(cat $H/pwm1_enable)"
