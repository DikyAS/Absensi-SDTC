import sys, unittest, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import date
from absensi import logic as L
from tests import golden_data as G

KOL = L.KOLOM_REKAP  # wajib hadir dl izin sakit cuti alpa telat_kali telat_menit itelat_kali itelat_menit pa_kali pa_menit ipa_kali ipa_menit
HARAP = {  # kunci jawaban Rekap November 2025 (toleransi 0)
 "K001": [17,12,1,1,1,0,2, 2,35, 1,40, 1,30, 1,120], "K002": [13,11,0,1,1,0,0, 1,20, 1,30, 0,0, 1,60],
 "K003": [14,13,1,0,0,3,0, 1,6, 0,0, 1,10, 0,0], "K004": [7,5,0,0,1,0,1, 0,0, 0,0, 0,0, 0,0], "K005": [10,9,0,0,0,0,1, 1,20, 0,0, 0,0, 0,0]}
PERSEN = {"K001": 13/17, "K002": 11/13, "K003": 1.0, "K004": 5/7, "K005": 0.9}

class TestGolden(unittest.TestCase):
    def test_jumlah_baris(self):
        snap, rows = G.bangun(); self.assertEqual(len(rows), 60)

    def test_rekap_november(self):
        snap, _ = G.bangun(); rk = L.rekap_bulanan(snap, 2025, 11)
        self.assertEqual(L.jendela_bulan(snap, 2025, 11), (date(2025,11,3), date(2025,11,28)))
        for r in rk:
            self.assertEqual([r[k] for k in KOL], HARAP[r["id"]], r["id"])
            self.assertAlmostEqual(r["persen"], PERSEN[r["id"]], places=9)

    def test_dashboard(self):
        snap, _ = G.bangun(); k = dict(L.dashboard(snap, 2025, 11)["kartu"])
        esp = {"Guru Aktif": 5, "Kejadian Telat (biasa)": 5, "Kejadian Pulang Awal (biasa)": 2, "Total Izin (hari)": 2, "Total Sakit (hari)": 3,
               "Total Alpa (hari)": 4, "Total Dinas Luar (hari)": 2, "Menit Telat (biasa)": 81, "Menit Pulang Awal (biasa)": 40, "Kejadian Izin Telat": 2,
               "Kejadian Izin Pulang Awal": 2, "Menit Izin Telat": 70, "Menit Izin Pulang Awal": 180, "Total Cuti (hari)": 3, "Hari Wajib (maks)": 17}
        for nama, v in esp.items(): self.assertEqual(k[nama], v, nama)
        self.assertAlmostEqual(k["Rata-rata Kehadiran"], 0.845029, places=5)
        self.assertEqual(len(k), 16)

    def test_status_baris(self):
        snap, rows = G.bangun(); idx = {(r["guru_id"], r["tanggal"]): r for r in rows}
        def st(g, d, m=11):
            r = idx[(g, date(2025, m, d))]; return L.hitung_baris(snap, g, r["tanggal"], r["jam_masuk"], r["jam_pulang"], r["ket"])
        esp = [("K001",3,"Telat",15), ("K001",4,"Tepat Waktu + Pulang Awal",0), ("K001",5,"Sakit",0), ("K001",6,"Izin Telat",40),
               ("K001",7,"Tepat Waktu + Izin Pulang Awal",0), ("K001",10,"Dinas Luar",0), ("K001",11,"Izin",0), ("K001",13,"Alpa",0), ("K001",17,"Telat",20),
               ("K002",4,"Telat",20), ("K002",5,"Izin Telat + Izin Pulang Awal",30), ("K003",4,"Tepat Waktu + Pulang Awal",0), ("K003",7,"Dinas Luar",0),
               ("K003",10,"Telat",6), ("K004",13,"Alpa",0), ("K004",18,"Sakit",0), ("K005",21,"Telat",20), ("K005",28,"Alpa",0)]
        for g, d, s, tl in esp:
            h = st(g, d); self.assertEqual((h["status"], h["telat"]), (s, tl), f"{g} {d}")
        self.assertEqual(st("K001", 4)["pa"], 30); self.assertEqual(st("K001", 7)["pa"], 120); self.assertEqual(st("K002", 5)["pa"], 60)
        self.assertEqual(st("K001", 17)["jadwal_masuk"], "07:00"); self.assertEqual(st("K002", 4)["jadwal_masuk"], "09:00")

    def test_toleransi_10(self):
        snap, _ = G.bangun(10); rk = {r["id"]: r for r in L.rekap_bulanan(snap, 2025, 11)}
        for gid, esp in HARAP.items():
            e = esp[:]
            if gid == "K003": e[7] = 0; e[8] = 0
            self.assertEqual([rk[gid][k] for k in KOL], e, gid)
        self.assertEqual(rk["K001"]["telat_menit"], 35)       # 15 menit > 10: dihitung penuh, bukan 15 - 10
        k = dict(L.dashboard(snap, 2025, 11)["kartu"]); self.assertEqual((k["Kejadian Telat (biasa)"], k["Menit Telat (biasa)"]), (4, 75))
        h = L.hitung_baris(snap, "K003", date(2025,11,10), "07:36", "15:00", ""); self.assertEqual(h["status"], "Tepat Waktu")

    def test_bulan_tanpa_data_dan_guru_aktif(self):
        snap, _ = G.bangun()
        for bln, aktif in ((10, 4), (12, 5), (11, 5)):
            self.assertEqual(len(L.guru_aktif_bulan(snap, 2025, bln)), aktif, bln)
        for bln in (10, 12):
            rk = L.rekap_bulanan(snap, 2025, bln)
            self.assertTrue(all(r["wajib"] == 0 and r["persen"] is None for r in rk))
            k = dict(L.dashboard(snap, 2025, bln)["kartu"]); self.assertEqual(k["Rata-rata Kehadiran"], 0)

    def test_rekap_tahunan_sama_dengan_november(self):
        snap, _ = G.bangun(); rt = L.rekap_tahunan(snap, 2025)
        for r in rt["tabel"]: self.assertEqual([r[k] for k in KOL], HARAP[r["id"]], r["id"])
        for m in rt["matriks"]:
            self.assertEqual([i for i, p in enumerate(m["bulan"]) if p is not None], [10]); self.assertAlmostEqual(m["rata"], PERSEN[m["id"]], places=9)

    def test_jam_dan_tanggal(self):
        for s, e in (("0745","07:45"),("745","07:45"),("07:45","07:45"),("07.45","07:45"),("7:45","07:45"),("","")): self.assertEqual(L.parse_jam(s), e)
        for s in ("25:00","12:60","abc","7"): self.assertIsNone(L.parse_jam(s))
        self.assertEqual(L.parse_tgl("12/11/2025"), date(2025,11,12)); self.assertEqual(L.parse_tgl("2025-11-12"), date(2025,11,12)); self.assertIsNone(L.parse_tgl("31/02/2025"))

    def test_prioritas_catatan(self):
        snap, _ = G.bangun()
        self.assertEqual(snap.catatan_hari("K001", date(2025,11,12)), "Libur")
        self.assertEqual(snap.catatan_hari("K001", date(2025,11,24)), "Libur")
        self.assertEqual(snap.catatan_hari("K001", date(2025,11,15)), "Tidak wajib (jadwal)")
        self.assertEqual(snap.catatan_hari("K003", date(2025,11,18)), "Cuti: Cuti Tahunan")
        self.assertEqual(snap.catatan_hari("K001", date(2025,11,18)), "")
        self.assertEqual(snap.catatan_hari("K005", date(2025,11,10)), "Tidak wajib (jadwal)")

if __name__ == "__main__": unittest.main()
