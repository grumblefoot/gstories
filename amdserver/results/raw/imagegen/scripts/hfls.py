import json, sys, urllib.request
repo, pat = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
d = json.load(urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}?blobs=true"))
for s in d.get("siblings", []):
    if pat in s["rfilename"]:
        l = s.get("lfs") or {}
        print(repo, s["rfilename"], s.get("size"), l.get("sha256", "-"), sep="\t")
