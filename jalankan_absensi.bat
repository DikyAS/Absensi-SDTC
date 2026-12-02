@echo off
chcp 65001 >nul
title Absensi Guru
cd /d "%~dp0"
echo ============================================
echo   ABSENSI GURU  (jangan tutup jendela hitam ini)
echo ============================================
where py >nul 2>nul
if %errorlevel%==0 (set PY=py -3) else (set PY=python)
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python belum terpasang. Unduh dari https://www.python.org/downloads/
  echo lalu centang "Add python.exe to PATH" saat memasang, kemudian jalankan file ini lagi.
  pause
  exit /b 1
)
%PY% -c "import reportlab, openpyxl" >nul 2>nul
if errorlevel 1 (
  echo Memasang pustaka yang dibutuhkan ^(perlu internet, hanya sekali^)...
  %PY% -m pip install -r requirements.txt --disable-pip-version-check
  %PY% -c "import reportlab, openpyxl" >nul 2>nul
  if errorlevel 1 (
    echo.
    echo GAGAL memasang pustaka. Periksa koneksi internet, lalu jalankan file ini lagi.
    pause
    exit /b 1
  )
)
echo Menjalankan aplikasi... jendela akan terbuka sebentar lagi.
%PY% jalankan_absensi.py %*
if errorlevel 1 (
  echo.
  echo Aplikasi berhenti karena ada kesalahan ^(lihat pesan di atas^).
  pause
)
