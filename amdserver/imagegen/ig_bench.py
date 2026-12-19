#!/usr/bin/env python3
"""Benchmark a ComfyUI workflow over its HTTP API (image/video test plan, PLAN.md).

Builds an API-format workflow, runs WARMUP untimed + RUNS timed generations
(seed = base + run index, so repeats are not served from ComfyUI's cache and
results are reproducible), and records wall time per run plus the sampler rate
read from the server's log (tqdm lines). Appends one JSON line per run to OUT.

Usage:
  ig_bench.py --url http://127.0.0.1:8188 --log SERVER.log --wf sdxl \
      --tag ai_I1 --out results.jsonl [--runs 3] [--warmup 1] [--set key=value ...]
"""
import argparse
import json
import re
import sys
import time
import urllib.request

# Owner's target (2026-12-17). Runs before 20:45 that day used a lighthouse / fox test prompt.
PROMPTS = {
    "image": "portrait of an adult woman with red hair and red eyes having tea at a cafe in "
             "Paris, sitting at a small table with a cup of tea, Parisian street in the "
             "background, soft natural light, portrait photography, highly detailed",
    "video": "portrait shot of an adult woman with red hair and red eyes sipping tea at a cafe "
             "in Paris, she lifts the cup and smiles gently, Parisian street behind her, soft "
             "daylight, slow camera push-in",
    "neg": "blurry, low quality, distorted, watermark, text, nsfw, nude",
}


def vae_decode(p, samples, vae):
    """Plain VAEDecode, or VAEDecodeTiled when tiled=1 (16 GB cards run out on video)."""
    if p.get("tiled", "0") == "1":
        return {"class_type": "VAEDecodeTiled", "inputs": {
            "samples": samples, "vae": vae, "tile_size": int(p.get("tile", 256)), "overlap": 64,
            "temporal_size": int(p.get("tsize", 32)), "temporal_overlap": 8}}
    return {"class_type": "VAEDecode", "inputs": {"samples": samples, "vae": vae}}


