import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import date
from absensi import actions as A, logic as L, importer
from absensi.db import DB
from tests import golden_data as G

def db_golden(toleransi=0):
    tmp = tempfile.mkdtemp(); db = DB(os.path.join(tmp, "t.db")); db.set_pengaturan({"toleransi_telat": str(toleransi)})
    for gid, nama in G.GURU: db.simpan_guru({"id": gid, "nama": nama, "jabatan": "Guru"})
    for v in G.VERSI: db.tambah_versi(v["guru_id"], v["mulai"], v["hari"], v["masuk"], v["pulang"])
    for l in G.LIBUR: db.tambah_libur(l["tanggal"], l["ket"])
    for s in G.SEMESTER: db.tambah_semester(s["nama"], s["mulai"], s["selesai"])
    for c in G.CUTI: db.tambah_cuti(c["guru_id"], c["jenis"], c["mulai"], c["selesai"], c["ket"])
    return db

def isi(db, rows):
    for r in rows: db.upsert_absensi(r["tanggal"], r["guru_id"], r["jam_masuk"], r["jam_pulang"], r["ket"], r["alasan"], commit=False)
    db.selesai_tulis()

class TestSimpan(unittest.TestCase):
    def test_database_menghasilkan_angka_kunci_jawaban(self):
        db = db_golden(); isi(db, G.bangun()[1]); rk = {r["id"]: r for r in L.rekap_bulanan(db.snapshot(), 2025, 11)}
        self.assertEqual([rk["K001"][k] for k in L.KOLOM_REKAP], [17,12,1,1,1,0,2, 2,35, 1,40, 1,30, 1,120])

    def form(self, db, tgl, isian):
        return [dict({"guru_id": g["id"], "jam_masuk": "", "jam_pulang": "", "ket": "", "alasan": ""}, **isian.get(g["id"], {})) for g in db.snapshot().gurus]

    def test_alpa_otomatis_dan_dilewati(self):
        db = db_golden(); tgl = "18/11/2025"   # Selasa: K001..K003 wajib (K003 cuti), K004 wajib, K005 wajib; K002 wajib
        f = self.form(db, tgl, {"K001": {"jam_masuk": "0730", "jam_pulang": "1500"}})
        pr = A.simpan_harian(db, tgl, f); self.assertTrue(pr["ok"]); self.assertFalse(pr["disimpan"])
        r = pr["ringkas"]; self.assertEqual((r["terisi"], r["alpa"], r["dilewati_catatan"]), (1, 3, 1))   # K002,K004,K005 Alpa; K003 cuti dilewati
        self.assertEqual(db.hitung_absensi(date(2025,11,18), date(2025,11,18))["baris"], 0)             # pratinjau tidak menulis
        A.simpan_harian(db, tgl, f, konfirmasi=True); ada = db.absensi_tanggal(date(2025,11,18))
        self.assertEqual(sorted(ada), ["K001", "K002", "K004", "K005"]); self.assertEqual(ada["K002"]["ket"], "Alpa"); self.assertEqual(ada["K001"]["jam_masuk"], "07:30")

    def test_simpan_ulang_memperbarui_dan_kosong_tidak_menimpa(self):
        db = db_golden(); tgl = "18/11/2025"
        A.simpan_harian(db, tgl, self.form(db, tgl, {"K001": {"jam_masuk": "07:50", "jam_pulang": "15:00"}}), True)
        pr = A.simpan_harian(db, tgl, self.form(db, tgl, {"K001": {"jam_masuk": "07:20", "jam_pulang": "15:00"}}), True)
        self.assertEqual((pr["ringkas"]["diperbarui"], pr["ringkas"]["dilewati_ada"]), (1, 3))                # K002,K004,K005 sudah Alpa, tidak ditimpa
        self.assertEqual(db.absensi_tanggal(date(2025,11,18))["K001"]["jam_masuk"], "07:20")
        self.assertEqual(db.hitung_absensi(date(2025,11,18), date(2025,11,18))["baris"], 4)

    def test_validasi(self):
        db = db_golden(); tgl = "18/11/2025"
        s0 = db.hitung_absensi(date(2025,1,1), date(2025,12,31))["baris"]
        for isian, kata in (({"K001": {"jam_masuk": "25:99"}}, "jam tidak valid"), ({"K001": {"ket": "Izin Telat Datang"}}, "harus disertai jam masuk"), ({"K001": {"ket": "Cuti Aneh"}}, "keterangan tidak dikenal")):
            r = A.simpan_harian(db, tgl, self.form(db, tgl, isian), True); self.assertFalse(r["ok"]); self.assertIn(kata, r["error"])
        self.assertEqual(db.hitung_absensi(date(2025,1,1), date(2025,12,31))["baris"], s0)
        self.assertFalse(A.simpan_harian(db, "31/02/2025", [])["ok"])
        w = A.simpan_harian(db, "18/11/2025", self.form(db, tgl, {"K001": {"ket": "Sakit"}}))
        self.assertTrue(any("belum ada alasan" in p for p in w["peringatan"]))
        w = A.simpan_harian(db, "16/11/2025", self.form(db, "16/11/2025", {})); self.assertTrue(any("akhir pekan" in p for p in w["peringatan"]))

    def test_hapus_rentang(self):
        db = db_golden(); isi(db, G.bangun()[1]); total = db.hitung_absensi(date(2025,1,1), date(2025,12,31))["baris"]
        self.assertFalse(A.hapus_rentang(db, "x", "10/11/2025")["ok"]); self.assertFalse(A.hapus_rentang(db, "10/11/2025", "01/11/2025")["ok"])
        self.assertFalse(A.hapus_rentang(db, "01/11/2025", "30/11/2025", "")["ok"]); self.assertFalse(A.hapus_rentang(db, "01/11/2025", "30/11/2025", "K999")["ok"])
        self.assertEqual(db.hitung_absensi(date(2025,1,1), date(2025,12,31))["baris"], total)
        pr = A.hapus_rentang(db, "03/11/2025", "07/11/2025", "k001,K002"); self.assertEqual(pr["ringkas"]["baris"], 9)   # K001 5 hari + K002 4 hari (Jumat tidak)
        self.assertEqual(db.hitung_absensi(date(2025,1,1), date(2025,12,31))["baris"], total)
        hasil = A.hapus_rentang(db, "03/11/2025", "07/11/2025", "k001,K002", True); self.assertEqual(hasil["dihapus"], 9); self.assertTrue(os.path.isfile(hasil["backup"]))
        self.assertEqual(db.hitung_absensi(date(2025,1,1), date(2025,12,31))["baris"], total - 9)
        kosong = A.hapus_rentang(db, "01/01/2024", "31/01/2024", "SEMUA", True); self.assertEqual(kosong["dihapus"], 0); self.assertIn("Tidak ada data", kosong["pesan"])

    def test_hapus_besar_perlu_kata_hapus(self):
        db = db_golden(); isi(db, G.bangun()[1])
        for i in range(120): db.upsert_absensi(date(2024, 1, 1) + __import__("datetime").timedelta(days=i), "K001", "07:30", "15:00", "", "", commit=False)
        db.selesai_tulis(); r = A.hapus_rentang(db, "01/01/2024", "31/12/2024", "SEMUA", True); self.assertFalse(r["ok"]); self.assertIn("HAPUS", r["error"])
        self.assertEqual(db.hitung_absensi(date(2024,1,1), date(2024,12,31))["baris"], 120)
        r = A.hapus_rentang(db, "01/01/2024", "31/12/2024", "SEMUA", True, "HAPUS"); self.assertEqual(r["dihapus"], 120)

    def test_versi_jadwal(self):
        db = db_golden(); r = A.buat_versi_jadwal(db, "01/12/2025", "SEMUA", True)
        self.assertEqual(sorted(r["dibuat"]), ["K001","K002","K003","K004","K005"])
        snap = db.snapshot(); self.assertEqual(snap.versi_pada("K001", date(2025,12,2))["masuk"][0], "07:00")          # salinan versi yang berlaku
        r2 = A.buat_versi_jadwal(db, "01/12/2025", "K001", True); self.assertEqual((r2["dibuat"], r2["dilewati"]), ([], ["K001"]))
        self.assertFalse(A.buat_versi_jadwal(db, "xx", "SEMUA")["ok"]); self.assertFalse(A.buat_versi_jadwal(db, "01/12/2025", "K999")["ok"])

    def test_libur_semester(self):
        db = db_golden(); r = A.tambah_libur_semester(db, "Libur Semester Ganjil", "22/12/2025", "03/01/2026", True)
        self.assertEqual((r["hari_kalender"], r["hari_kerja"], r["tumpang"]), (13, 10, [])); self.assertTrue(r["disimpan"])
        r = A.tambah_libur_semester(db, "Tambahan", "01/01/2026", "10/01/2026"); self.assertIn("Libur Semester Ganjil", r["tumpang"][0]); self.assertFalse(r["disimpan"])
        for args, kata in ((("", "01/01/2026", "02/01/2026"), "Nama libur"), (("X", "31/02/2026", "02/03/2026"), "awal tidak valid"), (("X", "01/03/2026", "abc"), "akhir tidak valid"), (("X", "10/03/2026", "01/03/2026"), "lebih awal")):
            self.assertIn(kata, A.tambah_libur_semester(db, *args)["error"])
        for i in range(25):
            if len(db.semester_list()) < 20: db.tambah_semester(f"P{i}", date(2027,1,1), date(2027,1,2))
        self.assertIn("sudah penuh", A.tambah_libur_semester(db, "Baru", "01/03/2028", "05/03/2028")["error"])

    def test_guru_baru(self):
        db = db_golden(); isi(db, G.bangun()[1])        # sudah ada data, mulai pakai = 03/11/2025
        r = A.tambah_guru(db, "Guru Baru", "17/11/2025", "Matematika", True); self.assertEqual((r["id"], r["perlu_versi"]), ("K006", True))
        s = db.snapshot(); self.assertEqual(s.kode_hari("K006", date(2025,11,10)), 0); self.assertEqual(s.kode_hari("K006", date(2025,11,18)), 1)
        self.assertEqual(db.guru("K006")["mapel"], "Matematika")
        r = A.tambah_guru(db, "Guru Lama", "01/10/2025", "", True); self.assertEqual((r["id"], r["perlu_versi"]), ("K007", False))
        self.assertEqual(db.snapshot().kode_hari("K007", date(2025,11,10)), 1)
        r = A.tambah_guru(db, "guru baru", "17/11/2025"); self.assertEqual(r["kembar"], ["K006"])
        self.assertFalse(A.tambah_guru(db, "", "17/11/2025")["ok"]); self.assertFalse(A.tambah_guru(db, "X", "31/02/2025")["ok"])

    def test_guru_keluar(self):
        db = db_golden(); isi(db, G.bangun()[1])
        r = A.guru_keluar(db, "k004", "14/11/2025", True); self.assertTrue(r["disimpan"]); self.assertEqual(r["berhenti"], "15/11/2025")
        s = db.snapshot(); self.assertEqual(s.kode_hari("K004", date(2025,11,13)), 1); self.assertEqual(s.kode_hari("K004", date(2025,11,18)), 0)
        self.assertIn("Keluar mulai 15/11/2025", db.guru("K004")["catatan"])
        self.assertIn("sudah punya versi", A.guru_keluar(db, "K004", "14/11/2025")["error"])
        self.assertIn("sudah tidak wajib hadir", A.guru_keluar(db, "K004", "20/11/2025")["error"])
        self.assertIn("tidak ditemukan", A.guru_keluar(db, "K999", "14/11/2025")["error"]); self.assertIn("Tanggal tidak valid", A.guru_keluar(db, "K001", "31/02/2025")["error"])
        db.simpan_guru(dict(db.guru("K001"), catatan="Wali kelas 8A")); r = A.guru_keluar(db, "K001", "14/11/2025")
        self.assertGreater(r["absensi_sesudah"], 0); A.guru_keluar(db, "K001", "14/11/2025", True); self.assertEqual(db.guru("K001")["catatan"], "Wali kelas 8A | Keluar mulai 15/11/2025")
        vid = [v for v in db.versi_list("K004") if v["mulai"] == date(2025,11,15)][0]["id"]; A.batalkan_guru_keluar(db, "K004", vid)
        self.assertEqual(db.snapshot().kode_hari("K004", date(2025,11,18)), 1); self.assertNotIn("Keluar mulai", db.guru("K004")["catatan"] or "")

