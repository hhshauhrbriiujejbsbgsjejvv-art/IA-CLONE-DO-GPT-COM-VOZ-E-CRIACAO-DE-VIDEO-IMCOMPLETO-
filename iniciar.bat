@echo off
title Motor da TIZIA
cd /d "%~dp0\.."
python -m motor --host 127.0.0.1 --port 8765
if errorlevel 1 (
  echo.
  echo O motor encerrou com erro.
  pause
)
