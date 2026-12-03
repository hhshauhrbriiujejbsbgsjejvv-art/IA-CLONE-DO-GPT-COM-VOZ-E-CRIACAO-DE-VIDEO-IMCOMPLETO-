from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class Intent:
    name: str
    confidence: float
    query: str = ""


def _normalize(text: str) -> str:
    value = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def classify_intent(text: str) -> Intent:
    value = _normalize(text.strip())
    if not value:
        return Intent("empty", 1.0)

    image_terms = r"(?:imagem|foto|ilustracao|desenho|arte)"
    image_request = re.search(
        rf"\b(?:crie|criar|gera|gerar|desenha|desenhar|ilustre)\b.{{0,50}}\b{image_terms}\b"
        rf"|\b{image_terms}\s+de\b",
        value,
    )
    if image_request:
        return Intent("image_generation", 0.94)

    search_prefix = re.match(
        r"^(?:pesquise na internet|pesquisar na internet|pesquise|pesquisar|"
        r"procure|buscar|busque|pesquisa|o que aconteceu com)\b[:\s,-]*(.*)$",
        text.strip(),
        flags=re.IGNORECASE | re.DOTALL,
    )
    if search_prefix:
        query = search_prefix.group(1).strip()
        query = re.sub(r"^(?:sobre|por|a respeito de)\s+", "", query, flags=re.IGNORECASE)
        return Intent("search", 0.96, query or text.strip())

    if re.search(
        r"\b(?:analise|analisar|verifique|verificar|corrija|corrigir|depure|depurar)\b"
        r".{0,40}\b(?:codigo|código|arquivo|função|funcao|bug)\b",
        value,
    ):
        return Intent("code_analysis", 0.91)

    coding_action = (
        r"\b(?:programe|programar|programacao|codifique|codigo|"
        r"crie|cria|criar|gere|gerar|escreva|escrever|faca|faz|fazer|"
        r"construa|construir|implemente|implementar|corrija|corrigir|"
        r"conserte|consertar|depure|depurar|debugue|debugar)\b"
    )
    code_object = (
        r"\b(?:programa|script|arquivo|tela|interface|pagina web|site|aplicativo|app|"
        r"funcao|classe|bug|html|css|codigo|código)\b"
    )
    language = (
        r"\b(?:python|javascript|typescript|php|java|c\+\+|c#|kotlin|"
        r"swift|sql|lua|pawn|react|node\.?js|dart|golang|go|rust|ruby|"
        r"c|html|css)\b"
    )
    if re.search(coding_action, value) and (
        re.search(code_object, value) or re.search(language, value)
    ):
        return Intent("programming", 0.91)

    if re.search(r"\b(?:analise|analisar|descreva|descrever)\b.{0,30}\b(?:imagem|foto)\b", value):
        return Intent("image_analysis", 0.9)

    greeting = re.fullmatch(
        r"\s*(?:(?:oi+|ola+)(?:[,\s]+tudo bem\??)?|bom dia|boa tarde|"
        r"boa noite|e ai|eai|tudo bem|hey|hello)[!.?,\s]*",
        value,
    )
    if greeting:
        return Intent("greeting", 0.99)

    about_assistant = re.search(
        r"\b(?:quem (?:e|eh) (?:voce|a tiz(?:ia))|qual (?:e|eh) "
        r"(?:o )?seu nome|o que (?:e|eh) voce|oque (?:e|eh) voce|"
        r"o que voce (?:e|eh)|"
        r"o que voce faz|o que voce consegue fazer|o que voce pode fazer|"
        r"como voce funciona|como funciona voce|como e que voce funciona|"
        r"como voce trabalha|como voce faz|como voce pode ajudar|"
        r"como posso usar voce|como te uso|"
        r"como voce foi (?:feita|feito|criada|criado|desenvolvida|desenvolvido|"
        r"programada|programado)|como foi (?:feita|feito|criada|criado)|"
        r"arquivos internos|arquivos do sistema|estrutura dos arquivos|codigo fonte|"
        r"quem (?:te|lhe) (?:criou|fez|programou)|"
        r"onde voce esta hospedada|onde voce e hospedada|"
        r"onde .{0,30}hospedad[oa]|"
        r"onde fica (?:o )?servidor|em que servidor|qual servidor|infraestrutura)\b",
        value,
    )
    if about_assistant:
        return Intent("about_assistant", 0.97)

    return Intent("question", 0.55, text.strip())
