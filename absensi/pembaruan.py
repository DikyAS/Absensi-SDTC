"""Pembaru aplikasi lewat Rilis GitHub. Hanya bekerja bila pengguna menekan 'Periksa pembaruan' (atau mengaktifkan pemeriksaan saat dibuka).
Tidak ada data guru yang dikirim; yang diminta hanya informasi rilis dan berkas pemasang. Berkas diverifikasi dengan SHA256."""
from __future__ import annotations
import hashlib, json, os, re, subprocess, sys, tempfile, urllib.error, urllib.parse, urllib.request
from . import VERSION

API_BASE = "https://api.github.com"
HOST_DIIZINKAN = {"github.com", "api.github.com", "objects.githubusercontent.com", "github-releases.githubusercontent.com", "release-assets.githubusercontent.com"}
NAMA_PEMASANG, NAMA_ZIP, NAMA_SUMS = "AbsensiGuru-Setup.exe", "AbsensiGuru-portabel.zip", "SHA256SUMS.txt"
POLA_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

class PembaruanError(Exception):
    """Pesan sudah berbahasa Indonesia dan aman ditampilkan ke pengguna."""

def versi_tuple(s):
    s = str(s or "").strip().lstrip("vV"); angka = []
    for bagian in s.split("."):
        m = re.match(r"\d+", bagian)
        if not m: break
        angka.append(int(m.group()))
    return tuple(angka) or (0,)

def lebih_baru(baru, sekarang): return versi_tuple(baru) > versi_tuple(sekarang)

def repo_valid(repo): return bool(POLA_REPO.match((repo or "").strip()))

def jenis_pemasangan():
    """'terpasang' (hasil installer), 'portabel' (.exe dari zip), atau 'sumber' (dijalankan dari kode Python)."""
    if not getattr(sys, "frozen", False): return "sumber"
    return "terpasang" if os.path.isfile(os.path.join(os.path.dirname(sys.executable), "unins000.exe")) else "portabel"

class _PengalihAman(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if (urllib.parse.urlparse(newurl).hostname or "") not in HOST_DIIZINKAN: raise PembaruanError("Pengalihan ke alamat yang tidak dipercaya ditolak.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def _buka(url, timeout=15):
    host = urllib.parse.urlparse(url).hostname or ""
    if host not in HOST_DIIZINKAN: raise PembaruanError("Alamat unduhan tidak dikenal, dibatalkan demi keamanan.")
    req = urllib.request.Request(url, headers={"User-Agent": f"AbsensiGuru/{VERSION}", "Accept": "application/vnd.github+json"})
    try: return urllib.request.build_opener(_PengalihAman).open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code == 404: raise PembaruanError("Repositori tidak ditemukan atau belum punya Rilis. Pastikan nama repositori benar, repositorinya publik, dan sudah ada rilis.")
        if e.code in (403, 429): raise PembaruanError("GitHub membatasi permintaan untuk sementara. Coba lagi beberapa menit lagi.")
        raise PembaruanError(f"GitHub menjawab galat {e.code}.")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise PembaruanError("Tidak dapat terhubung ke GitHub. Periksa koneksi internet. Data Anda tidak berubah.")

def ambil_rilis(repo):
    if not repo_valid(repo): raise PembaruanError("Nama repositori harus berbentuk pemilik/nama-repo, contoh: sekolah/absensi-guru.")
    with _buka(f"{API_BASE}/repos/{repo.strip()}/releases/latest") as r: data = json.loads(r.read().decode("utf-8"))
    return {"tag": data.get("tag_name", ""), "versi": str(data.get("tag_name", "")).lstrip("vV"), "catatan": (data.get("body") or "").strip(), "tanggal": (data.get("published_at") or "")[:10],
            "aset": {a["name"]: a["browser_download_url"] for a in data.get("assets", []) if a.get("name") and a.get("browser_download_url")}}

def periksa(repo, versi_sekarang=VERSION):
    """Mengembalikan {'ada': bool, 'versi', 'catatan', 'tanggal', 'rilis'}. Melempar PembaruanError bila gagal."""
    r = ambil_rilis(repo)
    if not r["versi"]: raise PembaruanError("Rilis terbaru tidak memiliki nomor versi.")
    return {"ada": lebih_baru(r["versi"], versi_sekarang), "versi": r["versi"], "catatan": r["catatan"], "tanggal": r["tanggal"], "rilis": r}

def hash_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blok in iter(lambda: f.read(1 << 20), b""): h.update(blok)
    return h.hexdigest()

def ambil_sha(teks, nama):
    """Baca berkas SHA256SUMS.txt berformat '<hash>  <nama berkas>'."""
    for baris in teks.splitlines():
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", baris)
        if m and m.group(2) == nama: return m.group(1).lower()
    return None

def _unduh(url, tujuan):
    with _buka(url, timeout=60) as r, open(tujuan, "wb") as f:
        while True:
            blok = r.read(1 << 20)
            if not blok: break
            f.write(blok)

def siapkan_pemasangan(rilis, jenis, folder):
    """Mengunduh berkas yang sesuai lalu memverifikasi SHA256. Mengembalikan path berkas; berkas rusak dihapus."""
    nama = NAMA_PEMASANG if jenis == "terpasang" else NAMA_ZIP; aset = rilis["aset"]
    if nama not in aset or NAMA_SUMS not in aset: raise PembaruanError(f"Rilis ini tidak menyertakan {nama} dan {NAMA_SUMS}, sehingga tidak dapat diverifikasi. Pasang manual dari halaman GitHub.")
    os.makedirs(folder, exist_ok=True)
    with _buka(aset[NAMA_SUMS]) as r: harapan = ambil_sha(r.read().decode("utf-8", "replace"), nama)
    if not harapan: raise PembaruanError(f"{NAMA_SUMS} tidak memuat checksum untuk {nama}. Dibatalkan.")
    tujuan = os.path.join(folder, nama); _unduh(aset[nama], tujuan)
    if hash_sha256(tujuan) != harapan:
        os.remove(tujuan); raise PembaruanError("Berkas unduhan rusak atau tidak cocok dengan checksum. Pemasangan dibatalkan; versi Anda tidak berubah.")
    return tujuan

def perintah_pemasang(path):
    """Pemasang Inno Setup dalam mode senyap; aplikasi dibuka lagi oleh pemasang sesudah selesai."""
    return [path, "/SILENT", "/SP-", "/NORESTART", "/CLOSEAPPLICATIONS"]

def jalankan_terpisah(perintah):
    kw = {"close_fds": True}
    if os.name == "nt": kw["creationflags"] = 0x00000008 | 0x00000200      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(perintah, **kw)
