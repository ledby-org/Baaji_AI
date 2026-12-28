"""Speech for Baaji: audio -> text (`make_asr`) and text -> audio (`make_tts`). Everything runs locally.

`cfg["provider"]` picks a class from the ASR / TTS registries at the bottom of the file;
to add a provider, write a class with `transcribe` or `speak` and register it there.
Models load on first use.
"""
import re
import subprocess
import tempfile
import threading
import unicodedata
from functools import cached_property
from typing import NamedTuple

import numpy as np

SAMPLE_RATE = 16_000
# Real recordings only: ffmpeg also opens playlists, which can point at other files on this computer.
AUDIO_FORMATS = "matroska,webm,mov,mp4,m4a,ogg,wav,mp3,aac,flac,caf,aiff"
_model_lock = threading.Lock()  # Metal crashes if two threads run models at once


class Transcript(NamedTuple):
    text: str
    language: str | None  # the language passed in, else the detected one (None if there was no speech)
    seconds: float  # duration of the audio


# ---------------------------------------------------------------- audio helpers

def decode_audio(audio: bytes) -> np.ndarray:
    """Any container ffmpeg reads -> 16 kHz mono float32."""
    with tempfile.NamedTemporaryFile() as f:  # a file, not a pipe: m4a needs seeking
        f.write(audio)
        f.flush()
        out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-format_whitelist", AUDIO_FORMATS, "-i", f.name,
                              "-f", "f32le", "-ac", "1", "-ar", str(SAMPLE_RATE), "-"], capture_output=True)
    if out.returncode:
        raise ValueError(f"Could not decode audio: {out.stderr.decode(errors='replace').strip()[-200:]}")
    return np.frombuffer(out.stdout, dtype=np.float32)


