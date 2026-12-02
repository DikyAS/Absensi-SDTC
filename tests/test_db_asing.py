"""Berkas database milik program lain tidak boleh diubah; aplikasi memakai berkasnya sendiri."""
import os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from absensi.db import DB, DatabaseAsing
from absensi import launcher

class TestAsing(unittest.TestCase):
    def buat_asing(self, folder):
        p = os.path.join(folder, "absensi.db"); c = sqlite3.connect(p)
        c.execute("CREATE TABLE pengaturan(id INTEGER PRIMARY KEY, a TEXT, b TEXT, c TEXT, d TEXT, e TEXT, f TEXT, g TEXT, h TEXT, i TEXT, j TEXT, k TEXT)")
        c.execute("INSERT INTO pengaturan VALUES(1,'x','y','z','a','b','c','d','e','f','g','h')"); c.execute("CREATE TABLE karyawan(id INTEGER, nama TEXT)"); c.commit(); c.close()
        return p, open(p, "rb").read()

    def test_db_asing_ditolak_dan_tidak_diubah(self):
        f = tempfile.mkdtemp(); p, isi = self.buat_asing(f)
        with self.assertRaises(DatabaseAsing): DB(p)
        self.assertEqual(open(p, "rb").read(), isi)

    def test_peluncur_memakai_berkas_sendiri(self):
        f = tempfile.mkdtemp(); p, isi = self.buat_asing(f); db = launcher.buka_db(f)
        self.assertTrue(db.path.endswith("absensi_guru.db")); db.simpan_guru({"id": "K001", "nama": "Uji"}); db.tutup()
        self.assertEqual(open(p, "rb").read(), isi)                                          # berkas asing utuh
        db2 = launcher.buka_db(f); self.assertEqual([g["id"] for g in db2.gurus()], ["K001"]); db2.tutup()   # dibuka lagi: data kita terbaca

    def test_berkas_lama_versi_awal_tetap_dikenali(self):
        f = tempfile.mkdtemp(); p = os.path.join(f, "absensi.db"); db = DB(p); db.simpan_guru({"id": "K001", "nama": "Lama"}); db.tutup()
        c = sqlite3.connect(p); c.execute("PRAGMA application_id=0"); c.commit(); c.close()        # meniru berkas dari versi awal (tanpa penanda)
        db2 = launcher.buka_db(f); self.assertTrue(db2.path.endswith("absensi.db")); self.assertEqual(db2.gurus()[0]["nama"], "Lama")

    def test_backup_tidak_menyentuh_berkas_program_lain(self):
        f = tempfile.mkdtemp(); db = DB(os.path.join(f, "t.db")); db.simpan_guru({"id": "K001", "nama": "A"}); b = db.folder_backup()
        asing = os.path.join(b, "absensi-20200101-000000-lain.db"); open(asing, "w").write("milik program lain")
        for i in range(35): db.backup(f"uji{i:02d}", simpan=30)
        self.assertTrue(os.path.isfile(asing)); self.assertEqual(len([x for x in os.listdir(b) if x.startswith("absensiguru-")]), 30)
        self.assertIn("Backup Absensi Guru", b)

if __name__ == "__main__": unittest.main()
