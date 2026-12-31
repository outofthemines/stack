# Upstream licenses and credits

The [MIT License](LICENSE) covers original work in this repository. The following projects run separately or are installed by the operator. This guide adds no conditions to the MIT grant.

## Signal calls

The [Python bridge](bridge/session.py) exchanges JSON messages and audio with local processes. The reference build used michaelburch’s [pipe backend](https://github.com/visigoth/signal-call-tunnel/pull/5), adapted for RingRTC 2.78.1. The [Python audio client](bridge/pipe_audio_io.py) speaks that socket protocol. The tunnel, the Rust and RingRTC changes, and the messaging daemon are outside this repository.

| Component | Upstream terms | Role |
| --- | --- | --- |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent/blob/main/LICENSE) | MIT, with a separate credential notice | Direct messages and conversation history |
| [signal-cli 0.14.11](https://github.com/AsamK/signal-cli/blob/v0.14.11/LICENSE) | GPLv3 | Call events and control |
| [Signal Call Tunnel](https://github.com/visigoth/signal-call-tunnel/blob/02c84e9bfbb45e6872956ac2168adcc0b1e7a8ba/README.md#license) and the [pipe contribution](https://github.com/michaelburch/signal-call-tunnel/blob/2f924268e1d3083eef70dd82718f1e7e760b13d1/README.md#license) | AGPL-3.0-only | Call transport and audio socket |
| [RingRTC 2.78.1](https://github.com/signalapp/ringrtc/blob/v2.78.1/README.md#license) | AGPL-3.0-only | Real-time media |

If users interact remotely with your modified AGPL program over a network, [AGPL section 13](https://opensource.org/license/agpl-3.0) requires a prominent offer of the corresponding source of that version, free of charge, to those users. The offer needs to cover your changes and the necessary build scripts. A link to this Python repository alone would leave out the modified tunnel. Review any combined build separately before distributing it.

## Engine and speech

[The overlay planner](overlay.py) reads an operator-supplied checkout and prints a mount plan. This repository ships no upstream patch files, containers or model weights.

| Component | Upstream terms |
| --- | --- |
| [vLLM](https://github.com/vllm-project/vllm/blob/main/LICENSE) and [snailbrainx’s SM80 patches](https://github.com/snailbrainx/qwen4-35b-sm80/blob/fe4228b1d8c7342bd3f213f55f90cb7b6bffa70c/LICENSE) | Apache-2.0. The pinned [NOTICE](https://github.com/snailbrainx/qwen4-35b-sm80/blob/fe4228b1d8c7342bd3f213f55f90cb7b6bffa70c/NOTICE) credits the vLLM contributors, snailbrainx and Tech2wild. |
| [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/LICENSE), [whisper.cpp](https://github.com/ggml-org/whisper.cpp/blob/master/LICENSE), [faster-whisper](https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE), [CTranslate2](https://github.com/OpenNMT/CTranslate2/blob/master/LICENSE) and [faster-qwen3-tts 0.3.2](https://github.com/andimarafioti/faster-qwen3-tts/blob/v0.3.2/LICENSE) | MIT |
| [NumPy](https://github.com/numpy/numpy/blob/main/LICENSE.txt) | BSD-3-Clause for NumPy itself. Binary distributions may include other notices. |
| [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS/blob/main/LICENSE) and [Transformers 4.57.3](https://github.com/huggingface/transformers/blob/v4.57.3/LICENSE) | Apache-2.0 |

When redistributing Apache-licensed patches, include the license, identify changed files, retain applicable notices and carry forward the relevant NOTICE credits as described in [Apache 2.0 section 4](https://www.apache.org/licenses/LICENSE-2.0#redistribution). Check the container’s other components separately.

**Vulkan speech experiment.** The [qwen3-tts.cpp revision tested](https://github.com/Olegd5g56/qwen3-tts.cpp/tree/a1c6240e7f7629f8a40db983fdb898c52158382e) has no license file. The [current branch](https://github.com/Olegd5g56/qwen3-tts.cpp/blob/main/LICENSE) lists MIT. Verify permission for the exact revision before redistributing that build.

## Model weights

The current model cards for [ISTA’s conversation GGUF](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF), [Qwen FP8](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8), [NVIDIA NVFP4](https://huggingface.co/nvidia/Qwen4-35B-A3B-NVFP4), [RadixArk DFlash2](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2) and [Qwen3-TTS Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base) list Apache-2.0. Check the actual revision, conversion and tokenizer you obtain, including any Whisper files. A runtime’s license alone cannot establish the terms for a model or voice recording.
