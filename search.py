from html.parser import HTMLParser
import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from .errors import EngineError


WIKIPEDIA_API = "https://pt.wikipedia.org/w/api.php"
USER_AGENT = "TiziaLocal/0.1 (local personal assistant)"
SEARCH_STOPWORDS = {
    "a", "ao", "aos", "as", "com", "da", "das", "de", "do", "dos",
    "e", "em", "é", "essa", "esse", "esta", "este", "foi", "me",
    "na", "nas", "no", "nos", "o", "os", "para", "por", "qual",
    "quando", "que", "quem", "se", "sobre", "um", "uma", "the", "what",
    "which", "who", "where", "when", "is", "are", "was", "were", "of",
    "in", "on", "and", "for", "to", "how",
}


def _search_terms(query: str) -> str:
    terms = []
    for term in re.findall(r"[\w+#.]+", query.casefold()):
        normalized = unicodedata.normalize("NFKD", term)
        plain_term = "".join(
            character for character in normalized
            if not unicodedata.combining(character)
        )
        if plain_term not in SEARCH_STOPWORDS:
            terms.append(term)
    return " ".join(terms) or query


def _rank_result(result: dict[str, str], terms: list[str]) -> int:
    title = set(re.findall(r"[\w+#.]+", result["title"].casefold()))
    snippet = set(re.findall(r"[\w+#.]+", result["snippet"].casefold()))
    title_plain = {_plain_term(term) for term in title}
    snippet_plain = {_plain_term(term) for term in snippet}
    exact_weight = max(1, len(terms)) * 10
    title_score = 0
    snippet_score = 0
    for index, term in enumerate(terms, start=1):
        weight = exact_weight * index
        if term in title:
            title_score += weight
        elif _plain_term(term) in title_plain:
            title_score += weight // 2
        else:
            title_score += 1
        if term in snippet:
            snippet_score += 2
        elif _plain_term(term) in snippet_plain:
            snippet_score += 1
    return title_score + snippet_score


def _plain_term(term: str) -> str:
    normalized = unicodedata.normalize("NFKD", term)
    return "".join(character for character in normalized if not unicodedata.combining(character))


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        cleaned = " ".join(data.split())
        if cleaned:
            self.parts.append(cleaned)


def _plain_text(value: str) -> str:
    parser = _TextExtractor()
    parser.feed(value)
    return " ".join(parser.parts)


def search_web(query: str, limit: int = 5, timeout: float = 12.0) -> list[dict[str, str]]:
    cleaned_query = query.strip()
    if not cleaned_query:
        raise EngineError("Escreva um assunto para pesquisar.")
    if len(cleaned_query) > 200:
        raise EngineError("A pesquisa deve ter no máximo 200 caracteres.")

    parameters = urllib.parse.urlencode(
        {
            "action": "query",
            "generator": "search",
            "gsrsearch": _search_terms(cleaned_query),
            "gsrlimit": max(1, min(limit, 5)),
            "prop": "extracts|info",
            "exintro": 1,
            "explaintext": 1,
            "exchars": 600,
            "inprop": "url",
            "format": "json",
            "utf8": 1,
        }
    )
    request = urllib.request.Request(
        f"{WIKIPEDIA_API}?{parameters}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise EngineError(f"A pesquisa retornou HTTP {response.status}.")
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise EngineError(f"A Wikipédia retornou HTTP {error.code}.") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise EngineError("Não foi possível acessar a Wikipédia. Confira sua conexão.") from error
    except (UnicodeError, json.JSONDecodeError) as error:
        raise EngineError("A resposta da pesquisa não pôde ser lida.") from error

    pages = payload.get("query", {}).get("pages", {})
    results = []
    for page in sorted(pages.values(), key=lambda item: item.get("index", 999)):
        title = str(page.get("title", "")).strip()
        snippet = _plain_text(str(page.get("extract", "")))
        if not title:
            continue
        results.append(
            {
                "title": title,
                "snippet": snippet[:600],
                "url": str(
                    page.get(
                        "fullurl",
                        "https://pt.wikipedia.org/wiki/"
                        + urllib.parse.quote(title.replace(" ", "_")),
                    )
                ),
                "source": "Wikipédia em português",
                "reliability": "encyclopedic_secondary",
                "reliability_label": "Fonte enciclopédica secundária",
            }
        )
    query_terms = list(dict.fromkeys(_search_terms(cleaned_query).casefold().split()))
    results.sort(key=lambda result: _rank_result(result, query_terms), reverse=True)
    return results
