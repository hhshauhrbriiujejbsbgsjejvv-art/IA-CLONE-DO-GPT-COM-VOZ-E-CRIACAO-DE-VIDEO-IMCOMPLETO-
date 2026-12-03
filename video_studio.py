import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Lock
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

from .errors import EngineError


MAX_VIDEO_SECONDS = 120
MAX_CLIPS = 8
MAX_CLIP_BYTES = 100 * 1024 * 1024
MAX_OUTPUT_VIDEO_BYTES = 128 * 1024 * 1024
VIDEO_OUTPUT_DIRECTORY = Path(__file__).resolve().parent / "output" / "videos"
PEXELS_API = "https://api.pexels.com/videos/search"
PIXABAY_API = "https://pixabay.com/api/videos/"
SEARCH_CACHE_TTL_SECONDS = 24 * 60 * 60
SEARCH_CACHE_LIMIT = 32
_SEARCH_CACHE: dict[str, tuple[float, dict[str, object]]] = {}
_SEARCH_CACHE_LOCK = Lock()


def video_provider_status() -> dict[str, object]:
    return {
        "ffmpeg_available": shutil.which("ffmpeg") is not None,
        "pexels_configured": bool(os.getenv("TIZIA_PEXELS_API_KEY", "").strip()),
        "pixabay_configured": bool(os.getenv("TIZIA_PIXABAY_API_KEY", "").strip()),
        "max_duration_seconds": MAX_VIDEO_SECONDS,
    }


def search_stock_videos(
    query: str,
    *,
    orientation: str = "portrait",
    limit: int = 12,
) -> dict[str, object]:
    cleaned_query = query.strip()
    if len(cleaned_query) < 2 or len(cleaned_query) > 200:
        raise EngineError("A busca de clipes precisa ter entre 2 e 200 caracteres.")
    if orientation not in {"portrait", "landscape"}:
        raise EngineError("Escolha o formato vertical ou horizontal.")
    if not 1 <= limit <= 20:
        raise EngineError("A quantidade de clipes solicitada está fora do limite.")

    pexels_key = os.getenv("TIZIA_PEXELS_API_KEY", "").strip()
    pixabay_key = os.getenv("TIZIA_PIXABAY_API_KEY", "").strip()
    if not pexels_key and not pixabay_key:
        raise EngineError(
            "Nenhum banco de vídeos está conectado. Configure TIZIA_PEXELS_API_KEY "
            "ou TIZIA_PIXABAY_API_KEY no ambiente do motor."
        )

    cache_key = hashlib.sha256(
        f"{cleaned_query.casefold()}|{orientation}|{pexels_key}|{pixabay_key}".encode("utf-8")
    ).hexdigest()
    with _SEARCH_CACHE_LOCK:
        cached = _SEARCH_CACHE.get(cache_key)
        if cached and monotonic() - cached[0] < SEARCH_CACHE_TTL_SECONDS:
            cached_clips = cached[1].get("clips")
            if isinstance(cached_clips, list):
                return {**cached[1], "clips": cached_clips[:limit]}
        if cached:
            del _SEARCH_CACHE[cache_key]

    clips: list[dict[str, object]] = []
    warnings: list[str] = []
    if pexels_key:
        try:
            clips.extend(_search_pexels(cleaned_query, orientation, 10, pexels_key))
        except EngineError as error:
            warnings.append(f"Pexels: {error}")
    if pixabay_key:
        try:
            clips.extend(
                _search_pixabay(
                    cleaned_query,
                    orientation,
                    10,
                    pixabay_key,
                )
            )
        except EngineError as error:
            warnings.append(f"Pixabay: {error}")

    if not clips and warnings:
        raise EngineError("Não foi possível consultar os bancos de vídeo. " + " ".join(warnings))
    result: dict[str, object] = {
        "query": cleaned_query,
        "clips": clips,
        "warnings": warnings,
        "max_duration_seconds": MAX_VIDEO_SECONDS,
    }
    with _SEARCH_CACHE_LOCK:
        if len(_SEARCH_CACHE) >= SEARCH_CACHE_LIMIT:
            oldest_key = min(_SEARCH_CACHE, key=lambda key: _SEARCH_CACHE[key][0])
            del _SEARCH_CACHE[oldest_key]
        _SEARCH_CACHE[cache_key] = (monotonic(), result)
    return {**result, "clips": result["clips"][:limit]}


