"""Titik masuk program (dipakai PyInstaller dan jalankan_absensi.bat). Galat apa pun ditampilkan, tidak hilang diam-diam."""
import sys, traceback

def utama():
    if "--uji" in sys.argv:
        from absensi.launcher import uji_mandiri
        sys.exit(uji_mandiri())
    from absensi.launcher import jalankan
    jalankan(tanpa_jendela="--tanpa-jendela" in sys.argv, peramban="--peramban" in sys.argv)

if __name__ == "__main__":
    try:
        utama()
    except Exception:
        pesan = traceback.format_exc()
        print("\n=== TERJADI KESALAHAN ===\n" + pesan)
        try:
            import os
            from absensi.launcher import folder_data
            os.makedirs(folder_data(), exist_ok=True)
            with open(os.path.join(folder_data(), "galat.log"), "a", encoding="utf-8") as f: f.write(pesan + "\n")
        except Exception: pass
        if sys.stdin and sys.stdin.isatty():
            try: input("\nTekan Enter untuk menutup...")
            except EOFError: pass
        sys.exit(1)
