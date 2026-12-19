"""Step A attention patch (PLAN_2.md section 3): make q/k/v contiguous in attention_pytorch()
before SDPA. On gfx1151, AOTriton runs strided q/k/v several times slower (ROCm/TheRock#8973).
Fails the build if ComfyUI's code no longer matches."""
import sys

path = sys.argv[1]
s = open(path).read()
start = s.index("def attention_pytorch(")
old = "        q, k, v = map(lambda t: t.transpose(1, 2), (q, k, v))\n"
i = s.index(old, start)
assert i < s.index("\ndef ", start + 1), "transpose line not inside attention_pytorch"
add = "        q, k, v = q.contiguous(), k.contiguous(), v.contiguous()  # gfx1151 (ROCm/TheRock#8973)\n"
s = s[:i] + old + add + s[i + len(old):]
open(path, "w").write(s)
print("patched", path)
