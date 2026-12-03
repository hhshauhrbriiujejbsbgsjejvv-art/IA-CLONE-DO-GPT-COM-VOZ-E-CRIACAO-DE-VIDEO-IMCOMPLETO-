@echo off
setlocal
cd /d "%~dp0"

title Inicializador da TIZIA
echo Iniciando a TIZIA...
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo ERRO: Python nao foi encontrado no PATH.
  pause
  exit /b 1
)

if not exist "%~dp0motor\runtime\llama-server.exe" (
  echo ERRO: O runtime local nao foi encontrado em motor\runtime.
  pause
  exit /b 1
)

if not exist "%~dp0motor\models\qwen2.5-1.5b-instruct-q4_k_m.gguf" (
  echo ERRO: O modelo local nao foi encontrado em motor\models.
  pause
  exit /b 1
)

if not exist "C:\xampp\php\php.exe" (
  echo ERRO: O PHP do XAMPP nao foi encontrado em C:\xampp\php\php.exe.
  pause
  exit /b 1
)

powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 'http://127.0.0.1:8765/api/health' | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
if errorlevel 1 (
  start "TIZIA Motor" /d "%~dp0" cmd /k "python -m motor --host 127.0.0.1 --port 8765"
)

powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 'http://127.0.0.1:8766/' | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
if errorlevel 1 (
  start "TIZIA Chat" /d "%~dp0" cmd /k ""C:\xampp\php\php.exe" -S 127.0.0.1:8766 -t "%~dp0" "%~dp0php-router.php""
)

set READY=0
for /l %%I in (1,1,60) do (
  powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 'http://127.0.0.1:8766/' | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
  if not errorlevel 1 (
    set READY=1
    goto chat_ready
  )
  timeout /t 1 /nobreak >nul
)

:chat_ready
if "%READY%"=="1" (
  start "" "http://127.0.0.1:8766/"
  echo.
  echo TIZIA iniciada. Voce pode fechar esta janela.
) else (
  echo ERRO: O servidor da interface nao iniciou em http://127.0.0.1:8766/
  pause
  exit /b 1
)

endlocal
