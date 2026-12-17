# Flash-Next, two cards: expert tensors of chosen layers pinned per card, other experts on CPU.
# Usage: fn_ot.sh LABEL "A-B" "C-D"   (layer ranges for ROCm0 and ROCm1)
cd ~/src/llama.cpp
rx(){ seq $1 $2 | paste -sd"|"; }
L=$1; r0=$2; r1=$3
OT="-ot blk\.($(rx ${r0%-*} ${r0#*-}))\.ffn_.*_exps\.=ROCm0;blk\.($(rx ${r1%-*} ${r1#*-}))\.ffn_.*_exps\.=ROCm1;ffn_.*_exps\.=CPU"
~/bench_run.sh $L build-rocm/bin/llama-bench -m /srv/models/gguf/flash-next/Qwen3.8-Flash-Next-UD-Q4_K_XL-00001-of-00004.gguf -ngl 99 $OT -fa 1 -p 512 -n 64 -r 1 -o md > /dev/null 2>&1
echo "$L (ROCm0 $r0, ROCm1 $r1): $(grep -E "pp512|tg64" ~/bench/$L.out | sed -E "s/.*\| *(pp512|tg64) *\| *([0-9.]+).*/\1 \2/" | tr "\n" " ") $(grep -m1 -iE "out of memory|failed to alloc|error" ~/bench/$L.err | cut -c1-90)"
