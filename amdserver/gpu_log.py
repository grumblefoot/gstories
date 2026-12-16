#!/usr/bin/env python3
"""Log AMD GPU and CPU sensors to CSV once per interval (plan E, step E5).

Reads only sysfs, so it runs as a normal user. CPU package power comes from
RAPL, which needs root on current kernels; the column stays empty without it.

Usage: gpu_log.py OUT.csv [interval_seconds]
Stop with Ctrl+C or SIGTERM.
"""
import glob
import os
import signal
import sys
import time


def read(path, scale=1.0):
    try:
        with open(path) as f:
            return float(f.read().strip()) / scale
    except (OSError, ValueError):
        return None


def gpus():
    found = []
    for card in sorted(glob.glob("/sys/class/drm/card[0-9]*/device")):
        hw = glob.glob(card + "/hwmon/hwmon*")
        if hw and open(hw[0] + "/name").read().strip() == "amdgpu":
            found.append((os.path.basename(os.path.realpath(card)), card, hw[0]))
    return found


def cpu_hwmon():
    for hw in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            if open(hw + "/name").read().strip() == "k10temp":
                return hw
        except OSError:
            pass
    return None


RAPL = "/sys/class/powercap/intel-rapl:0/energy_uj"


def main():
    out = sys.argv[1]
    interval = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
    cards = gpus()
    cpu = cpu_hwmon()
    cols = ["time"]
    for pci, _, _ in cards:
        p = "gpu_" + pci.replace(":", "").replace(".", "_") + "_"
        cols += [p + c for c in ("power_w", "edge_c", "junction_c", "mem_c",
                                 "sclk_mhz", "mclk_mhz", "fan_rpm", "busy_pct",
                                 "vram_used_mib")]
    cols += ["cpu_tctl_c", "cpu_pkg_w"]

    stop = []
    signal.signal(signal.SIGTERM, lambda *a: stop.append(1))
    last_e, last_t = None, time.time()  # first row has no CPU power
    with open(out, "w", buffering=1) as f:
        f.write(",".join(cols) + "\n")
        try:
            while not stop:
                now = time.time()
                row = [f"{now:.1f}"]
                for _, dev, hw in cards:
                    row += [read(hw + "/power1_average", 1e6),
                            read(hw + "/temp1_input", 1e3),
                            read(hw + "/temp2_input", 1e3),
                            read(hw + "/temp3_input", 1e3),
                            read(hw + "/freq1_input", 1e6),
                            read(hw + "/freq2_input", 1e6),
                            read(hw + "/fan1_input"),
                            read(dev + "/gpu_busy_percent"),
                            read(dev + "/mem_info_vram_used", 1048576)]
                row.append(read(cpu + "/temp1_input", 1e3) if cpu else None)
                e = read(RAPL)
                watts = None
                if e is not None and last_e is not None and e >= last_e:
                    watts = (e - last_e) / 1e6 / max(now - last_t, 1e-3)
                last_e, last_t = e, now
                row.append(watts)
                f.write(",".join("" if v is None else
                                 (v if isinstance(v, str) else f"{v:.1f}")
                                 for v in row) + "\n")
                time.sleep(max(0.0, interval - (time.time() - now)))
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
