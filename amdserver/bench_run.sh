#!/usr/bin/env bash
# Run one benchmark with the sensor logger alongside (plan E, step E5).
# Usage: bench_run.sh LABEL command [args...]
# Writes ~/bench/LABEL.out (command output) and ~/bench/LABEL.csv (sensors, 1 s).
set -u
label=$1; shift
mkdir -p ~/bench
sudo python3 -I ~/gpu_log.py ~/bench/"$label".csv 1 &
logger=$!
sleep 2                       # idle baseline before the run
start=$(date +%s)
"$@" > ~/bench/"$label".out 2> ~/bench/"$label".err
rc=$?
sleep 3                       # cool-down tail
sudo kill -TERM "$logger" 2>/dev/null   # sudo passes SIGTERM on to the logger
wait "$logger" 2>/dev/null
echo "label=$label rc=$rc seconds=$(( $(date +%s) - start ))"
exit $rc
