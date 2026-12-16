#!/usr/bin/env python3
"""Measure a llama-server chat endpoint the way the aiserver SPM bench did.

Sends one roleplay-style chat request (system prompt + story context, about
1,000 tokens) and asks for a fixed-length reply, streaming. Reports time to
first token, decode tokens per second and the server's own timings. Runs the
same request several times: run 1 is cold, later runs can reuse the prompt
cache. With --parallel N, sends N different requests at once and reports the
total decode rate.

Usage: chat_bench.py PROMPT_FILE [--url URL] [--n 300] [--runs 3] [--parallel 1]
Stdlib only.
"""
import argparse
import json
import threading
import time
import urllib.request


def one(url, messages, n, out, idx):
    body = json.dumps({
        "messages": messages,
        "max_tokens": n,
        "temperature": 0.8,
        "stream": True,
        "ignore_eos": True,
        "chat_template_kwargs": {"enable_thinking": False},
        "timings_per_token": False,
    }).encode()
    req = urllib.request.Request(url + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    ttft = None
    tokens = 0
    timings = {}
    with urllib.request.urlopen(req, timeout=600) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                ev = json.loads(data)
            except ValueError:
                continue
            if "timings" in ev:
                timings = ev["timings"]
            for ch in ev.get("choices", []):
                delta = ch.get("delta", {})
                if delta.get("content") or delta.get("reasoning_content"):
                    if ttft is None:
                        ttft = time.time() - t0
                    tokens += 1
    total = time.time() - t0
    out[idx] = {"ttft": ttft, "total": total, "chunks": tokens, "timings": timings}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt_file")
    ap.add_argument("--url", default="http://127.0.0.1:8099")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--parallel", type=int, default=1)
    a = ap.parse_args()
    story = open(a.prompt_file).read()
    system = ("You are the narrator of an interactive story. Stay in character, write vivid "
              "prose, never speak or act for the player, and keep the scene moving.")
    for run in range(1, a.runs + 1):
        reqs = []
        for p in range(a.parallel):
            user = f"(Player {p}) I step closer to the window and ask what she saw last night."
            reqs.append([{"role": "system", "content": system},
                         {"role": "assistant", "content": story},
                         {"role": "user", "content": user}])
        out = [None] * a.parallel
        th = [threading.Thread(target=one, args=(a.url, m, a.n, out, i)) for i, m in enumerate(reqs)]
        t0 = time.time()
        for t in th:
            t.start()
        for t in th:
            t.join()
        wall = time.time() - t0
        for i, r in enumerate(out):
            t = r["timings"]
            print(f"run {run} req {i}: ttft {r['ttft']:.2f} s | prompt {t.get('prompt_n')} tok "
                  f"@ {t.get('prompt_per_second', 0):.0f} t/s | decode {t.get('predicted_n')} tok "
                  f"@ {t.get('predicted_per_second', 0):.1f} t/s | cached {t.get('cache_n')} | "
                  f"draft acc {t.get('draft_n_accepted', '-')}/{t.get('draft_n', '-')}")
        if a.parallel > 1:
            gen = sum(r["timings"].get("predicted_n", 0) for r in out)
            print(f"run {run}: {a.parallel} parallel, {gen} tokens in {wall:.1f} s = {gen / wall:.1f} t/s total")


if __name__ == "__main__":
    main()
