#!/usr/bin/env python3
"""Plan E step 7a — P6: Side-by-side synthetic roleplay benchmark (AMDServer vs. aiserver).

Numbers-only output: never prints chat text, prompts, secrets, or IP addresses.
Usage:
  python3 amdserver/e7/p6_compare.py --label amdserver --url http://127.0.0.1:15050/v1 \
    --power-cmd "ssh -i ~/.ssh/amdserver_test -o ForwardAgent=no amdserveradmin@<host> '...'" \
    --out /tmp/p6_amdserver.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import threading
import time
import urllib.request
import uuid

SYSTEM_PROMPT = (
    "You are Elena, an astronomer working inside the Brass Observatory on a windy cliffside. "
    "Respond in vivid, grounded prose of roughly 120 to 160 words per turn."
)

USER_TURNS = [
    "Good evening, Elena. I brought the newly ground quartz lens up the spiral stairs—where should I set the wooden crate?",
    "Let's open the dome shutter a crack and align the equatorial mount toward Cassiopeia before the coastal fog rolls in.",
    "Do you notice the faint amber flicker near the eastern horizon? Record the bearing in the observatory logbook and tell me what you make of it.",
]


class PowerSampler:
    def __init__(self, power_cmd: str) -> None:
        self.power_cmd = power_cmd
        self.samples: list[float] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _read_once(self) -> float | None:
        try:
            out = subprocess.check_output(self.power_cmd, shell=True, text=True, timeout=3.0).strip()
            return float(out)
        except Exception:
            return None

    def _loop(self) -> None:
        while not self._stop.is_set():
            v = self._read_once()
            if v is not None:
                self.samples.append(v)
            self._stop.wait(0.5)

    def start(self) -> None:
        self.samples = []
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> tuple[float, float]:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=4.0)
        if not self.samples:
            return 0.0, 0.0
        return sum(self.samples) / len(self.samples), max(self.samples)


def run_turn(
    url: str,
    model: str,
    chat_id: str,
    turn_idx: int,
    messages: list[dict[str, str]],
    sampler: PowerSampler,
) -> tuple[dict[str, float | int], str]:
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": 256,
        "temperature": 0.0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    req = urllib.request.Request(
        url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-SPM-Chat-ID": chat_id,
            "X-SPM-Gen-Type": "normal",
            "X-SPM-User-Turns": str(turn_idx),
            "X-SPM-Char": "Elena",
            "X-SPM-User": "p6-bench",
        },
        method="POST",
    )

    sampler.start()
    t0 = time.monotonic()
    t_first_status: float | None = None
    t_first_content: float | None = None
    content_chunks: list[str] = []
    content_chunk_count = 0
    completion_tokens = 0

    with urllib.request.urlopen(req, timeout=240) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                obj = json.loads(data_str)
            except json.JSONDecodeError:
                continue
            usage = obj.get("usage")
            if isinstance(usage, dict) and usage.get("completion_tokens"):
                completion_tokens = int(usage["completion_tokens"])
            choices = obj.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            rc = delta.get("reasoning_content")
            if rc and t_first_status is None:
                t_first_status = time.monotonic()
            c = delta.get("content")
            if c:
                if t_first_content is None:
                    t_first_content = time.monotonic()
                content_chunks.append(c)
                content_chunk_count += 1

    t_done = time.monotonic()
    avg_w, peak_w = sampler.stop()

    reply_text = "".join(content_chunks)
    reply_chars = len(reply_text)
    reply_words = len(reply_text.split())
    if completion_tokens <= 0:
        completion_tokens = max(1, round(reply_chars / 4.0))

    ttft_s = (t_first_content - t0) if t_first_content is not None else (t_done - t0)
    spm_status_s = (t_first_content - t_first_status) if (t_first_content and t_first_status) else ttft_s
    gen_s = (t_done - t_first_content) if t_first_content is not None else 0.0
    total_s = t_done - t0
    tok_s = (completion_tokens / gen_s) if gen_s > 0.05 else 0.0

    metrics = {
        "turn": turn_idx,
        "ttft_s": round(ttft_s, 3),
        "spm_processing_s": round(spm_status_s, 3),
        "gen_s": round(gen_s, 3),
        "total_s": round(total_s, 3),
        "reply_chars": reply_chars,
        "reply_words": reply_words,
        "est_tokens": int(completion_tokens),
        "gen_tok_s": round(tok_s, 2),
        "gpu_power_avg_w": round(avg_w, 1),
        "gpu_power_peak_w": round(peak_w, 1),
    }
    return metrics, reply_text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--model", default="gstories-chat")
    ap.add_argument("--power-cmd", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    chat_id = str(uuid.uuid4())
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    sampler = PowerSampler(args.power_cmd)
    results = []

    for idx, user_msg in enumerate(USER_TURNS, 1):
        messages.append({"role": "user", "content": user_msg})
        metrics, reply = run_turn(args.url, args.model, chat_id, idx, messages, sampler)
        messages.append({"role": "assistant", "content": reply})
        results.append(metrics)
        print(
            f"[{args.label}] turn={idx} ttft={metrics['ttft_s']}s spm={metrics['spm_processing_s']}s "
            f"gen={metrics['gen_s']}s chars={metrics['reply_chars']} est_tok={metrics['est_tokens']} "
            f"speed={metrics['gen_tok_s']}tok/s pwr_avg={metrics['gpu_power_avg_w']}W pwr_peak={metrics['gpu_power_peak_w']}W",
            flush=True,
        )
        # Brief pause between turns so background SPM reflection settles
        time.sleep(3.0)

    summary = {"label": args.label, "turns": results}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)


if __name__ == "__main__":
    main()

