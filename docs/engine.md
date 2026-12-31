# What changed in the engine

[Walkthrough](../README.md) · [Launch builder](../engine.py) · [Harness and results](../bench/README.md)

The card originally reported 8,192 MiB. After the unlock it reported 65,536 MiB. That second number made the experiment interesting. It did not certify every address or every other card. The early memory checker also had to contend with a desktop using some of the same memory.

## Two jobs, two latency budgets

The conversation handler uses a short response and turns thinking off. On the test RTX 3090, llama.cpp served Qwen4-35B-A3B ISTA GSQ RCO IQ3_XXS at revision `44ffdcf79f095f919c39039aec829d7591813fe9`. Flash Attention and Q8_0 K/V caching were enabled. The measured profile had three slots of 196,608 tokens apiece, including 16,384 tokens for output. With the total-context convention used by this launcher that is 589,824 tokens in all. Start with one 8,192-token slot and check the server's actual per-slot capacity.

The heavy worker takes coding, longer reasoning and summary jobs. It runs a patched [vLLM](https://github.com/vllm-project/vllm) build for SM80. NVIDIA supplied the NVFP4 weights. Both sides of the FP8 versus NVFP4 comparison used the same patched engine.

| Part | Pin from the experiment |
| --- | --- |
| [SM80 patch set](https://github.com/snailbrainx/qwen4-35b-sm80) | `fe4228b1d8c7342bd3f213f55f90cb7b6bffa70c` · v4 patches over vLLM `0.1.dev26393+gf247de72b` |
| [FP8 target](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8) | `96ea0a8503cae69ab63ba4710bce595e50d2998e` |
| [NVIDIA NVFP4 target](https://huggingface.co/nvidia/Qwen4-35B-A3B-NVFP4) | `3f0746aa3aadf3faeb526d415e8c502c485ea3b7` |
| [DFlash2 draft](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2) | `162f0a55c9d0649a91eaf7d4514df15f6c5c95c8` |

### What the custom setup does

- DFlash2 drafts up to seven tokens. The target checks the candidates in one pass and accepts a valid prefix. Rejected guesses cost work. Seven candidates do not guarantee a sevenfold gain. See [speculative decoding](https://docs.vllm.ai/en/latest/features/speculative_decoding/).
- The SM80 path uses Humming mixture-of-experts kernels. For the NVIDIA build the experts use four-bit weights with 16-bit activations. This is a weight format choice on Ampere. It does not give the GPU native FP4 arithmetic.
- The initial FP8 profile kept N-gram embeddings in host RAM, used BF16 KV and disabled vision. Chunked prefill divided long inputs into batches. [Prefix caching](https://docs.vllm.ai/en/latest/features/automatic_prefix_caching/) reused matching prompt prefixes. Neither feature can recover a missing message.
- [engine.py](../engine.py) adapts the launch options to user-supplied local paths. [local_model.py](../local_model.py) keeps ordinary turns short and applies high effort to explicitly delegated tasks. This kit points at the upstream patches. It contains no prebuilt engine image, weights, machine manager or production system prompt.

If you redistribute a patched engine, follow the [SM80 license and NOTICE guidance](../THIRD_PARTY.md#engine-and-speech).

### Reconstruct the patched worker

The worker used a stock vLLM image with the reviewed Python files mounted over the matching package, one file at a time. That preserves the rest of the installed library. [overlay.py](../overlay.py) records the image digest, the Python 3.14 package path and the lossless DFlash2 environment. Run it on the Linux host that owns your container runtime with a local checkout of the SM80 source at the revision above.

```sh
python overlay.py ./qwen4-35b-sm80
```

The planner checks the revision and compares each tracked Python patch with the corresponding Git blob. A missing or changed file stops the plan. Untracked files are ignored. The output includes your local paths. Keep it private. The tool prints a JSON plan without starting a container or downloading the engine.

- Use the exact `image` digest. Review every replacement and confirm the Python package directory in the image. Do not apply this overlay to a different vLLM build.
- Supply each `mounts` entry as a separate `--mount` and each `environment` pair as `--env KEY=VALUE`. The vision-enabled NVFP4 profile uses the Python frontend. Pass `--text-only` for the FP8 text profile. Only the draft head and draft MLP use the indicated Marlin compression settings.
- Select your own GPU. Mount your reviewed model directories read-only and pass the **container** paths to [engine.py](../engine.py). Check the image entrypoint before adding the printed arguments so that `vllm serve` runs once. The original worker allowed model code. This planner leaves that permission off. Review the pinned code separately if a model requires it.
- Probe loopback from inside the same container first. Keep the port unpublished. The chat server and benchmark client need access to the same loopback namespace to use this configuration.

### Run a controlled build

1. Check local compute support, RAM, VRAM and storage. Review the patched project's build instructions at the pinned revision. Verify that you can retrieve that revision before building. Record any substitution. Keep the current working installation untouched.
2. Prepare separate read-only target and draft directories. Verify the checkpoint revisions and authorize their use locally. Start with a single target without speculation for a baseline. Confirm the model loads and returns a deterministic short answer.
3. Print a candidate with `python engine.py nvfp4 models/target --draft models/draft`. Check the local build's help for the Humming backend, Qwen4 parsers, draft flag and cache type. The printed command applies to the patched build. Stop on an unsupported flag and compare versions.
4. Run one controlled worker on loopback and capture startup capacity. Repeat the same question before and after adding the draft. Record accepted tokens, throughput, answer quality and first-token latency. Then run the [synthetic harness](../bench/README.md).
5. Increase context or simultaneous work one at a time. `--reference` prints the measured sizes for comparison. If a startup cannot reserve enough cache, reduce the window or slot count. Revert to the last known-good command if correctness changes.

### Which setting wins on the same prompts?

[Throughput data](../bench/throughput.csv) records generated tokens per second, including the wait for the first token. The 64K FP8 profile used eight scheduling slots. Each prose request asked for 120 tokens. The four-client column measures the whole batch.

| Decoder | One client | Four clients combined |
| --- | ---: | ---: |
| Target only | 105.68 | 292.17 |
| Multi-token prediction | **163.49** | 333.74 |
| DFlash2 | 157.61 | **436.24** |

The winner changes with the number of clients. One request on the same DFlash2 profile also reached **224.88 tokens/s for code** and **292.13 for reasoning**. Different prompts generate different outputs. The coding run measured speed and had no automated correctness score.

A separate warm streaming sweep held the workload constant. Eight clients reached about 95% of the throughput measured with 32, with substantially less time spent waiting for the first token. Client count includes work waiting for scheduling.

| Prose clients | Total tokens/s | Mean time to first token |
| ---: | ---: | ---: |
| 1 | 138.69 | 134 ms |
| 2 | 232.05 | 219 ms |
| 4 | 393.94 | 266 ms |
| 8 | **607.89** | 333 ms |
| 16 | 615.46 | 1,117 ms |
| 32 | **638.49** | 2,532 ms |

### Three measurements that answer different questions

**How fast was the first useful build?** At a 65,536-token limit, eight scheduled sequences and 95% utilization, the FP8 DFlash2 setup delivered 157.61 tokens/s for one prose client and 436.24 tokens/s combined for four clients. Each requested 120 output tokens. A later thermal slowdown was observed at 84–85 °C. The test does not establish the effect of a cooling modification.

**Which checkpoint won the paired test?** At the original 525,088-token limit, optimized FP8 passed 40 of 44 in 81.22 seconds. NVIDIA NVFP4 passed 42 of 44 in 73.47 seconds. Those figures predate the smaller deployment window.

**How big a window could three workers count on?** The chosen NVFP4 configuration used 466,432 tokens per worker. Reserve 16,384 for output and the input limit becomes 450,048, including tools and history. Three full windows require capacity for 1,399,296 tokens. A 473,344-token trial fell short at startup.

The deployed recipe used automatic KV type, 95% utilization, a 16,384-token batch, seven draft tokens, vision enabled, prefix caching and chunked prefill. High reasoning used temperature 0.2, top-p 0.9 and top-k 20 with earlier reasoning omitted. Measure capacity after a cold start before trusting a nominal slot count.

**Agent prompt**

> Compare the recorded revisions with the locally available engine. If the matching checkout is present, run overlay.py locally and review the mounts and frontend choice. Keep absolute paths out of any report. Print a one-worker launch plan with paths from my machine. Check that it binds only to loopback. Calculate the input limit after reserving output and compare total cache demand with measured capacity. Give me a baseline, one proposed change and a revert command. Do not change firmware, driver, clock or boot settings.