def unet(p, name_key="unet"):
    """Diffusion-model loader by p["loader"]: unet, gguf, distorch or gguf_distorch.
    DisTorch keeps compute on cuda:0 and moves VVRAM GB of the weights to p["donor"]
    (cuda:1 = the other card, cpu = system RAM)."""
    name, kind = p[name_key], p.get("loader", "unet")
    if kind == "unet":
        return {"class_type": "UNETLoader", "inputs": {"unet_name": name, "weight_dtype": "default"}}
    if kind == "gguf":
        return {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": name}}
    dist = {"compute_device": "cuda:0", "virtual_vram_gb": float(p.get("vvram", 4)),
            "donor_device": p.get("donor", "cuda:1"), "expert_mode_allocations": "",
            "eject_models": True}
    if kind == "distorch":
        return {"class_type": "UNETLoaderDisTorch2MultiGPU",
                "inputs": dict(unet_name=name, weight_dtype="default", **dist)}
    if kind == "gguf_distorch":
        return {"class_type": "UnetLoaderGGUFDisTorch2MultiGPU", "inputs": dict(unet_name=name, **dist)}
    raise SystemExit(f"unknown loader {kind}")


def work_units(wf, p, model_ref, node_id="90"):
    """Wrap a model in ComfyUI's MultiGPU_WorkUnits (CFG split across cards) when workunits=N."""
    n = int(p.get("workunits", 0))
    if n < 2:
        return model_ref
    wf[node_id] = {"class_type": "MultiGPU_WorkUnits", "inputs": {"model": model_ref, "max_gpus": n}}
    return [node_id, 0]


def save_image(p, images):
    return {"class_type": "SaveImage", "inputs": {"images": images, "filename_prefix": p["prefix"]}}


def save_video(p, images, fps):
    return ({"class_type": "CreateVideo", "inputs": {"images": images, "fps": float(fps)}},
            {"class_type": "SaveVideo", "inputs": {"video": None, "filename_prefix": p["prefix"],
                                                   "format": "mp4", "codec": "auto"}})


def wf_sdxl(p):
    pos = ("score_9, score_8_up, score_7_up, rating_safe, " if p.get("pony", "1") == "1" else "") + PROMPTS["image"]
    wf = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": p["ckpt"]}},
        "2": {"class_type": "CLIPSetLastLayer", "inputs": {"clip": ["1", 1], "stop_at_clip_layer": -2}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": pos}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": PROMPTS["neg"]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": int(p["w"]), "height": int(p["h"]), "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {
            "model": None, "positive": ["3", 0], "negative": ["4", 0], "latent_image": ["5", 0],
            "seed": 0, "steps": int(p["steps"]), "cfg": float(p["cfg"]),
            "sampler_name": p["sampler"], "scheduler": p["scheduler"], "denoise": 1.0}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": p["prefix"]}},
    }
    wf["6"]["inputs"]["model"] = work_units(wf, p, ["1", 0])
    return wf


def wf_wan5b(p):
    wf = {
        "1": unet(p),
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": p["clip"], "type": "wan", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": p["vae"]}},
        "4": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": float(p["shift"])}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": PROMPTS["video"]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": PROMPTS["neg"]}},
        "7": {"class_type": "Wan22ImageToVideoLatent", "inputs": {
            "vae": ["3", 0], "width": int(p["w"]), "height": int(p["h"]),
            "length": int(p["frames"]), "batch_size": 1}},
        "8": {"class_type": "KSampler", "inputs": {
            "model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0],
            "seed": 0, "steps": int(p["steps"]), "cfg": float(p["cfg"]),
            "sampler_name": p["sampler"], "scheduler": p["scheduler"], "denoise": 1.0}},
        "9": vae_decode(p, ["8", 0], ["3", 0]),
        "10": {"class_type": "CreateVideo", "inputs": {"images": ["9", 0], "fps": float(p["fps"])}},
        "11": {"class_type": "SaveVideo", "inputs": {
            "video": ["10", 0], "filename_prefix": p["prefix"], "format": "mp4", "codec": "auto"}},
    }
    wf["8"]["inputs"]["model"] = work_units(wf, p, ["4", 0])
    return wf


def wf_flux(p):
    """Flux.1-dev: the fp8 all-in-one checkpoint, or its CLIP/VAE with a separate GGUF model."""
    wf = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": p["ckpt"]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": PROMPTS["image"]}},
        "4": {"class_type": "FluxGuidance", "inputs": {"conditioning": ["3", 0], "guidance": float(p["guidance"])}},
        "5": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["3", 0]}},
        "6": {"class_type": "EmptySD3LatentImage",
              "inputs": {"width": int(p["w"]), "height": int(p["h"]), "batch_size": 1}},
        "7": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0],
            "seed": 0, "steps": int(p["steps"]), "cfg": 1.0, "sampler_name": "euler",
            "scheduler": "simple", "denoise": 1.0}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["1", 2]}},
        "9": save_image(p, ["8", 0]),
    }
    if p.get("loader", "ckpt") != "ckpt":
        wf["2"] = unet(p)
        wf["7"]["inputs"]["model"] = ["2", 0]
    return wf


