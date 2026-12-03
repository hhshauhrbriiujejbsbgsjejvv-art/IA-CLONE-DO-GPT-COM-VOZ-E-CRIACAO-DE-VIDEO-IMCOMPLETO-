from pathlib import Path
import re


DEFAULT_KNOWLEDGE_DIR = Path(__file__).with_name("conhecimento")
SUPPORTED_EXTENSIONS = {".md", ".txt"}


def load_documents(directory: Path = DEFAULT_KNOWLEDGE_DIR) -> list[dict[str, str]]:
    documents: list[dict[str, str]] = []
    if not directory.is_dir():
        return documents

    for path in sorted(directory.rglob("*")):
        if path.is_file() and path.suffix.casefold() in SUPPORTED_EXTENSIONS:
            try:
                content = path.read_text(encoding="utf-8").strip()
            except (OSError, UnicodeError):
                continue
            if content:
                documents.append({"title": path.stem, "content": content, "source": str(path)})
    return documents


def search_documents(
    query: str,
    documents: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    terms = {
        term
        for term in re.findall(r"[\w+#.]{2,}", query.casefold())
        if term not in {"para", "como", "qual", "quais", "sobre", "uma", "que"}
    }
    if not terms:
        return []

    matches = []
    for document in documents if documents is not None else load_documents():
        searchable = f"{document['title']} {document['content']}".casefold()
        score = sum(term in searchable for term in terms)
        if score:
            matches.append((score, document))
    matches.sort(key=lambda result: result[0], reverse=True)
    return [
        {
            "title": document["title"],
            "snippet": document["content"][:500],
            "url": "",
            "source": document["source"],
        }
        for _, document in matches[:5]
    ]
