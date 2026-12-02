"""Impor dari file Excel versi spreadsheet (Sistem_Absensi*.xlsx) dan impor absensi massal (Excel/CSV)."""
from __future__ import annotations
import csv, io
from datetime import date, datetime, time
from . import logic as L

def _jam(v):
    if v is None or v == "": return ""
    if isinstance(v, datetime): return f"{v.hour:02d}:{v.minute:02d}"
    if isinstance(v, time): return f"{v.hour:02d}:{v.minute:02d}"
    if isinstance(v, (int, float)):
        total = int(round((float(v) % 1) * 1440)); return f"{total // 60 % 24:02d}:{total % 60:02d}"
    return L.parse_jam(str(v)) or ""

def _tgl(v):
    if isinstance(v, datetime): return v.date()
    if isinstance(v, date): return v
    return L.parse_tgl(v) if v not in (None, "") else None

def _teks(v): return "" if v is None else str(v).strip()

def baca_xlsx_lama(path):
    """Membaca isi file lama menjadi struktur data. Hanya membaca nilai (bukan rumus)."""
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=False)
    need = ("Karyawan", "Jadwal", "Absensi")
    hilang = [n for n in need if n not in wb.sheetnames]
    if hilang: raise ValueError("Ini bukan file Sistem Absensi: sheet " + ", ".join(hilang) + " tidak ditemukan.")
    out = {"guru": [], "versi": [], "cuti": [], "libur": [], "semester": [], "pengaturan": {}, "absensi": []}
    ws = wb["Karyawan"]
    kol = ["id", "nama", "jabatan", "nip", "nik", "jk", "tempat_lahir", "tgl_lahir", "status", "mapel", "tgl_mulai", "email", "hp", "alamat", "kontak_darurat", "hp_darurat", "catatan"]
    for r in range(2, 32):
        v = [ws.cell(r, c).value for c in range(1, 18)]
        if not _teks(v[0]) and not _teks(v[1]): continue
        g = {k: _teks(x) for k, x in zip(kol, v)}
        for k in ("tgl_lahir", "tgl_mulai"):
            d = _tgl(v[kol.index(k)]); g[k] = L.iso(d) if d else _teks(v[kol.index(k)])
        out["guru"].append(g)
    ws = wb["Jadwal"]
    for r in range(4, 304):
        gid = _teks(ws.cell(r, 1).value)
        if not gid: continue
        hari = [1 if _teks(ws.cell(r, c).value) == "Ya" else 0 for c in range(4, 10)]
        masuk = [_jam(ws.cell(r, 12 + 2 * i).value) for i in range(6)]; pulang = [_jam(ws.cell(r, 13 + 2 * i).value) for i in range(6)]
        out["versi"].append({"guru_id": gid, "mulai": _tgl(ws.cell(r, 3).value), "hari": hari, "masuk": masuk, "pulang": pulang})
    if "Cuti" in wb.sheetnames:
        ws = wb["Cuti"]
        for r in range(2, 202):
            gid, jenis, a, b = _teks(ws.cell(r, 1).value), _teks(ws.cell(r, 3).value), _tgl(ws.cell(r, 4).value), _tgl(ws.cell(r, 5).value)
            if gid and jenis and a and b: out["cuti"].append({"guru_id": gid, "jenis": jenis, "mulai": a, "selesai": b, "ket": _teks(ws.cell(r, 6).value)})
    if "Libur" in wb.sheetnames:
        ws = wb["Libur"]
        for r in range(2, 62):
            d = _tgl(ws.cell(r, 1).value)
            if d: out["libur"].append({"tanggal": d, "ket": _teks(ws.cell(r, 2).value)})
        if _teks(ws.cell(1, 4).value) == "Nama Libur Semester":
            for r in range(2, 22):
                a, b = _tgl(ws.cell(r, 5).value), _tgl(ws.cell(r, 6).value)
                if a and b: out["semester"].append({"nama": _teks(ws.cell(r, 4).value), "mulai": a, "selesai": b})
    if "Pengaturan" in wb.sheetnames:
        ws = wb["Pengaturan"]; p = out["pengaturan"]
        jm, jp = _jam(ws["B1"].value), _jam(ws["B2"].value)
        if jm: p["jam_masuk"] = jm
        if jp: p["jam_pulang"] = jp
        if isinstance(ws["B3"].value, (int, float)): p["toleransi_telat"] = str(int(ws["B3"].value))
        for kunci, sel in (("instansi", "E2"), ("alamat", "E3"), ("kota", "E4"), ("penandatangan", "E5"), ("jabatan_ttd", "E6"), ("nip_ttd", "E7")):
            if _teks(ws[sel].value): p[kunci] = _teks(ws[sel].value)
    ws = wb["Absensi"]
    for row in ws.iter_rows(min_row=2, max_row=7001, values_only=True):
        d, gid = _tgl(row[0]), _teks(row[1])
        if not d or not gid: continue
        out["absensi"].append({"tanggal": d, "guru_id": gid, "jam_masuk": _jam(row[3]), "jam_pulang": _jam(row[4]), "ket": _teks(row[8]) if len(row) > 8 else "", "alasan": _teks(row[9]) if len(row) > 9 else ""})
    return out

