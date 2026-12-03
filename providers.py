import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, NoReturn

from .errors import EngineError
from .model import LocalModel


REMOTE_PROVIDERS = {
    "openai": {
        "label": "OpenAI",
        "key_env": "TIZIA_OPENAI_API_KEY",
        "model_env": "TIZIA_OPENAI_MODEL",
        "default_model": "gpt-6.2-sol",
        "endpoint": "https://api.openai.com/v1/responses",
    },
    "anthropic": {
        "label": "Claude",
        "key_env": "TIZIA_ANTHROPIC_API_KEY",
        "model_env": "TIZIA_ANTHROPIC_MODEL",
        "default_model": "claude-sonnet-5-5",
        "endpoint": "https://api.anthropic.com/v1/messages",
    },
    "gemini": {
        "label": "Gemini",
        "key_env": "TIZIA_GEMINI_API_KEY",
        "model_env": "TIZIA_GEMINI_MODEL",
        "default_model": "gemini-4-hydrogen",
        "endpoint": "https://generativelanguage.googleapis.com/v1beta/models",
    },
}


class MultiProviderModel:
    def __init__(
        self,
        local_model: LocalModel | None = None,
        timeout: float = 180.0,
    ) -> None:
        self.local_model = local_model or LocalModel()
        self.timeout = timeout

    @property
    def available(self) -> bool:
        return self.local_model.available or any(
            os.getenv(config["key_env"], "").strip()
            for config in REMOTE_PROVIDERS.values()
        )

    def ensure_running(self) -> bool:
        return self.local_model.ensure_running()

    def list_providers(self) -> list[dict[str, object]]:
        automatic_provider = self._automatic_provider()
        providers: list[dict[str, object]] = [{
            "id": "local",
            "label": "Modelo local",
            "model": "llama.cpp / TIZIA_MODEL_URL",
            "configured": self.local_model.available,
            "automatic": automatic_provider == "local",
        }]
        for provider_id, config in REMOTE_PROVIDERS.items():
            providers.append({
                "id": provider_id,
                "label": config["label"],
                "model": os.getenv(config["model_env"], "").strip() or config["default_model"],
                "configured": bool(os.getenv(config["key_env"], "").strip()),
                "automatic": automatic_provider == provider_id,
            })
        providers.append({
            "id": "codex",
            "label": "Codex",
            "model": "Integração oficial via SDK ainda não configurada",
            "configured": False,
            "automatic": False,
        })
        return providers

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        think: bool = False,
        json_mode: bool = False,
        max_tokens: int = 512,
        on_token: Callable[[str], None] | None = None,
    ) -> str:
        return self.complete_with_provider(
            messages,
            provider="auto",
            think=think,
            json_mode=json_mode,
            max_tokens=max_tokens,
            on_token=on_token,
        )

    def complete_with_provider(
        self,
        messages: list[dict[str, str]],
        *,
        provider: str,
        think: bool = False,
        json_mode: bool = False,
        max_tokens: int = 512,
        on_token: Callable[[str], None] | None = None,
    ) -> str:
        selected = self._resolve_provider(provider)
        if selected == "local":
            return self.local_model.complete(
                messages,
                think=think,
                json_mode=json_mode,
                max_tokens=max_tokens,
                on_token=on_token,
            )
        return self._complete_remote(
            selected,
            messages,
            max_tokens=max_tokens,
            on_token=on_token,
        )

    def _resolve_provider(self, requested: str) -> str:
        if requested == "auto":
            selected = self._automatic_provider()
            if selected:
                return selected
            raise EngineError(
                "O modo Automático não encontrou um modelo local nem um provedor "
                "conectado. Configure um modelo ou uma chave de API."
            )
        if requested == "local":
            if not self.local_model.available:
                raise EngineError("O modelo local não está configurado.")
            return requested
        if requested == "codex":
            raise EngineError(
                "Codex ainda não está conectado. A integração exige configurar "
                "o SDK oficial e sua autenticação própria."
            )
        config = REMOTE_PROVIDERS.get(requested)
        if config is None:
            raise EngineError("O provedor solicitado não é compatível.")
        if not os.getenv(config["key_env"], "").strip():
            raise EngineError(
                f"{config['label']} não está conectado. Configure a variável "
                f"{config['key_env']} no ambiente do motor."
            )
        return requested

    def _automatic_provider(self) -> str | None:
        configured_default = os.getenv("TIZIA_DEFAULT_PROVIDER", "").strip().lower()
        if configured_default == "local" and self.local_model.available:
            return "local"
        if configured_default in REMOTE_PROVIDERS:
            config = REMOTE_PROVIDERS[configured_default]
            if os.getenv(config["key_env"], "").strip():
                return configured_default
        if self.local_model.available:
            return "local"
        return next(
            (
                provider_id
                for provider_id, config in REMOTE_PROVIDERS.items()
                if os.getenv(config["key_env"], "").strip()
            ),
            None,
        )

    def _complete_remote(
        self,
        provider: str,
        messages: list[dict[str, str]],
        *,
        max_tokens: int,
        on_token: Callable[[str], None] | None,
    ) -> str:
        config = REMOTE_PROVIDERS[provider]
        api_key = os.getenv(config["key_env"], "").strip()
        model = os.getenv(config["model_env"], config["default_model"]).strip()
        if not re.fullmatch(r"[A-Za-z0-9._:-]+", model):
            raise EngineError(f"O identificador de modelo de {config['label']} é inválido.")

        payload, url, headers = self._build_request(
            provider,
            config,
            api_key,
            model,
            messages,
            max_tokens,
            on_token is not None,
        )
        if provider == "openai":
            headers["Authorization"] = f"Bearer {api_key}"
        request = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                if on_token is not None:
                    return self._read_remote_stream(provider, response, on_token)
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            self._raise_provider_http_error(provider, api_key, error)
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise EngineError(
                f"{REMOTE_PROVIDERS[provider]['label']} está indisponível. "
                "Nenhum outro provedor foi acionado."
            ) from error
        except (UnicodeError, json.JSONDecodeError) as error:
            raise EngineError(
                f"A resposta de {REMOTE_PROVIDERS[provider]['label']} não pôde ser lida."
            ) from error
        return self._extract_remote_text(provider, result)

    @staticmethod
    def _build_request(
        provider: str,
        config: dict[str, str],
        api_key: str,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int,
        stream: bool,
    ) -> tuple[dict[str, object], str, dict[str, str]]:
        if provider == "openai":
            payload: dict[str, object] = {
                "model": model,
                "input": messages,
                "max_output_tokens": max_tokens,
                "stream": stream,
                "store": False,
            }
            return payload, config["endpoint"], {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream" if stream else "application/json",
            }

        if provider == "anthropic":
            system = "\n\n".join(
                message["content"]
                for message in messages
                if message.get("role") in {"system", "developer"}
            )
            conversation = [
                {
                    "role": "assistant" if item.get("role") == "assistant" else "user",
                    "content": item.get("content", ""),
                }
                for item in messages
                if item.get("role") not in {"system", "developer"}
            ]
            payload = {
                "model": model,
                "max_tokens": max_tokens,
                "messages": conversation,
                "stream": stream,
            }
            if system:
                payload["system"] = system
            return payload, config["endpoint"], {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
                "Accept": "text/event-stream" if stream else "application/json",
            }

        system = "\n\n".join(
            message["content"]
            for message in messages
            if message.get("role") in {"system", "developer"}
        )
        contents = [
            {
                "role": "model" if item.get("role") == "assistant" else "user",
                "parts": [{"text": item.get("content", "")}],
            }
            for item in messages
            if item.get("role") not in {"system", "developer"}
        ]
        payload = {
            "contents": contents,
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        endpoint = f"{config['endpoint']}/{model}:"
        endpoint += "streamGenerateContent?alt=sse" if stream else "generateContent"
        return payload, endpoint, {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if stream else "application/json",
        }

    @staticmethod
    def _extract_remote_text(provider: str, result: Any) -> str:
        try:
            if provider == "openai":
                if result.get("status") == "incomplete":
                    details = result.get("incomplete_details", {})
                    if details.get("reason") == "max_output_tokens":
                        raise EngineError(
                            f"{REMOTE_PROVIDERS[provider]['label']} encerrou a resposta no limite de tokens."
                        )
                content = result.get("output_text", "")
                if not content:
                    content = "".join(
                        part.get("text", "")
                        for item in result["output"]
                        if item.get("type") == "message"
                        for part in item.get("content", [])
                        if part.get("type") == "output_text"
                    )
            elif provider == "anthropic":
                if result.get("stop_reason") == "max_tokens":
                    raise EngineError(f"{REMOTE_PROVIDERS[provider]['label']} encerrou a resposta no limite de tokens.")
                content = "".join(
                    item.get("text", "")
                    for item in result["content"]
                    if isinstance(item, dict) and item.get("type") == "text"
                )
            else:
                candidate = result["candidates"][0]
                if candidate.get("finishReason") == "MAX_TOKENS":
                    raise EngineError(f"{REMOTE_PROVIDERS[provider]['label']} encerrou a resposta no limite de tokens.")
                content = "".join(
                    part.get("text", "")
                    for part in candidate["content"]["parts"]
                    if isinstance(part, dict)
                )
        except EngineError:
            raise
        except (KeyError, IndexError, TypeError) as error:
            raise EngineError(
                f"{REMOTE_PROVIDERS[provider]['label']} retornou uma resposta vazia ou incompatível."
            ) from error
        if not isinstance(content, str) or not content.strip():
            raise EngineError(f"{REMOTE_PROVIDERS[provider]['label']} retornou uma resposta vazia.")
        return content.strip()

    def _read_remote_stream(
        self,
        provider: str,
        response,
        on_token: Callable[[str], None],
    ) -> str:
        content: list[str] = []
        finish_reason = ""
        try:
            for raw_data in self._event_stream_data(response):
                if raw_data == "[DONE]":
                    continue
                event = json.loads(raw_data)
                delta = ""
                if provider == "openai":
                    event_type = event.get("type")
                    if event_type == "response.output_text.delta":
                        delta = event.get("delta", "")
                    elif event_type == "response.incomplete":
                        details = event.get("response", {}).get("incomplete_details", {})
                        if details.get("reason") == "max_output_tokens":
                            finish_reason = "max_output_tokens"
                    elif event_type in {"error", "response.failed"}:
                        raise EngineError(self._remote_event_error(provider, event))
                elif provider == "anthropic":
                    if event.get("type") == "error":
                        raise EngineError(self._remote_event_error(provider, event))
                    if event.get("type") == "content_block_delta":
                        value = event.get("delta", {})
                        if value.get("type") == "text_delta":
                            delta = value.get("text", "")
                    if event.get("type") == "message_delta":
                        finish_reason = event.get("delta", {}).get("stop_reason") or finish_reason
                else:
                    candidates = event.get("candidates", [])
                    if candidates:
                        candidate = candidates[0]
                        finish_reason = candidate.get("finishReason") or finish_reason
                        delta = "".join(
                            part.get("text", "")
                            for part in candidate.get("content", {}).get("parts", [])
                            if isinstance(part, dict)
                        )
                if delta:
                    content.append(delta)
                    on_token(delta)
        except EngineError:
            raise
        except (UnicodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as error:
            raise EngineError(
                f"O fluxo de {REMOTE_PROVIDERS[provider]['label']} retornou um formato inválido."
            ) from error
        if finish_reason in {"length", "max_tokens", "MAX_TOKENS", "max_output_tokens"}:
            raise EngineError(f"{REMOTE_PROVIDERS[provider]['label']} encerrou a resposta no limite de tokens.")
        answer = "".join(content).strip()
        if not answer:
            raise EngineError(f"{REMOTE_PROVIDERS[provider]['label']} retornou uma resposta vazia.")
        return answer

    @staticmethod
    def _event_stream_data(response):
        data_lines: list[str] = []
        for raw_line in response:
            line = raw_line.decode("utf-8").rstrip("\r\n")
            if not line:
                if data_lines:
                    yield "\n".join(data_lines)
                    data_lines.clear()
            elif line.startswith("data:"):
                data_lines.append(line[5:].lstrip())
        if data_lines:
            yield "\n".join(data_lines)

    @staticmethod
    def _remote_event_error(provider: str, event: dict[str, object]) -> str:
        details = event.get("error", {})
        message = details.get("message") if isinstance(details, dict) else None
        if isinstance(message, str) and message:
            return f"{REMOTE_PROVIDERS[provider]['label']}: {message[:500]}"
        return f"{REMOTE_PROVIDERS[provider]['label']} encerrou a geração com erro."

    @staticmethod
    def _raise_provider_http_error(
        provider: str,
        api_key: str,
        error: urllib.error.HTTPError,
    ) -> NoReturn:
        try:
            body = json.loads(error.read(8_192).decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError):
            body = {}
        details = body.get("error", {})
        message = details.get("message") if isinstance(details, dict) else None
        if not isinstance(message, str):
            message = f"HTTP {error.code}."
        message = message.replace(api_key, "[oculta]")[:500]
        label = REMOTE_PROVIDERS[provider]["label"]
        if error.code == 401:
            reason = "a chave de API foi rejeitada"
        elif error.code == 402:
            reason = "o provedor informou um problema de cobrança"
        elif error.code == 403:
            reason = "a chave não tem permissão para este modelo"
        elif error.code == 429:
            reason = "o provedor informou um limite ou cota atingida; nenhum fallback foi tentado"
        elif error.code >= 500:
            reason = "o serviço do provedor está indisponível"
        else:
            reason = f"a solicitação foi rejeitada (HTTP {error.code})"
        raise EngineError(f"{label}: {reason}. {message}") from error
