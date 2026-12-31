# Voice cards and settings

[Walkthrough](../README.md) · [Signal integration](signal.md) · [Conversation and reasoning](engine.md)

The speech worker turns audio into text and the answer back into audio. Conversation is a separate job. The RTX 3090 normally supplied the text. The CMP handled longer work. A call never needed both language models for every sentence.

## What we actually tried

| Hardware | Recognition | Synthesis | Evidence and starting load |
| --- | --- | --- | --- |
| RTX 3060 · 12 GB | faster-whisper large-v3, CUDA FP16, English, beam 3 | Qwen3-TTS 12 Hz 0.6B Base, CUDA BF16 | Live inbound voice path. Warm both models before the first call. |
| RTX A2000 · 6 GB, PCIe 3.0 ×1 | whisper.cpp small.en, Vulkan, four CPU threads, English beam 3, no fallback or timestamps | Same 0.6B CUDA stream as the 3060 | Matched playback test. Start at one caller per warm worker. |
| RTX A2000 · 6 GB, Vulkan trial | whisper.cpp small.en, English beam 3 | qwen3-tts.cpp Q8_0, F16 tokenizer, four-frame streaming | Scripted two-way trials with one recognizer and one synthesizer. Four interruption phrases were transcribed during generation in 311–332 ms. Cancellation and echo control need a separate test. |
| RTX A2000 · ×8 standby | Whisper large-v3 | Qwen3-TTS 0.6B, local socket | Alternate speech worker configuration for another call. Check free memory and both warm-up probes locally. The ×1 timings below belong to a different setup. |
| Radeon RX Vega 56 · 8 GiB | One whisper.cpp small.en process, Vulkan, English beam 3 | Three independent qwen3-tts.cpp processes, Q8_0, F16 tokenizer, four-frame streaming | Scripted concurrency experiment. Start with one voice process. Add processes only after measuring headroom and queueing. |

**Vega caveat.** With four independently timed simulated callers, none of 44 turns exceeded solo latency by more than half a second in the reported run. With five callers, 4 of 55 did. Four simultaneous finishes incurred waits up to 3.90 seconds. Those runs used scripted answers. They excluded Signal transport, endpoint delay, LLM generation and external callers. Both Vulkan trials pinned whisper.cpp `c331e9ca` and qwen3-tts.cpp `a1c6240e`. Do not use those results as a live call capacity guarantee.

Before sharing a Vulkan build, check the [license note for the tested qwen3-tts.cpp revision](../THIRD_PARTY.md#engine-and-speech).

## What to measure first

The matched long-answer test used the production speech client and playback driver with an in-memory sink. Each card handled the same four answers. These are synthesis and playback measurements. The caller's speech, reasoning and network delay are outside the timer.

| Metric | RTX 3060 | RTX A2000 ×1 |
| --- | ---: | ---: |
| First usable 320 ms slice, mean | 676 ms | 772 ms |
| First 10 ms frame, mean | 677 ms | 772 ms |
| Generated audio seconds per wall second | 2.06 | 1.86 |
| Smallest reserve between sentences | 1.625 s | 1.569 s |
| Playback underruns | 0 | 0 |
| Peak sampled memory, all processes | 7,233 MiB | 4,727 MiB |

Leave clocks at the card's defaults for your first run. Speed alone missed errors during a separate A2000 clock experiment. A short compute check passed settings that later failed memory readback.

## Recipe for the CUDA path

1. Choose a compatible build of [faster-whisper](https://github.com/SYSTRAN/faster-whisper) for the 3060, or use [whisper.cpp](https://github.com/ggml-org/whisper.cpp) with small.en for the lower-memory lab profile. Give the worker one local GPU. Keep the model loaded. The optional [Python recognizer](../bridge/stt_engine.py) imports NumPy and faster-whisper lazily and requires locally available weights. The Vulkan option needs a separate adapter.
2. Use [Qwen3-TTS 12 Hz 0.6B Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base). The matched CUDA trial used BF16, SDPA, CUDA graphs, eight codec steps per block, seed 42, temperature 0.75 and top-k 40. The measured runtime used faster-qwen3-tts 0.3.2, qwen-tts 0.1.1 and Transformers 4.57.3. Check compatibility before installing. Supply a voice you own or have permission to use. A full reference needs the matching transcript and `xvec_only=False`. No reference recordings are included.
3. On the streaming path, preserve 25 preceding codec frames for decoder context. Retain 100 ms of pre-roll. The reference service began playback once a block cost less than 90% of its duration and the trimmed buffer covered the larger of 450 ms or block cost plus 70 ms.
4. Return mono signed little-endian PCM at 24 kHz. The [client](../local_model.py) requests `call_stream=true` and reads 15,360 bytes at a time. That is 320 ms. Pace outgoing 48 kHz audio in 960-byte windows every 10 ms. Keep one ordered playback queue per call.
5. Run a synthetic question, a single digit, a longer sentence, a second turn during playback and a disconnect. A cold worker stays unavailable until recognition and synthesis both pass. If playback gaps appear, log only queue depth, time to first block, synthesis rate and underruns.

The original streaming service sent the first complete sentence early, batched later fragments near 100 characters and capped sentences at 240 characters. The portable example waits for a complete model answer before streaming audio. Expect different latency.

**Agent prompt**

> Use this table as measured evidence. Identify whether my card is an exact match. Give untested cards a single-worker trial. Keep stock clocks and use synthetic words. Report the recognition latency, first playable frame, peak memory, generation rate and underruns separately. Do not send a call or enable any persistent service.
