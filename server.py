import argparse
import logging
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

from .api import create_server


def _voice_worker_ready() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8768/health", timeout=1) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _start_voice_worker() -> subprocess.Popen[bytes] | None:
    motor_directory = Path(__file__).resolve().parent
    project_root = motor_directory.parent
    python = motor_directory / "tts-runtime" / "Scripts" / "python.exe"
    model = motor_directory / "models" / "voice" / "kokoro-v1.0.int8.onnx"
    voices = motor_directory / "models" / "voice" / "voices-v1.0.bin"
    if not python.is_file() or not model.is_file() or not voices.is_file():
        print(
            "Voz própria ainda não instalada. Para ativá-la, execute "
            "motor\\instalar-voz-tizia.bat."
        )
        return None
    if _voice_worker_ready():
        print("Voz local da TÍZIA já está ativa em 127.0.0.1:8768.")
        return None

    try:
        process = subprocess.Popen(
            [str(python), "-m", "motor.voice_worker"],
            cwd=str(project_root),
            stdout=sys.stdout,
            stderr=sys.stderr,
        )
    except OSError:
        logging.exception("Não foi possível iniciar o serviço local de voz.")
        return None

    for _ in range(60):
        if process.poll() is not None:
            logging.error("O serviço local de voz encerrou antes de ficar pronto.")
            return None
        if _voice_worker_ready():
            print("Voz feminina local da TÍZIA ativa em 127.0.0.1:8768.")
            return process
        time.sleep(0.5)

    logging.error("O serviço local de voz não ficou pronto no tempo esperado.")
    process.terminate()
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Inicia a API local da TÍZIA.")
    parser.add_argument("--host", default="127.0.0.1", help="Endereço local (127.0.0.1).")
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("TIZIA_PORT", "8765")),
        help="Porta HTTP local (padrão: 8765).",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    voice_process = _start_voice_worker()
    try:
        server = create_server(args.host, args.port)
        print(f"Motor da TÍZIA disponível em http://127.0.0.1:{args.port}")
        if not server.engine.model.available:
            print("Sem modelo de linguagem. Conversas gerais usarão pesquisa; código não será inventado.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nEncerrando o motor da TÍZIA.")
        finally:
            server.server_close()
    finally:
        if voice_process is not None and voice_process.poll() is None:
            voice_process.terminate()
            try:
                voice_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                voice_process.kill()


if __name__ == "__main__":
    main()
