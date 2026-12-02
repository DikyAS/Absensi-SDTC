@echo off
REM Pakai file ini bila jendela aplikasi tampil kosong: aplikasi dibuka di peramban biasa.
chcp 65001 >nul
cd /d "%~dp0"
call jalankan_absensi.bat --peramban
