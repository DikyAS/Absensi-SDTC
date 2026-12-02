"""Data uji kecil (5 guru, November 2025) dengan hasil yang sudah dicocokkan ke sistem spreadsheet asli."""
from datetime import date, timedelta
from absensi.logic import Snapshot

T = lambda s: s            # jam ditulis sebagai teks 'HH:MM'
D = date

GURU = [("K001", "Ayu"), ("K002", "Budi"), ("K003", "Citra"), ("K004", "Dani"), ("K005", "Eka")]
KOSONG6 = [""] * 6
def versi(vid, gid, mulai, hari, masuk=None, pulang=None):
    return {"id": vid, "guru_id": gid, "mulai": mulai, "hari": hari, "masuk": masuk or KOSONG6[:], "pulang": pulang or KOSONG6[:]}
YA5 = [1, 1, 1, 1, 1, 0]
VERSI = [
    versi(1, "K001", None, YA5), versi(2, "K002", None, [1, 1, 1, 1, 0, 0], ["", "09:00", "", "", "", ""][::1], ["", "16:00", "", "", "", ""]),
    versi(3, "K003", None, YA5), versi(4, "K004", None, [0, 1, 0, 1, 0, 0]), versi(5, "K005", None, [0] * 6),
    versi(6, "K001", D(2025, 11, 17), YA5, ["07:00"] * 5 + [""]), versi(7, "K005", D(2025, 11, 13), YA5),
]
# K002: Selasa (indeks 1) jam 09:00-16:00
VERSI[1]["masuk"] = ["", "09:00", "", "", "", ""]
LIBUR = [{"tanggal": D(2025, 11, 12), "ket": "Hari Contoh"}]
SEMESTER = [{"nama": "Libur Contoh", "mulai": D(2025, 11, 24), "selesai": D(2025, 11, 25)}]
CUTI = [{"guru_id": "K003", "jenis": "Cuti Tahunan", "mulai": D(2025, 11, 17), "selesai": D(2025, 11, 19), "ket": "Contoh"}]
# (jam masuk, jam pulang, keterangan, alasan); None = tidak ada baris sama sekali
EX = {
 ("K001", D(2025,11,3)): ("07:45","15:00","",""), ("K001", D(2025,11,4)): ("07:30","14:30","",""),
 ("K001", D(2025,11,5)): ("","","Sakit","Demam"), ("K001", D(2025,11,6)): ("08:10","15:00","Izin Telat Datang","Ban bocor"),
 ("K001", D(2025,11,7)): ("07:30","13:00","Izin Pulang Awal","Kontrol dokter"), ("K001", D(2025,11,10)): ("","","Dinas Luar","Rapat MGMP"),
 ("K001", D(2025,11,11)): ("","","Izin","Acara keluarga"), ("K001", D(2025,11,13)): ("","","Alpa",""), ("K001", D(2025,11,14)): None,
 ("K001", D(2025,11,17)): ("07:20","15:00","",""),
 ("K002", D(2025,11,4)): ("09:20","16:00","",""), ("K002", D(2025,11,5)): ("08:00","14:00","Izin Telat dan Pulang Awal","Urusan keluarga"),
 ("K002", D(2025,11,20)): ("","","Sakit","Flu"), ("K002", D(2025,11,27)): ("","","Izin","Urusan pribadi"),
 ("K003", D(2025,11,4)): ("07:30","14:50","",""), ("K003", D(2025,11,7)): ("","","Dinas Luar","Pelatihan"), ("K003", D(2025,11,10)): ("07:36","15:00","",""),
 ("K004", D(2025,11,13)): ("","","Alpa",""), ("K004", D(2025,11,18)): ("","","Sakit","Flu"),
 ("K005", D(2025,11,21)): ("07:50","15:00","",""), ("K005", D(2025,11,28)): ("","","Alpa",""),
}

def bangun(toleransi=0):
    pengaturan = {"jam_masuk": "07:30", "jam_pulang": "15:00", "toleransi_telat": str(toleransi)}
    gurus = [{"id": i, "nama": n} for i, n in GURU]
    snap0 = Snapshot(pengaturan, gurus, VERSI, CUTI, LIBUR, SEMESTER, [])
    rows, d = [], D(2025, 11, 3)
    while d <= D(2025, 11, 28):
        for gid, _ in GURU:
            if snap0.kode_hari(gid, d) != 1: continue
            ex = EX.get((gid, d), "default")
            if ex is None: continue
            if ex == "default":
                jm, jp = snap0.jadwal_jam(gid, d); ex = (jm, jp, "", "")
            rows.append({"tanggal": d, "guru_id": gid, "jam_masuk": ex[0], "jam_pulang": ex[1], "ket": ex[2], "alasan": ex[3]})
        d += timedelta(days=1)
    return Snapshot(pengaturan, gurus, VERSI, CUTI, LIBUR, SEMESTER, rows), rows
