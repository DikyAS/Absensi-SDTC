"""Logika bisnis murni (tanpa database dan tanpa tampilan).

Semua aturan di sini sama dengan versi Google Spreadsheet. Menit telat, menit pulang awal, dan status
TIDAK disimpan; selalu dihitung dari jadwal yang berlaku pada tanggal absensi.
"""
from __future__ import annotations
import calendar, re
from datetime import date, timedelta

KET_SAH = ["Izin", "Sakit", "Alpa", "Dinas Luar", "Izin Telat Datang", "Izin Pulang Awal", "Izin Telat dan Pulang Awal"]
KET_IZIN_TELAT = ("Izin Telat Datang", "Izin Telat dan Pulang Awal")
KET_IZIN_PA = ("Izin Pulang Awal", "Izin Telat dan Pulang Awal")
JENIS_CUTI = ["Cuti Melahirkan", "Cuti Tahunan", "Cuti Besar", "Cuti Alasan Penting", "Cuti Lainnya", "Tidak Wajib Hadir"]
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
BULAN_PENDEK = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
KOLOM_REKAP = ["wajib", "hadir", "dl", "izin", "sakit", "cuti", "alpa", "telat_kali", "telat_menit", "itelat_kali", "itelat_menit",
               "pa_kali", "pa_menit", "ipa_kali", "ipa_menit"]


# ------------------------------------------------------------------ pembacaan tanggal dan jam
def parse_jam(s):
    """'0745', '745', '07:45', '07.45', '7:45' -> '07:45'. Kosong -> ''. Tidak valid -> None."""
    if s is None: return ""
    s = str(s).strip()
    if s == "": return ""
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", s) or re.fullmatch(r"(\d{1,2})(\d{2})", s)
    if not m: return None
    h, mn = int(m.group(1)), int(m.group(2))
    if h > 23 or mn > 59: return None
    return f"{h:02d}:{mn:02d}"

def menit(jam):                     # 'HH:MM' -> menit sejak 00:00
    h, m = jam.split(":"); return int(h) * 60 + int(m)

def parse_tgl(s):
    """dd/mm/yyyy atau yyyy-mm-dd (atau objek date) -> date; tidak valid -> None."""
    if isinstance(s, date): return s
    s = str(s or "").strip()
    for pat, order in ((r"(\d{1,2})/(\d{1,2})/(\d{4})", "dmy"), (r"(\d{4})-(\d{1,2})-(\d{1,2})", "ymd")):
        m = re.fullmatch(pat, s)
        if m:
            a, b, c = map(int, m.groups())
            try: return date(c, b, a) if order == "dmy" else date(a, b, c)
            except ValueError: return None
    return None

def iso(d): return d.isoformat() if d else ""
def tgl_id(d): return d.strftime("%d/%m/%Y") if d else ""
def akhir_bulan(y, m): return date(y, m, calendar.monthrange(y, m)[1])


