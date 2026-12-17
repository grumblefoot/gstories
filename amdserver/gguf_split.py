"""Print (or set) the split.* header fields of a GGUF file. Usage: gguf_split.py FILE [no count]"""
import struct, sys
SZ = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
FMT = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
path = sys.argv[1]
f = open(path, "r+b" if len(sys.argv) > 2 else "rb")
assert f.read(4) == b"GGUF"
ver, nt, nkv = struct.unpack("<IQQ", f.read(20))
found = {}
def skip_val(t):
    if t == 8:
        n, = struct.unpack("<Q", f.read(8)); f.seek(n, 1)
    elif t == 9:
        at, n = struct.unpack("<IQ", f.read(12))
        for _ in range(n): skip_val(at)
    else:
        f.seek(SZ[t], 1)
for _ in range(nkv):
    kl, = struct.unpack("<Q", f.read(8)); key = f.read(kl).decode()
    t, = struct.unpack("<I", f.read(4))
    if key.startswith(("split.", "general.architecture")) and t != 9:
        pos = f.tell()
        if t == 8:
            n, = struct.unpack("<Q", f.read(8)); val = f.read(n).decode()
        else:
            val, = struct.unpack("<" + FMT[t], f.read(SZ[t]))
        found[key] = (val, t, pos)
    else:
        skip_val(t)
print(path.rsplit("/", 1)[-1], "tensors", nt, {k: v[0] for k, v in found.items()})
if len(sys.argv) > 2:
    for key, new in (("split.no", int(sys.argv[2])), ("split.count", int(sys.argv[3]))):
        val, t, pos = found[key]; f.seek(pos); f.write(struct.pack("<" + FMT[t], new))
    print("set split.no/count to", sys.argv[2], sys.argv[3])
