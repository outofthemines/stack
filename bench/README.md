# The stopwatch nearly picked the wrong setting

[Walkthrough](../README.md) · [Results CSV](results.csv) · [Cases and graders](cases.py) · [Runner](run.py)

A fast answer can still use an obsolete revision. In the first shop-record test, a model found a genuine approved slip for Cedar-00 and missed its replacement. It finished in 53.1 seconds and got four of eight bays right. The slower model took 137.7 seconds and got eight. That was a separate warm request over 2,640 synthetic slips.

## What the custom harness measures

| Group | Construction | Scored in the primary timer |
| --- | --- | --- |
| 36 primary | 12 synthetic tasks × seeds 311, 523 and 809 | Yes |
| 8 held out | Separate cases at seed 743 | Yes |
| 8 follow-ups | Prior answers and updated facts | No |
| 4 history controls | Empty, default, explicit keep and explicit omit | No |
| 3 overlapping requests | Capacity, code and scheduling submitted concurrently | No |

One pass issues 59 requests. The 44 primary cases include an image, numerical checks, stale revisions, code and structured tool selection. The grader rejects duplicate JSON keys. A model proposing a tool must name it and supply the expected arguments. Nothing invokes that tool. The formula task uses a small integer expression interpreter and 160 boundary checks.

Try the history case on paper. An open job needs 17 parts. Six pass inspection. The correct answer keeps the exact job ID and returns 11. The large block of fake earlier metadata changes across controls. The job does not.

## Run it from the project root

```sh
python -B -m bench.run
python -B -m unittest -v
```

Those commands never contact a model. The fixture self-test should score 44/44, 8/8, 4/4 and 3/3. For actual model measurements, use an idle loopback server that supports images, tool schemas, the reasoning controls and sufficient context. Some jobs request up to 16,384 output tokens. The small chat demo configuration is insufficient for the full run.

```sh
python -B -m bench.run --run --port 8082 --model reason --effort high
python -B -m bench.run --run --port 8082 --model reason --effort low
```

Run each twice under matched conditions. Keep model versions, cache warm-up, allowed output, sampling and background load fixed. Record timeouts and unsupported requests. A failed request stops the run. The program never sends benchmark data outside loopback. Do not substitute a server that forwards requests elsewhere.

## How to read the episode numbers

| Experiment | Setting | Primary correct | Mean seconds per pass | History |
| --- | --- | ---: | ---: | ---: |
| Paired comparison, one pass | Optimized FP8, high | 40/44 | 81.22 | — |
| Paired comparison, one pass | NVIDIA NVFP4, high | 42/44 | 73.47 | — |
| Repeat check, two passes | NVFP4, high | 80/88 | 74.92 | 7/8 |
| Repeat check, two passes | NVFP4, low | 83/88 | 44.77 | 2/8 |

The first pair used a 525,088-token context. The later deployment used 466,432. In the repeats, low cut mean primary time by 40.2% and passed three more primary checks. It missed six of eight history controls. The default stayed high for work that depends on prior turns.

The wider investigation measured 9,316 requests in 8 h 38 min including setup and cooling. A CUDA graph capture limit of 32 also looked promising. High finished in 68.97 s and scored 82/88 primary and 8/8 history, but follow-ups slipped from 13/16 to 12/16. The sample was too small to promote it.

**Reproduction limits.** This export retains the case generators and strict graders with fictional service labels. The portable client uses complete responses and a local alias. The original harness also logged streaming timing, cache behavior and device samples under private deployment settings. You can compare settings on your own machine. The historical rows are measured aggregates from the original setup, not output from the fixture self-test.

**Agent prompt**

> Run the offline checks first. Verify no tool gets executed and no private prompt enters the cases. For a local model trial, capture only profile labels, aggregate scores, timing and failure categories. Compare the repeat means and state whether the faster option preserved history.