# ------------------------------------------------------------------ snapshot data
class Snapshot:
    """Salinan data yang dibutuhkan perhitungan. Dibangun dari database (lihat db.py) atau dari data uji."""

    def __init__(self, pengaturan, gurus, versi, cuti, libur, semester, absensi):
        self.p = {"jam_masuk": "07:30", "jam_pulang": "15:00", "toleransi_telat": "0"}
        self.p.update({k: v for k, v in (pengaturan or {}).items() if v is not None})
        self.gurus = list(gurus)                               # [{'id','nama',...}] berurutan
        self.versi = {}
        for v in versi:                                        # {'id','guru_id','mulai':date|None,'hari':[6],'masuk':[6],'pulang':[6]}
            self.versi.setdefault(v["guru_id"], []).append(v)
        for lst in self.versi.values(): lst.sort(key=lambda v: (v["mulai"] or date.min, v.get("id", 0)))
        self.cuti = {}
        for c in cuti: self.cuti.setdefault(c["guru_id"], []).append(c)
        self.libur = {l["tanggal"]: l.get("ket", "") for l in libur}
        self.semester = list(semester)                         # [{'nama','mulai','selesai'}]
        self.absensi = {}
        self.by_guru = {}
        self.by_tanggal = {}
        for r in absensi:
            self.absensi[(r["tanggal"], r["guru_id"])] = r
            self.by_guru.setdefault(r["guru_id"], []).append(r)
            self.by_tanggal.setdefault(r["tanggal"], []).append(r)
        self._tmin = min((r["tanggal"] for r in absensi), default=None)

    # ---- pengaturan
    @property
    def toleransi(self):
        try: return int(float(self.p.get("toleransi_telat") or 0))
        except ValueError: return 0

    @property
    def mulai_pakai(self):
        ov = parse_tgl(self.p.get("tanggal_mulai_pakai") or "")
        return ov or self._tmin

    # ---- jadwal
    def versi_pada(self, gid, d):
        hasil = None
        for v in self.versi.get(gid, []):
            if (v["mulai"] or date.min) <= d: hasil = v
            else: break
        return hasil

    def jadwal_jam(self, gid, d):
        v = self.versi_pada(gid, d); wd = d.weekday()
        masuk, pulang = self.p["jam_masuk"], self.p["jam_pulang"]
        if v is not None and wd < 6:
            masuk = v["masuk"][wd] or masuk
            pulang = v["pulang"][wd] or pulang
        return masuk, pulang

    def wajib_jadwal(self, gid, d):
        v = self.versi_pada(gid, d)
        if v is None: return d.weekday() < 5
        return d.weekday() < 6 and bool(v["hari"][d.weekday()])

    def nama_libur(self, d):
        if d in self.libur: return self.libur[d] or "Libur"
        for s in self.semester:
            if s["mulai"] <= d <= s["selesai"]: return s["nama"] or "Libur"
        return ""

    def kode_hari(self, gid, d):
        """0 tidak dihitung (libur / di luar jadwal), 1 wajib hadir, 2 pengecualian (Tidak Wajib Hadir), 3 cuti."""
        if self.nama_libur(d): return 0
        if not self.wajib_jadwal(gid, d): return 0
        lst = self.cuti.get(gid, [])
        if any(c["mulai"] <= d <= c["selesai"] and c["jenis"] != "Tidak Wajib Hadir" for c in lst): return 3
        if any(c["mulai"] <= d <= c["selesai"] and c["jenis"] == "Tidak Wajib Hadir" for c in lst): return 2
        return 1

    def catatan_hari(self, gid, d):
        """Catatan pada layar Input Harian. Prioritas: Libur > Tidak wajib (jadwal) > Cuti."""
        if self.nama_libur(d): return "Libur"
        if not self.wajib_jadwal(gid, d): return "Tidak wajib (jadwal)"
        cocok = [c for c in self.cuti.get(gid, []) if c["mulai"] <= d <= c["selesai"]]
        if cocok:
            c = cocok[-1]
            return "Tidak wajib hadir" if c["jenis"] == "Tidak Wajib Hadir" else "Cuti: " + c["jenis"]
        return ""

    def hari_dalam(self, gid, awal, akhir, kode):
        n, d = 0, awal
        while d <= akhir:
            if self.kode_hari(gid, d) == kode: n += 1
            d += timedelta(days=1)
        return n


# ------------------------------------------------------------------ hitungan per baris
def menit_telat(jam_masuk, jadwal_masuk, toleransi):
    """Bila selisih > toleransi: seluruh selisih dihitung (bukan selisih dikurangi toleransi)."""
    if not jam_masuk or not jadwal_masuk: return 0
    m = menit(jam_masuk) - menit(jadwal_masuk)
    return m if m > toleransi else 0

def menit_pulang_awal(jam_pulang, jadwal_pulang):
    """Toleransi tidak berlaku untuk pulang awal."""
    if not jam_pulang or not jadwal_pulang: return 0
    return max(0, menit(jadwal_pulang) - menit(jam_pulang))

def status_baris(jam_masuk, jam_pulang, ket, telat, pa):
    """Status pada sheet Absensi (data yang sudah disimpan)."""
    ket = ket or ""
    if jam_masuk:
        s = ("Izin Telat" if ket in KET_IZIN_TELAT else "Telat") if telat > 0 else "Tepat Waktu"
        if pa > 0: s += " + Izin Pulang Awal" if ket in KET_IZIN_PA else " + Pulang Awal"
        return s
    if ket in ("", "Izin Pulang Awal", "Izin Telat Datang", "Izin Telat dan Pulang Awal"): return "Alpa"
    return ket

