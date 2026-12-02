"""Pembaruan skema database: selalu ada backup sebelum migrasi, dan data dari versi lebih baru tidak dibuka versi lama."""
import os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from absensi import db as D

class TestMigrasi(unittest.TestCase):
    def setUp(self): self.skema, self.mig = D.SKEMA_VERSI, dict(D.MIGRASI)
    def tearDown(self): D.SKEMA_VERSI, D.MIGRASI = self.skema, self.mig

    def test_migrasi_dengan_backup_pengaman_dan_data_utuh(self):
        f = tempfile.mkdtemp(); p = os.path.join(f, "x.db"); d = D.DB(p); d.simpan_guru({"id": "K001", "nama": "Ayu"}); d.upsert_absensi(__import__("datetime").date(2025, 11, 3), "K001", "07:30", "15:00", "", ""); d.tutup()
        D.SKEMA_VERSI = 3
        D.MIGRASI = {2: lambda c: c.execute("ALTER TABLE guru ADD COLUMN foto TEXT"), 3: lambda c: c.execute("CREATE TABLE tambahan(a TEXT)")}
        d = D.DB(p)                                                                                  # dibuka dengan program "versi baru"
        self.assertEqual(d.con.execute("PRAGMA user_version").fetchone()[0], 3)
        self.assertIn("foto", [r[1] for r in d.con.execute("PRAGMA table_info(guru)")])
        self.assertEqual(d.gurus()[0]["nama"], "Ayu"); self.assertEqual(len(d.absensi_semua()), 1)     # data lama utuh
        b = sorted(os.listdir(os.path.join(f, "Backup Absensi Guru"))); self.assertEqual(len(b), 2, b)
        self.assertTrue(b[0].endswith("sebelum-migrasi-v2.db") and b[1].endswith("sebelum-migrasi-v3.db"))
        lama = sqlite3.connect(os.path.join(f, "Backup Absensi Guru", b[0])); self.assertEqual(lama.execute("PRAGMA user_version").fetchone()[0], 1)      # backup = keadaan sebelum migrasi
        self.assertEqual(lama.execute("SELECT COUNT(*) FROM absensi").fetchone()[0], 1); lama.close(); d.tutup()

    def test_database_baru_tidak_perlu_backup(self):
        D.SKEMA_VERSI = 2; D.MIGRASI = {2: lambda c: c.execute("ALTER TABLE guru ADD COLUMN foto TEXT")}
        f = tempfile.mkdtemp(); d = D.DB(os.path.join(f, "baru.db")); self.assertEqual(d.con.execute("PRAGMA user_version").fetchone()[0], 2); self.assertFalse(os.path.isdir(os.path.join(f, "Backup Absensi Guru"))); d.tutup()

    def test_data_dari_versi_lebih_baru_ditolak_tanpa_diubah(self):
        f = tempfile.mkdtemp(); p = os.path.join(f, "x.db"); D.SKEMA_VERSI = 2; D.MIGRASI = {2: lambda c: None}; D.DB(p).tutup()
        isi = open(p, "rb").read(); D.SKEMA_VERSI = 1                                                   # program lama membuka data skema 2
        with self.assertRaises(D.DatabaseLebihBaru): D.DB(p)
        self.assertEqual(open(p, "rb").read(), isi)

    def test_migrasi_belum_tersedia_menolak_dengan_jelas(self):
        f = tempfile.mkdtemp(); p = os.path.join(f, "x.db"); D.DB(p).tutup(); D.SKEMA_VERSI = 2; D.MIGRASI = {}
        with self.assertRaises(RuntimeError): D.DB(p)

if __name__ == "__main__": unittest.main()
