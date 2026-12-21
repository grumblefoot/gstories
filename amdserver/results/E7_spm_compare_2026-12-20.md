# Plan E step 7a — P6: SPM side-by-side comparison (AMDServer vs. aiserver, 2026-12-20)

Numbers-only benchmark report (no chat text, prompts, or private addresses).

## Configuration (identical on both machines)

| Parameter | Value |
|---|---|
| Chat model | `Gemma4-26B-A4B-QAT-Uncensored-HauhauCS-Balanced-Q4_K_M.gguf` (`sha256:3c131334...`) |
| Embedding model | `Qwen3-Embedding-0.6B-Q8_0.gguf` (`sha256:06507c7b...`, CPU-only `-ngl 0`, dim=1024) |
| Context / KV / slots | `262,144` ctx, `q8_0` KV (`-ctk q8_0 -ctv q8_0`), `--parallel 1`, `-fa on`, `--fit off`, `-n 4096` |
| SPM revision | `6586fa94735f3649463eb731d346b53d6728919e` (tag `v0.6.0`), `SPM_CONTEXT_WINDOW_OVERRIDE=262144` |
| Test flow | 3-turn synthetic roleplay (`amdserver/e7/p6_compare.py`), `temperature=0.0`, `max_tokens=256`, streaming |
| AMDServer path | SSH `-L 15050:127.0.0.1:5050` (`ForwardAgent no`), 2x RX 6800 XT (ROCm, `gpu-tune` 2100 MHz / 239 W cap) |
| aiserver path | Local `127.0.0.1:15055` (Vulkan, Strix Halo 8060S iGPU, isolated throwaway Postgres container) |

## Per-turn measurements

### AMDServer (2x RX 6800 XT, ROCm)

| Turn | TTFT (s) | SPM pre-reply (s) | Stream window (s) | Total turn (s) | Reply chars | Est. tokens (~4 ch/tok) | Effective turn speed (est. tok/s) | GPU power avg (W, 2 cards) | GPU power peak (W, 2 cards) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4.190 | 2.260 | 1.294 | 5.484 | 878 | 220 | 40.12 | 118.8 | 161.0 |
| 2 | 3.837 | — | 0.000* | 3.837 | 879 | 220 | 57.34 | 161.0 | 161.0 |
| 3 | 11.550 | 10.815 | 0.000* | 11.550 | 885 | 221 | 19.13 | 153.0 | 153.0 |
| **Mean** | **6.526** | — | — | **6.957** | **881** | **220** | **31.67** | **144.3** | **161.0** |

*\*Note: On turns 2 and 3, SPM buffered the reply during its background reply-check/gating pass and emitted the content in a single SSE flush (`gen_s=0.000`), so total turn time and effective turn speed (`est_tokens / total_s`) are the apples-to-apples user-perceived metrics.*

### aiserver (Ryzen AI Max+ 395 / 8060S iGPU, Vulkan)

| Turn | TTFT (s) | SPM pre-reply (s) | Stream window (s) | Total turn (s) | Reply chars | Est. tokens (~4 ch/tok) | Effective turn speed (est. tok/s) | APU/GPU power avg (W) | APU/GPU power peak (W) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 3.010 | 2.990 | 1.794 | 4.804 | 885 | 221 | 46.00 | 85.9 | 99.6 |
| 2 | 1.839 | 1.784 | 1.665 | 3.504 | 845 | 211 | 60.22 | 78.2 | 96.3 |
| 3 | 2.433 | 2.373 | 1.464 | 3.897 | 872 | 218 | 55.94 | 81.3 | 99.6 |
| **Mean** | **2.427** | **2.382** | **1.641** | **4.068** | **867** | **217** | **53.26** | **81.8** | **99.6** |

## Summary comparison

| Metric (3-turn mean) | AMDServer | aiserver | Notes |
|---|---:|---:|---|
| Turn 1–2 total time (s) | 4.66 | 4.15 | Very close (~0.5 s apart) on normal turns |
| Turn 3 total time (s) | 11.55 | 3.90 | AMDServer Turn 3 included an SPM background helper/gating pause |
| Stream decode window (Turn 1, s) | 1.294 | 1.794 | AMDServer streamed ~28% faster once tokens started (`~170` vs `~123` burst est. tok/s) |
| Mean GPU power (W) | 144.3 | 81.8 | Sum of 2x RX 6800 XT vs. single Strix Halo APU package |
| Peak GPU power (W) | 161.0 | 99.6 | Well within AMDServer's 239 W/card `gpu-tune` cap |

