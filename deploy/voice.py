"""Baaji's voice without a Mac: Kokoro, a small open model (Apache 2.0) that runs on the CPU. Sound is sent as MP3."""
import subprocess
from pathlib import Path

from baaji.speech import speakable

FILES = Path("/opt/kokoro")
VOICES = {"en": ("af_heart", "en-us"), "hi": ("hf_alpha", "hi")}   # American English and Hindi, both women


class KokoroTTS:
    """cfg: say_as, as for the Mac voice. Hinglish and Urdu arrive here as Hindi (see baaji/voice.py)."""

    def __init__(self, cfg):
        from kokoro_onnx import Kokoro
        self.say_as = cfg.get("say_as", {})
        self.model = Kokoro(str(FILES / "kokoro-v1.0.onnx"), str(FILES / "voices-v1.0.bin"))

    def speak(self, text, language):
        for word, spelled in self.say_as.items():
            text = text.replace(word, spelled)
        voice, accent = VOICES["en" if language == "en" else "hi"]
        samples, rate = self.model.create(speakable(text) or ".", voice=voice, lang=accent)
        sound = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-", "-b:a", "64k", "-f", "mp3", "-"],
                               input=samples.astype("float32").tobytes(), capture_output=True, check=True)
        return sound.stdout, "audio/mpeg"
