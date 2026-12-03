from hashlib import sha256
from pathlib import Path
import os
import tarfile
import urllib.request


MODEL_DIRECTORY = (
    Path(__file__).resolve().parent
    / "models"
    / "asr"
    / "qwen3-asr-0.6b-int8"
)
ARCHIVE_NAME = "sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25.tar.bz2"
ARCHIVE_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
    f"asr-models/{ARCHIVE_NAME}"
)
ARCHIVE_SHA256 = "393f8a14e2f5fb96746aaab342997a40641001fbd5bf9592a080a8329178ee96"
ARCHIVE_PATH = MODEL_DIRECTORY.parent / ARCHIVE_NAME
ARCHIVE_TEMP_PATH = ARCHIVE_PATH.with_suffix(ARCHIVE_PATH.suffix + ".part")
MODEL_FILES = {
    "conv_frontend.onnx": "conv_frontend.onnx",
    "encoder.int8.onnx": "encoder.int8.onnx",
    "decoder.int8.onnx": "decoder.int8.onnx",
    "tokenizer/vocab.json": "tokenizer/vocab.json",
    "tokenizer/merges.txt": "tokenizer/merges.txt",
    "tokenizer/tokenizer_config.json": "tokenizer/tokenizer_config.json",
}


def _file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _model_is_installed() -> bool:
    return all((MODEL_DIRECTORY / path).is_file() for path in MODEL_FILES)


def _download_archive() -> None:
    request = urllib.request.Request(
        ARCHIVE_URL,
        headers={"User-Agent": "Tizia-Sherpa-ASR-Installer/1.0"},
    )
    digest = sha256()
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            with ARCHIVE_TEMP_PATH.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
                    digest.update(chunk)
        if digest.hexdigest() != ARCHIVE_SHA256:
            raise ValueError("A verificação SHA-256 do modelo Sherpa-ONNX falhou.")
        os.replace(ARCHIVE_TEMP_PATH, ARCHIVE_PATH)
    except Exception:
        ARCHIVE_TEMP_PATH.unlink(missing_ok=True)
        raise


def _extract_model() -> None:
    expected_names = set(MODEL_FILES)
    found = set()
    MODEL_DIRECTORY.mkdir(parents=True, exist_ok=True)
    with tarfile.open(ARCHIVE_PATH, mode="r:bz2") as archive:
        for member in archive:
            if not member.isfile():
                continue
            name = member.name.replace("\\", "/")
            relative_name = name.split("/", 1)[-1]
            if relative_name not in expected_names:
                continue
            source = archive.extractfile(member)
            if source is None:
                raise ValueError(f"Não foi possível ler o arquivo {relative_name}.")
            destination = MODEL_DIRECTORY / relative_name
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_suffix(destination.suffix + ".part")
            with source, temporary.open("wb") as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
            os.replace(temporary, destination)
            found.add(relative_name)

    missing = expected_names - found
    if missing:
        raise ValueError(
            "O pacote Sherpa-ONNX não contém os arquivos necessários: "
            + ", ".join(sorted(missing))
        )


def main() -> None:
    if _model_is_installed():
        print("Modelo Sherpa-ONNX Qwen3-ASR já instalado.")
        return

    ARCHIVE_PATH.parent.mkdir(parents=True, exist_ok=True)
    if ARCHIVE_PATH.is_file() and _file_hash(ARCHIVE_PATH) != ARCHIVE_SHA256:
        ARCHIVE_PATH.unlink()
    if not ARCHIVE_PATH.is_file():
        print("Baixando modelo Qwen3-ASR int8 do Sherpa-ONNX (aprox. 879 MB).")
        _download_archive()

    print("Verificando e instalando os arquivos do modelo.")
    _extract_model()
    ARCHIVE_PATH.unlink()
    print("Modelo Sherpa-ONNX Qwen3-ASR pt-BR instalado e verificado.")


if __name__ == "__main__":
    main()