def create_stock_video(
    query: str,
    *,
    duration_seconds: int = 60,
    orientation: str = "portrait",
) -> dict[str, object]:
    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int):
        raise EngineError("A duração do vídeo precisa ser um número inteiro de segundos.")
    if not 10 <= duration_seconds <= MAX_VIDEO_SECONDS:
        raise EngineError("A duração permitida é de 10 a 120 segundos por episódio.")
    if orientation not in {"portrait", "landscape"}:
        raise EngineError("Escolha o formato vertical ou horizontal.")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise EngineError(
            "O FFmpeg não está instalado ou não está no PATH. Instale o FFmpeg "
            "e reinicie o motor antes de montar o MP4."
        )

    search = search_stock_videos(query, orientation=orientation, limit=MAX_CLIPS)
    clips = [item for item in search["clips"] if isinstance(item, dict)]
    if not clips:
        raise EngineError("Os bancos de vídeos não encontraram clipes para este pedido.")
    usable = [clip for clip in clips if _is_valid_video_url(clip.get("download_url"))]
    if not usable:
        raise EngineError("Os bancos retornaram clipes sem um endereço de download seguro.")

    VIDEO_OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    video_id = uuid4().hex
    output_path = VIDEO_OUTPUT_DIRECTORY / f"{video_id}.mp4"
    width, height = (720, 1280) if orientation == "portrait" else (1280, 720)

    try:
        with tempfile.TemporaryDirectory(prefix=f"tizia-{video_id}-") as temporary:
            work_directory = Path(temporary)
            segment_paths: list[Path] = []
            remaining = duration_seconds
            selected_sources: list[dict[str, str]] = []
            for index, clip in enumerate(usable):
                if remaining <= 0:
                    break
                source_duration = clip.get("duration_seconds")
                if not isinstance(source_duration, (int, float)) or source_duration <= 0:
                    source_duration = remaining
                segment_duration = min(remaining, max(1, int(source_duration)))
                source_path = work_directory / f"source-{index}.mp4"
                segment_path = work_directory / f"segment-{index}.mp4"
                _download_clip(str(clip["download_url"]), source_path)
                _render_segment(
                    ffmpeg,
                    source_path,
                    segment_path,
                    segment_duration,
                    width,
                    height,
                )
                segment_paths.append(segment_path)
                selected_sources.append({
                    "provider": str(clip.get("provider", "")),
                    "creator": str(clip.get("creator", "")),
                    "url": str(clip.get("source_url", "")),
                })
                remaining -= segment_duration

            if not segment_paths:
                raise EngineError("Não foi possível obter clipes utilizáveis para o vídeo.")
            concat_file = work_directory / "segments.txt"
            concat_file.write_text(
                "".join(f"file '{path.as_posix()}'\n" for path in segment_paths),
                encoding="utf-8",
            )
            _run_ffmpeg([
                ffmpeg,
                "-hide_banner",
                "-loglevel", "error",
                "-f", "concat",
                "-safe", "0",
                "-i", str(concat_file),
                "-c", "copy",
                "-movflags", "+faststart",
                "-y",
                str(output_path),
            ])
    except (OSError, subprocess.TimeoutExpired) as error:
        output_path.unlink(missing_ok=True)
        raise EngineError(
            "A montagem do MP4 falhou. Confira se o FFmpeg e os clipes de origem "
            "estão acessíveis e tente novamente."
        ) from error
    except EngineError:
        output_path.unlink(missing_ok=True)
        raise

    if not output_path.is_file() or output_path.stat().st_size == 0:
        output_path.unlink(missing_ok=True)
        raise EngineError("O FFmpeg terminou sem criar um arquivo de vídeo válido.")
    if output_path.stat().st_size > MAX_OUTPUT_VIDEO_BYTES:
        output_path.unlink(missing_ok=True)
        raise EngineError("O MP4 ultrapassou o limite de 128 MB.")
    return {
        "id": video_id,
        "filename": f"tizia-{video_id}.mp4",
        "download_url": f"/api/video/{video_id}",
        "duration_seconds": duration_seconds - remaining,
        "orientation": orientation,
        "audio": "sem narração",
        "sources": selected_sources,
        "warnings": search["warnings"],
        "message": (
            "Montei um MP4 com clipes de banco de vídeo. O áudio/narração não foi "
            "gerado nesta etapa; os créditos dos clipes estão listados abaixo."
        ),
    }


