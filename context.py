from .history import MAX_HISTORY_MESSAGES, normalize_history


def build_context(history: list[dict[str, str]], message: str) -> list[dict[str, str]]:
    context = list(history)
    if not context or context[-1] != {"role": "user", "content": message}:
        context.append({"role": "user", "content": message})
    return context[-MAX_HISTORY_MESSAGES:]


def contextual_search_query(history: list[dict[str, str]], message: str) -> str:
    recent_user_message = next(
        (item["content"] for item in reversed(history) if item["role"] == "user"),
        "",
    )
    if recent_user_message and len(message.split()) <= 5:
        return f"{recent_user_message} {message}".strip()
    return message
