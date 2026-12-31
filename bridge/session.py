"""One already-authorized incoming session. No automatic daemon startup or outbound dial."""
import asyncio
import time
from .endpoint import Endpoint, spoken_reply
from .router import direct_message, incoming_call
from .pipe_audio_io import WIRE_WINDOW_BYTES, _resample_s16, SocketRecorder
from local_model import ask, speech


async def handle_event(notification, *, allowed, accept, reply, conversation=ask):
    """The owner supplies accept(peer, id) and reply(peer, text) coroutines.

    Reject events early. The reply adapter must target the same enrolled DM.
    """
    dm = direct_message(notification)
    if dm and dm.peer in allowed:
        text = await asyncio.to_thread(conversation, dm.text)
        await reply(dm.peer, text)
        return True
    incoming = incoming_call(notification)
    if incoming and incoming[0].peer in allowed:
        await accept(incoming[0].peer, incoming[1])
        return True
    return False


async def play_response(pipe, answer, interrupted, synthesize=speech):
    """Pace 24 kHz speech onto a local 48 kHz tunnel, dropping stale audio."""
    stream = iter(synthesize(spoken_reply(answer)))
    due = time.monotonic()
    try:
        while not interrupted.is_set():
            audio = await asyncio.to_thread(next, stream, None)
            if audio is None:
                return
            wire = _resample_s16(audio, 24000, 48000)
            for i in range(0, len(wire), WIRE_WINDOW_BYTES):
                await asyncio.sleep(max(0, due - time.monotonic()))
                if interrupted.is_set() or not pipe.connected:
                    return
                data = wire[i:i+WIRE_WINDOW_BYTES].ljust(WIRE_WINDOW_BYTES, b"\x00")
                await asyncio.to_thread(pipe._sock.sendall, data)
                due = max(due, time.monotonic()) + 0.010
    finally:
        if hasattr(stream, "close"):
            stream.close()


async def connected_call(pipe, recognizer, ended, conversation=ask, synthesize=speech):
    """Use one pipe and one session per accepted caller. Set ended on disconnect."""
    mic = SocketRecorder(pipe, chunk_ms=40)
    endpoint = Endpoint({})
    interrupted = asyncio.Event()
    playing = None
    voiced = 0
    await mic.start()
    try:
        while pipe.connected and not ended.is_set():
            if playing is not None and playing.done():
                await playing
                playing = None
            try:
                frame = await asyncio.wait_for(mic.chunks.get(), 0.25)
            except asyncio.TimeoutError:
                continue
            active, pcm = endpoint.feed(frame)
            voiced = voiced + 40 if active else 0
            if voiced >= 300 and playing is not None:
                interrupted.set()
            if not pcm:
                continue
            if playing is not None:
                interrupted.set()
                await playing
                playing = None
            text = await recognizer.transcribe(pcm)
            if not text or ended.is_set():
                continue
            answer = await asyncio.to_thread(conversation, text)
            if not ended.is_set() and pipe.connected:
                interrupted = asyncio.Event()
                playing = asyncio.create_task(play_response(pipe, answer, interrupted, synthesize))
    finally:
        interrupted.set()
        pipe.close()
        await mic.stop()
        if playing:
            await playing
