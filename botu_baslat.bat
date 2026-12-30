@echo off
title Kick Bot
cd /d "%~dp0"

if not exist ".env" (
  echo .env dosyasi bulunamadi.
  echo Once .env.example dosyasini kopyalayip adini .env yapin.
  echo Sonra KICK_CHANNEL ve KICK_BEARER_TOKEN alanlarini doldurun.
  echo.
  pause
  exit /b 1
)

python "%~dp0bot.py"
echo.
echo Bot durdu. Kapatmak icin bir tuse basin...
pause > nul