def status_input(jam_masuk, jam_pulang, ket, alasan, telat, pa):
    """Status pada layar Input Harian (sebelum disimpan), termasuk 'Alpa (kosong)' dan 'Cek jam masuk'."""
    ket = ket or ""
    if jam_masuk: return status_baris(jam_masuk, jam_pulang, ket, telat, pa)
    if ket in ("Izin Pulang Awal", "Izin Telat Datang", "Izin Telat dan Pulang Awal"): return "Cek jam masuk"
    if ket: return ket
    if jam_pulang: return "Cek jam masuk"
    if alasan: return alasan
    return "Alpa (kosong)"

def hitung_baris(snap, gid, d, jam_masuk, jam_pulang, ket):
    jm, jp = snap.jadwal_jam(gid, d)
    telat = menit_telat(jam_masuk, jm, snap.toleransi)
    pa = menit_pulang_awal(jam_pulang, jp)
    return {"jadwal_masuk": jm, "jadwal_pulang": jp, "telat": telat, "pa": pa, "status": status_baris(jam_masuk, jam_pulang, ket, telat, pa)}


# ------------------------------------------------------------------ rekap
def _tanpa_angka():
    return {k: 0 for k in KOLOM_REKAP}

def hitung_baris_guru(snap, gid, baris_list):
    """Angka kejadian dari baris absensi (tanpa hari wajib/cuti): dipakai rekap bulanan maupun tahunan."""
    r = _tanpa_angka()
    for b in baris_list:
        jm, ket = b["jam_masuk"], b["ket"] or ""
        if jm: r["hadir"] += 1
        else:
            if ket == "Dinas Luar": r["dl"] += 1
            elif ket == "Izin": r["izin"] += 1
            elif ket == "Sakit": r["sakit"] += 1
        h = hitung_baris(snap, gid, b["tanggal"], jm, b["jam_pulang"], ket)
        if h["telat"] > 0:
            k = "itelat" if ket in KET_IZIN_TELAT else "telat"
            r[k + "_kali"] += 1; r[k + "_menit"] += h["telat"]
        if h["pa"] > 0:
            k = "ipa" if ket in KET_IZIN_PA else "pa"
            r[k + "_kali"] += 1; r[k + "_menit"] += h["pa"]
    return r

def persen(wajib, hadir, dl):
    return None if wajib == 0 else min(1.0, (hadir + dl) / wajib)

def jendela_bulan(snap, y, m):
    """(awal, akhir) bulan yang dihitung: mulai = max(tgl 1, mulai pakai); akhir = min(akhir bulan, data terakhir). Kosong bila tanpa data."""
    first, last = date(y, m, 1), akhir_bulan(y, m)
    tgls = [d for d in snap.by_tanggal if first <= d <= last]
    if not tgls: return None, None
    mp = snap.mulai_pakai
    return (max(first, mp) if mp else first), min(last, max(tgls))

def rekap_bulanan(snap, y, m):
    """Satu baris per guru, berurutan seperti sheet Karyawan."""
    first, last = date(y, m, 1), akhir_bulan(y, m)
    awal, akhir = jendela_bulan(snap, y, m)
    hasil = []
    for g in snap.gurus:
        gid = g["id"]
        r = hitung_baris_guru(snap, gid, [b for b in snap.by_guru.get(gid, []) if first <= b["tanggal"] <= last])
        r["wajib"] = snap.hari_dalam(gid, awal, akhir, 1) if awal else 0
        r["cuti"] = snap.hari_dalam(gid, awal, akhir, 3) if awal else 0
        r["alpa"] = max(0, r["wajib"] - r["hadir"] - r["dl"] - r["izin"] - r["sakit"])
        r["persen"] = persen(r["wajib"], r["hadir"], r["dl"])
        r["id"], r["nama"] = gid, g["nama"]
        hasil.append(r)
    return hasil

