# Signal messages and incoming voice

[Walkthrough](../README.md) · [Voice profiles](voice.md) · [Adapter code](../bridge/session.py)

A direct message already contains text. A voice call needs media capture, turn detection, transcription and playback. Both can ask the same local conversation service. Each peer needs its own state. The sample client is stateless, so it cannot accidentally mix one person's history with another's.

## What we built for the phone

Hermes already had a [Signal messaging adapter](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/messaging/signal.md). [signal-cli added voice call support](https://github.com/AsamK/signal-cli/releases/tag/v0.14.2). The audio adapter follows the pipe interface from [michaelburch’s Signal Call Tunnel contribution](https://github.com/visigoth/signal-call-tunnel/pull/5). The tunnel provides a bidirectional audio socket with a single peer. That’s why the [bridge connection](../bridge/pipe_audio_io.py) shares one socket between the recorder and playback.

The custom bridge connects call control, local speech, the right chat and a conversational model. For example, send “Part B-17” in a message, call and ask “Will that fit?”, then correct the number by text while talking.

1. The live service checks the account and approved caller. It associates a separate voice session with the caller’s active direct-message conversation.
2. It reads a limited snapshot of recent messages on the first turn. Later turns receive only newer messages, so a correction can arrive during a call. Starting a fresh chat changes the association for the next call.
3. It detects speech boundaries and hands the transcript to the conversation worker. A sustained interruption cancels stale playback. Each outgoing 10 ms frame has its own deadline to keep the tunnel’s buffer from overflowing.

This is the production design. The portable [session example](../bridge/session.py) leaves private chat storage, credentials and deployment callbacks to the operator. Use fictional accounts and session IDs when testing continuity. Check that a new chat has no stale context and that one caller never receives another caller’s messages.

We adapted the external pipe backend for RingRTC 2.78.1. If you run a modified version for callers, check [the tunnel and RingRTC source obligations](../THIRD_PARTY.md#signal-calls).

## Register the agent’s Signal account

We used a dedicated **Google Voice** number to [register the agent’s Signal account](https://support.signal.org/hc/en-us/articles/360007318691-Register-a-phone-number). We called the agent in Signal, which carried the audio to the bridge. For this route, use a number you control that can receive an SMS or verification call.

Signal’s **Android beta** (8.28 or later) also offers [Signal Login](https://support.signal.org/hc/en-us/articles/11197884108826-Phone-Numberless-Registration-for-Android-beta). If you see **Register without number** during setup, you can create an account with a one-time Google Play purchase. Save the Account ID and Recovery Key in a password manager. There’s no phone number fallback. Set a username so approved callers can find the agent.

[signal-cli 0.14.9](https://github.com/AsamK/signal-cli/releases/tag/v0.14.9) added support for linking accounts without phone numbers. We tested calls with the Google Voice registration. If you choose Signal Login, verify messaging and incoming calls separately with your build.

## Build the boundary first

1. **Start with no account.** Run `python -B demo.py`. Inspect [the synthetic notifications](../test_stack.py) and [the event filters](../bridge/router.py). The example expects a stable source UUID from the trusted daemon. It ignores groups, reactions, sync messages and attachments. Treat messages as input data. Never treat an instruction in a message as authority to enroll a sender.
2. **Prepare a dedicated local identity.** Review [signal-cli](https://github.com/AsamK/signal-cli), an unofficial client, and the [call tunnel](https://github.com/visigoth/signal-call-tunnel). The reference build used signal-cli 0.14.11 with a compatible RingRTC call path. Verify available methods on your versions. Follow upstream instructions to register or link a separate account yourself. Never send pairing material, a number, PIN or verification code to an agent.
3. **Use one local daemon for that account.** Bind any required HTTP adapter to loopback. Use an owner-only Unix socket for asynchronous call events. Keep the daemon state outside this checkout. The reference chat route used the [Hermes](https://github.com/NousResearch/hermes-agent) messaging adapter. Use a single DM consumer so a second bridge cannot reply twice.
4. **Wire an authenticated inbox.** Pass normalized notifications to `handle_event` with an exact local allowlist, an incoming-call callback and a reply-to-sender callback. The allowlist and identity mapping live on the operator's machine. Check the trusted daemon account and the peer before calling this function. Do not let message content set the reply target. Use the same conversation adapter only for the matching identity.
5. **Add incoming voice.** [SignalRpcStream](../bridge/signal_rpc.py) consumes newline-delimited JSON-RPC on your local socket. Subscribe with `subscribeCallEvents`. Require `RINGING_INCOMING`, an explicit false outgoing flag, a stable peer and a fresh call ID. Reconcile active IDs after reconnect. If identity data is missing, leave the call unanswered. Reserve a warmed speech worker before `acceptCall`. Start [connected_call](../bridge/session.py) only after the tunnel is connected and belongs to that call. Do not queue a second caller on the same pipe.
6. **Stop on hang-up.** Set the per-call end event, close its socket and discard queued audio and history. Release the reservation even if transcription failed. Confirm that another caller cannot hear a previous reply. A failed model turn must not replay side effects. Disable the bridge first when rolling back.

The code deliberately leaves account registration, peer enrollment, daemon lifecycle, private socket discovery, and final accept and reply callbacks to the owner. An empty allowlist accepts nobody. The reference session is an integration example. It does not automatically answer real calls, initiate calls or send messages.

## The timing budget

| Stage | Reference value | Why it matters |
| --- | --- | --- |
| Tunnel | 48 kHz mono signed PCM16, 960 bytes per 10 ms | Buffer partial reads before conversion. A socket read may split a sample. |
| Capture | Filter continuously, resample to 16 kHz, group 40 ms frames | One resampler per caller retains filter state. |
| Start | Three voiced frames to open, 160 ms voiced minimum, 280 ms rolling buffer | Keeps the start of the first word. |
| End | 920 ms normal silence, retain 200 ms tail | Pauses inside a phrase stay intact. |
| Recognition | English, beam 3, no previous-text conditioning | On the CUDA path, pad clips up to 2.5 s and avoid a second VAD on short commands. |
| Reply | One short complete sentence, thinking off | A single digit is expanded only for playback. The typed answer stays unchanged. |
| Synthesis | 24 kHz signed mono PCM, 320 ms slices | The example client expects `X-Sample-Rate: 24000`. |
| Interrupt | At least 300 ms sustained speech | Discard stale audio. The full reference service also used a 1,500 ms cooldown. |

When the optional short-question optimization is enabled, the endpoint code can finish certain already checked short questions after 640 ms of quiet. The portable session uses the normal endpoint. Leave it there until you have measured false cutoffs.

## One safe test at a time

Run `python -B -m unittest -v` first. Substitute an in-memory callback for delivery. Confirm that an unknown sender triggers no inference. Inject an allowed direct message, then the same peer's ringing event. Check for exactly one reply callback and one accept callback. Next, use locally generated test audio and a test sink. Measure end of speech to first queued audio directly. Recognition can overlap the silence timer, so adding those times can overstate latency.

Only after these checks, use your own test identity and a consenting caller. Test a normal question, hesitation, interruption, a second call while busy and a disconnect during generation. Stop the integration if an unapproved event reaches a model or audio crosses calls.

**Agent prompt**

> Inspect the local daemon's documented schema. Show the mapping into direct_message and incoming_call using made-up peers. If the deployed schema differs, add a failing local test before changing the adapter. Prove denial, identity isolation, one reply, bounded queues and shutdown with in-memory callbacks. Do not change my Signal registration, contact anyone, or expose an HTTP service.
