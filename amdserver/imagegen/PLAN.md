# Image and video generation tests: AMDServer and aiserver (plan E side test, draft rev 3)

Draft 2026-12-17. Rev 3: scaled to a homelab hardware test (owner, 2026-12-17). AMDServer is a
test box that gets wiped before it goes live, so it gets ordinary installs; the review's
AMDServer hardening (rev 2) is dropped. aiserver is not wiped, so nothing new runs there. Not
yet approved; nothing deployed.

## 1. Goal

Find out what image and video generation each machine can do, and how fast, so the owner can
decide whether AMDServer has a second job beyond the LLM. Measure the following:

- **AMDServer** (2 × RX 6800 XT, RDNA2 gfx1030, 16 GB each, 64 GB RAM, PCIe Gen3 x8):
  - one card;
  - two jobs at once, one per card;
  - one model split across both cards.
- **aiserver** (Strix Halo 8060S, about 124 GiB unified memory): the same models, plus the larger
  ones that only fit there.

Out of scope:
- a service, starting at boot, access from other devices, SPM integration;
- choosing a model for the household.

This is a measurement pass only.

## 2. Ground rules

- **LLMs and SillyTavern off during the aiserver tests**:
  - Check `gufo-flash` and `lemond` with `systemctl --user is-active`, and stop whichever is
    running. GTT use should be about 2 GB.
  - Stop SillyTavern for the whole test window. Its connection and image-generation settings can
    point at localhost services, and tester accounts have no password.
  - The owner confirms no testers are active before the start.
  - At the end: stop ComfyUI, check `ss -ltnp`, start lemond, start SillyTavern, then confirm
    SPM is healthy (`python -m spm status`).
  - On AMDServer, check that no llama-server is running and both cards' VRAM is free.
- **Localhost only.** ComfyUI listens on 127.0.0.1 (port 8188, never 8000, which is
  SillyTavern's tailnet port). Check with `ss -ltnp`. No SSH port forwards, tunnels or firewall
  changes.
- **Headless.** Runs go through ComfyUI's HTTP API from a script on the same machine. The owner
  views outputs as files copied to aiserver.
- **No paid or cloud nodes, no add-on installers.**
  - Start with `--disable-api-nodes`.
  - Not used: ComfyUI-Manager, `--enable-manager`, `--front-end-version`, comfy-cli.
- **Model files:** `.safetensors` and `.gguf` only (no `.ckpt`, `.pt` or `.pth`, which can run
  code when loaded), sha256 checked against the Hugging Face listing. Downloaded on aiserver and
  rsynced to AMDServer, as for the Qwen4 tests.
- **Prompts** are ours and fixed: a short set of safe-for-work scenes with fixed seeds. No
  tester or household chat content.
- **Heat watchdog on AMDServer** (`gpu_log.py` extended):
  - logs power and temperatures every second;
  - if either card's junction (`temp2`) or memory (`temp3`) temperature reaches 100 °C, it sends
    ComfyUI's `/interrupt` and stops the instance.
  - `gpu-tune.service` stays as is (2100 MHz, 239 W, reference card fan 50%).
  - The first two-card run is short (5 minutes), to see where the temperatures settle.
- **Time cap:** 30 minutes per run. Anything slower is recorded as "too slow" and skipped.

## 3. Software

### aiserver: the existing ComfyUI toolbox, nothing new installed

- The installed `comfyui-strix-halo` toolbox (kyuz0 image, ComfyUI 0.31.0). No image pull, no
  custom nodes, no ComfyUI-Manager.
- Started by hand, not with the `start_comfy_ui` alias (which uses port 8000):
  `cd /opt/ComfyUI && python main.py --listen 127.0.0.1 --port 8188 --disable-api-nodes
  --output-directory ~/comfy-outputs --disable-mmap --gpu-only --bf16-vae`
- Models: the image's download scripts or by hand into `~/comfy-models/`. Skip MiniMax H3 (its
  licence excludes the US).
- **Decision point (owner):** if 0.31.0 lacks a node a test needs (Ideogram 4.6, LTX-2.5), skip
  that test or pull a newer image. Default: skip.

### AMDServer: plain install as `amdserveradmin`

- A venv in `~/comfyui/venv` (Python 3.12 if the default is too new for PyTorch ROCm).
- PyTorch ROCm from `download.pytorch.org` (`--index-url`, a version that lists gfx1030); then
  ComfyUI from `github.com/Comfy-Org/ComfyUI` at a release tag; then two custom nodes,
  `city96/ComfyUI-GGUF` and `pollockjj/ComfyUI-MultiGPU`. Versions recorded with `pip freeze`
  and the git hashes.