def _search_pexels(
    query: str,
    orientation: str,
    limit: int,
    api_key: str,
) -> list[dict[str, object]]:
    parameters = urlencode({
        "query": query,
        "per_page": limit,
        "orientation": orientation,
    })
    data = _fetch_json(
        Request(
            f"{PEXELS_API}?{parameters}",
            headers={"Authorization": api_key, "Accept": "application/json"},
        ),
        "Pexels",
    )
    videos = data.get("videos")
    if not isinstance(videos, list):
        raise EngineError("A resposta do Pexels não contém uma lista de vídeos.")
    clips: list[dict[str, object]] = []
    for video in videos:
        if not isinstance(video, dict):
            continue
        files = video.get("video_files")
        if not isinstance(files, list):
            continue
        candidates = [
            item for item in files
            if isinstance(item, dict)
            and isinstance(item.get("link"), str)
            and _is_valid_video_url(item["link"])
        ]
        if not candidates:
            continue
        selected = min(candidates, key=_resolution_distance)
        user = video.get("user")
        creator = user.get("name") if isinstance(user, dict) else None
        clips.append({
            "provider": "Pexels",
            "creator": str(creator or "Pexels"),
            "source_url": str(video.get("url", "")),
            "preview_url": str(selected["link"]),
            "download_url": str(selected["link"]),
            "duration_seconds": video.get("duration"),
        })
    return clips


def _search_pixabay(
    query: str,
    orientation: str,
    limit: int,
    api_key: str,
) -> list[dict[str, object]]:
    parameters = urlencode({
        "key": api_key,
        "q": query,
        "per_page": limit,
        "video_type": "film",
        "safesearch": "true",
        "orientation": "vertical" if orientation == "portrait" else "horizontal",
    })
    data = _fetch_json(
        Request(f"{PIXABAY_API}?{parameters}", headers={"Accept": "application/json"}),
        "Pixabay",
    )
    hits = data.get("hits")
    if not isinstance(hits, list):
        raise EngineError("A resposta do Pixabay não contém uma lista de vídeos.")
    clips: list[dict[str, object]] = []
    for hit in hits:
        if not isinstance(hit, dict):
            continue
        media = hit.get("videos")
        if not isinstance(media, dict):
            continue
        variants = sorted(
            (item for item in media.values() if isinstance(item, dict)),
            key=_resolution_distance,
        )
        if not variants:
            continue
        selected = variants[0]
        url = selected.get("url")
        if not isinstance(url, str) or not _is_valid_video_url(url):
            continue
        width = selected.get("width", 0)
        height = selected.get("height", 0)
        is_portrait = isinstance(height, int) and isinstance(width, int) and height > width
        if orientation == "portrait" and isinstance(width, int) and isinstance(height, int):
            if is_portrait and width < 360:
                continue
        clips.append({
            "provider": "Pixabay",
            "creator": str(hit.get("user", "Pixabay")),
            "source_url": str(hit.get("pageURL", "")),
            "preview_url": url,
            "download_url": url,
            "duration_seconds": hit.get("duration"),
        })
    return clips


