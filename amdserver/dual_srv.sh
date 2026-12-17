#!/usr/bin/env bash
# Two-card pass of section 0: every model through llama-server (both GPUs, layer split), the
# same SPM-shaped request (chat_bench, 1,050-token prompt, 300-token reply), Vulkan and ROCm,
# 32k context, q8_0 KV. Runs at whatever GPU settings are applied (apply_tune.sh).
# Usage: dual_srv.sh [backends] [models...]
BES=${BES:-vulkan rocm}
MODELS=${*:-gemma-4-E4B-it-Q4_K_M gemma-4-26B-A4B-it-QAT-Q4_0 gemma-4-26B-A4B-it-UD-Q4_K_M Gemma4-26B-A4B-QAT-Uncensored-HauhauCS-Balanced-Q4_K_M Dark-Scarlett-v1.0-26B-A4B-Q5_K_M Wicked-Stuff-26B-A4B-v3.0-Final.i1-Q5_K_M Erebus-RP-Engine-26B-A4B.i1-Q5_K_M Qwen3.8-27B-UD-Q4_K_XL Gembrain-X-Core-31B-Q4_K_M Gemma-4-Novelist-Eclipse-31B.i1-Q5_K_M}
for m in $MODELS; do for be in $BES; do
  short=$(echo $m | cut -d- -f1-3 | tr -c 'A-Za-z0-9\n' _)
  bash ~/srv_bench.sh dsrv_${be}_$short $be $m.gguf -c ${CTX:-32768} -ctk q8_0 -ctv q8_0 "${EXTRA[@]}"
done; done
