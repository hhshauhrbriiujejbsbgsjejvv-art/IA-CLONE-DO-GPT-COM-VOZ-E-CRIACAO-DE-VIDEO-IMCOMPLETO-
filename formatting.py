from .programming import extract_code_blocks


def format_code_reply(text: str) -> dict[str, object]:
    explanation, blocks = extract_code_blocks(text)
    return {"reply": explanation, "blocks": blocks}
