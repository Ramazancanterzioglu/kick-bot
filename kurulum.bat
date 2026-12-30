@echo off
title Kick Bot Kurulum
cd /d "%~dp0"
echo Paketler kuruluyor...
python -m pip install -r requirements.txt
echo.
if not exist ".env" (
  copy ".env.example" ".env" > nul
  echo .env dosyasi olusturuldu.
  echo Lutfen .env dosyasini acip KICK_CHANNEL ve KICK_BEARER_TOKEN alanlarini doldurun.
) else (
  echo .env zaten var. Kick bilgilerinizin dolu oldugundan emin olun.
)
echo.
echo Kurulum bitti. Botu acmak icin botu_baslat.bat dosyasina cift tiklayin.
pause