def impor_xlsx_lama(db, path, mode="semua"):
    """mode: 'semua', 'absensi' (hanya absensi), 'guru' (data guru, jadwal, cuti, libur, pengaturan). Selalu membuat backup pengaman."""
    data = baca_xlsx_lama(path)
    pengaman = db.backup("sebelum-impor")
    lap = {"pengaman": pengaman, "guru": 0, "versi": 0, "cuti": 0, "libur": 0, "semester": 0, "absensi_baru": 0, "absensi_dilewati": 0}
    with db.lock:
        c = db.con
        if mode in ("semua", "guru"):
            for t in ("guru", "jadwal_versi", "cuti", "libur", "libur_semester"): c.execute(f"DELETE FROM {t}")
            for g in data["guru"]: db.simpan_guru(g)
            for v in data["versi"]: db.tambah_versi(v["guru_id"], v["mulai"], v["hari"], v["masuk"], v["pulang"])
            for x in data["cuti"]: db.tambah_cuti(x["guru_id"], x["jenis"], x["mulai"], x["selesai"], x["ket"])
            for x in data["libur"]: db.tambah_libur(x["tanggal"], x["ket"])
            for x in data["semester"]: db.tambah_semester(x["nama"], x["mulai"], x["selesai"])
            if data["pengaturan"]: db.set_pengaturan(data["pengaturan"])
            lap.update(guru=len(data["guru"]), versi=len(data["versi"]), cuti=len(data["cuti"]), libur=len(data["libur"]), semester=len(data["semester"]))
        if mode in ("semua", "absensi"):
            ada = {(r[0], r[1]) for r in c.execute("SELECT tanggal, guru_id FROM absensi")}
            for a in data["absensi"]:
                if (L.iso(a["tanggal"]), a["guru_id"]) in ada: lap["absensi_dilewati"] += 1; continue
                db.upsert_absensi(a["tanggal"], a["guru_id"], a["jam_masuk"], a["jam_pulang"], a["ket"], a["alasan"], commit=False); lap["absensi_baru"] += 1
        c.commit(); db._ubah()
    db.catat("impor-file-lama", f"mode {mode}: " + ", ".join(f"{k}={v}" for k, v in lap.items() if k != "pengaman"))
    return lap

# ---------------------------------------------------------------- impor absensi massal
def baca_berkas_massal(nama, isi_bytes):
    """CSV atau XLSX -> daftar baris [Tanggal, ID, Jam Masuk, Jam Pulang, Keterangan, Alasan]. Baris judul dilewati otomatis."""
    rows = []
    if nama.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(isi_bytes), data_only=True).active
        for r in ws.iter_rows(values_only=True): rows.append(list(r)[:6])
    else:
        txt = isi_bytes.decode("utf-8-sig", errors="replace"); sample = txt[:2000]
        delim = ";" if sample.count(";") > sample.count(",") else ","
        rows = [r[:6] for r in csv.reader(io.StringIO(txt), delimiter=delim)]
    rows = [r + [None] * (6 - len(r)) for r in rows if any(_teks(x) for x in r)]
    if rows and not _tgl(rows[0][0]) and _teks(rows[0][0]).lower().startswith("tanggal"): rows = rows[1:]
    return rows

def impor_massal(db, rows, duplikat="lewati", maks=1000):
    """duplikat: 'lewati' atau 'timpa'. Mengembalikan daftar hasil per baris."""
    if len(rows) > maks: raise ValueError(f"Maksimal {maks} baris sekali proses (file berisi {len(rows)} baris).")
    snap = db.snapshot(); ids = {g["id"].lower(): g["id"] for g in snap.gurus}
    kanon = {k.lower(): k for k in L.KET_SAH}
    sudah = {(L.iso(r["tanggal"]), r["guru_id"]) for r in db.absensi_semua()}
    hasil, lihat = [], set()
    if duplikat == "timpa" and any(True for _ in rows): db.backup("sebelum-impor")
    for i, r in enumerate(rows, 1):
        d, gid_raw, jm_raw, jp_raw, ket_raw, alasan = _tgl(r[0]), _teks(r[1]), r[2], r[3], _teks(r[4]), _teks(r[5])
        def err(m): hasil.append({"baris": i, "hasil": "Error: " + m})
        if not d: err("tanggal tidak valid"); continue
        gid = ids.get(gid_raw.lower())
        if not gid: err("ID tidak dikenal"); continue
        jm, jp = _jam(jm_raw), _jam(jp_raw)
        if (_teks(jm_raw) and not jm) or (_teks(jp_raw) and not jp): err("jam tidak valid"); continue
        ket = ""
        if ket_raw:
            ket = kanon.get(ket_raw.lower(), "")
            if not ket: err("keterangan tidak dikenal"); continue
        if ket in ("Izin Telat Datang", "Izin Pulang Awal", "Izin Telat dan Pulang Awal") and not jm: err("keterangan izin telat/pulang awal butuh jam masuk"); continue
        kunci = (L.iso(d), gid)
        if kunci in lihat: err("ganda di dalam file"); continue
        lihat.add(kunci)
        if not (jm or jp or ket): ket = "Alpa"
        if kunci in sudah and duplikat == "lewati": hasil.append({"baris": i, "hasil": "Dilewati: sudah ada"}); continue
        st = db.upsert_absensi(d, gid, jm, jp, ket, alasan, commit=False)
        hasil.append({"baris": i, "hasil": "OK (baru)" if st == "baru" else "OK (diperbarui)"})
    db.selesai_tulis()
    db.catat("impor-massal", f"{len(rows)} baris: " + ", ".join(f"{k}={sum(1 for h in hasil if h['hasil'].startswith(k))}" for k in ("OK (baru)", "OK (diperbarui)", "Dilewati", "Error")))
    return hasil
