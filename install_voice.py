from hashlib import sha256
from pathlib import Path
import os
import urllib.request


MODEL_DIRECTORY = Path(__file__).resolve().parent / "models" / "voice"
ASSETS = (
    (
        "kokoro-v1.0.int8.onnx",
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.int8.onnx",
        "ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c",
    ),
    (
        "voices-v1.0.bin",
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin",
        "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
    ),
)


def download_asset(filename: str, url: str, expected_hash: str) -> None:
    destination = MODEL_DIRECTORY / filename
    if destination.is_file() and _file_hash(destination) == expected_hash:
        print(f"Já verificado: {filename}")
        return

    temporary = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Tizia-Local-Voice-Installer/1.0"},
    )
    digest = sha256()
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            with temporary.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
                    digest.update(chunk)
        if digest.hexdigest() != expected_hash:
            raise ValueError(f"A verificação SHA-256 falhou para {filename}.")
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    print(f"Baixado e verificado: {filename}")


def _file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    MODEL_DIRECTORY.mkdir(parents=True, exist_ok=True)
    for asset in ASSETS:
        download_asset(*asset)
    print("Voz feminina pt-BR da TÍZIA instalada.")


if __name__ == "__main__":
    main()
