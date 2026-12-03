from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import re
from pathlib import Path
from urllib.parse import urlsplit
import urllib.error
import urllib.request

from .conversation import ConversationEngine
from .code_tools import analyze_code
from .errors import EngineError
from .image_tools import analyze_image_data, create_svg
from .video_studio import (
    VIDEO_OUTPUT_DIRECTORY,
    create_stock_video,
    search_stock_videos,
    video_provider_status,
)


MAX_BODY_BYTES = 16 * 1024 * 1024
MAX_ASR_AUDIO_BYTES = 8 * 1024 * 1024
MAX_TTS_TEXT_LENGTH = 50_000
MAX_TTS_AUDIO_BYTES = 64 * 1024 * 1024
ALLOWED_HOSTS = {"localhost", "127.0.0.1"}
LOGGER = logging.getLogger("tizia.api")


class TiziaRequestHandler(BaseHTTPRequestHandler):
    server_version = "TiziaLocal/0.1"

    def log_message(self, format_string: str, *args: object) -> None:
        LOGGER.info("%s - %s", self.address_string(), format_string % args)

    def _write_json(self, payload: dict[str, object], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        origin = self.headers.get("Origin", "")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        if self._is_allowed_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(body)

    def _write_video_file(self, path: Path) -> None:
        origin = self.headers.get("Origin", "")
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(path.stat().st_size))
        self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if self._is_allowed_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        with path.open("rb") as video:
            while chunk := video.read(1024 * 1024):
                self.wfile.write(chunk)

    def _write_bytes(self, body: bytes, content_type: str, status: int = 200) -> None:
        origin = self.headers.get("Origin", "")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        if self._is_allowed_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def _is_allowed_origin(origin: str) -> bool:
        if not origin:
            return False
        try:
            parsed = urlsplit(origin)
        except ValueError:
            return False
        return parsed.scheme == "http" and parsed.hostname in ALLOWED_HOSTS

    def do_OPTIONS(self) -> None:
        origin = self.headers.get("Origin", "")
        if not self._is_allowed_origin(origin):
            self._write_json({"error": "Origem não permitida."}, 403)
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def do_GET(self) -> None:
        route_path = urlsplit(self.path).path
        if route_path == "/api/video/providers":
            self._write_json({"providers": video_provider_status()})
            return
        video_match = re.fullmatch(r"/api/video/([a-f0-9]{32})", route_path)
        if video_match:
            video_path = VIDEO_OUTPUT_DIRECTORY / f"{video_match.group(1)}.mp4"
            if not video_path.is_file():
                self._write_json({"error": "O vídeo solicitado não existe."}, 404)
                return
            self._write_video_file(video_path)
            return
        if self.path == "/api/providers":
            model = self.server.engine.model
            list_providers = getattr(model, "list_providers", None)
            providers = list_providers() if callable(list_providers) else [{
                "id": "local",
                "label": "Modelo local",
                "model": "TIZIA_MODEL_URL",
                "configured": bool(model.available),
            }]
            self._write_json({"providers": providers})
            return
        if self.path != "/api/health":
            self._write_json({"error": "Rota não encontrada."}, 404)
            return
        model = self.server.engine.model
        model.ensure_running()
        model_configured = bool(model.available)
        self._write_json(
            {
                "status": "ok",
                "model_configured": model_configured,
                "search": "Wikipédia em português",
                "history": "somente navegador",
            }
        )

    def do_POST(self) -> None:
        if self.path not in {
            "/api/chat",
            "/api/chat/stream",
            "/api/research",
            "/api/image/analyze",
            "/api/image/create",
            "/api/code/analyze",
            "/api/voice/synthesize",
            "/api/voice/transcribe",
            "/api/video/search",
            "/api/video/create",
        }:
            self._write_json({"error": "Rota não encontrada."}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._write_json({"error": "Tamanho da solicitação inválido."}, 400)
            return
        if length < 1 or length > MAX_BODY_BYTES:
            self._write_json({"error": "A solicitação está vazia ou excede 16 MB."}, 413)
            return
        if self.path == "/api/voice/transcribe":
            if self.headers.get_content_type() != "audio/wav":
                self._write_json({"error": "Envie o áudio no formato WAV."}, 415)
                return
            if length > MAX_ASR_AUDIO_BYTES:
                self._write_json({"error": "O áudio excede o limite de 8 MB."}, 413)
                return
            audio = self.rfile.read(length)
            if len(audio) != length:
                self._write_json({"error": "O áudio enviado está incompleto."}, 400)
                return
            request = urllib.request.Request(
                "http://127.0.0.1:8768/transcribe",
                data=audio,
                headers={"Content-Type": "audio/wav"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=300) as asr_response:
                    result = json.loads(asr_response.read().decode("utf-8"))
                if not isinstance(result, dict) or not isinstance(result.get("text"), str):
                    raise ValueError("O serviço Sherpa-ONNX retornou uma resposta inválida.")
                self._write_json({"text": result["text"]})
            except urllib.error.HTTPError as error:
                try:
                    details = json.loads(error.read().decode("utf-8"))
                    message = details.get("error", "O reconhecimento de voz retornou um erro.")
                except (UnicodeError, json.JSONDecodeError):
                    message = "O reconhecimento de voz retornou um erro."
                self._write_json({"error": str(message)}, 503)
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                LOGGER.exception("O serviço local de reconhecimento não respondeu.")
                self._write_json(
                    {
                        "error": (
                            "O reconhecimento Sherpa-ONNX não está ativo. "
                            "Reinicie o motor e confira a instalação da voz."
                        )
                    },
                    503,
                )
            except (UnicodeError, json.JSONDecodeError, ValueError):
                LOGGER.exception("Resposta inválida do serviço Sherpa-ONNX.")
                self._write_json({"error": "O reconhecimento de voz retornou uma resposta inválida."}, 502)
            return
        if self.headers.get_content_type() != "application/json":
            self._write_json({"error": "Envie a solicitação com Content-Type application/json."}, 415)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError):
            self._write_json({"error": "O corpo precisa conter JSON UTF-8 válido."}, 400)
            return
        if not isinstance(payload, dict):
            self._write_json({"error": "O corpo JSON precisa ser um objeto."}, 400)
            return

        if self.path == "/api/video/search":
            query = payload.get("query")
            orientation = payload.get("orientation", "portrait")
            if not isinstance(query, str) or not isinstance(orientation, str):
                self._write_json({"error": "Informe uma busca e um formato de vídeo válidos."}, 400)
                return
            try:
                self._write_json(search_stock_videos(query, orientation=orientation))
            except EngineError as error:
                self._write_json({"error": str(error)}, 502)
            return
        if self.path == "/api/video/create":
            query = payload.get("prompt")
            orientation = payload.get("orientation", "portrait")
            duration_seconds = payload.get("duration_seconds", 60)
            if not isinstance(query, str) or not isinstance(orientation, str):
                self._write_json({"error": "Informe uma descrição e um formato de vídeo válidos."}, 400)
                return
            try:
                self._write_json(create_stock_video(
                    query,
                    duration_seconds=duration_seconds,
                    orientation=orientation,
                ))
            except EngineError as error:
                self._write_json({"error": str(error)}, 502)
            return

        if self.path == "/api/chat/stream":
            self._start_event_stream()
            try:
                self.server.engine.model.ensure_running()
                sent_tokens = False

                def send_token(token: str) -> None:
                    nonlocal sent_tokens
                    sent_tokens = True
                    self._write_event({"type": "token", "text": token})

                result = self.server.engine.respond(payload, on_token=send_token)
                if not sent_tokens and result.get("reply"):
                    self._write_event({"type": "token", "text": result["reply"]})
                self._write_event({"type": "complete", "response": result})
            except EngineError as error:
                self._write_event({"type": "error", "message": str(error)})
            except (KeyError, TypeError, ValueError):
                LOGGER.exception("Erro interno ao processar o fluxo da conversa.")
                self._write_event({
                    "type": "error",
                    "message": "Ocorreu um erro interno. Consulte o terminal do motor.",
                })
            return

        try:
            if self.path == "/api/voice/synthesize":
                text = payload.get("text")
                if not isinstance(text, str) or not text.strip():
                    raise EngineError("Informe o texto para a voz.")
                if len(text) > MAX_TTS_TEXT_LENGTH:
                    raise EngineError("O texto para voz excede o limite seguro de 50.000 caracteres.")
                request = urllib.request.Request(
                    "http://127.0.0.1:8768/synthesize",
                    data=json.dumps({"text": text.strip()}, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(request, timeout=3_600) as voice_response:
                        audio = voice_response.read(MAX_TTS_AUDIO_BYTES + 1)
                        if len(audio) > MAX_TTS_AUDIO_BYTES:
                            raise EngineError("O áudio gerado excedeu o limite permitido.")
                        self._write_bytes(audio, "audio/wav")
                except urllib.error.HTTPError as error:
                    try:
                        details = json.loads(error.read().decode("utf-8"))
                        message = details.get("error", "O serviço de voz retornou um erro.")
                    except (UnicodeError, json.JSONDecodeError):
                        message = "O serviço de voz retornou um erro."
                    raise EngineError(str(message)) from error
                except (urllib.error.URLError, TimeoutError, OSError) as error:
                    raise EngineError(
                        "A voz local da TÍZIA não está ativa. Execute "
                        "motor\\instalar-voz-tizia.bat e reinicie o motor."
                    ) from error
                return
            if self.path == "/api/image/analyze":
                data_url = payload.get("data_url")
                if not isinstance(data_url, str):
                    raise EngineError("Envie uma imagem.")
                self._write_json({
                    "intent": "image_analysis",
                    "reply": "Análise local concluída.",
                    "analysis": analyze_image_data(data_url),
                    "model": "Pillow local",
                })
                return
            if self.path == "/api/image/create":
                prompt = payload.get("prompt")
                if not isinstance(prompt, str):
                    raise EngineError("Descreva a imagem.")
                created = create_svg(prompt)
                self._write_json({
                    "intent": "image_generation",
                    "reply": "Criei uma composição vetorial offline a partir da sua descrição.",
                    "image": created,
                    "model": "gerador vetorial local",
                })
                return
            if self.path == "/api/code/analyze":
                code = payload.get("code")
                if not isinstance(code, str):
                    raise EngineError("Envie o código.")
                filename = payload.get("filename")
                analysis = analyze_code(code, filename if isinstance(filename, str) else "")
                self._write_json({
                    "intent": "code_analysis",
                    "reply": analysis["summary"],
                    "analysis": analysis,
                    "model": "analisador estático local",
                })
                return
            if self.path == "/api/research":
                query = payload.get("query")
                if not isinstance(query, str) or not query.strip():
                    raise EngineError("Escreva um assunto para pesquisar.")
                self._write_json(self.server.engine.search_preview(query.strip()))
                return
            model = self.server.engine.model
            model.ensure_running()
            result = self.server.engine.respond(payload)
        except EngineError as error:
            self._write_json({"error": str(error)}, 502)
            return
        except (KeyError, TypeError, ValueError) as error:
            LOGGER.exception("Erro interno ao processar a solicitação.")
            self._write_json({"error": "Ocorreu um erro interno. Consulte o terminal do motor."}, 500)
            return
        self._write_json(result)

    def _start_event_stream(self) -> None:
        origin = self.headers.get("Origin", "")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        if self._is_allowed_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()

    def _write_event(self, payload: dict[str, object]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.wfile.write(b"data: " + body + b"\n\n")
        self.wfile.flush()


class TiziaHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        engine: ConversationEngine | None = None,
    ) -> None:
        super().__init__(server_address, TiziaRequestHandler)
        self.engine = engine or ConversationEngine()


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    engine: ConversationEngine | None = None,
) -> TiziaHTTPServer:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("O motor só pode escutar no próprio computador.")
    return TiziaHTTPServer((host, port), engine)
