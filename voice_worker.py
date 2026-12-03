from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging

from .asr import TiziaAsr
from .voice import TiziaVoice


LOGGER = logging.getLogger("tizia.voice")
MAX_TEXT_LENGTH = 50_000
MAX_REQUEST_BYTES = 256 * 1024
MAX_ASR_AUDIO_BYTES = 8 * 1024 * 1024
VOICE = TiziaVoice()
ASR = TiziaAsr()


class VoiceRequestHandler(BaseHTTPRequestHandler):
    server_version = "TiziaVoiceLocal/1.0"

    def log_message(self, format_string: str, *args: object) -> None:
        LOGGER.info("%s - %s", self.address_string(), format_string % args)

    def _write_json(self, payload: dict[str, str], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path != "/health":
            self._write_json({"error": "Rota não encontrada."}, 404)
            return
        self._write_json(
            {
                "status": "ok",
                "voice": "TÍZIA feminina pt-BR",
                "asr_available": ASR.available,
            }
        )

    def do_POST(self) -> None:
        if self.path not in {"/synthesize", "/transcribe"}:
            self._write_json({"error": "Rota não encontrada."}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._write_json({"error": "Tamanho da solicitação inválido."}, 400)
            return
        if self.path == "/transcribe":
            if length < 1 or length > MAX_ASR_AUDIO_BYTES:
                self._write_json({"error": "O áudio está vazio ou excede o limite de 8 MB."}, 413)
                return
            if self.headers.get_content_type() != "audio/wav":
                self._write_json({"error": "Envie o áudio no formato WAV."}, 415)
                return
            audio = self.rfile.read(length)
            if len(audio) != length:
                self._write_json({"error": "O áudio enviado está incompleto."}, 400)
                return
            try:
                text = ASR.transcribe_wav(audio)
            except FileNotFoundError as error:
                self._write_json({"error": str(error)}, 503)
                return
            except RuntimeError as error:
                LOGGER.exception("O reconhecimento Sherpa-ONNX não iniciou.")
                self._write_json({"error": str(error)}, 503)
                return
            except (OSError, ValueError) as error:
                self._write_json({"error": str(error)}, 400)
                return
            self._write_json({"text": text})
            return

        if length < 1 or length > MAX_REQUEST_BYTES:
            self._write_json({"error": "A solicitação está vazia ou excede o limite."}, 413)
            return
        if self.headers.get_content_type() != "application/json":
            self._write_json({"error": "Envie JSON com Content-Type application/json."}, 415)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError):
            self._write_json({"error": "O corpo precisa conter JSON UTF-8 válido."}, 400)
            return
        if not isinstance(payload, dict):
            self._write_json({"error": "O corpo JSON precisa ser um objeto."}, 400)
            return
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            self._write_json({"error": "Informe o texto para a voz."}, 400)
            return
        if len(text) > MAX_TEXT_LENGTH:
            self._write_json({"error": "O texto para voz excede o limite seguro de 50.000 caracteres."}, 413)
            return
        try:
            audio = VOICE.synthesize(text.strip())
        except (OSError, RuntimeError, ValueError):
            LOGGER.exception("Falha ao sintetizar voz.")
            self._write_json({"error": "Não foi possível gerar o áudio da TÍZIA."}, 500)
            return

        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = ThreadingHTTPServer(("127.0.0.1", 8768), VoiceRequestHandler)
    server.daemon_threads = True
    print("Voz local da TÍZIA disponível em 127.0.0.1:8768.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando a voz local da TÍZIA.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
