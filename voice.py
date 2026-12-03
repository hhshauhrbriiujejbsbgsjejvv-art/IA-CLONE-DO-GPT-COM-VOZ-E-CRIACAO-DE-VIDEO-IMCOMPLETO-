from __future__ import annotations

from io import BytesIO
from pathlib import Path
from threading import Lock
import wave

import numpy
from kokoro_onnx import Kokoro


MODEL_DIRECTORY = Path(__file__).resolve().parent / "models" / "voice"
MODEL_PATH = MODEL_DIRECTORY / "kokoro-v1.0.int8.onnx"
VOICES_PATH = MODEL_DIRECTORY / "voices-v1.0.bin"
VOICE_NAME = "pf_dora"
SPEECH_SPEED = 1.4


class TiziaVoice:
    def __init__(self) -> None:
        if not MODEL_PATH.is_file() or not VOICES_PATH.is_file():
            raise FileNotFoundError(
                "Modelo local de voz ausente. Execute motor\\instalar-voz-tizia.bat."
            )
        self._kokoro = Kokoro(str(MODEL_PATH), str(VOICES_PATH))
        self._lock = Lock()

    def synthesize(self, text: str) -> bytes:
        with self._lock:
            samples, sample_rate = self._kokoro.create(
                text,
                voice=VOICE_NAME,
                speed=SPEECH_SPEED,
                lang="pt-br",
            )
        pcm = numpy.clip(numpy.asarray(samples, dtype=numpy.float32), -1.0, 1.0)
        pcm_bytes = (pcm * 32767).astype("<i2").tobytes()

        audio = BytesIO()
        with wave.open(audio, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            wav_file.writeframes(pcm_bytes)
        return audio.getvalue()