def rekap_tahunan(snap, y):
    """Total setahun (wajib, hadir, dl, cuti = jumlah bulanan; izin/sakit/telat/pulang awal = hitung langsung setahun;
    alpa dihitung dari total) dan matriks % per bulan."""
    bulanan = [rekap_bulanan(snap, y, m) for m in range(1, 13)]
    ada = [jendela_bulan(snap, y, m)[0] is not None for m in range(1, 13)]
    d1, d2 = date(y, 1, 1), date(y, 12, 31)
    hasil, matriks = [], []
    for i, g in enumerate(snap.gurus):
        gid = g["id"]
        r = hitung_baris_guru(snap, gid, [b for b in snap.by_guru.get(gid, []) if d1 <= b["tanggal"] <= d2])
        for k in ("wajib", "hadir", "dl", "cuti"): r[k] = sum(bulanan[m][i][k] for m in range(12))
        r["alpa"] = max(0, r["wajib"] - r["hadir"] - r["dl"] - r["izin"] - r["sakit"])
        r["persen"] = persen(r["wajib"], r["hadir"], r["dl"])
        r["id"], r["nama"] = gid, g["nama"]
        hasil.append(r)
        bln = [bulanan[m][i]["persen"] for m in range(12)]
        vals = [p for p in bln if p is not None]
        matriks.append({"id": gid, "nama": g["nama"], "bulan": bln, "rata": (sum(vals) / len(vals)) if vals else None})
    total_bulan = []
    for m in range(12):
        w = sum(b["wajib"] for b in bulanan[m]); h = sum(b["hadir"] for b in bulanan[m]); dl = sum(b["dl"] for b in bulanan[m])
        total_bulan.append(persen(w, h, dl))
    return {"tabel": hasil, "matriks": matriks, "total_bulan": total_bulan, "bulanan": bulanan, "ada_data": ada}

def guru_aktif_bulan(snap, y, m):
    """Guru yang punya setidaknya satu hari berkode 1/2/3 pada bulan itu (tidak bergantung pada data absensi)."""
    first, last = date(y, m, 1), akhir_bulan(y, m)
    hasil = set()
    for g in snap.gurus:
        d = first
        while d <= last:
            if snap.kode_hari(g["id"], d) >= 1: hasil.add(g["id"]); break
            d += timedelta(days=1)
    return hasil

def guru_aktif_tahun(snap, y):
    return {gid for m in range(1, 13) for gid in guru_aktif_bulan(snap, y, m)}


# ------------------------------------------------------------------ dashboard
def top5(rekap, kunci):
    """5 guru dengan nilai terbesar (> 0). Seri: guru yang lebih awal di daftar menang."""
    urut = sorted(((r[kunci], -i, r["nama"]) for i, r in enumerate(rekap) if r[kunci] >= 1), reverse=True)
    return [(nama, nilai) for nilai, _, nama in urut[:5]]

def dashboard(snap, y, m):
    rk = rekap_bulanan(snap, y, m)
    ps = [r["persen"] for r in rk if r["persen"] is not None]
    S = lambda k: sum(r[k] for r in rk)
    kartu = [
        ("Guru Aktif", len(guru_aktif_bulan(snap, y, m))), ("Rata-rata Kehadiran", (sum(ps) / len(ps)) if ps else 0.0),
        ("Kejadian Telat (biasa)", S("telat_kali")), ("Kejadian Pulang Awal (biasa)", S("pa_kali")),
        ("Total Izin (hari)", S("izin")), ("Total Sakit (hari)", S("sakit")), ("Total Alpa (hari)", S("alpa")), ("Total Dinas Luar (hari)", S("dl")),
        ("Menit Telat (biasa)", S("telat_menit")), ("Menit Pulang Awal (biasa)", S("pa_menit")),
        ("Kejadian Izin Telat", S("itelat_kali")), ("Kejadian Izin Pulang Awal", S("ipa_kali")),
        ("Menit Izin Telat", S("itelat_menit")), ("Menit Izin Pulang Awal", S("ipa_menit")),
        ("Total Cuti (hari)", S("cuti")), ("Hari Wajib (maks)", max((r["wajib"] for r in rk), default=0))]
    komposisi = [("Hadir (Kantor)", S("hadir")), ("Dinas Luar", S("dl")), ("Izin", S("izin")), ("Sakit", S("sakit")), ("Alpa", S("alpa"))]
    tren = []
    for mm in range(1, 13):
        bm = rekap_bulanan(snap, y, mm)
        w = sum(b["wajib"] for b in bm)
        tren.append(min(1.0, (sum(b["hadir"] for b in bm) + sum(b["dl"] for b in bm)) / max(1, w)))
    return {"kartu": kartu, "komposisi": komposisi, "tren": tren, "rekap": rk,
            "top_telat": top5(rk, "telat_kali"), "top_pa": top5(rk, "pa_kali"), "top_alpa": top5(rk, "alpa")}
