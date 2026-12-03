@echo off
setlocal
cd /d "%~dp0\.."
title Instalador da voz local da TIZIA

echo Instalando a voz feminina local da TIZIA.
echo Reserve aproximadamente 2 GB livres durante o download e a instalacao dos modelos.
echo Esta etapa nao inicia o motor nem altera o Apache.
echo.

where py.exe >nul 2>&1
if errorlevel 1 (
  echo ERRO: o inicializador Python "py" nao foi encontrado.
  echo Instale Python 3.12 e habilite o Python Launcher.
  pause
  exit /b 1
)

py -3.12 -c "import sys; print(sys.version)" >nul 2>&1
if errorlevel 1 (
  echo ERRO: Python 3.12 nao esta instalado.
  echo A voz local precisa de Python 3.12; o motor principal pode continuar usando outra versao.
  pause
  exit /b 1
)

if not exist "%~dp0tts-runtime\Scripts\python.exe" (
  py -3.12 -m venv "%~dp0tts-runtime"
  if errorlevel 1 (
    echo ERRO: nao foi possivel criar o ambiente isolado da voz.
    pause
    exit /b 1
  )
)

"%~dp0tts-runtime\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
  echo ERRO: nao foi possivel atualizar o pip no ambiente da voz.
  pause
  exit /b 1
)

"%~dp0tts-runtime\Scripts\python.exe" -m pip install -r "%~dp0requirements-voice.txt"
if errorlevel 1 (
  echo ERRO: nao foi possivel instalar as dependencias da voz.
  pause
  exit /b 1
)

"%~dp0tts-runtime\Scripts\python.exe" -m motor.install_voice
if errorlevel 1 (
  echo ERRO: nao foi possivel baixar e verificar os modelos da voz.
  pause
  exit /b 1
)

"%~dp0tts-runtime\Scripts\python.exe" -m motor.install_asr
if errorlevel 1 (
  echo ERRO: nao foi possivel baixar e verificar o modelo Sherpa-ONNX Qwen3-ASR.
  pause
  exit /b 1
)

echo.
echo Instalacao concluida. Reinicie o motor uma vez para ativar a voz e o reconhecimento.
pause
