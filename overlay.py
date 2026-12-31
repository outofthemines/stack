"""Describe the SM80 v4 read-only overlay for a local Linux checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

REVISION = "fe4228b1d8c7342bd3f213f55f90cb7b6bffa70c"
IMAGE = "docker.io/vllm/vllm-openai@sha256:63a160daa7b2c7eac713d2097c6d84d52d4ccf9a935788acdd610a563d39d286"
PACKAGE = "/usr/local/lib/python3.14/dist-packages/vllm"
PREFIX = "patches/vllm/"


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    return subprocess.check_output(["git", "-C", str(root), *args], env=env)


def overlay(checkout, *, vision=True):
    """Return Docker options for tracked, unmodified patch files only."""
    root = Path(checkout).resolve(strict=True)
    if any(c in str(root) for c in ',\n\r"'):
        raise ValueError("Choose a checkout path without CSV delimiters")
    if git(root, "rev-parse", "--show-prefix").strip():
        raise ValueError("Specify the root of the reviewed checkout")
    if git(root, "rev-parse", "HEAD").decode().strip() != REVISION:
        raise ValueError("Unexpected SM80 patch revision")
    tree = git(root, "ls-tree", "-rz", "--full-tree", REVISION, "--", PREFIX)
    mounts = []
    for entry in tree.split(b"\0"):
        if not entry.endswith(b".py"):
            continue
        meta, name = entry.decode().split("\t", 1)
        mode, kind, digest = meta.split()
        rel = name.removeprefix(PREFIX)
        if (rel == name or mode not in ("100644", "100755") or kind != "blob"
                or not re.fullmatch(r"(?:[\w-]+/)*[\w.-]+\.py", rel)):
            raise ValueError("Unexpected patch path or type")
        src = root / name
        if src.resolve(strict=True) != src or not src.is_file():
            raise ValueError("Patch path must be a regular file without symlinks")
        data = src.read_bytes()
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != digest:
            raise ValueError(f"Patch differs from the pinned revision: {rel}")
        mounts.append(f"type=bind,src={src},dst={PACKAGE}/{rel},readonly")
    if len(mounts) < 10:
        raise ValueError("Incomplete SM80 patch set")
    env = {
        "VLLM_USE_RUST_FRONTEND": "0" if vision else "1",
        "VLLM_MARLIN_USE_ATOMIC_ADD": "1",
        "QWEN4_DRAFT_LM_HEAD_MARLIN": "i8_hybrid",
        "QWEN4_DRAFT_MLP_MARLIN": "w8",
        "QWEN4_TARGET_LM_HEAD_MARLIN": "off",
        "QWEN4_TARGET_ATTN_W8A16": "0",
        "TRANSFORMERS_OFFLINE": "1",
        "VLLM_NO_USAGE_STATS": "1",
        "DO_NOT_TRACK": "1",
    }
    return {"image": IMAGE, "revision": REVISION, "environment": env, "mounts": mounts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--text-only", action="store_true", help="Use the text-only frontend")
    args = parser.parse_args()
    try:
        print(json.dumps(overlay(args.checkout, vision=not args.text_only), indent=2))
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        parser.error(str(exc))
