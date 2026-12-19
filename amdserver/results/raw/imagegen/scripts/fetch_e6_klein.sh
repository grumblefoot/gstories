#!/usr/bin/env bash
# E6 step B: FLUX.2 klein 4B from Comfy-Org, pinned to one repo revision, sha256 checked (PLAN_2.md N8).
set -u
REPO=Comfy-Org/Flux-2-Klein-4B
REV=5b3abca5c0dc1ecd4eaf3340868d09063fc1c965
ST=~/comfy-models/.stage; mkdir -p "$ST"
while read -r path sha sub; do
  f=$(basename "$path"); dest=~/comfy-models/$sub/$f
  [ -f "$dest" ] && { echo "have $f"; continue; }
  curl -sSL --fail -C - --retry 5 --retry-delay 10 -o "$ST/$f" "https://huggingface.co/$REPO/resolve/$REV/$path"
  if [ "$(sha256sum "$ST/$f" | cut -d' ' -f1)" = "$sha" ]; then mv "$ST/$f" "$dest"; echo "$(date +%T) ok $f"
  else echo "$(date +%T) SHA MISMATCH $f"; rm -f "$ST/$f"; fi
done <<LIST
split_files/diffusion_models/flux-2-klein-4b.safetensors ec3d4e733a771f61c052fb4856c48b336c55eaf2c65487c2a1faeb9bbda7a343 diffusion_models
split_files/diffusion_models/flux-2-klein-base-4b.safetensors 9c5fed22b76baea749d88fc2abe3ad53245e7b21a0d353a762665eea00043b92 diffusion_models
split_files/text_encoders/qwen_3_4b.safetensors 6c671498573ac2f7a5501502ccce8d2b08ea6ca2f661c458e708f36b36edfc5a text_encoders
split_files/vae/flux2-vae.safetensors 868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3 vae
LIST
echo "$(date +%T) all done"
