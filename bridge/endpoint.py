"""Adaptive endpointing from the call bridge. Feed 40 ms mono signed PCM16 frames."""
from collections import deque
import re

FRAME_MS = 40


class Vad:
    @staticmethod
    def rms(chunk: bytes) -> float:
        if len(chunk) < 2:
            return 0.0
        import array
        samples = array.array("h")
        samples.frombytes(chunk[:len(chunk) - (len(chunk) % 2)])
        if not samples:
            return 0.0
        n = len(samples)
        mean = sum(samples) / n
        var = sum((s - mean) ** 2 for s in samples) / n
        return var ** 0.5


class Endpoint:
    """Accept framed mono s16. Return (voiced_now, completed_utterance)."""

    def __init__(self, speech):
        self.floor = 70.0
        self.threshold = float(speech.get("vad_rms_threshold", 180))
        self.alpha = float(speech.get("noise_floor_alpha", 0.035))
        self.lead = deque(maxlen=max(3, int(speech.get("lead_ms", 280)) // FRAME_MS))
        self.tail = int(speech.get("tail_ms", 200)) // FRAME_MS
        self.minimum = int(speech.get("min_speech_ms", 160))
        self.silence = int(speech.get("endpoint_silence_ms", 920))
        self.limit = float(speech.get("max_utterance_s", 60)) * 1000
        self._reset()

    def _reset(self):
        self.lead.clear()
        self.frames = []
        self.run = self.voiced = self.quiet = 0

    def preview(self):
        """One local decode opportunity per pause, once the tail is complete."""
        if (self.quiet != max(6, self.tail) or self.voiced * FRAME_MS < self.minimum
                or len(self.frames) * FRAME_MS > 8000):
            return None
        return self._clip()

    def _clip(self):
        cut = len(self.frames) - max(0, self.quiet - self.tail)
        return b"".join(self.frames[:cut])

    def finish_question(self, candidate, text):
        """Short, closed questions may finish after 640 ms of actual quiet.

        Keep the full window for commands, incomplete clauses and all
        uncertain or stale previews. Recheck the exact captured bytes.
        """
        if (self.quiet * FRAME_MS < 640 or not text or not text.endswith("?")
                or len(candidate) > 80000 or candidate != self._clip()):
            return None
        words = re.findall(r"[a-z0-9']+", text.lower())
        if not 4 <= len(words) <= 12:
            return None
        if words[0] not in {"what", "what's", "when", "where", "who", "how", "why"}:
            if words[:3] != ["can", "you", "hear"]:
                return None
        if words[-1] in {"a", "the", "and", "or", "to", "if", "in", "is", "are", "of",
                          "for", "on", "with", "that", "about", "my", "your", "at"}:
            return None
        self._reset()
        return candidate

    def feed(self, frame):
        level = Vad.rms(frame)
        if not self.frames:
            self.lead.append(frame)
            if level < max(self.threshold, self.floor * 2.8):
                self.run = 0
                self.floor += (level - self.floor) * self.alpha
                return False, None
            self.run += 1
            if self.run == 3:
                self.frames = list(self.lead)
                self.voiced = self.run
            return True, None

        # Preserve everything between words, including unvoiced consonants.
        self.frames.append(frame)
        speaking = level >= max(self.threshold * 125 / 180, self.floor * 1.9)
        if speaking:
            self.voiced += 1
            self.quiet = 0
        else:
            self.quiet += 1
        if self.quiet * FRAME_MS < self.silence and len(self.frames) * FRAME_MS < self.limit:
            return speaking, None
        pcm = None
        if self.voiced * FRAME_MS >= self.minimum:
            pcm = self._clip()
        self._reset()
        return speaking, pcm


def spoken_reply(text):
    """Give isolated numbers a pronounceable context without altering history."""
    digits = "zero one two three four five six seven eight nine".split()
    word = text.strip().lower().rstrip(".!")
    if word in digits:
        return f"It's {word}."
    match = re.fullmatch(r"(0|[1-9][0-9]{0,2})[.!]?", text.strip())
    if not match:
        return text
    number = match.group(1)
    if len(number) == 1:
        return f"It's {digits[int(number)]}."
    return f"The answer is {number}."