def wf_ideogram(p):
    """Ideogram 4.6 Dev (official template, magic-prompt LoRA off)."""
    wf = {
        "1": unet(p),
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": p["clip"], "type": "ideogram4", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": p["vae"]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": PROMPTS["image"]}},
        "5": {"class_type": "BasicGuider", "inputs": {"model": ["1", 0], "conditioning": ["4", 0]}},
        "6": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "7": {"class_type": "RandomNoise", "inputs": {"noise_seed": 0}},
        "8": {"class_type": "Ideogram4Scheduler", "inputs": {
            "steps": int(p["steps"]), "width": int(p["w"]), "height": int(p["h"]),
            "mu": 1.25, "std": 2.25}},
        "9": {"class_type": "EmptyFlux2LatentImage",
              "inputs": {"width": int(p["w"]), "height": int(p["h"]), "batch_size": 1}},
        "10": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["7", 0], "guider": ["5", 0], "sampler": ["6", 0], "sigmas": ["8", 0],
            "latent_image": ["9", 0]}},
        "11": {"class_type": "VAEDecode", "inputs": {"samples": ["10", 0], "vae": ["3", 0]}},
        "12": save_image(p, ["11", 0]),
    }
    if p.get("alpha", "0.25") != "none":  # ComfyUI 0.31 has no alpha input (fixed at 4.0's 0.5)
        wf["8"]["inputs"]["alpha"] = float(p.get("alpha", 0.25))
    return wf


def wf_ideogram4(p):
    """Ideogram 4.0 (official template, "Default" preset: 20 steps, mu 0, std 1.75; a separate
    unconditional model for the negative pass)."""
    caption = json.dumps({"aspect_ratio": "1:1", "high_level_description": PROMPTS["image"]})
    return {
        "1": unet(p),
        "2": unet(p, "unet_unc"),
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": p["clip"], "type": "ideogram4", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": p["vae"]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["3", 0], "text": caption}},
        "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}},
        "7": {"class_type": "CFGOverride", "inputs": {"model": ["1", 0], "cfg": 3.0,
                                                      "start_percent": 0.7, "end_percent": 1.0}},
        "8": {"class_type": "DualModelGuider", "inputs": {
            "model": ["7", 0], "positive": ["5", 0], "cfg": 7.0, "model_negative": ["2", 0],
            "negative": ["6", 0]}},
        "9": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": 0}},
        "11": {"class_type": "Ideogram4Scheduler", "inputs": {
            "steps": int(p["steps"]), "width": int(p["w"]), "height": int(p["h"]), "mu": 0.0, "std": 1.75}},
        "12": {"class_type": "EmptyFlux2LatentImage",
               "inputs": {"width": int(p["w"]), "height": int(p["h"]), "batch_size": 1}},
        "13": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["10", 0], "guider": ["8", 0], "sampler": ["9", 0], "sigmas": ["11", 0],
            "latent_image": ["12", 0]}},
        "14": {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["4", 0]}},
        "15": save_image(p, ["14", 0]),
    }


def wf_qwenimage(p):
    """Qwen-Image 2512 (official template without the Lightning LoRA)."""
    wf = {
        "1": unet(p),
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": p["clip"], "type": "qwen_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": p["vae"]}},
        "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3.1}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": PROMPTS["image"]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": PROMPTS["neg"]}},
        "7": {"class_type": "EmptySD3LatentImage",
              "inputs": {"width": int(p["w"]), "height": int(p["h"]), "batch_size": 1}},
        "8": {"class_type": "KSampler", "inputs": {
            "model": None, "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0],
            "seed": 0, "steps": int(p["steps"]), "cfg": float(p["cfg"]), "sampler_name": "euler",
            "scheduler": "simple", "denoise": 1.0}},
        "9": vae_decode(p, ["8", 0], ["3", 0]),
        "10": save_image(p, ["9", 0]),
    }
    wf["8"]["inputs"]["model"] = work_units(wf, p, ["4", 0])
    return wf


