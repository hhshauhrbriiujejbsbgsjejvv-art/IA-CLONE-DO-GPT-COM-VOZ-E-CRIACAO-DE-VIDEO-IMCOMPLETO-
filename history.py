from collections.abc import Mapping, Sequence


MAX_HISTORY_MESSAGES = 12
MAX_MESSAGE_LENGTH = 4_000


def normalize_history(value: object) -> list[dict[str, str]]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []

    messages: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, Mapping):
            continue
        role = item.get("role")
        content = item.get("content")
        if role not in {"user", "assistant"} or not isinstance(content, str):
            continue
        cleaned = content.strip()[:MAX_MESSAGE_LENGTH]
        if cleaned:
            messages.append({"role": role, "content": cleaned})
    return messages[-MAX_HISTORY_MESSAGES:]
