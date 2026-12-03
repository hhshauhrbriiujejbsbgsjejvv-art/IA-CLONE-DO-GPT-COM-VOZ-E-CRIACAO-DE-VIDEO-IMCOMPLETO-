import base64
import binascii
from io import BytesIO
import re
from xml.sax.saxutils import escape

from PIL import Image

from .errors import EngineError


def analyze_image_data(data_url: str) -> dict[str, object]:
    if not isinstance(data_url, str) or "," not in data_url:
        raise EngineError("Envie a imagem em uma URL de dados válida.")
    header, encoded = data_url.split(",", 1)
    if not header.lower().startswith("data:image/"):
        raise EngineError("O arquivo enviado não é reconhecido como imagem.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise EngineError("Não foi possível decodificar a imagem.") from error
    if len(raw) > 12 * 1024 * 1024:
        raise EngineError("A imagem precisa ter menos de 12 MB.")

    try:
        with Image.open(BytesIO(raw)) as image:
            image.load()
            width, height = image.size
            mode = image.mode
            colors = image.convert("RGB").resize((80, 80)).getcolors(80 * 80) or []
            top_colors = sorted(colors, reverse=True)[:5]
            dominant = [
                "#{:02x}{:02x}{:02x}".format(r, g, b)
                for count, (r, g, b) in sorted(top_colors, reverse=True)
            ]
            sample = list(image.convert("RGB").resize((64, 64)).getdata())
            brightness = sum((r * 299 + g * 587 + b * 114) // 1000 for r, g, b in sample) // len(sample)
    except Exception as error:
        raise EngineError("A imagem está danificada ou usa um formato não suportado.") from error

    return {
        "width": width,
        "height": height,
        "format": header.split(";")[0].removeprefix("data:image/").upper(),
        "mode": mode,
        "brightness": brightness,
        "dominant_colors": dominant,
        "transparent": "A" in mode,
        "orientation": "horizontal" if width > height else "vertical" if height > width else "quadrada",
    }


def create_svg(prompt: str) -> dict[str, str]:
    cleaned = " ".join(prompt.strip().split())
    if not cleaned:
        raise EngineError("Descreva a imagem que você quer criar.")
    if len(cleaned) > 600:
        raise EngineError("A descrição da imagem deve ter no máximo 600 caracteres.")

    words = re.findall(r"[a-zA-ZÀ-ÿ]+", cleaned.casefold())
    word_set = set(words)
    label = escape(cleaned[:90])
    night = bool(word_set & {"noturno", "noite", "lua", "preto"})
    nature = bool(word_set & {"paisagem", "natureza", "floresta", "montanha", "verde", "rio"})
    person = bool(word_set & {"homem", "mulher", "pessoa", "garoto", "menina", "personagem"})
    car = bool(word_set & {"carro", "automovel", "automóvel", "moto"})

    background = "#17182a" if night else "#dceeff"
    sky = "#11142d" if night else "#69b7ed"
    ground = "#1a2733" if night else "#78bc67"
    sun = '<circle cx="725" cy="112" r="48" fill="#f6e8a9" opacity=".95"/>' if night else '<circle cx="725" cy="112" r="52" fill="#ffe49a" opacity=".95"/>'
    scene = ""
    if nature:
        scene = (
            '<path d="M0 420 L180 230 L310 420 Z" fill="#526884"/>'
            '<path d="M220 420 L430 210 L610 420 Z" fill="#3f5e78"/>'
            '<path d="M0 420 Q150 350 300 420 T600 420 T900 420 V600 H0Z" fill="#6cab60"/>'
            '<path d="M480 600 Q560 430 650 600Z" fill="#75b9d2" opacity=".8"/>'
        )
    elif car:
        scene = (
            '<rect x="250" y="330" width="410" height="150" rx="70" fill="#d64b5c"/>'
            '<path d="M360 330 L420 250 H520 L600 330Z" fill="#89b7c9"/>'
            '<circle cx="355" cy="480" r="55" fill="#202126"/><circle cx="555" cy="480" r="55" fill="#202126"/>'
        )
    elif person:
        scene = (
            '<circle cx="450" cy="220" r="78" fill="#d9b18c"/>'
            '<path d="M330 430 Q450 300 570 430 L610 600 H290Z" fill="#7d64b4"/>'
            '<path d="M390 170 Q450 105 510 170Z" fill="#31556f"/>'
            '<rect x="370" y="155" width="160" height="48" rx="18" fill="#4a7c54"/>'
        )
    else:
        scene = (
            '<rect x="290" y="220" width="320" height="280" rx="28" fill="#a99bd0"/>'
            '<circle cx="450" cy="330" r="82" fill="#f5f1ff" opacity=".8"/>'
            '<path d="M450 270 L475 320 L530 328 L488 365 L500 420 L450 392 L400 420 L412 365 L370 328 L425 320Z" fill="#7d64b4"/>'
        )

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="600" viewBox="0 0 900 600">'
        f'<rect width="900" height="600" rx="28" fill="{background}"/>'
        f'<rect width="900" height="430" fill="{sky}"/>'
        f'<rect y="430" width="900" height="170" fill="{ground}"/>'
        f'{sun}{scene}'
        '<rect x="40" y="510" width="820" height="52" rx="14" fill="#111827" opacity=".82"/>'
        f'<text x="450" y="544" text-anchor="middle" fill="white" font-family="Arial, sans-serif" font-size="20">{label}</text>'
        '</svg>'
    )
    return {
        "svg": svg,
        "data_url": "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii"),
    }
