"""Pembaru: periksa rilis, unduh, verifikasi checksum, keamanan alamat, dan alur lewat aplikasi (GitHub palsu di komputer lokal)."""
import hashlib, json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
from absensi import pembaruan as P, VERSION
from absensi.db import DB
from absensi.web import buat_server

ISI = {"AbsensiGuru-Setup.exe": b"PEMASANG" * 500, "AbsensiGuru-portabel.zip": b"ZIPPORTABEL" * 500}
KEADAAN = {"sums_salah": False, "tanpa_sums": False}

class GitHubPalsu(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        port = self.server.server_address[1]
        if self.path == "/repos/uji/absensi/releases/latest":
            aset = [{"name": n, "browser_download_url": f"http://127.0.0.1:{port}/dl/{n}"} for n in list(ISI) + ([] if KEADAAN["tanpa_sums"] else ["SHA256SUMS.txt"])]
            return self._json({"tag_name": "v9.9.0", "body": "Perbaikan uji.\n- hal baru", "published_at": "2030-01-02T10:00:00Z", "assets": aset})
        if self.path == "/repos/uji/kosong/releases/latest": self.send_response(404); self.end_headers(); return
        if self.path == "/dl/SHA256SUMS.txt":
            teks = "".join(f"{('0' * 64) if KEADAAN['sums_salah'] else hashlib.sha256(v).hexdigest()}  {n}\n" for n, v in ISI.items()); return self._kirim(teks.encode())
        if self.path.startswith("/dl/") and self.path[4:] in ISI: return self._kirim(ISI[self.path[4:]])
        if self.path == "/dl/redir": self.send_response(302); self.send_header("Location", "http://jahat.example/x.exe"); self.end_headers(); return
        self.send_response(404); self.end_headers()
    def _json(self, o): self._kirim(json.dumps(o).encode(), "application/json")
    def _kirim(self, b, tipe="application/octet-stream"): self.send_response(200); self.send_header("Content-Type", tipe); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

class TestPembaruan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gh = ThreadingHTTPServer(("127.0.0.1", 0), GitHubPalsu); threading.Thread(target=cls.gh.serve_forever, daemon=True).start()
        cls.api_lama, cls.host_lama = P.API_BASE, set(P.HOST_DIIZINKAN); P.API_BASE = f"http://127.0.0.1:{cls.gh.server_address[1]}"; P.HOST_DIIZINKAN.add("127.0.0.1")
    @classmethod
    def tearDownClass(cls): P.API_BASE = cls.api_lama; P.HOST_DIIZINKAN.clear(); P.HOST_DIIZINKAN.update(cls.host_lama); cls.gh.shutdown()
    def setUp(self): KEADAAN.update(sums_salah=False, tanpa_sums=False)

    def test_periksa_dan_perbandingan_versi(self):
        r = P.periksa("uji/absensi", "1.0.0"); self.assertTrue(r["ada"]); self.assertEqual((r["versi"], r["tanggal"]), ("9.9.0", "2030-01-02")); self.assertIn("hal baru", r["catatan"])
        self.assertFalse(P.periksa("uji/absensi", "9.9.0")["ada"]); self.assertFalse(P.periksa("uji/absensi", "10.0.0")["ada"])
        self.assertTrue(P.lebih_baru("1.10.0", "1.9.9")); self.assertFalse(P.lebih_baru("1.0", "1.0.0")); self.assertEqual(P.versi_tuple("v2.1.3-beta"), (2, 1, 3))

    def test_galat_yang_ramah(self):
        with self.assertRaises(P.PembaruanError) as c: P.periksa("uji/kosong", "1.0.0")
        self.assertIn("belum punya Rilis", str(c.exception))
        for salah in ("", "tanpa-garis-miring", "a/b/c", "x; rm -rf /", "../etc/passwd"):
            with self.assertRaises(P.PembaruanError): P.periksa(salah, "1.0.0")
        P.API_BASE = "http://127.0.0.1:9"                                                                  # tidak ada server
        try:
            with self.assertRaises(P.PembaruanError) as c: P.periksa("uji/absensi", "1.0.0")
            self.assertIn("Tidak dapat terhubung", str(c.exception))
        finally: P.API_BASE = f"http://127.0.0.1:{self.gh.server_address[1]}"

    def test_unduh_dan_verifikasi_checksum(self):
        rilis = P.periksa("uji/absensi", "1.0.0")["rilis"]; folder = tempfile.mkdtemp()
        for jenis, nama in (("terpasang", "AbsensiGuru-Setup.exe"), ("portabel", "AbsensiGuru-portabel.zip"), ("sumber", "AbsensiGuru-portabel.zip")):
            path = P.siapkan_pemasangan(rilis, jenis, folder); self.assertEqual(os.path.basename(path), nama); self.assertEqual(open(path, "rb").read(), ISI[nama])
        KEADAAN["sums_salah"] = True
        with self.assertRaises(P.PembaruanError) as c: P.siapkan_pemasangan(rilis, "terpasang", folder)
        self.assertIn("checksum", str(c.exception)); self.assertFalse(os.path.exists(os.path.join(folder, "AbsensiGuru-Setup.exe")))      # berkas rusak dihapus

    def test_tanpa_checksum_ditolak(self):
        KEADAAN["tanpa_sums"] = True; rilis = P.periksa("uji/absensi", "1.0.0")["rilis"]
        with self.assertRaises(P.PembaruanError) as c: P.siapkan_pemasangan(rilis, "terpasang", tempfile.mkdtemp())
        self.assertIn("SHA256SUMS.txt", str(c.exception))

    def test_alamat_tidak_dipercaya_ditolak(self):
        with self.assertRaises(P.PembaruanError): P._buka("http://jahat.example/x.exe")
        with self.assertRaises(P.PembaruanError) as c: P._buka(f"http://127.0.0.1:{self.gh.server_address[1]}/dl/redir")                  # pengalihan ke host asing
        self.assertIn("tidak dipercaya", str(c.exception))

    def test_perintah_pemasang(self):
        self.assertEqual(P.perintah_pemasang("C:\\x\\Setup.exe"), ["C:\\x\\Setup.exe", "/SILENT", "/SP-", "/NORESTART", "/CLOSEAPPLICATIONS"])

class TestPembaruanDiAplikasi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        TestPembaruan.setUpClass.__func__(TestPembaruan); cls.tmp = tempfile.mkdtemp(); cls.db = DB(os.path.join(cls.tmp, "t.db")); cls.db.simpan_guru({"id": "K001", "nama": "Ayu"})
        cls.srv, cls.app = buat_server(cls.db); threading.Thread(target=cls.srv.serve_forever, daemon=True).start(); cls.B = f"http://127.0.0.1:{cls.srv.server_address[1]}"
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown(); TestPembaruan.tearDownClass.__func__(TestPembaruan)
    def setUp(self): KEADAAN.update(sums_salah=False, tanpa_sums=False); self.app.pembaruan = None; self.app.setelah_keluar.clear(); self.app.berhenti.clear()
    def post(self, nama, data=None):
        req = urllib.request.Request(f"{self.B}/api/{nama}", data=json.dumps(data or {}).encode(), method="POST", headers={"X-Token": self.app.token, "Content-Type": "application/json"}); return json.loads(urllib.request.urlopen(req).read())

    def test_alur_periksa_dan_pasang_manual(self):
        self.assertIn("Isi dulu", self.post("pembaruan_periksa")["error"])
        self.assertFalse(self.post("pembaruan_simpan", {"repo": "bukan repo"})["ok"])
        self.assertTrue(self.post("pembaruan_simpan", {"repo": "uji/absensi", "otomatis": True})["ok"]); p = self.db.pengaturan(); self.assertEqual((p["repo_pembaruan"], p["pembaruan_otomatis"]), ("uji/absensi", "1"))
        r = self.post("pembaruan_periksa"); self.assertTrue(r["ok"] and r["ada"]); self.assertEqual((r["versi"], r["sekarang"]), ("9.9.0", VERSION)); self.assertEqual(self.app.pembaruan, {"versi": "9.9.0"})
        self.assertIn("Pembaruan tersedia: v9.9.0", urllib.request.urlopen(f"{self.B}/input").read().decode())                      # spanduk di menu
        r = self.post("pembaruan_pasang"); self.assertTrue(r["ok"]); self.assertEqual(r["mode"], "manual"); self.assertEqual(open(r["berkas"], "rb").read(), ISI["AbsensiGuru-portabel.zip"])
        self.assertTrue(any("sebelum-pembaruan" in f for f in self.db.daftar_backup())); self.assertFalse(self.app.berhenti.is_set())
        KEADAAN["sums_salah"] = True; r = self.post("pembaruan_pasang"); self.assertFalse(r["ok"]); self.assertIn("checksum", r["error"])

    def test_pasang_otomatis_menjalankan_pemasang_setelah_keluar(self):
        self.post("pembaruan_simpan", {"repo": "uji/absensi"}); jenis_lama, jalan_lama = P.jenis_pemasangan, P.jalankan_terpisah; panggilan = []
        P.jenis_pemasangan = lambda: "terpasang"; P.jalankan_terpisah = lambda cmd: panggilan.append(cmd)
        try:
            r = self.post("pembaruan_pasang"); self.assertEqual((r["ok"], r["mode"]), (True, "otomatis")); self.assertTrue(self.app.berhenti.is_set()); self.assertEqual(panggilan, [])      # belum jalan sebelum aplikasi keluar
            for aksi in self.app.setelah_keluar: aksi()
            self.assertEqual(len(panggilan), 1); self.assertTrue(panggilan[0][0].endswith("AbsensiGuru-Setup.exe")); self.assertIn("/SILENT", panggilan[0])
        finally: P.jenis_pemasangan, P.jalankan_terpisah = jenis_lama, jalan_lama

    def test_sudah_versi_terbaru(self):
        self.post("pembaruan_simpan", {"repo": "uji/absensi"}); lama = P.lebih_baru; P.lebih_baru = lambda a, b: False
        try:
            self.assertFalse(self.post("pembaruan_periksa")["ada"]); self.assertIn("versi terbaru", self.post("pembaruan_pasang")["error"]); self.assertIsNone(self.app.pembaruan)
        finally: P.lebih_baru = lama

    @unittest.skipIf(sync_playwright is None, "Playwright tidak tersedia")
    def test_halaman_pembaruan_di_peramban(self):
        with sync_playwright() as pw:
            br = pw.chromium.launch(); pg = br.new_page(); galat = []; pg.on("pageerror", lambda e: galat.append(str(e)))
            pg.goto(f"{self.B}/pembaruan"); self.assertIn("Versi saat ini", pg.inner_text("body")); pg.fill("[name=repo]", "uji/absensi"); pg.click("#b-periksa"); pg.wait_for_selector("text=Versi 9.9.0 tersedia")
            self.assertIn("hal baru", pg.inner_text("#hasil")); pg.click("text=Unduh dan pasang versi 9.9.0"); pg.wait_for_selector(".modal.buka"); self.assertIn("Backup dibuat otomatis", pg.inner_text(".modal.buka .isi"))
            pg.click(".modal.buka button:has-text('Pasang')"); pg.wait_for_selector(".modal.buka:has-text('Berkas siap')"); self.assertIn("terverifikasi", pg.inner_text(".modal.buka .isi")); br.close()
        self.assertEqual(galat, [])

if __name__ == "__main__": unittest.main()
