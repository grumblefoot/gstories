import importlib.util, json, sys, urllib.request
s = importlib.util.spec_from_file_location("b", sys.argv[1]); b = importlib.util.module_from_spec(s); s.loader.exec_module(b)
oi = json.load(urllib.request.urlopen(sys.argv[2] + "/object_info"))
for k, (f, d, *_ ) in b.WORKFLOWS.items():
    for extra in ({}, {"loader": "gguf"}, {"loader": "gguf_distorch"}, {"workunits": "2", "lora": "1", "tiled": "1"}):
        wf = f(dict(d, prefix="t", **dict(extra, **({"alpha": "none"} if "aiserver" in sys.argv[3:] else {})))); probs = []
        for nid, n in wf.items():
            ct = n["class_type"]
            if ct not in oi: probs.append(f"missing node {ct}"); continue
            spec = oi[ct]["input"]; req = spec.get("required", {}); opt = spec.get("optional", {})
            for r in req:
                if r not in n["inputs"]: probs.append(f"{ct}: needs {r}")
            for i in n["inputs"]:
                if i not in req and i not in opt: probs.append(f"{ct}: unknown input {i}")
        print(k, extra or "", "OK" if not probs else sorted(set(probs)))
