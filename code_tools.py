import ast
import re

from .errors import EngineError
from .programming import detect_language


def analyze_code(code: str, filename: str = "") -> dict[str, object]:
    if not isinstance(code, str) or not code.strip():
        raise EngineError("Envie o código que deseja analisar.")
    if len(code) > 100_000:
        raise EngineError("O código deve ter no máximo 100.000 caracteres.")

    language = detect_language(filename + "\n" + code)
    issues: list[str] = []
    summary = ""
    if language == "python":
        try:
            tree = ast.parse(code)
            functions = sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in ast.walk(tree))
            classes = sum(isinstance(node, ast.ClassDef) for node in ast.walk(tree))
            imports = sum(isinstance(node, (ast.Import, ast.ImportFrom)) for node in ast.walk(tree))
            summary = f"Python válido: {functions} função(ões), {classes} classe(s), {imports} importação(ões)."
        except SyntaxError as error:
            line = error.lineno or 1
            issues.append(f"Erro de sintaxe na linha {line}: {error.msg}")
            summary = "Python inválido."
    else:
        pairs = {"(": ")", "[": "]", "{": "}"}
        stack: list[str] = []
        in_string = None
        escaped = False
        for character in code:
            if escaped:
                escaped = False
                continue
            if character == "\\" and in_string:
                escaped = True
                continue
            if in_string:
                if character == in_string:
                    in_string = None
                continue
            if character in {"'", '"', "`"}:
                in_string = character
            elif character in pairs:
                stack.append(pairs[character])
            elif character in pairs.values():
                if not stack or stack[-1] != character:
                    issues.append("Há um delimitador fechado sem o correspondente aberto.")
                    break
                stack.pop()
        if in_string:
            issues.append("Há uma aspas ou string possivelmente não fechada.")
        if stack:
            issues.append("Há delimitadores possivelmente não fechados.")
        summary = f"Análise estrutural básica em {language or 'texto'}."

    lines = code.count("\n") + 1
    return {
        "language": language,
        "lines": lines,
        "summary": summary,
        "issues": issues,
        "fix_available": bool(not issues and language == "python"),
    }
