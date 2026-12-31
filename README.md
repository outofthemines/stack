# Out Of The Mines · The local AI stack

**Can an old mining card hold down a day job?** The first job was answering questions. Then came phone calls, code reviews and a deceptively hard question about a work order. Which revision is current when two approved slips disagree?

This is the companion to *The CMP Saga, Part 1*. The first five minutes of this walkthrough need only Python. You can try a synthetic message, a voice turn and the scoring harness before downloading a model.

[Engine and results](docs/engine.md) · [Voice cards and settings](docs/voice.md) · [Signal wiring](docs/signal.md) · [Benchmark harness](bench/README.md) · [Privacy checklist](SECURITY.md) · [License](#license)

## What runs where

```mermaid
flowchart LR
    D[Signal DM] --> A[Authenticated inbox]
    C[Incoming Signal call] --> B[Allowlisted call]
    B --> S[Speech to text]
    S --> R[Conversation]
    A --> R
    R -->|Short answer| P[Same DM or call]
    R -. Explicit heavy task .-> H[Reasoning and code]
    H -. Result .-> R
    P -->|Call only| T[Speech to caller]
```

The reference build uses an RTX 3090 for conversation, an RTX 3060 or A2000 for speech, and a CMP 170HX for longer reasoning jobs. **Yours can be different.** Start with one local text model. Add speech after a typed reply works. Add a second model only if you need it.

The repository contains a working local demo, the benchmark generators and graders, a launch-argument builder, and reusable bridge modules. Real calls require your own account, call-capable daemon, audio tunnel and model services. The demo has no listener, dials nobody and sends no messages. Personal audio, weights, registration data and deployment secrets stay with the operator.

## Walkthrough

You can follow the commands yourself or paste the prompt under each step into Codex, Claude Code or another coding agent. Work from this directory. Commands use Python 3.11 or newer. Substitute `python3` or `py -3` if that is how you start Python. The live tunnel instructions assume Linux.

### 1 · Prove the wiring on a laptop

```sh
python -B demo.py
python -B -m unittest -v
python -B -m bench.run
```

The demo prints `DM reply = 4`, `Call reply = It's four.` and `Unknown sender rejected`. The test tone goes through the actual endpoint detector. Recognition, answering and synthesis are simulated. The audio pacing test skips when NumPy is absent. The grader self-test feeds known answers through the scoring code. A perfect score here tells you the test machinery works.

**Agent prompt**

> Work only in this checkout. Read SECURITY.md, then run the three offline commands in step 1. Explain what was simulated, what ran for real and any skipped tests. Do not install anything, read secrets, open a network connection or link an account.

### 2 · Find a job for the hardware you have

Check available RAM, free VRAM and the runtime actually supported by each device. On NVIDIA, `nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv` gives a useful starting point. For AMD, inspect the local Vulkan device list. Keep serial numbers and full system reports private.

| What you have | First experiment |
| --- | --- |
| CPU or laptop | Keep the demo. Try a small compatible local chat model. |
| One supported GPU | Run the text probe first. Benchmark speech separately before trying both at once. |
| A spare 6–12 GB card | Pick the closest [speech profile](docs/voice.md). Warm one recognizer and one synthesizer. |
| A high-memory Ampere device | Measure the actual memory budget and read the [SM80 notes](docs/engine.md) before trying a draft model. |

**Agent prompt**

> Inventory this machine only, using read-only commands. Summarize GPU model, usable VRAM, system RAM, free disk and available runtimes. Omit IDs, paths, addresses and usernames. Compare with docs/voice.md and docs/engine.md. Propose the smallest viable local setup and label untested substitutions. Do not contact another host or change drivers.

### 3 · Get a typed answer

[llama.cpp](https://github.com/ggml-org/llama.cpp) is the conversation backend in the reference system. Use a compatible local GGUF you have permission to run. Replace the example file with your own path. This prints a proposed command for inspection.

```sh
python engine.py chat models/chat.gguf
```

Check the flags against your installed `llama-server --help`. After you choose and start the service on loopback, use a second terminal.

```sh
python demo.py --probe chat
```

Expect `Local model replied 42`. For an existing compatible server, add `--port 8081 --model chat` with your values. Ports in this project are examples on your computer. A connection refusal usually means the server is stopped or listening elsewhere.

**Agent prompt**

> Find a compatible local chat model I already have. Ask before downloading anything. Compare the printed chat command with this runtime's help. Start with one slot and a modest context on loopback only. With my approval, start the model, run the chat probe, record available memory and show how to stop it. Leave boot settings untouched.

### 4 · Give the assistant ears and a voice

Pick a row in the [voice walkthrough](docs/voice.md). Feed a short, nonpersonal test question into the recognizer. Then send a known sentence straight to synthesis. Test them independently before inserting the language model. Confirm that a second utterance can stop stale audio.

**Agent prompt**

> Using only the hardware we found, choose a speech profile from docs/voice.md. Explain any differences. Prepare an isolated environment and use a stock or consented voice. Test recognition, first playable audio, sustained playback and interruption with synthetic input. Return aggregate timings. Keep audio, transcripts and credentials out of Git and chat.

### 5 · Add reasoning when it earns its place

[The engine write-up](docs/engine.md) covers model pins, the custom SM80 build, the draft model and the memory math. Skip this step if you only need conversation. The launch builder prints arguments and never changes an existing service.

```sh
python engine.py nvfp4 models/target --draft models/draft
python engine.py fp8 models/target --draft models/draft
```

These are two different target checkpoints. Use the right path for each. Once a compatible reasoning server is running, try `python demo.py --probe reason`. Keep long tasks explicit. The demo never routes personal chats into a benchmark.

**Agent prompt**

> Read docs/engine.md. Check runtime compatibility, model licenses, available memory and explicit local files. Compare a plain baseline with one speculative setting at a time. Do not assume my GPU supports these weights or fits the published context. Explain any build changes before applying them. Keep the existing conversation service available and give me a rollback command.

### 6 · Test the answer before rewarding the stopwatch

Read [how the harness scores a run](bench/README.md). Use a local multimodal model with tool-call support and enough room for the workload. This next command sends 59 synthetic requests to the local reasoning server. Start with the grader self-test if the server is missing.

```sh
python -B -m bench.run --run --port 8082 --model reason --effort high
```

Expect separate primary, follow-up, history and burst scores. The printed time sums the 44 primary requests. Preserve failures. A low time with poor recall was the most interesting result of the whole build.

**Agent prompt**

> Verify the local server can handle images, structured tool calls and the largest input plus answer budget. Check for other users before any load. Run the self-test first. Once approved, run two matched passes per setting. Compare the four score groups and the mean primary time. Never execute a proposed tool call or include customer data in the test.

### 7 · Connect messaging, then inbound calls

Read [Signal wiring and acceptance checks](docs/signal.md). Start with the synthetic envelopes in `test_stack.py`. Use a dedicated Signal identity you control and an empty allowlist. Confirm denial first. Only then add one consenting tester in your private configuration. Keep unsolicited outbound calls disabled.

**Agent prompt**

> Map the message and call paths in docs/signal.md to my local services. Build the adapter against synthetic envelopes first. Test an unknown peer, an outgoing event, an allowed DM and a hang-up. Leave the account unlinked and real delivery off. Stop for me to complete registration or linking myself. Never request a verification code, phone number, voice file or private key in chat.

### 8 · Rehearse stopping it

Disconnect the test call. Stop the bridge before shutting down its model workers. Verify that nothing answers another test request after shutdown. Review [the privacy checklist](SECURITY.md) before sharing logs or a fork.

**Agent prompt**

> Produce a stop and restore checklist for only the services created during this walkthrough. Verify no unexpected listener, public bind, scheduled task, audio file or credential entered the source tree. Report categories and file names only. Leave unrelated services and files alone.

## Source map

| File | What to change |
| --- | --- |
| [engine.py](engine.py) | Model command construction, cache and speculative decoding options |
| [local_model.py](local_model.py) | Loopback conversation, explicit reasoning and streamed PCM |
| [bridge/router.py](bridge/router.py) · [session.py](bridge/session.py) | Event validation, allowlist and single-call orchestration |
| [endpoint.py](bridge/endpoint.py) · [stt_engine.py](bridge/stt_engine.py) | When a turn ends and how to transcribe it |
| [signal_rpc.py](bridge/signal_rpc.py) · [pipe_audio_io.py](bridge/pipe_audio_io.py) | Local events, resampling and playback |
| [cases.py](bench/cases.py) · [run.py](bench/run.py) | Synthetic jobs, grading and the 59-request pass |
| [results.csv](bench/results.csv) | Aggregate results from the episode |

## License

We release our code, documentation, synthetic benchmark cases and results under the [MIT License](LICENSE). You can use, modify and sell copies. Keep the copyright and permission notices with copies or substantial portions of the work.

The services, engine patches and model weights you install separately keep their own terms. See [upstream licenses and credits](THIRD_PARTY.md) before sharing a patched build or running a modified Signal tunnel for other users.

*Out Of The Mines · The CMP Saga, Part 1*
