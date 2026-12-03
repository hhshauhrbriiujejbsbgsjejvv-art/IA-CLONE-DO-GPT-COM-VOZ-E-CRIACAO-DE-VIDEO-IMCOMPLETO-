from __future__ import annotations

from io import BytesIO
from pathlib import Path
from threading import Lock
import wave


MODEL_DIRECTORY = (
    Path(__file__).resolve().parent
    / "models"
    / "asr"
    / "qwen3-asr-0.6b-int8"
)
SAMPLE_RATE = 16_000
MAX_AUDIO_SECONDS = 120


class TiziaAsr:
    def __init__(self) -> None:
        self._recognizer = None
        self._lock = Lock()

    @property
    def available(self) -> bool:
        return all(
            path.is_file()
            for path in (
                MODEL_DIRECTORY / "conv_frontend.onnx",
                MODEL_DIRECTORY / "encoder.int8.onnx",
                MODEL_DIRECTORY / "decoder.int8.onnx",
                MODEL_DIRECTORY / "tokenizer" / "vocab.json",
                MODEL_DIRECTORY / "tokenizer" / "merges.txt",
                MODEL_DIRECTORY / "tokenizer" / "tokenizer_config.json",
            )
        )

    def _load_recognizer(self):
        if self._recognizer is not None:
            return self._recognizer
        if not self.available:
            raise FileNotFoundError(
                "O reconhecimento Sherpa-ONNX ainda não foi instalado. "
                "Execute motor\\instalar-voz-tizia.bat."
            )
        try:
            import sherpa_onnx
        except ImportError as error:
            raise RuntimeError(
                "A dependência sherpa-onnx está ausente. "
                "Execute motor\\instalar-voz-tizia.bat."
            ) from error

        self._recognizer = sherpa_onnx.OfflineRecognizer.from_qwen3_asr(
            conv_frontend=str(MODEL_DIRECTORY / "conv_frontend.onnx"),
            encoder=str(MODEL_DIRECTORY / "encoder.int8.onnx"),
            decoder=str(MODEL_DIRECTORY / "decoder.int8.onnx"),
            tokenizer=str(MODEL_DIRECTORY / "tokenizer"),
            num_threads=2,
            sample_rate=SAMPLE_RATE,
            max_new_tokens=128,
        )
        return self._recognizer

    def transcribe_wav(self, audio_data: bytes) -> str:
        import numpy

        try:
            with wave.open(BytesIO(audio_data), "rb") as wav_file:
                if (
                    wav_file.getnchannels() != 1
                    or wav_file.getsampwidth() != 2
                    or wav_file.getframerate() != SAMPLE_RATE
                    or wav_file.getcomptype() != "NONE"
                ):
                    raise ValueError(
                        "O áudio precisa ser WAV PCM mono de 16 kHz."
                    )
                frame_count = wav_file.getnframes()
                if frame_count < 1:
                    raise ValueError("O áudio não contém fala.")
                if frame_count > SAMPLE_RATE * MAX_AUDIO_SECONDS:
                    raise ValueError("O áudio excede o limite de 120 segundos.")
                samples = numpy.frombuffer(
                    wav_file.readframes(frame_count),
                    dtype="<i2",
                ).astype(numpy.float32) / 32768.0
        except (wave.Error, EOFError) as error:
            raise ValueError("O áudio enviado não é um arquivo WAV válido.") from error

        with self._lock:
            recognizer = self._load_recognizer()
            stream = recognizer.create_stream()
            stream.accept_waveform(SAMPLE_RATE, samples)
            recognizer.decode_stream(stream)
            return stream.result.text.strip()
