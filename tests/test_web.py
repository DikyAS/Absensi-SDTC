"""Uji ujung-ke-ujung dengan Chromium tanpa layar: input harian, simpan, muat, hapus, guru baru/keluar, libur semester, keamanan, PDF."""
import os, sys, tempfile, threading, unittest, urllib.request, urllib.error, json, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import date
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
from absensi.web import buat_server
from tests.test_actions import db_golden, isi
from tests import golden_data as G

@unittest.skipIf(sync_playwright is None, "Playwright tidak tersedia")
class TestWeb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = db_golden(); isi(cls.db, G.bangun()[1]); cls.srv, cls.app = buat_server(cls.db); cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start(); cls.B = f"http://127.0.0.1:{cls.port}"
        cls.pw = sync_playwright().start(); cls.br = cls.pw.chromium.launch(); cls.galat = []
    @classmethod
    def tearDownClass(cls): cls.br.close(); cls.pw.stop(); cls.srv.shutdown()
    def setUp(self):
        self.ctx = self.br.new_context(viewport={"width": 1366, "height": 820}); self.pg = self.ctx.new_page()
        self.pg.on("response", lambda r: print("HTTP", r.status, r.request.method, r.url) if r.status >= 400 else None); self.pg.on("pageerror", lambda e: self.galat.append(str(e))); self.pg.on("console", lambda m: self.galat.append(m.text) if m.type == "error" else None)
    def tearDown(self): self.ctx.close(); self.assertEqual(self.galat, []); self.galat.clear()

    def klik(self, label, teks=None):
        if teks is not None: self.assertIn(teks, self.pg.inner_text(".modal.buka .isi"))
        self.pg.click(f".modal.buka button:has-text('{label}')"); self.pg.wait_for_timeout(150)
    def baris(self, gid): return self.pg.locator(f"#tabel-input tr[data-id={gid}]")
    def isi_jam(self, gid, kolom, nilai): b = self.baris(gid).locator(f".{kolom}"); b.fill(nilai); b.press("Tab"); self.pg.wait_for_timeout(450)

    def test_alur_input_harian_lengkap(self):
        pg = self.pg; pg.goto(f"{self.B}/input?tgl=2025-12-01"); pg.wait_for_timeout(300)        # Senin, belum ada data
        self.assertIn("Alpa (kosong)", self.baris("K001").locator(".status").inner_text())
        self.isi_jam("K001", "jm", "0745"); self.assertEqual(self.baris("K001").locator(".jm").input_value(), "07:45")      # 0745 -> 07:45
        self.assertEqual(self.baris("K001").locator(".status").inner_text(), "Telat")                                     # jadwal versi baru 07:00
        self.isi_jam("K001", "jp", "15.00"); self.assertEqual(self.baris("K001").locator(".jp").input_value(), "15:00")
        self.baris("K002").locator(".ket").select_option("Sakit"); self.baris("K002").locator(".alasan").fill("Flu"); pg.wait_for_timeout(450)
        self.assertEqual(self.baris("K002").locator(".status").inner_text(), "Sakit")
        self.baris("K003").locator(".ket").select_option("Izin Telat Datang"); pg.wait_for_timeout(450)
        self.assertEqual(self.baris("K003").locator(".status").inner_text(), "Cek jam masuk")
        self.assertIn("3 dari 4", pg.inner_text("#terisi"))                                                                 # K001, K002, K003 terisi; K004 tidak wajib Senin
        self.assertIn("Tidak wajib (jadwal)", self.baris("K004").locator(".catatan").inner_text())
        pg.click("#b-simpan"); pg.wait_for_selector(".modal.buka"); self.klik("OK", "harus disertai jam masuk")                  # kesalahan menahan penyimpanan
        self.assertEqual(self.db.hitung_absensi(date(2025,12,1), date(2025,12,1))["baris"], 0)
        self.baris("K003").locator(".ket").select_option(""); pg.wait_for_timeout(300)
        pg.keyboard.press("Control+s"); pg.wait_for_selector(".modal.buka")
        self.klik("Simpan", "Terisi: 2 guru")                                                                               # konfirmasi + ringkasan
        pg.wait_for_selector(".modal.buka"); self.klik("OK", "baris baru"); pg.wait_for_load_state(); pg.wait_for_timeout(300)
        ada = self.db.absensi_tanggal(date(2025,12,1)); self.assertEqual(ada["K001"]["jam_masuk"], "07:45"); self.assertEqual(ada["K002"]["ket"], "Sakit")
        self.assertEqual(ada["K003"]["ket"], "Alpa"); self.assertEqual(ada["K005"]["ket"], "Alpa"); self.assertNotIn("K004", ada)       # K004 tidak wajib hadir hari Senin: dilewati
        self.assertIn("Sudah ada", pg.inner_text(".info")); self.assertEqual(self.baris("K001").locator(".jm").input_value(), "")        # form kosong setelah simpan
        pg.click("#b-muat"); pg.wait_for_selector(".modal.buka"); self.klik("OK", "guru dimuat"); self.assertEqual(self.baris("K001").locator(".jm").input_value(), "07:45")
        self.assertEqual(self.baris("K002").locator(".ket").input_value(), "Sakit")
        pg.click("#b-hapus"); pg.wait_for_selector(".modal.buka"); self.klik("Hapus", "baris absensi pada tanggal"); pg.wait_for_selector(".modal.buka"); self.klik("OK"); pg.wait_for_load_state()
        self.assertEqual(self.db.hitung_absensi(date(2025,12,1), date(2025,12,1))["baris"], 0)

    def test_draf_dipulihkan_dan_peringatan_ganti_tanggal(self):
        pg = self.pg; pg.goto(f"{self.B}/input?tgl=2025-12-02"); self.isi_jam("K003", "jm", "0730")
        pg.reload(); pg.wait_for_timeout(400); self.assertEqual(self.baris("K003").locator(".jm").input_value(), "07:30"); self.assertTrue(pg.is_visible("#draf"))
        pg.click("#buang-draf"); self.assertEqual(self.baris("K003").locator(".jm").input_value(), "")
        self.isi_jam("K003", "jm", "0730"); pg.fill("#tgl", "2025-12-03"); pg.wait_for_selector(".modal.buka"); self.klik("Batal", "belum disimpan")
        self.assertIn("2025-12-02", pg.url); pg.click("#b-kosong"); pg.wait_for_selector(".modal.buka"); self.klik("Kosongkan")

    def test_guru_baru_keluar_dan_libur_semester(self):
        pg = self.pg; pg.goto(f"{self.B}/guru"); pg.fill("#f-baru [name=nama]", "Guru Uji Baru"); pg.fill("#f-baru [name=mulai]", "2025-11-20"); pg.fill("#f-baru [name=mapel]", "Seni"); pg.click("#b-baru")
        pg.wait_for_selector(".modal.buka"); self.klik("Tambah", "ID: K006"); pg.wait_for_selector(".modal.buka"); self.klik("OK"); pg.wait_for_load_state()
        self.assertEqual(self.db.guru("K006")["mapel"], "Seni"); self.assertEqual(self.db.snapshot().kode_hari("K006", date(2025,11,10)), 0)
        pg.select_option("#f-keluar [name=id]", "K004"); pg.fill("#f-keluar [name=terakhir]", "2025-11-14"); pg.click("#b-keluar"); pg.wait_for_selector(".modal.buka"); self.klik("Tandai keluar", "15/11/2025"); pg.wait_for_selector(".modal.buka"); self.klik("OK"); pg.wait_for_load_state()
        self.assertIn("Keluar mulai 15/11/2025", pg.inner_text("tr:has-text('K004')")); self.assertEqual(self.db.snapshot().kode_hari("K004", date(2025,11,18)), 0)
        pg.click("tr:has-text('K004') >> text=Batalkan keluar"); pg.wait_for_selector(".modal.buka"); self.klik("Batalkan"); pg.wait_for_load_state(); self.assertEqual(self.db.snapshot().kode_hari("K004", date(2025,11,18)), 1)
        pg.goto(f"{self.B}/libur"); pg.fill("#sn", "Libur Uji"); pg.fill("#sd", "2026-01-05"); pg.fill("#ss", "2026-01-09"); pg.click("#sb"); pg.wait_for_selector(".modal.buka"); self.klik("Tambah", "5 hari kalender, 5 hari kerja"); pg.wait_for_load_state()
        self.assertTrue(any(s["nama"] == "Libur Uji" for s in self.db.semester_list()))

    def test_hapus_rentang_dengan_kata_hapus_dan_backup(self):
        pg = self.pg; n0 = self.db.hitung_absensi(date(2025,11,3), date(2025,11,7))["baris"]; self.assertGreater(n0, 0); pg.goto(f"{self.B}/backup")
        pg.fill("#hd", "2025-11-03"); pg.fill("#hs", "2025-11-07"); pg.fill("#hg", "K001"); pg.click("#hb"); pg.wait_for_selector(".modal.buka"); self.klik("Hapus", "dari 03/11/2025 sampai 07/11/2025")
        pg.wait_for_selector(".modal.buka"); self.klik("OK", "5 baris dihapus"); pg.wait_for_load_state()
        self.assertEqual(self.db.hitung_absensi(date(2025,11,3), date(2025,11,7))["baris"], n0 - 5); self.assertTrue(any("sebelum-hapus" in f for f in self.db.daftar_backup()))

    def test_pengaturan_validasi_dan_simpan(self):
        pg = self.pg; pg.goto(f"{self.B}/pengaturan"); pg.fill("[name=jam_masuk]", "25:00"); pg.click("#b"); pg.wait_for_selector(".modal.buka"); self.klik("OK", "Jam masuk tidak valid")
        pg.fill("[name=jam_masuk]", "07:30"); pg.fill("[name=instansi]", "SMP Uji"); pg.click("#b"); pg.wait_for_selector(".modal.buka"); self.klik("OK", "Pengaturan disimpan"); pg.wait_for_load_state()
        self.assertEqual(self.db.pengaturan()["instansi"], "SMP Uji")

    def test_halaman_baca_tampil(self):
        pg = self.pg
        for h, kata in (("rekap?bulan=2025-11", "TOTAL / RATA-RATA"), ("tahunan?tahun=2025", "SEMUA GURU"), ("dashboard?bulan=2025-11", "Guru Aktif"), ("lihat?tgl=2025-11-10", "Jadwal Masuk"),
                        ("profil?id=K001&bulan=2025-11", "Riwayat versi jadwal"), ("jadwal?id=K001", "Berlaku mulai"), ("cuti", "Cuti Tahunan"), ("log", "Aktivitas") if False else ("log", "Waktu")):
            pg.goto(f"{self.B}/{h}"); self.assertIn(kata, pg.inner_text("body"), h)
        pg.goto(f"{self.B}/rekap?bulan=2025-11"); self.assertEqual(pg.inner_text("tr:has-text('K001') td:nth-child(3)"), "17")

    def test_keamanan_dan_unduhan(self):
        def post(url, headers=None, host=None):
            req = urllib.request.Request(url, data=b"{}", method="POST", headers=dict({"Content-Type": "application/json"}, **(headers or {})))
            try: return urllib.request.urlopen(req).status
            except urllib.error.HTTPError as e: return e.code
        self.assertEqual(post(f"{self.B}/api/simpan"), 403)                                           # tanpa token
        self.assertEqual(post(f"{self.B}/api/simpan", {"X-Token": "salah"}), 403)
        self.assertEqual(post(f"{self.B}/api/simpan", {"X-Token": self.app.token}), 200)
        req = urllib.request.Request(f"{self.B}/input", headers={"Host": "jahat.example"})
        with self.assertRaises(urllib.error.HTTPError) as c: urllib.request.urlopen(req)
        self.assertEqual(c.exception.code, 403)
        for path, tipe in (("pdf/bulanan?bulan=2025-11", "application/pdf"), ("pdf/tahunan?tahun=2025", "application/pdf"), ("pdf/persen?tahun=2025", "application/pdf"), ("pdf/guru?id=K001&bulan=2025-11", "application/pdf"),
                           ("pdf/harian?tgl=2025-11-10", "application/pdf"), ("export/absensi.csv", "text/csv"), ("export/rekap.xlsx?bulan=2025-11", "spreadsheetml")):
            r = urllib.request.urlopen(f"{self.B}/{path}"); self.assertIn(tipe, r.headers["Content-Type"]); data = r.read(); self.assertGreater(len(data), 500, path)
            if path.startswith("pdf/"):
                f = tempfile.mktemp(suffix=".pdf"); open(f, "wb").write(data); info = subprocess.run(["pdfinfo", f], capture_output=True, text=True).stdout; os.remove(f)
                self.assertIn("Pages:           1", info, path)                                       # semua laporan satu halaman

if __name__ == "__main__": unittest.main()
