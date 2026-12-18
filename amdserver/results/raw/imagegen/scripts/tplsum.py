import json, sys
d = json.load(open(sys.argv[1]))
def show(nodes, links, label):
    print(f"--- {label}")
    lk = {}
    for l in links:
        if isinstance(l, dict): lk[l["id"]] = (l["origin_id"], l["origin_slot"])
        else: lk[l[0]] = (l[1], l[2])
    for n in sorted(nodes, key=lambda n: n.get("order", 0)):
        if n.get("mode", 0) in (2, 4): continue  # muted / bypassed
        ins = {i["name"]: lk.get(i.get("link")) for i in n.get("inputs", []) if i.get("link") is not None}
        print(n["id"], n["type"], json.dumps(n.get("widgets_values"))[:200], ins)
show(d.get("nodes", []), d.get("links", []), "top")
for sg in d.get("definitions", {}).get("subgraphs", []):
    show(sg.get("nodes", []), sg.get("links", []), "subgraph " + sg.get("name", ""))