def is_silent(samples: np.ndarray, threshold_db: float) -> bool:
    """True if even the loudest 5% of 30 ms frames stay below `threshold_db` (dBFS)."""
    frame = SAMPLE_RATE * 30 // 1000
    if len(samples) < frame:
        return True
    frames = samples[: len(samples) // frame * frame].reshape(-1, frame)
    loud = np.percentile(np.sqrt((frames ** 2).mean(axis=1)), 95)
    return 20 * np.log10(loud + 1e-10) < threshold_db


def split_at_pauses(samples: np.ndarray, longest: int = 30, search: int = 10) -> list[np.ndarray]:
    """Pieces of at most `longest` seconds (Whisper's window), cut at the quietest 0.3 s of the last `search` seconds."""
    longest, search, frame = longest * SAMPLE_RATE, search * SAMPLE_RATE, SAMPLE_RATE * 3 // 10
    pieces = []
    while len(samples) > longest:
        tail = samples[longest - search:longest]
        energy = (tail[: len(tail) // frame * frame].reshape(-1, frame) ** 2).mean(axis=1)
        cut = longest - search + int((energy.argmin() + 0.5) * frame)
        pieces.append(samples[:cut])
        samples = samples[cut:]
    return pieces + [samples]


# ---------------------------------------------------------------- speech to text

class WhisperASR:
    """cfg: model, device, dtype, `languages` (app language -> Whisper languages it may choose from),
    silence_db (quieter audio is treated as blank) and no_speech (1.0 = off).
    With whisper-large-v3, no_speech 0.1 also returns "" for steady noise, but it can drop a one-word answer.
    whisper-large-v3-turbo reports about 0 for noise and speech alike, so there it has no effect."""

    def __init__(self, cfg: dict):
        self.model_id = cfg.get("model", "openai/whisper-large-v3")
        self.device = cfg.get("device", "mps")
        self.dtype = cfg.get("dtype", "float16")
        # hinglish: "hi" keeps English words in Roman script; "en" translates or drops the Hindi ones
        self.languages = cfg.get("languages", {"en": ["en"], "hi": ["hi"], "ur": ["ur"], "hinglish": ["hi"]})
        self.silence_db = cfg.get("silence_db", -50)
        self.no_speech = cfg.get("no_speech", 1.0)

    @cached_property
    def _loaded(self):
        import torch
        from transformers import AutoProcessor, WhisperForConditionalGeneration
        model = WhisperForConditionalGeneration.from_pretrained(self.model_id, dtype=getattr(torch, self.dtype))
        return AutoProcessor.from_pretrained(self.model_id), model.to(self.device).eval()

    def _features(self, samples: np.ndarray):
        processor, model = self._loaded
        features = processor(samples, sampling_rate=SAMPLE_RATE, return_tensors="pt", padding="max_length", truncation=False)
        return features.input_features.to(self.device, model.dtype)

    def _listen(self, samples: np.ndarray) -> tuple[dict, float]:
        """Up to 30 s of audio -> ({language: probability}, probability that nobody is speaking)."""
        import torch
        model = self._loaded[1]
        config = model.generation_config
        start = torch.tensor([[config.decoder_start_token_id]], device=self.device)
        with torch.no_grad():
            logits = model(input_features=self._features(samples), decoder_input_ids=start).logits[0, -1]
        first = logits.float().softmax(-1).tolist()
        no_speech_token = config.no_timestamps_token_id - 1
        return {token.strip("<|>"): first[i] for token, i in config.lang_to_id.items()}, first[no_speech_token]

    def transcribe(self, audio: bytes, language: str | None = None) -> Transcript:
        samples = decode_audio(audio) if audio else np.zeros(0, dtype=np.float32)
        seconds = len(samples) / SAMPLE_RATE
        pieces = [piece for piece in split_at_pauses(samples) if not is_silent(piece, self.silence_db)]
        choices = self.languages[language] if language else sorted({c for g in self.languages.values() for c in g})
        with _model_lock:
            if pieces and (len(choices) > 1 or self.no_speech < 1):  # costs about 1 s per 30 s of audio
                heard = [(piece, *self._listen(piece)) for piece in pieces]
                heard = [h for h in heard if h[2] <= self.no_speech]
                pieces = [piece for piece, _, _ in heard]
                # one language for the whole recording: judged per piece, a mixed clip flips script midway
                choices = [max(choices, key=lambda code: sum(odds[code] for _, odds, _ in heard))]
            if not pieces:
                return Transcript("", language, seconds)
            processor, model = self._loaded
            tokens = model.generate(
                self._features(np.concatenate(pieces)), language=choices[0], task="transcribe",
                return_timestamps=True,  # lets Whisper step through audio over 30 s; also gives better text
                condition_on_prev_tokens=False,  # carrying text forward is what makes Whisper loop
                # retry at a higher temperature only if the text is repetitive or low-confidence
                temperature=(0.0, 0.2, 0.4), compression_ratio_threshold=2.4, logprob_threshold=-1.0,
                no_speech_threshold=0.6)
        text = processor.batch_decode(tokens, skip_special_tokens=True, clean_up_tokenization_spaces=False)[0]
        return Transcript(text.strip() if re.search(r"\w", text) else "", language or choices[0], seconds)


# ---------------------------------------------------------------- text to speech

def speakable(text: str) -> str:
    """Drop what a voice should not read out: emoji, markdown marks and `say`'s [[commands]]. "" if no words remain."""
    text = re.sub(r"\[\[.*?\]\]|[*#`_~]", " ", text)
    text = "".join(c for c in text if unicodedata.category(c) != "So").strip()
    return text if re.search(r"\w", text) else ""


class MacSayTTS:
    """macOS `say`. cfg: voices (language -> voice name), say_as (words it misreads -> how to spell them for the voice).
    The Indian voices are silent on Urdu script and mispronounce Roman Hindi: pass the Hindi version instead."""

    def __init__(self, cfg: dict):
        self.voices, self.say_as = cfg["voices"], cfg.get("say_as", {})

    def speak(self, text: str, language: str) -> tuple[bytes, str]:
        if language not in self.voices:
            raise ValueError(f"No voice for {language!r}; configured: {', '.join(self.voices)}")
        for word, spelled in self.say_as.items():
            text = text.replace(word, spelled)
        with tempfile.NamedTemporaryFile(suffix=".wav") as f:
            subprocess.run(["say", "-v", self.voices[language], "-f", "-", "-o", f.name,
                            "--file-format=WAVE", "--data-format=LEI16@22050"], input=speakable(text).encode(), check=True)
            return f.read(), "audio/wav"


# ---------------------------------------------------------------- registries

ASR = {"whisper": WhisperASR}
TTS = {"macos_say": MacSayTTS}


def make_asr(cfg: dict):
    return ASR[cfg["provider"]](cfg)


def make_tts(cfg: dict):
    return TTS[cfg["provider"]](cfg)
