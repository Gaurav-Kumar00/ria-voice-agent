"""Audio plumbing: 24k->16k resampling, voice detection, and the stereo line recording."""
import wave

import numpy as np

RATE = 16000


class Resampler:
    """Streaming 24 kHz -> 16 kHz (up 2, low-pass, down 3). Keeps state so chunk edges don't click."""

    def __init__(self, taps=97):
        n = np.arange(taps) - (taps - 1) / 2
        cutoff = 7400 / 48000
        h = 2 * cutoff * np.sinc(2 * cutoff * n) * np.hamming(taps)
        self.h = h / h.sum() * 2
        self.taps = taps
        self.reset()

    def reset(self):
        self.buf = np.zeros(self.taps // 4, dtype=np.float64)
        self.phase = 0
        self.odd = b""

    def __call__(self, pcm: bytes) -> bytes:
        pcm = self.odd + pcm
        cut = len(pcm) - len(pcm) % 2
        self.odd, pcm = pcm[cut:], pcm[:cut]
        self.buf = np.concatenate([self.buf, np.frombuffer(pcm, "<i2").astype(np.float64)])
        up = np.zeros(len(self.buf) * 2)
        up[::2] = self.buf
        avail = len(up) - self.taps + 1
        if avail <= self.phase:
            return b""
        y = np.convolve(up, self.h, "valid")[self.phase::3]
        nxt = self.phase + 3 * len(y)
        drop = min(nxt // 2, len(self.buf))
        self.buf = self.buf[drop:]
        self.phase = nxt - 2 * drop
        return np.clip(np.round(y), -32768, 32767).astype("<i2").tobytes()

    def flush(self) -> bytes:
        tail = self(np.zeros(self.taps // 4 + 1, dtype="<i2").tobytes())
        self.reset()
        return tail


class Vad:
    """Energy voice detector with a moving noise floor. Works on 20 ms frames of 16 kHz audio."""
    FRAME = 320

    def __init__(self, start_ms=60, end_ms=500, min_rms=220.0, ratio=3.0):
        self.start_n, self.end_n = start_ms // 20, end_ms // 20
        self.min_rms, self.ratio = min_rms, ratio
        self.floor, self.loud, self.quiet = 80.0, 0, 0
        self.active = False
        self.speech_ms = 0      # voiced ms in the current utterance
        self.rest = b""

    def feed(self, pcm: bytes):
        """Yields 'start' / 'end' / 'speech' / 'silence' per 20 ms frame."""
        data = self.rest + pcm
        size = self.FRAME * 2
        for i in range(0, len(data) - size + 1, size):
            x = np.frombuffer(data[i:i + size], "<i2").astype(np.float32)
            rms = float(np.sqrt(np.mean(x * x)))
            voiced = rms > max(self.min_rms, self.floor * self.ratio)
            if not voiced:
                self.floor = 0.95 * self.floor + 0.05 * rms
            else:
                self.floor = min(self.floor * 1.002, 2000)   # slowly accept constant noise
            if voiced:
                self.loud, self.quiet = self.loud + 1, 0
            else:
                self.quiet += 1
                if self.quiet > 3:
                    self.loud = 0
            if not self.active and self.loud >= self.start_n:
                self.active, self.speech_ms = True, self.loud * 20
                yield "start"
            elif self.active:
                self.speech_ms += 20 if voiced else 0
                if self.quiet >= self.end_n:
                    self.active = False
                    yield "end"
                else:
                    yield "speech" if voiced else "silence"
            else:
                yield "silence"
        self.rest = data[len(data) - len(data) % size:]


class LineRecorder:
    """The call as heard on the line. Sample 0 is the moment the call connected.

    Caller audio is placed when it arrives. Ria's audio is placed when the caller hears it: we may
    send it faster than real time, so it queues behind what is still playing, and `clear` removes
    whatever had not been played yet.
    """

    def __init__(self):
        self.ch = [np.zeros(RATE * 60, dtype="<i2"), np.zeros(RATE * 60, dtype="<i2")]
        self.caller_pos = None
        self.play_end = 0       # sample at which Ria's queued audio finishes
        self.max_end = 0

    def _put(self, c, pos, x):
        end = pos + len(x)
        if end > len(self.ch[c]):
            grow = max(end, len(self.ch[c]) * 2) - len(self.ch[c])
            self.ch[c] = np.concatenate([self.ch[c], np.zeros(grow, dtype="<i2")])
        self.ch[c][pos:end] = x
        self.max_end = max(self.max_end, end)

    def caller(self, pcm, now):
        x = np.frombuffer(pcm, "<i2")
        arrived = max(0, now - len(x))
        if self.caller_pos is None or arrived - self.caller_pos > RATE // 4:
            self.caller_pos = arrived if self.caller_pos is None else max(self.caller_pos, arrived)
        self._put(0, self.caller_pos, x)
        self.caller_pos += len(x)

    def agent(self, pcm, now):
        """Returns (start, end) samples at which the caller hears this chunk."""
        x = np.frombuffer(pcm, "<i2")
        start = max(now, self.play_end)
        self._put(1, start, x)
        self.play_end = start + len(x)
        return start, self.play_end

    def clear(self, now):
        if self.play_end > now:
            self.ch[1][now:self.play_end] = 0
            self.play_end = now

    def save(self, path, end):
        data = np.zeros((end, 2), dtype="<i2")
        for c in (0, 1):
            n = min(end, len(self.ch[c]))
            data[:n, c] = self.ch[c][:n]
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(data.tobytes())
