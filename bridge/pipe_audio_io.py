"""Local call transport. One authenticated Unix socket per session."""
from __future__ import annotations

import asyncio
import logging
import os
import socket
import time
import wave
from typing import Optional

logger = logging.getLogger("signal-voice.pipe")

WIRE_RATE = 48_000
WIRE_WINDOW_BYTES = 960  # 480 samples * 2 bytes = 10 ms @ 48 kHz mono s16


# Resampling

class SpeechInput:
    """48 kHz to 16 kHz with a continuous low-pass filter per microphone."""

    def __init__(self, rate=16000):
        import numpy as np
        self.rate = rate
        # 2.5 ms window, 1.25 ms delay. Suppress energy above the new
        # Nyquist limit instead of folding it back into the speech band.
        t = np.arange(-60, 61)
        h = np.sinc((2 * 7200 / WIRE_RATE) * t) * np.kaiser(len(t), 8.0)
        self.h = h / h.sum()
        self.tail = np.zeros(len(h) - 1, dtype="<i2")

    def convert(self, data):
        if self.rate != 16000:
            return _resample_s16(data, WIRE_RATE, self.rate)
        import numpy as np
        if not data or len(data) % 6:
            raise ValueError("Expected complete 48 kHz triplets")
        signal = np.concatenate((self.tail, np.frombuffer(data, dtype="<i2")))
        self.tail = signal[-len(self.tail):].copy()
        filtered = np.convolve(signal, self.h, "valid")[1::3]
        return np.clip(np.rint(filtered), -32768, 32767).astype("<i2").tobytes()

