"""Uji kunci jawaban skala penuh: impor berkas contoh 2025 lalu cocokkan SEMUA angka dengan nilai yang dihitung sistem spreadsheet."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from absensi import logic as L, importer
from absensi.db import DB

BERKAS = os.path.join(os.path.dirname(__file__), "..", "contoh", "Sistem_Absensi_Contoh_2025.xlsx")
KOL = L.KOLOM_REKAP

class TestSkalaPenuh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from openpyxl import load_workbook
        cls.tmp = tempfile.mkdtemp(); cls.db = DB(os.path.join(cls.tmp, "uji.db")); importer.impor_xlsx_lama(cls.db, BERKAS)
        cls.snap = cls.db.snapshot(); cls.wb = load_workbook(BERKAS, data_only=True); cls.dibandingkan = 0

    def cocok(self, got, exp, ket):
        self.__class__.dibandingkan += 1
        if exp in (None, ""): self.assertIn(got, (None, ""), ket)
        elif isinstance(exp, float): self.assertAlmostEqual(got, exp, places=9, msg=ket)
        else: self.assertEqual(got, exp, ket)

    def test_rekap_november(self):
        ws = self.wb["Rekap"]; rk = L.rekap_bulanan(self.snap, 2025, 11)
        for i, r in enumerate(rk):
            self.assertEqual(r["id"], ws.cell(4 + i, 1).value)
            for j, k in enumerate(KOL): self.cocok(r[k], ws.cell(4 + i, 3 + j).value, f"Rekap {r['id']} {k}")
            self.cocok(r["persen"], ws.cell(4 + i, 18).value, f"Rekap {r['id']} persen")

    def test_rekap_tahunan_dan_matriks(self):
        ws = self.wb["Rekap Tahunan"]; rt = L.rekap_tahunan(self.snap, 2025)
        for i, r in enumerate(rt["tabel"]):
            for j, k in enumerate(KOL): self.cocok(r[k], ws.cell(6 + i, 3 + j).value, f"Tahunan {r['id']} {k}")
            self.cocok(r["persen"], ws.cell(6 + i, 18).value, f"Tahunan {r['id']} persen")
        for i, m in enumerate(rt["matriks"]):
            for b in range(12): self.cocok(m["bulan"][b], ws.cell(40 + i, 3 + b).value, f"Matriks {m['id']} bulan {b + 1}")
            self.cocok(m["rata"], ws.cell(40 + i, 15).value, f"Matriks {m['id']} rata-rata")
        for b in range(12): self.cocok(rt["total_bulan"][b], ws.cell(70, 3 + b).value, f"Total bulan {b + 1}")

    def test_dashboard(self):
        ws = self.wb["Dashboard"]; d = L.dashboard(self.snap, 2025, 11)
        sel = ["A6", "C6", "E6", "G6", "A9", "C9", "E9", "G9", "A12", "C12", "E12", "G12", "A15", "C15", "E15", "G15"]
        for (nama, nilai), s in zip(d["kartu"], sel): self.cocok(nilai, ws[s].value, f"Kartu {nama}")
        for i, (nama, v) in enumerate(d["komposisi"]): self.cocok(v, ws.cell(28 + i, 7).value, f"Komposisi {nama}")
        for b in range(12): self.cocok(d["tren"][b], ws.cell(36 + b, 3).value, f"Tren bulan {b + 1}")
        for kunci, col in (("top_telat", 1), ("top_pa", 5), ("top_alpa", 1)):
            baris0 = 28 if kunci == "top_alpa" else 20
            for i in range(5):
                nama = ws.cell(baris0 + i, col + 1).value; nilai = ws.cell(baris0 + i, col + 2).value
                got = d[kunci][i] if i < len(d[kunci]) else ("-", 0)
                self.cocok(got[0], nama, f"{kunci} nama #{i + 1}"); self.cocok(got[1], nilai, f"{kunci} nilai #{i + 1}")

    def test_status_semua_baris(self):
        """Status dan menit tiap baris absensi harus sama dengan kolom H, F, G sheet Absensi."""
        ws = self.wb["Absensi"]; n = 0
        for row in ws.iter_rows(min_row=2, max_row=7001, values_only=True):
            if not row[0] or not row[1]: continue
            r = self.snap.absensi[(row[0].date(), row[1])]
            h = L.hitung_baris(self.snap, r["guru_id"], r["tanggal"], r["jam_masuk"], r["jam_pulang"], r["ket"])
            self.assertEqual(h["status"], row[7], f"{row[0]} {row[1]}"); self.assertEqual(h["telat"], row[5] or 0); self.assertEqual(h["pa"], row[6] or 0); n += 1
        self.assertEqual(n, len(self.snap.absensi)); self.__class__.dibandingkan += n * 3

    @classmethod
    def tearDownClass(cls): print(f"\n[uji skala penuh] jumlah angka yang dibandingkan: {cls.dibandingkan}")

if __name__ == "__main__": unittest.main()