def _fetch_json(request: Request, provider: str) -> dict[str, object]:
    try:
        with urlopen(request, timeout=20) as response:
            raw_data = response.read(4 * 1024 * 1024 + 1)
            if len(raw_data) > 4 * 1024 * 1024:
                raise EngineError(f"{provider} retornou uma resposta acima do limite.")
            data = json.loads(raw_data.decode("utf-8"))
    except HTTPError as error:
        if error.code == 401 or error.code == 403:
            raise EngineError("a chave de API foi rejeitada ou não tem permissão.") from error
        if error.code == 429:
            raise EngineError("o limite de consultas foi atingido.") from error
        raise EngineError(f"o serviço respondeu com HTTP {error.code}.") from error
    except (URLError, TimeoutError, OSError) as error:
        raise EngineError("o serviço de pesquisa está indisponível.") from error
    except (UnicodeError, json.JSONDecodeError) as error:
        raise EngineError("o serviço retornou uma resposta inválida.") from error
    if not isinstance(data, dict):
        raise EngineError("o serviço retornou um formato inesperado.")
    return data


def _is_valid_video_url(url: object) -> bool:
    if not isinstance(url, str):
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    allowed = host == "videos.pexels.com" or host.endswith(".videos.pexels.com")
    allowed = allowed or host == "cdn.pixabay.com"
    try:
        port = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and port in {None, 443}
        and allowed
        and not parsed.username
        and not parsed.password
    )


def _resolution_distance(item: dict[str, object]) -> int:
    width = item.get("width")
    if isinstance(width, int) and not isinstance(width, bool):
        return abs(width - 720)
    return 1_000_000


def _download_clip(url: str, destination: Path) -> None:
    if not _is_valid_video_url(url):
        raise EngineError("O endereço de um clipe foi rejeitado por segurança.")
    try:
        with urlopen(Request(url, headers={"User-Agent": "TiziaVideoStudio/1.0"}), timeout=45) as response:
            content_length = response.headers.get("Content-Length")
            if content_length and int(content_length) > MAX_CLIP_BYTES:
                raise EngineError("Um clipe excede o limite de 100 MB.")
            total = 0
            with destination.open("wb") as target:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_CLIP_BYTES:
                        raise EngineError("Um clipe excede o limite de 100 MB.")
                    target.write(chunk)
    except HTTPError as error:
        raise EngineError(f"Não consegui baixar um clipe (HTTP {error.code}).") from error
    except (URLError, TimeoutError, OSError) as error:
        raise EngineError("Não consegui acessar um clipe de vídeo.") from error
    except ValueError as error:
        raise EngineError("Um clipe retornou um tamanho inválido.") from error
    if total == 0:
        raise EngineError("Um banco retornou um clipe vazio.")


def _render_segment(
    ffmpeg: str,
    source: Path,
    destination: Path,
    duration: int,
    width: int,
    height: int,
) -> None:
    video_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,fps=24"
    )
    _run_ffmpeg([
        ffmpeg,
        "-hide_banner",
        "-loglevel", "error",
        "-i", str(source),
        "-t", str(duration),
        "-map", "0:v:0",
        "-an",
        "-vf", video_filter,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "24",
        "-pix_fmt", "yuv420p",
        "-y",
        str(destination),
    ])


def _run_ffmpeg(command: list[str]) -> None:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise EngineError("O FFmpeg não conseguiu processar os clipes.") from error
    if result.returncode:
        detail = re.sub(r"\s+", " ", result.stderr).strip()[:300]
        raise EngineError(
            "O FFmpeg falhou ao montar o vídeo."
            + (f" Detalhe: {detail}" if detail else "")
        )
