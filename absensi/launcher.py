"""Peluncur: membuka database, menjalankan server lokal, membuka jendela aplikasi, dan menutup rapi dengan backup."""
import os, shutil, subprocess, sys, threading, time, webbrowser
from datetime import date
from .db import DB, DatabaseAsing
from . import pembaruan
from .web import buat_server

def folder_data():
    if os.environ.get("ABSENSI_DATA"): return os.environ["ABSENSI_DATA"]
    dok = os.path.join(os.path.expanduser("~"), "Documents"); return os.path.join(dok if os.path.isdir(dok) else os.path.expanduser("~"), "AbsensiGuru")

def buka_jendela(url, paksa_peramban=False):
    """Edge/Chrome dalam mode aplikasi (jendela tanpa tab) bila ada; jika tidak, peramban bawaan."""
    if paksa_peramban: webbrowser.open(url); return False
    kandidat = []
    for env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            kandidat += [os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"), os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")]
    kandidat += [shutil.which(x) or "" for x in ("msedge", "google-chrome", "chromium", "chrome")]
    for exe in kandidat:
        if exe and os.path.isfile(exe):
            try: subprocess.Popen([exe, f"--app={url}", "--window-size=1366,820"]); return True
            except OSError: pass
    webbrowser.open(url); return False

def buka_db(folder):
    """Memakai absensi_guru.db (atau absensi.db versi awal bila milik kita). Berkas milik program lain dilewati dan TIDAK diubah."""
    for nama in ("absensi_guru.db", "absensi.db"):
        p = os.path.join(folder, nama)
        if os.path.isfile(p):
            try: return DB(p)
            except DatabaseAsing: print(f"Catatan: {nama} di folder itu milik program lain, jadi dilewati dan tidak diubah.")
    return DB(os.path.join(folder, "absensi_guru.db"))

def _periksa_otomatis(app):
    """Hanya bila pengguna mengaktifkannya di menu Pembaruan. Galat jaringan diabaikan tanpa suara."""
    time.sleep(4)
    try:
        p = app.db.pengaturan()
        if p.get("pembaruan_otomatis") == "1" and pembaruan.repo_valid(p.get("repo_pembaruan")):
            info = pembaruan.periksa(p["repo_pembaruan"])
            if info["ada"]: app.pembaruan = {"versi": info["versi"]}
    except Exception: pass

def _amankan_keluaran(folder):
    """Aplikasi tanpa konsol (PyInstaller --windowed) tidak punya stdout/stderr; arahkan galat ke galat.log agar mudah ditelusuri."""
    if getattr(sys, "frozen", False) or sys.stderr is None:
        try: sys.stderr = open(os.path.join(folder, "galat.log"), "a", encoding="utf-8", buffering=1)
        except OSError: sys.stderr = open(os.devnull, "w")
    if sys.stdout is None: sys.stdout = open(os.devnull, "w")

def jalankan(tanpa_jendela=False, port=0, peramban=False):
    folder = folder_data(); os.makedirs(folder, exist_ok=True); _amankan_keluaran(folder); db = buka_db(folder)
    if db.gurus() or db.absensi_semua(): db.backup("otomatis-buka")
    srv, app = buat_server(db, port); url = f"http://127.0.0.1:{srv.server_address[1]}/"
    threading.Thread(target=srv.serve_forever, daemon=True).start(); threading.Thread(target=_periksa_otomatis, args=(app,), daemon=True).start()
    print(f"Absensi Guru berjalan di {url}\nData: {folder}\nTutup jendela aplikasi (atau menu 'Keluar dari aplikasi') untuk menghentikan.")
    mode_app = False
    if not tanpa_jendela: mode_app = buka_jendela(url, peramban)
    print("Jika jendela tidak muncul atau kosong, buka alamat ini di Chrome atau Edge:  " + url)
    mulai = time.time()
    tunggu = float(os.environ.get("ABSENSI_TUNGGU_PING", "15")); sudah_cadangan = False
    while not app.berhenti.is_set():
        time.sleep(1)
        if mode_app and not sudah_cadangan and not app.ping and time.time() - mulai > tunggu:
            sudah_cadangan = True                                       # jendela aplikasi tidak tersambung: pakai peramban biasa
            print("Jendela aplikasi tidak tersambung. Membuka di peramban biasa...")
            webbrowser.open(url)
        if app.ping and time.time() - app.ping > 150: break          # jendela sudah ditutup
        if not app.ping and time.time() - mulai > 600: break          # tidak pernah dibuka
    try:
        if db.gurus() or db.absensi_semua(): db.backup("otomatis-tutup")
    finally:
        srv.shutdown(); db.tutup()
        for aksi in app.setelah_keluar:                              # mis. menjalankan pemasang pembaruan setelah data ditutup rapi
            try: aksi()
            except Exception: import traceback; traceback.print_exc()


def uji_mandiri():
    """Uji cepat untuk .exe hasil build: memastikan server, berkas tampilan (static), PDF, dan Excel berfungsi. Hasil ditulis ke %TEMP%\\absensi_uji.txt."""
    import tempfile, traceback, urllib.request
    from datetime import date
    hasil, ok = [], True
    def cek(nama, kondisi):
        nonlocal ok
        hasil.append(("OK    " if kondisi else "GAGAL ") + nama); ok = ok and bool(kondisi)
    try:
        folder = tempfile.mkdtemp(prefix="absensi_uji_"); db = DB(os.path.join(folder, "uji.db"))
        db.simpan_guru({"id": "K001", "nama": "Guru Uji"}); db.tambah_versi("K001", None, [1, 1, 1, 1, 1, 0]); db.upsert_absensi(date(2025, 11, 3), "K001", "07:45", "15:00", "", "")
        srv, app = buat_server(db); threading.Thread(target=srv.serve_forever, daemon=True).start(); base = f"http://127.0.0.1:{srv.server_address[1]}"
        for path, tipe, kata in (("/tes", "text/plain", "berjalan"), ("/input?tgl=2025-11-03", "text/html", "Input Harian"), ("/static/app.css", "text/css", "--navy"), ("/static/app.js", "javascript", "kirim"),
                                 ("/rekap?bulan=2025-11", "text/html", "Guru Uji"), ("/dashboard?bulan=2025-11", "text/html", "Guru Aktif"), ("/pdf/bulanan?bulan=2025-11", "application/pdf", None),
                                 ("/pdf/guru?id=K001&bulan=2025-11", "application/pdf", None), ("/export/rekap.xlsx?bulan=2025-11", "spreadsheetml", None)):
            r = urllib.request.urlopen(base + path); data = r.read()
            cek(path, tipe in (r.headers.get("Content-Type") or "") and ((len(data) > 500) if kata is None else (kata.encode() in data)))
        srv.shutdown(); db.tutup()
    except Exception:
        ok = False; hasil.append("GAGAL pengecualian:\n" + traceback.format_exc())
    teks = "\n".join(hasil) + ("\nUJI OK" if ok else "\nUJI GAGAL")
    try:
        with open(os.path.join(tempfile.gettempdir(), "absensi_uji.txt"), "w", encoding="utf-8") as f: f.write(teks)
    except OSError: pass
    try: print(teks)
    except Exception: pass
    return 0 if ok else 1
