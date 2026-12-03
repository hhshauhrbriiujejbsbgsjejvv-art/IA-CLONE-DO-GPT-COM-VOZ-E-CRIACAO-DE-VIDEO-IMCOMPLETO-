import json
import os
from pathlib import Path
import subprocess
import time
from collections.abc import Callable
from typing import Protocol
from urllib.parse import urlsplit
import urllib.error
import urllib.request

from .errors import EngineError


class LanguageModel(Protocol):
    @property
    def available(self) -> bool: ...

    def ensure_running(self) -> bool: ...

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        think: bool = False,
        json_mode: bool = False,
        max_tokens: int = 512,
        on_token: Callable[[str], None] | None = None,
    ) -> str: ...


class LocalModel:
    """Modelo local integrado; usa somente llama.cpp encontrado na pasta do projeto."""

    def __init__(self, endpoint: str | None = None, timeout: float = 120.0) -> None:
        self.endpoint = (endpoint if endpoint is not None else os.getenv("TIZIA_MODEL_URL", "")).strip()
        self.timeout = timeout
        self.process: subprocess.Popen[bytes] | None = None
        self.allow_bundled = endpoint is None and not os.getenv("TIZIA_MODEL_URL", "").strip()
        if endpoint is None and not self.endpoint:
            bundled_server = Path(__file__).resolve().parent / "runtime" / "llama-server.exe"
            bundled_model = Path(__file__).resolve().parent / "models" / "qwen2.5-0.5b-instruct-q4_k_m.gguf"
            if bundled_server.is_file() and bundled_model.is_file():
                self.endpoint = "http://127.0.0.1:8767/v1/chat/completions"
            self._start_bundled_model()
        if self.endpoint:
            parsed = urlsplit(self.endpoint)
            if (
                parsed.scheme != "http"
                or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
                or parsed.username is not None
                or parsed.password is not None
                or not parsed.path.startswith("/")
            ):
                raise ValueError(
                    "TIZIA_MODEL_URL deve apontar para um servidor HTTP local "
                    "(127.0.0.1, localhost ou ::1)."
                )

    def _start_bundled_model(self) -> None:
        project_root = Path(__file__).resolve().parent
        server = project_root / "runtime" / "llama-server.exe"
        if os.name != "nt":
            linux_server = project_root / "runtime" / "llama-server"
            if linux_server.is_file():
                server = linux_server
        model = project_root / "models" / "qwen2.5-0.5b-instruct-q4_k_m.gguf"
        if not server.is_file() or not model.is_file():
            return

        endpoint = "http://127.0.0.1:8767/v1/chat/completions"
        self.endpoint = endpoint
        if self._server_ready(endpoint):
            return

        try:
            self.process = subprocess.Popen(
                [
                    str(server),
                    "--host", "127.0.0.1",
                    "--port", "8767",
                    "--model", str(model),
                    "--ctx-size", "4096",
                    "--batch-size", "64",
                    "--threads", "2",
                ],
                cwd=str(server.parent),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
            )
        except (OSError, PermissionError):
            self.process = None
            return

        for _ in range(90):
            if self.process.poll() is not None:
                self.process = None
                return
            if self._server_ready(endpoint):
                self.endpoint = endpoint
                return
            time.sleep(0.5)

        self.process.terminate()
        self.process = None

    def _server_ready(self, endpoint: str) -> bool:
        health = endpoint.replace("/v1/chat/completions", "/health")
        try:
            with urllib.request.urlopen(
                urllib.request.Request(health, headers={"Accept": "application/json"}),
                timeout=0.8,
            ) as response:
                return response.status == 200
        except (urllib.error.URLError, TimeoutError, OSError):
            return False

    @property
    def available(self) -> bool:
        if self.endpoint:
            return True
        return False

    def ensure_running(self) -> bool:
        if not self.allow_bundled:
            return False
        if self._server_ready("http://127.0.0.1:8767/health"):
            self.endpoint = "http://127.0.0.1:8767/v1/chat/completions"
            return True
        if self.endpoint and self.endpoint.startswith("http://127.0.0.1:8767/"):
            self.endpoint = ""
        self._start_bundled_model()
        return self._server_ready("http://127.0.0.1:8767/health")

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        think: bool = False,
        json_mode: bool = False,
        max_tokens: int = 512,
        on_token: Callable[[str], None] | None = None,
    ) -> str:
        if not self.endpoint:
            raise EngineError("Nenhum modelo local foi configurado.")

        request_messages = list(messages)
        request_max_tokens = max_tokens
        retried_without_history = False
        while True:
            payload: dict[str, object] = {
                "messages": request_messages,
                "stream": on_token is not None,
                "temperature": 0.35 if think else 0.55,
                "max_tokens": request_max_tokens,
                "stop": ["<|im_end|>", "<|endoftext|>"],
            }
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            request = urllib.request.Request(
                self.endpoint,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    if on_token is not None:
                        return self._read_stream(response, on_token)
                    result = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as error:
                try:
                    details = json.loads(error.read(4_096).decode("utf-8"))
                except (UnicodeError, json.JSONDecodeError):
                    details = {}
                model_error = details.get("error", {})
                if not isinstance(model_error, dict):
                    model_error = {}
                error_code = model_error.get("code")
                error_type = model_error.get("type")

                if error_code == "exceed_context_size_error" or error_type == "exceed_context_size_error":
                    if not retried_without_history and len(request_messages) > 2:
                        request_messages = [request_messages[0], request_messages[-1]]
                        context_size = model_error.get("n_ctx")
                        if isinstance(context_size, int) and context_size > 256:
                            request_max_tokens = min(request_max_tokens, context_size - 128)
                        retried_without_history = True
                        continue
                    prompt_tokens = model_error.get("n_prompt_tokens")
                    context_size = model_error.get("n_ctx")
                    raise EngineError(
                        "O pedido ainda excede a memória disponível do modelo local"
                        + (
                            f" ({prompt_tokens} tokens para um limite de {context_size})."
                            if isinstance(prompt_tokens, int) and isinstance(context_size, int)
                            else "."
                        )
                        + " Tente encurtar a descrição ou iniciar uma nova conversa."
                    ) from error

                description = model_error.get("message")
                if not isinstance(description, str) or not description:
                    description = f"O modelo local retornou HTTP {error.code}."
                raise EngineError(description) from error
            except (urllib.error.URLError, TimeoutError) as error:
                raise EngineError("O servidor do modelo local não está respondendo.") from error
            except (UnicodeError, json.JSONDecodeError) as error:
                raise EngineError("A resposta do modelo local não pôde ser lida.") from error

        try:
            choice = result["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise EngineError("O servidor do modelo retornou um formato desconhecido.") from error
        if choice.get("finish_reason") in {"length", "max_tokens"}:
            raise EngineError(
                "A resposta atingiu o limite de geração e foi interrompida. "
                "Peça uma versão mais curta para receber o código completo."
            )
        if not isinstance(content, str) or not content.strip():
            raise EngineError("O modelo local retornou uma resposta vazia.")
        return content.strip()

    @staticmethod
    def _read_stream(response, on_token: Callable[[str], None]) -> str:
        content: list[str] = []
        finish_reason = None
        try:
            for raw_line in response:
                line = raw_line.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                event = json.loads(data)
                choice = event["choices"][0]
                delta = choice.get("delta", {}).get("content", "")
                if isinstance(delta, str) and delta:
                    content.append(delta)
                    on_token(delta)
                if choice.get("finish_reason") is not None:
                    finish_reason = choice["finish_reason"]
        except (UnicodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as error:
            raise EngineError("O fluxo do modelo local retornou um formato desconhecido.") from error

        if finish_reason in {"length", "max_tokens"}:
            raise EngineError(
                "A resposta atingiu o limite de geração e foi interrompida. "
                "Peça uma versão mais curta para receber o código completo."
            )
        answer = "".join(content).strip()
        if not answer:
            raise EngineError("O modelo local retornou uma resposta vazia.")
        return answer
