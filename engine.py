"""Print reviewed launch arguments. This module never starts a service."""
import argparse
import json
import shlex
from pathlib import Path

PROFILES = {
    "chat": dict(context=196608, workers=3, output=16384, kv="q8_0"),
    "fp8": dict(context=65536, workers=8, output=16384, kv="bfloat16"),
    "nvfp4": dict(context=466432, workers=3, output=16384, kv="auto"),
}


def launch(profile, weights, draft=None, *, reference=False):
    s = PROFILES[profile]
    window, workers = (s["context"], s["workers"]) if reference else (8192, 1)
    bind = ["--host", "127.0.0.1", "--port", "8081" if profile == "chat" else "8082"]
    if profile == "chat":
        return ["llama-server", "-m", str(weights), "--alias", "chat", *bind,
                "-c", str(window * workers), "-np", str(workers),
                "-ctk", s["kv"], "-ctv", s["kv"], "-fa", "on"]
    if not draft:
        raise ValueError("DFlash2 requires a separate local draft model")
    spec = dict(method="dflash", model=str(draft), num_speculative_tokens=7)
    args = ["vllm", "serve", str(weights), "--served-model-name", "reason", *bind,
            "--max-model-len", str(window), "--max-num-seqs", str(workers),
            "--gpu-memory-utilization", "0.95" if reference else "0.85",
            "--enable-prefix-caching", "--enable-chunked-prefill",
            "--kv-cache-dtype", s["kv"], "--reasoning-parser", "qwen4",
            "--enable-auto-tool-choice", "--tool-call-parser", "qwen4",
            "--kernel-config.moe_backend", "humming",
            "--speculative-config", json.dumps(spec, separators=(",", ":"))]
    if profile == "fp8":
        args.append("--language-model-only")
    elif reference:
        args.extend(["--max-num-batched-tokens", "16384"])
    return args


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("profile", choices=PROFILES)
    p.add_argument("weights", type=Path)
    p.add_argument("--draft", type=Path)
    p.add_argument("--reference", action="store_true", help="Print lab sizes instead of the single-slot starting point")
    opts = p.parse_args()
    if opts.profile != "chat" and opts.draft is None:
        p.error("supply --draft with a local DFlash2 directory")
    print(shlex.join(launch(opts.profile, opts.weights, opts.draft, reference=opts.reference)))