def _resample_s16(data: bytes, src_rate: int, dst_rate: int) -> bytes:
    """Resample mono s16 PCM between *src_rate* and *dst_rate*.

    Integral downsample ratios use a box (moving-average) anti-alias filter;
    integral upsample ratios and everything else use linear interpolation.
    """
    if src_rate == dst_rate or not data:
        return data
    import numpy as np

    x = np.frombuffer(data, dtype="<i2")
    if src_rate > dst_rate and src_rate % dst_rate == 0:
        factor = src_rate // dst_rate
        n = (len(x) // factor) * factor
        return x[:n].reshape(-1, factor).mean(axis=1).astype("<i2").tobytes()
    # Linear interpolation (upsampling and non-integral ratios).
    n_out = int(round(len(x) * dst_rate / src_rate))
    if n_out == 0:
        return b""
    xi = np.arange(n_out, dtype=np.float64) * (src_rate / dst_rate)
    y = np.interp(xi, np.arange(len(x), dtype=np.float64), x.astype(np.float64))
    return np.clip(y, -32768, 32767).astype("<i2").tobytes()


def _read_wav_s16(path: str) -> tuple[Optional[bytes], int]:
    """Read a WAV file as mono s16 PCM; returns (pcm_bytes, sample_rate)."""
    try:
        with wave.open(path, "rb") as w:
            n_ch = w.getnchannels()
            sampwidth = w.getsampwidth()
            rate = w.getframerate()
            data = w.readframes(w.getnframes())
    except (wave.Error, OSError) as e:
        logger.error('pipe playback')
        return None, 0
    if sampwidth != 2:
        logger.error('pipe playback')
        return None, 0
    if n_ch == 2:
        import numpy as np
        x = np.frombuffer(data, dtype="<i2")
        n = (len(x) // 2) * 2
        data = x[:n].reshape(-1, 2).mean(axis=1).astype("<i2").tobytes()
    return data, rate


# Connection

class PipeConnection:
    """The single bidirectional Unix socket shared by recorder + playback."""

    def __init__(self, socket_path: str, connect_retries: int = 20,
                 retry_delay: float = 0.25):
        self.socket_path = socket_path
        self._connect_retries = connect_retries
        self._retry_delay = retry_delay
        self._sock: Optional[socket.socket] = None

    @property
    def connected(self) -> bool:
        return self._sock is not None

    async def ensure_connected(self) -> bool:
        """Connect to the tunnel's listening socket (idempotent)."""
        if self._sock is not None:
            return True
        for attempt in range(self._connect_retries):
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.connect(self.socket_path)
                self._sock = sock
                logger.info('Voice adapter event')
                return True
            except OSError as e:
                try:
                    sock.close()
                except Exception:
                    pass
                if attempt < self._connect_retries - 1:
                    await asyncio.sleep(self._retry_delay)
        logger.error('Voice adapter event')
        return False

    def close(self) -> None:
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass


# Recorder

class SocketRecorder:
    """Reads 48 kHz playout PCM from the pipe, resamples, feeds ``chunks``.

    Drop-in replacement for :class:`audio_io.StreamRecorder`: same
    ``chunks`` queue (bytes at *rate*, s16 mono), ``start()``/``stop()``.
    """

    def __init__(self, pipe: PipeConnection, rate: int = 16_000,
                 chunk_ms: int = 40):
        self.pipe = pipe
        self.rate = rate
        self.chunk_ms = chunk_ms
        self.chunk_bytes = int(rate * 2 * chunk_ms / 1000)
        self.input_audio = SpeechInput(rate)
        self.chunks: asyncio.Queue[bytes] = asyncio.Queue(maxsize=200)
        self.bytes_received = 0
        self._task: Optional[asyncio.Task] = None
        self._stopped = False

    async def start(self) -> None:
        if not self.pipe.connected and not await self.pipe.ensure_connected():
            raise RuntimeError(f"pipe socket unreachable: {self.pipe.socket_path}")
        self._task = asyncio.create_task(self._run())
        logger.info('pipe recorder started')

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        sock = self.pipe._sock
        assert sock is not None
        buf = bytearray()
        wire = bytearray()
        try:
            while not self._stopped:
                data = await loop.run_in_executor(None, sock.recv, WIRE_WINDOW_BYTES)
                if not data:
                    logger.info('pipe recorder')
                    break
                self.bytes_received += len(data)
                # SOCK_STREAM can split even a single s16 sample. Only
                # downsample whole 10 ms windows, never partial reads.
                wire.extend(data)
                if len(wire) < WIRE_WINDOW_BYTES:
                    continue
                buf.extend(self.input_audio.convert(bytes(wire[:WIRE_WINDOW_BYTES])))
                del wire[:WIRE_WINDOW_BYTES]
                while len(buf) >= self.chunk_bytes:
                    chunk = bytes(buf[:self.chunk_bytes])
                    del buf[:self.chunk_bytes]
                    try:
                        self.chunks.put_nowait(chunk)
                    except asyncio.QueueFull:
                        # Drop oldest to bound memory under stall conditions.
                        try:
                            self.chunks.get_nowait()
                            self.chunks.put_nowait(chunk)
                        except Exception:
                            pass
        except asyncio.CancelledError:
            raise
        except Exception:
            if not self._stopped:
                logger.error('pipe recorder failed')

    async def stop(self) -> None:
        self._stopped = True
        # Close the socket FIRST: shutdown() wakes any recv() blocked in an
        # executor thread, so the pump task can actually finish.
        self.pipe.close()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        logger.info('pipe recorder stopped')


# Playback

class SocketPlayback:
    """Writes TTS WAVs into the pipe at real-time pace; killable for barge-in.

    Drop-in replacement for :class:`audio_io.PlaybackQueue`: same
    ``play_wav()``/``interrupt()``/``interrupted_flag()``/``reset()``/
    ``playing``/``cleanup()`` surface.
    """

    def __init__(self, pipe: PipeConnection):
        self.pipe = pipe
        self._lock = asyncio.Lock()
        self._interrupted = False
        self._active = False
        self.played_files: list[str] = []

    @property
    def playing(self) -> bool:
        return self._active

    def interrupt(self) -> None:
        """Stop current playback at the next window boundary (barge-in)."""
        self._interrupted = True

    def interrupted_flag(self) -> bool:
        return self._interrupted

    def reset(self) -> None:
        self._interrupted = False

    async def play_wav(self, path: str, timeout: float = 120.0) -> bool:
        """Write one WAV file into the call at real-time pace.

        Returns False if interrupted.  Returns when the final window has been
        handed to the tunnel (up to ~80 ms of it may still be buffered there).
        """
        async with self._lock:
            if self._interrupted:
                return False
            self._active = True
            try:
                pcm, src_rate = _read_wav_s16(path)
                if pcm is None:
                    return False
                wire = _resample_s16(pcm, src_rate, WIRE_RATE)
                if not wire:
                    return False
                self.played_files.append(path)
                sock = self.pipe._sock
                if sock is None:
                    logger.error('pipe playback')
                    return False
                loop = asyncio.get_running_loop()
                window_s = WIRE_WINDOW_BYTES / (WIRE_RATE * 2)  # 10 ms
                deadline = time.monotonic()
                for off in range(0, len(wire), WIRE_WINDOW_BYTES):
                    if self._interrupted:
                        logger.info('pipe playback')
                        return False
                    window = wire[off:off + WIRE_WINDOW_BYTES]
                    try:
                        await loop.run_in_executor(None, sock.sendall, window)
                    except OSError as e:
                        logger.error('pipe playback')
                        return False
                    deadline += window_s
                    delay = deadline - time.monotonic()
                    if delay > 0:
                        await asyncio.sleep(delay)
                    else:
                        deadline = time.monotonic()  # fell behind; re-anchor
                return not self._interrupted
            finally:
                self._active = False

    async def cleanup(self) -> None:
        self.interrupt()
        await asyncio.sleep(0.2)
        for path in self.played_files:
            try:
                os.unlink(path)
            except OSError:
                pass
        self.played_files.clear()