def wf_wan14b(p):
    """Wan 2.2 A14B text-to-video: high-noise expert for the first half of the steps, low-noise
    for the rest (official template). lora=1 adds the lightx2v 4-step LoRAs."""
    steps, half = int(p["steps"]), int(p["steps"]) // 2
    hp, lp = dict(p), dict(p)
    wf = {
        "1": unet(hp, "unet_high"),
        "2": unet(lp, "unet_low"),
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": p["clip"], "type": "wan", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": p["vae"]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["3", 0], "text": PROMPTS["video"]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["3", 0], "text": PROMPTS["neg"]}},
        "7": {"class_type": "EmptyHunyuanLatentVideo", "inputs": {
            "width": int(p["w"]), "height": int(p["h"]), "length": int(p["frames"]), "batch_size": 1}},
    }
    hi, lo = ["1", 0], ["2", 0]
    if p.get("lora", "0") == "1":
        wf["20"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": hi, "lora_name": p["lora_high"], "strength_model": 1.0}}
        wf["21"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": lo, "lora_name": p["lora_low"], "strength_model": 1.0}}
        hi, lo = ["20", 0], ["21", 0]
    wf["8"] = {"class_type": "ModelSamplingSD3", "inputs": {"model": hi, "shift": float(p["shift"])}}
    wf["9"] = {"class_type": "ModelSamplingSD3", "inputs": {"model": lo, "shift": float(p["shift"])}}
    common = {"positive": ["5", 0], "negative": ["6", 0], "steps": steps, "cfg": float(p["cfg"]),
              "sampler_name": "euler", "scheduler": "simple"}
    wf["10"] = {"class_type": "KSamplerAdvanced", "inputs": dict(
        common, model=["8", 0], latent_image=["7", 0], add_noise="enable", noise_seed=0,
        start_at_step=0, end_at_step=half, return_with_leftover_noise="enable")}
    wf["11"] = {"class_type": "KSamplerAdvanced", "inputs": dict(
        common, model=["9", 0], latent_image=["10", 0], add_noise="disable", noise_seed=0,
        start_at_step=half, end_at_step=10000, return_with_leftover_noise="disable")}
    wf["12"] = vae_decode(p, ["11", 0], ["4", 0])
    wf["13"], wf["14"] = save_video(p, ["12", 0], 16)
    wf["14"]["inputs"]["video"] = ["13", 0]
    return wf


def wf_hunyuan15(p):
    """HunyuanVideo 1.5 text-to-video (official template; cfg-distilled model at cfg 1)."""
    wf = {
        "1": unet(p),
        "2": {"class_type": "DualCLIPLoader", "inputs": {
            "clip_name1": p["clip"], "clip_name2": p["clip2"], "type": "hunyuan_video_15", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": p["vae"]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": PROMPTS["video"]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": ""}},
        "6": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 7.0}},
        "7": {"class_type": "CFGGuider", "inputs": {
            "model": ["6", 0], "positive": ["4", 0], "negative": ["5", 0], "cfg": float(p["cfg"])}},
        "8": {"class_type": "BasicScheduler", "inputs": {"model": ["6", 0], "scheduler": "simple",
                                                         "steps": int(p["steps"]), "denoise": 1.0}},
        "9": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": 0}},
        "11": {"class_type": "EmptyHunyuanVideo15Latent", "inputs": {
            "width": int(p["w"]), "height": int(p["h"]), "length": int(p["frames"]), "batch_size": 1}},
        "12": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["10", 0], "guider": ["7", 0], "sampler": ["9", 0], "sigmas": ["8", 0],
            "latent_image": ["11", 0]}},
        "13": vae_decode(p, ["12", 0], ["3", 0]),
    }
    wf["14"], wf["15"] = save_video(p, ["13", 0], 24)
    wf["15"]["inputs"]["video"] = ["14", 0]
    return wf