- Check: `torch.cuda.device_count() == 2` and a short matmul on each card.
- One instance per card for the parallel test (`HIP_VISIBLE_DEVICES=0` / `1`, ports 8188 /
  8189); one instance seeing both cards for the split tests (built-in "MultiGPU CFG Split" if
  the ComfyUI version has it, otherwise DisTorch).
- Nothing at boot; started by hand, stopped at the end.

## 4. Test matrix

Each run:
- one warm-up run, not counted (ROCm compiles kernels on first use);
- then three timed runs with fixed seeds.

Columns: machine, setup, model and precision, resolution, frames, steps, s/it, seconds per
image or clip, load time, peak VRAM/GTT, GPU power and peak junction temperature.

### Image (1024 × 1024 unless noted)

| # | Model | aiserver | AMDServer |
|---|---|---|---|
| I1 | SDXL family: the Pony V6 checkpoint already on aiserver, 30 steps | full precision | 1 card; 2 parallel jobs; CFG split on both cards |
| I2 | Flux.1-dev class (12B), 20 steps | fp16/bf16 | GGUF Q8_0, 1 card; DisTorch split |
| I3 | Ideogram 4.6 Dev (9.3B), if ComfyUI supports it | bf16 | GGUF or fp16, 1 card |
| I4 | Qwen-Image 2512 (20B): bf16 already on aiserver | bf16 | GGUF Q4/Q5: 1 card plus RAM offload vs DisTorch split |

### Video (832 × 480, 49 frames unless noted)

| # | Model | aiserver | AMDServer |
|---|---|---|---|
| V1 | Wan 2.2 TI2V 5B | bf16 | 1 card; 2 parallel jobs |
| V2 | Wan 2.2 A14B T2V (high + low noise experts), 20 steps, then with the 4-step distill LoRA | fp8/bf16 | GGUF Q4/Q5: DisTorch split vs offload |
| V3 | HunyuanVideo 1.5 | bf16 | GGUF, if it fits with offload |
| V4 | LTX-2.5 (22B), aiserver only (needs about 32 GB) | bf16/fp8 | — |
| V5 | Wan 2.2 A14B at 1280 × 720, 81 frames, aiserver only | fp8/bf16 | — |

Order: I1, then V1, on both machines first (smoke tests). Then the rest in table order. If a
model's ComfyUI support is missing at the pinned version, mark it "not supported" and move on.

## 5. Records

- Results: `amdserver/results/E5_imagegen_<date>.md`, written in the same way as the Qwen4
  report: summary first, tables, then what was not done.
- Raw data in `amdserver/results/raw/imagegen/`. Committed: per-run JSON timings, GPU logs as
  CSV, workflow JSONs, versions, commit hashes and the `pip freeze` output.
- Not committed: images, videos, model files, and ComfyUI's `user/` folder and server logs.
  `.gitignore` gains `*.safetensors`, `*.gguf`, `*.png`, `*.mp4` and `*.webm`. The owner picks
  any outputs to keep.
- When the tests are done: draft an update to `~/Desktop/Playbooks/comfyui_playbook.md`,
  covering the port 8000 note, the locked-down container start, and the results. Draft only;
  commit after the owner's go.

## 6. Steps

1. Owner's go on this plan (rev 3).
2. aiserver smoke test: check no testers; stop lemond and SillyTavern; start ComfyUI on
   127.0.0.1:8188; run I1 and V1.
3. AMDServer smoke test: install as in section 3; check both cards; add the heat stop to
   `gpu_log.py`; run I1 and V1 (first two-card run 5 minutes).
4. Download the remaining models (aiserver, hash-checked, rsynced to AMDServer).
5. Run the rest of the matrix. Both machines can run at the same time.
6. Stop everything and check ports; on aiserver start lemond, then SillyTavern, and check SPM.
7. Write the report; commit after the owner's go.

## 7. Review

Rev 1 was reviewed on 2026-12-17 by the security-architect subagent (ready once five changes
are made). The owner scoped this as homelab hardware testing on a box that gets wiped, so rev 3
keeps only:
- SillyTavern stopped during the aiserver tests (its settings can reach localhost services);
- the automatic heat stop;
- the `.gitignore` additions for images, videos and model files.

Dropped, for AMDServer: the separate user, binary-only installs, the network-restricted scope
and an owner-approved hash list. For aiserver, the review's locked-down container instead of the
toolbox is also not taken: the toolbox is the existing setup, and no new code goes into it.
