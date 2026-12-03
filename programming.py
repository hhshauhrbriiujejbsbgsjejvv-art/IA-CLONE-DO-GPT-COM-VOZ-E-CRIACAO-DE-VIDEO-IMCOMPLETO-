import re
import unicodedata


LANGUAGE_ALIASES = {
    "c++": "cpp",
    "c#": "csharp",
    "c sharp": "csharp",
    "csharp": "csharp",
    "javascript": "javascript",
    "js": "javascript",
    "node": "javascript",
    "node.js": "javascript",
    "typescript": "typescript",
    "ts": "typescript",
    "python": "python",
    "py": "python",
    "php": "php",
    "html": "html",
    "css": "css",
    "java": "java",
    "kotlin": "kotlin",
    "swift": "swift",
    "sql": "sql",
    "lua": "lua",
    "pawn": "pawn",
    "react": "jsx",
    "jsx": "jsx",
    "tsx": "tsx",
    "dart": "dart",
    "go": "go",
    "golang": "go",
    "rust": "rust",
    "ruby": "ruby",
    "rb": "ruby",
    "c": "c",
    "shell": "bash",
    "bash": "bash",
}

FENCE_PATTERN = re.compile(
    r"```(?P<language>[^\r\n`]*)\r?\n(?P<code>.*?)```",
    re.DOTALL,
)


def _normalize(text: str) -> str:
    value = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def detect_language(text: str) -> str:
    normalized = _normalize(text)
    ordered = sorted(LANGUAGE_ALIASES, key=len, reverse=True)
    for alias in ordered:
        if re.search(rf"(?<![\w]){re.escape(alias)}(?![\w])", normalized):
            return LANGUAGE_ALIASES[alias]
    return "text"


def extract_code_blocks(text: str) -> tuple[str, list[dict[str, str]]]:
    blocks = []
    for match in FENCE_PATTERN.finditer(text):
        header = match.group("language").strip()
        header_match = re.match(r"^(?P<language>\S+)(?:\s+(?P<filename>\S+))?$", header)
        language = detect_language(header_match.group("language")) if header_match else "text"
        filename = header_match.group("filename") if header_match else ""
        blocks.append(
            {
                "language": language,
                "filename": filename or "",
                "code": match.group("code").rstrip(),
            }
        )
    explanation = FENCE_PATTERN.sub("", text).strip()
    return explanation, blocks


def format_code_reply(text: str) -> dict[str, object]:
    explanation, blocks = extract_code_blocks(text)
    return {
        "reply": explanation,
        "blocks": blocks,
    }