# name: (builder, defaults, seed node, seed input, steps per sampler bar)
def wf_flux2klein(p):
    """FLUX.2 klein 4B, from ComfyUI's image_flux2_klein_text_to_image template: distilled
    (4 steps, cfg 1, zeroed negative) or base (cfg 5, our negative prompt)."""
    distilled = p.get("distilled", "1") == "1"
    w, h = int(p["w"]), int(p["h"])
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": p["unet"], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": p["clip"], "type": "flux2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": p["vae"]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": PROMPTS["image"]}},
        "5": ({"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}} if distilled else
              {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": PROMPTS["neg"]}}),
        "6": {"class_type": "CFGGuider", "inputs": {"model": ["1", 0], "positive": ["4", 0],
                                                    "negative": ["5", 0], "cfg": float(p["cfg"])}},
        "7": {"class_type": "RandomNoise", "inputs": {"noise_seed": 0}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "9": {"class_type": "Flux2Scheduler", "inputs": {"steps": int(p["steps"]), "width": w, "height": h}},
        "10": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "11": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["7", 0], "guider": ["6", 0], "sampler": ["8", 0], "sigmas": ["9", 0],
            "latent_image": ["10", 0]}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}},
        "13": save_image(p, ["12", 0]),
    }
    return wf


WORKFLOWS = {
    "klein": (wf_flux2klein, {"unet": "flux-2-klein-4b.safetensors", "clip": "qwen_3_4b.safetensors",
                              "vae": "flux2-vae.safetensors", "w": 1024, "h": 1024, "steps": 4, "cfg": 1,
                              "distilled": "1"}, "7", "noise_seed", None),
    "klein_base": (wf_flux2klein, {"unet": "flux-2-klein-base-4b.safetensors", "clip": "qwen_3_4b.safetensors",
                                   "vae": "flux2-vae.safetensors", "w": 1024, "h": 1024, "steps": 20, "cfg": 5,
                                   "distilled": "0"}, "7", "noise_seed", None),
    "sdxl": (wf_sdxl, {"ckpt": "ponyDiffusionV6XL_v6.safetensors", "w": 1024, "h": 1024,
                       "steps": 30, "cfg": 7, "sampler": "euler", "scheduler": "normal",
                       "pony": "1", "prefix": "bench/sdxl"}, "6", "seed", None),
    "wan5b": (wf_wan5b, {"unet": "wan2.2_ti2v_5B_fp16.safetensors",
                         "clip": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                         "vae": "wan2.2_vae.safetensors", "w": 832, "h": 480, "frames": 49,
                         "steps": 20, "cfg": 5, "shift": 8, "sampler": "uni_pc",
                         "scheduler": "simple", "fps": 24, "prefix": "bench/wan5b"}, "8", "seed", None),
    "flux": (wf_flux, {"ckpt": "flux1-dev-fp8.safetensors", "unet": "flux1-dev-Q8_0.gguf",
                       "loader": "ckpt", "w": 1024, "h": 1024, "steps": 20, "guidance": 3.5},
             "7", "seed", None),
    "ideogram": (wf_ideogram, {"unet": "ideogram_4.6_bf16.safetensors",
                               "clip": "qwen3vl_8b_bf16.safetensors", "vae": "flux2-vae.safetensors",
                               "w": 1024, "h": 1024, "steps": 12}, "7", "noise_seed", None),
    "ideogram4": (wf_ideogram4, {"unet": "ideogram4_fp8_scaled.safetensors",
                                 "unet_unc": "ideogram4_unconditional_fp8_scaled.safetensors",
                                 "clip": "qwen3vl_8b_fp8_scaled.safetensors", "vae": "flux2-vae.safetensors",
                                 "w": 1024, "h": 1024, "steps": 20}, "10", "noise_seed", None),
    "qwenimage": (wf_qwenimage, {"unet": "qwen_image_2512_bf16.safetensors",
                                 "clip": "qwen_2.5_vl_7b_fp8_scaled.safetensors",
                                 "vae": "qwen_image_vae.safetensors", "w": 1328, "h": 1328,
                                 "steps": 20, "cfg": 4}, "8", "seed", None),
    "wan14b": (wf_wan14b, {"unet_high": "wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors",
                           "unet_low": "wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors",
                           "lora_high": "wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors",
                           "lora_low": "wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors",
                           "clip": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                           "vae": "wan_2.1_vae.safetensors", "w": 832, "h": 480, "frames": 49,
                           "steps": 20, "cfg": 3.5, "shift": 5, "lora": "0"},
               "10", "noise_seed", "half"),
    "hunyuan15": (wf_hunyuan15, {"unet": "hunyuanvideo1.5_480p_t2v_cfg_distilled_fp8_scaled.safetensors",
                                 "clip": "qwen_2.5_vl_7b_fp8_scaled.safetensors",
                                 "clip2": "byt5_small_glyphxl_fp16.safetensors",
                                 "vae": "hunyuanvideo15_vae_fp16.safetensors", "w": 832, "h": 480,
                                 "frames": 49, "steps": 20, "cfg": 1}, "10", "noise_seed", None),
}

