@echo off
REM Membangun aplikasi Windows (.exe) dari kode sumber. Jalankan di komputer Windows yang sudah ada Python 3.10+ dan internet.
chcp 65001 >nul
title Bangun Absensi Guru (.exe)
cd /d "%~dp0"
echo ============================================
echo   MEMBANGUN ABSENSI GURU UNTUK WINDOWS
echo ============================================
where py >nul 2>nul
if %errorlevel%==0 (set PY=py -3) else (set PY=python)
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python belum terpasang. Pasang dari python.org ^(centang Add python.exe to PATH^) lalu jalankan lagi.
  pause
  exit /b 1
)
echo.
echo [1/5] Memasang pustaka ^(perlu internet^)...
%PY% -m pip install -r requirements-build.txt --disable-pip-version-check
if errorlevel 1 ( echo GAGAL memasang pustaka. Periksa internet. & pause & exit /b 1 )
echo.
echo [2/5] Menjalankan tes logika...
%PY% -m unittest tests.test_logic_golden tests.test_actions tests.test_import_real tests.test_db_asing tests.test_migrasi tests.test_pembaruan
if errorlevel 1 ( echo Tes GAGAL. Kirim pesan di atas agar diperbaiki. & pause & exit /b 1 )
echo.
echo [3/5] Membangun AbsensiGuru.exe dengan PyInstaller ^(beberapa menit^)...
%PY% -m PyInstaller --noconfirm --clean --windowed --name AbsensiGuru --add-data "absensi\static;absensi\static" --collect-data reportlab jalankan_absensi.py
if errorlevel 1 ( echo PyInstaller GAGAL. Kirim pesan di atas agar diperbaiki. & pause & exit /b 1 )
echo.
echo [4/5] Menguji AbsensiGuru.exe hasil build...
del "%TEMP%\absensi_uji.txt" 2>nul
start "" /wait "dist\AbsensiGuru\AbsensiGuru.exe" --uji
if exist "%TEMP%\absensi_uji.txt" type "%TEMP%\absensi_uji.txt"
findstr /c:"UJI OK" "%TEMP%\absensi_uji.txt" >nul 2>nul
if errorlevel 1 ( echo. & echo UJI EXE GAGAL. Kirim isi hasil uji di atas agar diperbaiki. & pause & exit /b 1 )
echo.
echo [5/5] Membuat zip portabel...
powershell -NoProfile -Command "Compress-Archive -Path 'dist\AbsensiGuru\*' -DestinationPath 'AbsensiGuru-portabel.zip' -Force"
echo.
echo ============================================
echo   SELESAI
echo   Program : dist\AbsensiGuru\AbsensiGuru.exe
echo   Zip     : AbsensiGuru-portabel.zip  ^(salin ke komputer lain, ekstrak, klik AbsensiGuru.exe^)
echo   Komputer tujuan TIDAK perlu Python.
echo   Installer ^(opsional^): buka installer.iss dengan Inno Setup lalu klik Compile.
echo ============================================
pause