class TestImporMassal(unittest.TestCase):
    def test_hasil_per_baris(self):
        db = db_golden(); isi(db, G.bangun()[1])
        rows = [["01/12/2025","K001","0730","15:00","","" ], ["2025-12-01","k002","","","sakit","Flu"], ["31/02/2025","K001","","","",""], ["01/12/2025","K999","","","",""],
                ["01/12/2025","K004","7.5","","",""], ["01/12/2025","K004","","","Cuti Aneh",""], ["01/12/2025","K005","","","Izin Telat Datang",""],
                ["01/12/2025","K001","","","",""], ["02/12/2025","K005","","","",""], ["03/11/2025","K001","07:30","15:00","",""]]
        h = importer.impor_massal(db, rows); r = [x["hasil"] for x in h]
        self.assertEqual(r[0], "OK (baru)"); self.assertEqual(r[1], "OK (baru)"); self.assertIn("tanggal tidak valid", r[2]); self.assertIn("ID tidak dikenal", r[3]); self.assertIn("jam tidak valid", r[4])
        self.assertIn("keterangan tidak dikenal", r[5]); self.assertIn("butuh jam masuk", r[6]); self.assertIn("ganda", r[7]); self.assertEqual(r[8], "OK (baru)"); self.assertEqual(r[9], "Dilewati: sudah ada")
        self.assertEqual(db.absensi_tanggal(date(2025,12,2))["K005"]["ket"], "Alpa")        # baris hanya tanggal + ID = Alpa
        h = importer.impor_massal(db, [["03/11/2025","K001","08:00","15:00","",""]], "timpa"); self.assertEqual(h[0]["hasil"], "OK (diperbarui)")
        with self.assertRaises(ValueError): importer.impor_massal(db, [["01/12/2025","K001","","","",""]] * 1001)

if __name__ == "__main__": unittest.main()
