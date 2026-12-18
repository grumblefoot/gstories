import csv, sys
r = list(csv.DictReader(open(sys.argv[1]))); step = int(sys.argv[2]) if len(sys.argv) > 2 else 10
t0 = float(r[0]["time"]); a, b = "gpu_00000f00_0_", "gpu_00000c00_0_"
for x in r[::step] + [r[-1]]:
    print(f'{float(x["time"])-t0:5.0f}s  ref(0f): {x[a+"power_w"]:>5}W J{x[a+"junction_c"]:>6} mem{x[a+"mem_c"]:>5} fan{x[a+"fan_rpm"]:>6} busy{x[a+"busy_pct"]:>5} | PC(0c): {x[b+"power_w"]:>5}W J{x[b+"junction_c"]:>6} mem{x[b+"mem_c"]:>5} fan{x[b+"fan_rpm"]:>6}')
