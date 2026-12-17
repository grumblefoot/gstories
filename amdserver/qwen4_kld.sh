#!/usr/bin/env bash
# KL divergence of UD-Q4_K_XL and UD-Q5_K_XL against UD-Q8_K_XL (all with the same Q8_0 engram), 60 x 2048 tokens.
B=~/src/llama.cpp/build-rocm/bin; MD=/srv/models/gguf/qwen4; O=~/bench/qwen4; T=$O/corpus.txt
P="-c 2048 --chunks 60 -fa on -ngl 99"
$B/llama-perplexity -m $MD/Qwen4-35B-A3B-UD-Q8_K_XL-00001-of-00002.gguf $P -f $T -ot "per_layer_token_embd=CPU,blk\.(1[0-9]|3[0-9])\.ffn_.*_exps=CPU" --kl-divergence-base $O/q8.kld > $O/amd_kld_q8base.out 2>&1
echo "== q8 base: $(grep -E "Final estimate" $O/amd_kld_q8base.out)"
for k in Q4_K_XL Q5_K_XL; do
  $B/llama-perplexity -m $MD/Qwen4-35B-A3B-UD-$k-00001-of-00002.gguf $P -ot per_layer_token_embd=CPU --kl-divergence-base $O/q8.kld --kl-divergence > $O/amd_kld_$k.out 2>&1
  echo "== $k"; grep -E "Mean PPL|Mean +KLD|Maximum KLD|99\.0% +KLD|Same top p|RMS Δp" $O/amd_kld_$k.out
done
