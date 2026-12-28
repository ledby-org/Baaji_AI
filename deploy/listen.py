"""Whisper large-v3 without a GPU: the same model as on the Mac, in CTranslate2, 8-bit.

Measured on Modal in India on a 5-second clip: 3 to 8 s here. PyTorch took 17 s to over a minute on the same machines.
More than 8 threads made it slower.
"""
from functools import cached_property

import numpy as np

from baaji.speech import SAMPLE_RATE, Transcript, WhisperASR, _model_lock, decode_audio, is_silent, split_at_pauses

MODEL, THREADS = "Systran/faster-whisper-large-v3", 8


class WhisperOnCPU(WhisperASR):
    @cached_property
    def _loaded(self):
        from faster_whisper import WhisperModel
        return WhisperModel(MODEL, device="cpu", compute_type="int8", cpu_threads=THREADS)

    def transcribe(self, audio, language=None):
        samples = decode_audio(audio) if audio else np.zeros(0, dtype=np.float32)
        seconds = len(samples) / SAMPLE_RATE
        pieces = [piece for piece in split_at_pauses(samples) if not is_silent(piece, self.silence_db)]
        if not pieces:
            return Transcript("", language, seconds)
        choices = self.languages[language] if language else sorted({c for g in self.languages.values() for c in g})
        speech = np.concatenate(pieces)
        with _model_lock:
            if len(choices) > 1:   # judged on the first 30 s, only among Baaji's languages
                odds = dict(self._loaded.detect_language(speech)[2])
                choices = [max(choices, key=lambda code: odds.get(code, 0))]
            segments, _ = self._loaded.transcribe(speech, language=choices[0], beam_size=1, condition_on_previous_text=False,
                                                  temperature=(0.0, 0.2, 0.4))
            text = "".join(segment.text for segment in segments).strip()
        return Transcript(text if any(c.isalnum() for c in text) else "", language or choices[0], seconds)
