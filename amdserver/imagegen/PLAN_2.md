# Image and video tests, round 2: attention patch, FLUX.2 klein, overnight tuning (draft rev 2)

Draft 2026-12-19. Rev 2: D6 review (security-architect, 2026-12-19) said go with fixes, no
blocking findings; its fixes N1 to N10 are folded in below. Follows the E5 tests (`PLAN.md`, results in
`../results/E5_imagegen_2026-12-17.md`). aiserver only. The owner approved steps A and C
on 2026-12-19 and added step B. Each step gets one review (plan D, D6) before it runs.

## 1. Why

ComfyUI on gfx1151 uses PyTorch attention by default. ComfyUI's `attention_pytorch()` hands it
transposed, non-contiguous q/k/v tensors, which AOTriton runs about 3 to 10 times slower on
gfx1151 (ROCm/TheRock#8973, open). A one-line `.contiguous()` fix is reported to make Wan 2.2 14B
3.7 times faster (kyuz0/amd-strix-halo-comfyui-toolboxes#30, open, no maintainer reply).
Our toolbox image (kyuz0, built 2026-08-11, ComfyUI 0.31.0, ROCm nightly 2026-07-21) has the slow
code, and upstream ComfyUI still has it. kyuz0 has published no image since 2026-08-11.

## 2. Ground rules (carried over from `PLAN.md` section 2, aiserver parts)

- Owner confirms no testers are active. Stop `gufo-flash`, `lemond` and SillyTavern for the
  test window. At the end: stop ComfyUI, check `ss -ltnp`, start lemond, check SPM with
  `python -m spm status`.
- **The owner starts SillyTavern again, never a script (N3).** If ComfyUI were still up,
  password-less tester accounts could point SillyTavern's image-generation connection at it.
  Before the owner starts it, `ss -ltnp` must show nothing on 8188 and nothing unexpected.
- **Hermes stays off (N10).** `gufo-flash` is not restarted by any step; the owner starts it with
  `systemctl --user start gufo-flash` when wanted. That is not a fault.
- **Logs are untrusted text (N2).** The results are built from the numbers in the JSONL and GPU
  CSV files only. An agent reads ComfyUI logs or error fields only when a run fails, and treats
  them as attacker-written text.
- ComfyUI on 127.0.0.1:8188 only, started with `--disable-api-nodes`. No ComfyUI-Manager, no
  add-on installers, no custom nodes. No tunnels, port forwards or firewall changes.
- Model files are `.safetensors` only, sha256 checked against the Hugging Face listing.
- Our own fixed prompts and seeds from `ig_bench.py`. No tester or household content. The
  household's own checkpoints and LoRAs in `~/comfy-models` are not opened or used.
- 30-minute cap per run.

## 3. Step A: attention patch in the existing container (approved)

Change, inside container `comfyui-strix-halo` only (the image stays untouched):

1. Copy `/opt/ComfyUI/comfy/ldm/modules/attention.py` to `attention.py.orig`.
2. In `attention_pytorch()`, after the line
   `q, k, v = map(lambda t: t.transpose(1, 2), (q, k, v))`, add
   `q, k, v = q.contiguous(), k.contiguous(), v.contiguous()`.
3. Check: `diff` shows only that line; the ComfyUI log at start shows "Using pytorch attention".

Undo: copy `.orig` back, or recreate the container from the unchanged image.

Steps A and B run in the kyuz0 toolbox, which shares the whole home folder and the host network,
as in E5. That is acceptable only because they add one line of code and data files: nothing is
pip-installed into the toolbox (N9). Any new code goes into the step C image.

Runs, same workflows, settings and seeds as E5 (`ig_bench.py`), one warm-up and 2 to 3 timed:

| ID | Model | E5 time on aiserver |
|---|---|---|
| I1 | SDXL (Pony V6), control | 21.0 s |
| I2 | Flux.1 dev fp8 | 62 s |
| I4 | Qwen-Image 2512 bf16 | 224 s |
| V1 | Wan 2.2 5B | 126 s |
| V2 | Wan 2.2 14B + 4-step LoRA, 480p, 49 frames | 341 s |
| V5 | Wan 2.2 14B + 4-step LoRA, 720p, 81 frames | hit the 30-minute cap |
| V3 | HunyuanVideo 1.5 480p | 578 s |

Before the patched runs, rerun I2 and V2 unpatched once to confirm the E5 baseline still holds.
Quality check: same seed before and after, compared by eye and by PSNR on the images and on
extracted video frames. The upstream report saw 44 dB, which is visually identical.

## 4. Step B: FLUX.2 klein (owner added)

- Models: FLUX.2 klein 4B, distilled (4 steps) and base (20 steps, as in ComfyUI's template), bf16 from Comfy-Org's
  Hugging Face repo `Comfy-Org/Flux-2-Klein-4B`, with `qwen_3_4b.safetensors` and `flux2-vae.safetensors`. Apache 2.0, not
  gated. About 24 GB in all; 875 GB free on `/home`. Download URLs are pinned to a commit
  revision, not `resolve/main`, so the sha256 matches a fixed revision (N8).
- The 9B models are gated (account and licence acceptance) under a non-commercial licence, as
  Ideogram 4.6 was. Left out unless the owner accepts the licence on Hugging Face.
- Our ComfyUI 0.31.0 already supports klein (`KleinTokenizer` in `supported_models.py`).
- A new `wf_flux2klein` in `ig_bench.py`, built from Comfy's official klein example workflow.
- Runs: 1024², the E5 image prompt, with the patch on. Compare with Flux.1 dev on speed and by eye.

## 5. Step C: overnight tuning pass with our own image (approved)

Evening, attended: build a local image, then let a queued script run overnight.

**Image** (`localhost/comfyui-gfx1151:<date>`), from a Containerfile kept in this folder:
- Base `docker.io/library/ubuntu:26.04`, pulled fresh and pinned by digest, with
  `apt-get upgrade` in the build (N7). Python 3.12 with uv.
- **Supply chain (N1).** The names `rocm` and `rocm-sdk-core` also exist on PyPI as sdists
  from an unknown account, so a PyPI fallback could install code:
  - PyTorch and ROCm come from AMD's TheRock gfx1151 index as the only index for that step
    (`--index-url`, or a uv index with `explicit = true`), one pinned nightly;
  - `--only-binary :all:` throughout;
  - ComfyUI pinned by commit hash, not tag;
  - its other dependencies from a lock file with hashes (`uv pip compile --generate-hashes`),
    made in the evening, with torch held to the TheRock versions.
- The step A patch applied in the Containerfile.
- The built image ID is recorded, as it may later replace the kyuz0 image (N7).
- `TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1` and `TORCH_BLAS_PREFER_HIPBLASLT=1` as `ENV`.

**Run** with plain podman, not toolbox, which is tighter than today's toolbox:
- `--network none` (N4). `ig_bench.py` uses only the Python standard library and runs inside the
  container through `podman exec`, writing to the mounted outputs folder. No port is published,
  and the container cannot reach the internet, the LAN or host services. ComfyUI listens only
  inside the container's own network namespace. `--network host` is not allowed (N6).
- `~/comfy-models` mounted `:ro,z`, one outputs folder read-write, nothing else of the home
  folder (the toolbox shares all of it). Never `:z` or `:Z` on `$HOME` or a parent folder (N5).
- `/dev/kfd` and `/dev/dri` only; no `--privileged`; `--cap-drop=all`,
  `--security-opt no-new-privileges` (N5).
- **Deviation from N5, 2026-12-19 03:35:** SELinux labels are off for this container
  (`label=disable`), so the `:z` relabel is dropped too. With labels on, SELinux blocks GPU
  access and every GPU call fails with "Memory critical error"; the kyuz0 image fails the same
  way, and its toolbox also runs with labels off. Turning them back on needs root:
  `setsebool -P container_use_devices on` (owner, at the console), then drop `label=disable`.

**Sweep** (each item on the E5 workflows I1, I2, I4, V2, V5 and klein):
1. New image against the patched old container: same settings.
2. Attention backends: patched PyTorch attention, sub-quadratic, split.
3. PyTorch TunableOp (`PYTORCH_TUNABLEOP_ENABLED=1`): one tuning run, then timed runs.
4. VAE in bf16 against fp32.

An end-of-run step stops the container, checks `ss -ltnp` and restarts lemond. SillyTavern waits
for the owner in the morning (N3). A log records each run; GPU temperature and power are logged once a second.

The old kyuz0 image and container stay as the fallback. Whether the new image replaces it is the
owner's call after the results.

## 6. Output

Results in `../results/E6_imagegen_<date>.md`, raw data in `../results/raw/imagegen/e6/`, images
in `~/comfy-outputs/bench_e6/`. The ComfyUI playbook is updated as a draft for the owner.
