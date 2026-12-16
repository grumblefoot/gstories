#!/usr/bin/env python3
"""Summarise a sensor CSV from gpu_log.py for the busy part of a run.

Usage: bench_summary.py LABEL.csv [busy_threshold_pct]
Prints, per GPU, mean and peak power, peak edge/junction/memory temperature,
mean shader clock while busy, and peak VRAM; plus peak CPU temperature and
mean CPU package power while the GPU was busy.
"""
import csv
import sys


def main():
    path = sys.argv[1]
    thr = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
    rows = list(csv.DictReader(open(path)))
    if not rows:
        print("no rows")
        return
    gpus = sorted({k.rsplit("_", 2)[0].replace("_power", "")
                   for k in rows[0] if k.startswith("gpu_") and k.endswith("_power_w")})
    def f(r, k):
        try:
            return float(r[k])
        except (KeyError, ValueError, TypeError):
            return None
    for g in gpus:
        busy = [r for r in rows if (f(r, g + "_busy_pct") or 0) >= thr]
        if not busy:
            print(f"{g}: never busy >= {thr}%")
            continue
        def col(k, rs=busy):
            return [v for v in (f(r, g + "_" + k) for r in rs) if v is not None]
        p = col("power_w")
        print(f"{g}: busy {len(busy)} s | power mean {sum(p)/len(p):.0f} W peak {max(p):.0f} W | "
              f"edge {max(col('edge_c')):.0f} C junction {max(col('junction_c')):.0f} C "
              f"mem {max(col('mem_c')):.0f} C | sclk {sum(col('sclk_mhz'))/len(busy):.0f} MHz | "
              f"vram peak {max(col('vram_used_mib', rows)):.0f} MiB | fan peak {max(col('fan_rpm')):.0f} rpm")
        cpu_t = [v for v in (f(r, "cpu_tctl_c") for r in busy) if v is not None]
        cpu_w = [v for v in (f(r, "cpu_pkg_w") for r in busy) if v is not None]
        if cpu_t:
            print(f"  cpu: tctl peak {max(cpu_t):.0f} C | package mean {sum(cpu_w)/max(len(cpu_w),1):.0f} W")


if __name__ == "__main__":
    main()
