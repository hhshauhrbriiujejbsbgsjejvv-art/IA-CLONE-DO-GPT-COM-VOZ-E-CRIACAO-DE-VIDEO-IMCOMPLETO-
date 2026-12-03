@echo off
setlocal
cd /d "%~dp0"
title Motor da TIZIA - VPS

echo Iniciando somente o motor da TIZIA.
echo O Apache existente nao sera alterado.
echo.

if not exist "%~dp0motor\runtime\llama-server.exe" (
  echo ERRO: runtime nao encontrado:
  echo %~dp0motor\runtime\llama-server.exe
  echo Confira se a pasta motor foi copiada completa para a VPS.
  pause
  exit /b 1
)

if not exist "%~dp0motor\models\qwen2.5-0.5b-instruct-q4_k_m.gguf" (
  echo ERRO: modelo local nao encontrado:
  echo %~dp0motor\models\qwen2.5-0.5b-instruct-q4_k_m.gguf
  echo Confira se a pasta motor foi copiada completa para a VPS.
  pause
  exit /b 1
)

where python.exe >nul 2>&1
if errorlevel 1 (
  echo ERRO: Python nao foi encontrado no PATH desta VPS.
  echo Instale Python 3 e habilite a opcao para adiciona-lo ao PATH.
  pause
  exit /b 1
)

powershell -NoProfile -Command "try { $r=Invoke-RestMethod -TimeoutSec 2 'http://127.0.0.1:8765/api/health'; if ($r.status -eq 'ok') { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
if not errorlevel 1 (
  echo O motor da TIZIA ja esta ativo em 127.0.0.1:8765.
  echo O Apache pode continuar usando o motor existente.
  pause
  exit /b 0
)

echo O motor vai iniciar em 127.0.0.1:8765.
echo Aguarde o modelo carregar. Mantenha esta janela aberta.
echo Para encerrar o motor, pressione Ctrl+C nesta janela.
echo.

python.exe -u -m motor --host 127.0.0.1 --port 8765

set MOTOR_EXIT=%ERRORLEVEL%
echo.
echo O motor da TIZIA foi encerrado com codigo %MOTOR_EXIT%.
pause
exit /b %MOTOR_EXIT%
