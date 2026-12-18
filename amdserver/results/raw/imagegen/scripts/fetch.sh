#!/usr/bin/env bash
# fetch.sh LIST.tsv : download (resumable) into ~/comfy-models/.stage, check sha256, move into place,
# then rsync to AMDServer /srv/models/comfy/<subdir>/. TSV: repo path size sha256 subdir
set -u
ST=~/comfy-models/.stage; mkdir -p "$ST"
K=(-i "$HOME/.ssh/amdserver_test"); H=${AMD_HOST:?set AMD_HOST=user@host}
while IFS=$'\t' read -r repo name size sha sub where; do
  f=$(basename "$name"); dest=~/comfy-models/$sub/$f
  if [ ! -f "$dest" ]; then
    for try in 1 2 3; do
      curl -sSL --fail -C - --retry 5 --retry-delay 10 -o "$ST/$f" "https://huggingface.co/$repo/resolve/main/$name"
      if [ "$(sha256sum "$ST/$f" | cut -d' ' -f1)" = "$sha" ]; then mkdir -p ~/comfy-models/$sub; mv "$ST/$f" "$dest"; echo "$(date +%T) ok $f"; break
      else echo "$(date +%T) sha mismatch $f (try $try)"; rm -f "$ST/$f"; fi
    done
  fi
  [ -f "$dest" ] || { echo "FAILED $f"; continue; }
  [ "${where:-both}" = ai ] && continue
  ssh -n "${K[@]}" $H "mkdir -p /srv/models/comfy/$sub" && rsync -a --partial -e "ssh ${K[*]}" "$dest" $H:/srv/models/comfy/$sub/ </dev/null && echo "$(date +%T) copied $f"
done < "$1"
echo "$(date +%T) all done"
