#!/usr/bin/env python3
"""Log AMD GPU and CPU sensors to CSV once per interval (plan E, step E5).

Reads only sysfs, so it runs as a normal user. CPU package power comes from
RAPL, which needs root on current kernels; the column stays empty without it.

Usage: gpu_log.py OUT.csv [interval_seconds]
Stop with Ctrl+C or SIGTERM.

Heat stop (optional, environment variables):
  GPU_LOG_LIMIT_C=100            junction or memory temperature that trips it
  GPU_LOG_INTERRUPT=URL[,URL]    ComfyUI base URLs; POST /interrupt to each on trip
  GPU_LOG_KILL_PIDS=PID[,PID]    processes to SIGTERM on trip (after the interrupt)
It trips after 3 readings in a row at or above the limit. Readings above 150 C are
ignored: the cards' sensors occasionally return a single bogus sample (1000 C and more).
A trip writes a line to stderr and to OUT.csv.trip; logging continues.
"""
import glob
import os
import signal
import sys
import time
import urllib.request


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


def trip(out, why):
    msg = f"{time.strftime('%H:%M:%S')} HEAT STOP: {why}"
    print(msg, file=sys.stderr, flush=True)
    with open(out + ".trip", "a") as f:
        f.write(msg + "\n")
    for url in filter(None, os.environ.get("GPU_LOG_INTERRUPT", "").split(",")):
        try:
            urllib.request.urlopen(urllib.request.Request(
                url.rstrip("/") + "/interrupt", data=b"", method="POST"), timeout=5)
        except OSError as e:
            print(f"interrupt {url} failed: {e}", file=sys.stderr)
    time.sleep(2)
    for pid in filter(None, os.environ.get("GPU_LOG_KILL_PIDS", "").split(",")):
        try:
            os.kill(int(pid), signal.SIGTERM)
        except (OSError, ValueError) as e:
            print(f"kill {pid} failed: {e}", file=sys.stderr)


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
                                 "vram_used_mib", "gtt_used_mib")]
    cols += ["cpu_tctl_c", "cpu_pkg_w"]

    limit = os.environ.get("GPU_LOG_LIMIT_C")
    limit = float(limit) if limit else None
    tripped = False
    over = {}
    stop = []
    signal.signal(signal.SIGTERM, lambda *a: stop.append(1))
    last_e, last_t = None, time.time()  # first row has no CPU power
    with open(out, "w", buffering=1) as f:
        f.write(",".join(cols) + "\n")
        try:
            while not stop:
                now = time.time()
                row = [f"{now:.1f}"]
                for pci, dev, hw in cards:
                    hot = [v for v in (read(hw + "/temp2_input", 1e3),
                                       read(hw + "/temp3_input", 1e3))
                           if v is not None and v <= 150]
                    if limit is not None and hot and max(hot) >= limit:
                        over[pci] = over.get(pci, 0) + 1
                    else:
                        over[pci] = 0
                    if not tripped and over[pci] >= 3:
                        tripped = True
                        trip(out, f"{pci} at {max(hot):.0f} C (limit {limit:.0f})")
                    row += [read(hw + "/power1_average", 1e6),
                            read(hw + "/temp1_input", 1e3),
                            read(hw + "/temp2_input", 1e3),
                            read(hw + "/temp3_input", 1e3),
                            read(hw + "/freq1_input", 1e6),
                            read(hw + "/freq2_input", 1e6),
                            read(hw + "/fan1_input"),
                            read(dev + "/gpu_busy_percent"),
                            read(dev + "/mem_info_vram_used", 1048576),
                            read(dev + "/mem_info_gtt_used", 1048576)]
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