TQDM = re.compile(r"(\d+)/(\d+) \[[\d:]+<[\d:?]+,\s+([\d.]+)(it/s|s/it)\]")


def api(url, path, data=None):
    req = urllib.request.Request(url + path, method="POST" if data is not None else "GET",
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"{}")


def log_size(path):
    try:
        with open(path, "rb") as f:
            return f.seek(0, 2)
    except OSError:
        return 0


def sampler_rate(path, start, steps):
    """Seconds per step of the last completed sampler bar written after START."""
    try:
        with open(path, "rb") as f:
            f.seek(start)
            text = f.read().decode(errors="replace")
    except OSError:
        return None
    done = [m for m in TQDM.finditer(text) if m.group(1) == m.group(2) == str(steps)]
    if not done:
        return None
    rates = [float(m.group(3)) if m.group(4) == "s/it" else 1.0 / float(m.group(3)) for m in done]
    return sum(rates) / len(rates)  # several bars (e.g. Wan 14B's two experts): their mean


def run_once(url, wf, seed_node, seed_key, seed, cap):
    wf[seed_node]["inputs"][seed_key] = seed
    pid = api(url, "/prompt", {"prompt": wf})["prompt_id"]
    t0 = time.time()
    while True:
        time.sleep(1)
        h = api(url, f"/history/{pid}").get(pid)
        if h:
            st = h.get("status", {})
            if st.get("completed") or st.get("status_str") in ("success", "error"):
                ok = st.get("status_str") == "success"
                err = None
                if not ok:
                    for m in st.get("messages", []):
                        if m[0] == "execution_error":
                            e = m[1]
                            err = f'{e.get("node_type")}: {e.get("exception_message", "")}'.splitlines()[0][:300]
                return time.time() - t0, ok, err
        if time.time() - t0 > cap:
            api(url, "/interrupt", {})
            return time.time() - t0, False, "time cap"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8188")
    ap.add_argument("--log", required=True)
    ap.add_argument("--wf", required=True, choices=WORKFLOWS)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--warmup", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1000)
    ap.add_argument("--cap", type=float, default=1800)
    ap.add_argument("--set", nargs="*", default=[])
    ap.add_argument("--subdir", default="bench")
    a = ap.parse_args()
    build, params, seed_node, seed_key, bar = WORKFLOWS[a.wf]
    params = dict(params, **dict(kv.split("=", 1) for kv in a.set))
    params["prefix"] = f"{a.subdir}/{a.tag}"
    for i in range(a.warmup + a.runs):
        timed = i >= a.warmup
        start = log_size(a.log)
        wall, ok, err = run_once(a.url, build(params), seed_node, seed_key, a.seed + i, a.cap)
        bar_steps = int(params["steps"]) // 2 if bar == "half" else params["steps"]
        rate = sampler_rate(a.log, start, bar_steps)
        rec = {"tag": a.tag, "wf": a.wf, "run": i - a.warmup if timed else "warmup",
               "wall_s": round(wall, 2), "s_per_it": round(rate, 3) if rate else None,
               "ok": ok, "err": err, "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
               "params": params}
        print(json.dumps(rec), flush=True)
        with open(a.out, "a") as f:
            f.write(json.dumps(rec) + "\n")
        if not ok:
            sys.exit(1)


if __name__ == "__main__":
    main()
