"""Operasi bisnis yang mengubah data. Setiap operasi punya mode pratinjau (konfirmasi=False) dan mode simpan (konfirmasi=True)."""
from __future__ import annotations
import re
from datetime import date, timedelta
from . import logic as L

MAKS_SEMESTER = 20
KET_BUTUH_ALASAN = ("Izin", "Sakit", "Dinas Luar", "Izin Telat Datang", "Izin Pulang Awal", "Izin Telat dan Pulang Awal")
KET_BUTUH_JAM = ("Izin Telat Datang", "Izin Pulang Awal", "Izin Telat dan Pulang Awal")

def _ket_kanon(s):
    s = (s or "").strip()
    for k in L.KET_SAH:
        if k.lower() == s.lower(): return k
    return None if s else ""

# ------------------------------------------------------------------ simpan harian
def pratinjau_baris(snap, tgl, baris):
    """Status, catatan, dan jadwal tiap guru pada layar Input Harian (belum disimpan)."""
    out = {}
    for b in baris:
        gid = b["guru_id"]; jm = L.parse_jam(b.get("jam_masuk")); jp = L.parse_jam(b.get("jam_pulang")); ket = _ket_kanon(b.get("ket")) or ""
        jmasuk, jpulang = snap.jadwal_jam(gid, tgl)
        telat = L.menit_telat(jm or "", jmasuk, snap.toleransi); pa = L.menit_pulang_awal(jp or "", jpulang)
        out[gid] = {"status": L.status_input(jm or "", jp or "", ket, b.get("alasan") or "", telat, pa), "catatan": snap.catatan_hari(gid, tgl),
                    "jadwal_masuk": jmasuk, "jadwal_pulang": jpulang, "jam_masuk": jm if jm is not None else b.get("jam_masuk"), "jam_pulang": jp if jp is not None else b.get("jam_pulang"),
                    "salah_jam_masuk": jm is None, "salah_jam_pulang": jp is None}
    terisi = sum(1 for b in baris if (L.parse_jam(b.get("jam_masuk")) or L.parse_jam(b.get("jam_pulang")) or _ket_kanon(b.get("ket"))))
    wajib = sum(1 for g in snap.gurus if snap.catatan_hari(g["id"], tgl) == "")
    return {"baris": out, "terisi": terisi, "wajib": wajib}

def simpan_harian(db, tgl, baris, konfirmasi=False):
    """Aturan penyimpanan harian (lihat dokumentasi): kosong = Alpa kecuali catatan terisi; simpan ulang = perbarui."""
    snap = db.snapshot(); tgl = L.parse_tgl(tgl)
    if not tgl: return {"ok": False, "error": "Tanggal tidak valid. Gunakan format dd/mm/yyyy."}
    data = {b["guru_id"]: b for b in baris}; ada = db.absensi_tanggal(tgl)
    errors, peringatan, rencana = [], [], []
    r = {"terisi": 0, "alpa": 0, "dilewati_catatan": 0, "dilewati_ada": 0, "baru": 0, "diperbarui": 0}
    for g in snap.gurus:
        gid = g["id"]; b = data.get(gid, {})
        jm, jp, ket = L.parse_jam(b.get("jam_masuk")), L.parse_jam(b.get("jam_pulang")), _ket_kanon(b.get("ket"))
        alasan = (b.get("alasan") or "").strip()
        if jm is None or jp is None: errors.append(f"{g['nama']}: jam tidak valid (contoh yang benar: 07:45)."); continue
        if ket is None: errors.append(f"{g['nama']}: keterangan tidak dikenal."); continue
        if ket in KET_BUTUH_JAM and not jm: errors.append(f"{g['nama']}: keterangan '{ket}' harus disertai jam masuk."); continue
        isi = bool(jm or jp or ket); catatan = snap.catatan_hari(gid, tgl)
        if isi and ket in KET_BUTUH_ALASAN and not alasan: peringatan.append(f"{g['nama']}: keterangan {ket} belum ada alasan.")
        if not isi:
            if catatan: r["dilewati_catatan"] += 1; continue
            if gid in ada: r["dilewati_ada"] += 1; continue
            r["alpa"] += 1; rencana.append((gid, "", "", "Alpa", alasan, "baru")); continue
        r["terisi"] += 1; rencana.append((gid, jm, jp, ket, alasan, "diperbarui" if gid in ada else "baru"))
    if tgl.weekday() >= 5: peringatan.append("Tanggal ini jatuh pada akhir pekan (Sabtu/Minggu).")
    for x in rencana: r[x[5]] += 1
    r["baru"] -= 0
    if errors: return {"ok": False, "error": "Data belum bisa disimpan:\n" + "\n".join(errors), "errors": errors}
    out = {"ok": True, "ringkas": r, "peringatan": peringatan, "tanggal": L.tgl_id(tgl), "disimpan": False}
    if konfirmasi:
        for gid, jm, jp, ket, alasan, _ in rencana: db.upsert_absensi(tgl, gid, jm, jp, ket, alasan, commit=False)
        db.selesai_tulis(); out["disimpan"] = True
        db.catat("simpan-harian", f"{L.tgl_id(tgl)}: baru {r['baru']}, diperbarui {r['diperbarui']}, alpa otomatis {r['alpa']}, dilewati {r['dilewati_catatan'] + r['dilewati_ada']}")
    return out

def hapus_tanggal(db, tgl, konfirmasi=False):
    tgl = L.parse_tgl(tgl)
    if not tgl: return {"ok": False, "error": "Tanggal tidak valid."}
    n = db.hitung_absensi(tgl, tgl)["baris"]
    if konfirmasi and n:
        db.hapus_absensi(tgl, tgl); db.catat("hapus-tanggal", f"{L.tgl_id(tgl)}: {n} baris")
    return {"ok": True, "baris": n, "dihapus": bool(konfirmasi and n)}

def hapus_rentang(db, dari, sampai, ids_teks="SEMUA", konfirmasi=False, kata_hapus=""):
    d1, d2 = L.parse_tgl(dari), L.parse_tgl(sampai)
    if not d1: return {"ok": False, "error": "Tanggal awal tidak valid. Gunakan format dd/mm/yyyy."}
    if not d2: return {"ok": False, "error": "Tanggal akhir tidak valid. Gunakan format dd/mm/yyyy."}
    if d2 < d1: return {"ok": False, "error": "Tanggal akhir lebih awal dari tanggal awal."}
    teks = (ids_teks or "").strip()
    if not teks: return {"ok": False, "error": "Pilihan guru kosong. Ketik SEMUA atau daftar ID (contoh K001,K005)."}
    ids = None
    if teks.upper() != "SEMUA":
        peta = {g["id"].lower(): g["id"] for g in db.gurus()}; ids = []
        for x in re.split(r"[,\s;]+", teks):
            if x and x.lower() not in peta: return {"ok": False, "error": f"ID '{x}' tidak ditemukan."}
            if x: ids.append(peta[x.lower()])
    h = db.hitung_absensi(d1, d2, ids); out = {"ok": True, "ringkas": h, "perlu_ketik_hapus": h["baris"] > 100, "dihapus": 0}
    if h["baris"] == 0: out["pesan"] = "Tidak ada data pada rentang itu. Tidak ada yang dihapus dan tidak ada backup yang dibuat."; return out
    if konfirmasi:
        if h["baris"] > 100 and kata_hapus.strip() != "HAPUS": return {"ok": False, "error": "Untuk menghapus lebih dari 100 baris, ketik HAPUS (huruf besar)."}
        out["backup"] = db.backup("sebelum-hapus"); out["dihapus"] = db.hapus_absensi(d1, d2, ids)
        db.catat("hapus-rentang", f"{L.tgl_id(d1)} s/d {L.tgl_id(d2)} ({'semua guru' if ids is None else ','.join(ids)}): {out['dihapus']} baris")
    return out

# ------------------------------------------------------------------ jadwal
def buat_versi_jadwal(db, tgl, ids_teks="SEMUA", konfirmasi=False):
    d = L.parse_tgl(tgl)
    if not d: return {"ok": False, "error": "Tanggal tidak valid."}
    snap = db.snapshot(); semua = [g["id"] for g in snap.gurus]
    if (ids_teks or "").strip().upper() in ("", "SEMUA"): target = semua
    else:
        peta = {x.lower(): x for x in semua}; target = []
        for x in re.split(r"[,\s;]+", ids_teks):
            if x and x.lower() not in peta: return {"ok": False, "error": f"ID '{x}' tidak ditemukan."}
            if x: target.append(peta[x.lower()])
    dibuat, dilewati = [], []
    for gid in target:
        if any(v["mulai"] == d for v in snap.versi.get(gid, [])): dilewati.append(gid); continue
        v = snap.versi_pada(gid, d); hari = v["hari"] if v else [1, 1, 1, 1, 1, 0]
        dibuat.append((gid, hari, list(v["masuk"]) if v else [""] * 6, list(v["pulang"]) if v else [""] * 6))
    if konfirmasi:
        for gid, h, m, p in dibuat: db.tambah_versi(gid, d, h, m, p)
        db.catat("versi-jadwal", f"berlaku {L.tgl_id(d)}: {len(dibuat)} guru, dilewati {len(dilewati)}")
    return {"ok": True, "dibuat": [x[0] for x in dibuat], "dilewati": dilewati, "disimpan": bool(konfirmasi)}

def tambah_libur_semester(db, nama, dari, sampai, konfirmasi=False):
    nama = (nama or "").strip()
    if not nama: return {"ok": False, "error": "Nama libur belum diisi."}
    d1, d2 = L.parse_tgl(dari), L.parse_tgl(sampai)
    if not d1: return {"ok": False, "error": "Tanggal awal tidak valid. Gunakan format dd/mm/yyyy."}
    if not d2: return {"ok": False, "error": "Tanggal akhir tidak valid. Gunakan format dd/mm/yyyy."}
    if d2 < d1: return {"ok": False, "error": "Tanggal akhir lebih awal dari tanggal awal."}
    ada = db.semester_list()
    if len(ada) >= MAKS_SEMESTER: return {"ok": False, "error": f"Ruang libur semester sudah penuh ({MAKS_SEMESTER} periode). Hapus periode lama yang tidak diperlukan."}
    tumpang = [f"{s['nama']} ({L.tgl_id(s['mulai'])} - {L.tgl_id(s['selesai'])})" for s in ada if s["mulai"] <= d2 and s["selesai"] >= d1]
    kal = (d2 - d1).days + 1; kerja = sum(1 for i in range(kal) if (d1 + timedelta(days=i)).weekday() < 5)
    if konfirmasi: db.tambah_semester(nama, d1, d2); db.catat("libur-semester", f"{nama}: {L.tgl_id(d1)} s/d {L.tgl_id(d2)}")
    return {"ok": True, "hari_kalender": kal, "hari_kerja": kerja, "tumpang": tumpang, "disimpan": bool(konfirmasi)}

# ------------------------------------------------------------------ guru baru dan guru keluar
def id_baru(gurus):
    ada = {g["id"].upper() for g in gurus}; maks = 0
    for g in gurus:
        m = re.fullmatch(r"K(\d+)", g["id"], re.I)
        if m: maks = max(maks, int(m.group(1)))
    n = maks + 1
    while f"K{n:03d}" in ada: n += 1
    return f"K{n:03d}"

def tambah_guru(db, nama, mulai, mapel="", konfirmasi=False):
    nama = (nama or "").strip()
    if not nama: return {"ok": False, "error": "Nama guru belum diisi."}
    d = L.parse_tgl(mulai)
    if not d: return {"ok": False, "error": "Tanggal mulai bertugas tidak valid. Gunakan format dd/mm/yyyy."}
    snap = db.snapshot(); gid = id_baru(snap.gurus)
    kembar = [g["id"] for g in snap.gurus if g["nama"].strip().lower() == nama.lower()]
    mp = snap.mulai_pakai; perlu_versi = bool(mp and d > mp)
    out = {"ok": True, "id": gid, "kembar": kembar, "perlu_versi": perlu_versi, "disimpan": False}
    if konfirmasi:
        db.simpan_guru({"id": gid, "nama": nama, "jabatan": "Guru", "mapel": (mapel or "").strip(), "tgl_mulai": L.iso(d)})
        if perlu_versi:
            db.tambah_versi(gid, None, [0] * 6); db.tambah_versi(gid, d, [1, 1, 1, 1, 1, 0])
        else: db.tambah_versi(gid, None, [1, 1, 1, 1, 1, 0])
        db.catat("guru-baru", f"{gid} {nama}, mulai {L.tgl_id(d)}"); out["disimpan"] = True
    return out

def guru_keluar(db, gid_teks, terakhir, konfirmasi=False):
    snap = db.snapshot(); g = next((x for x in snap.gurus if x["id"].lower() == (gid_teks or "").strip().lower()), None)
    if not g: return {"ok": False, "error": f"ID '{(gid_teks or '').strip()}' tidak ditemukan."}
    gid = g["id"]; t = L.parse_tgl(terakhir)
    if not t: return {"ok": False, "error": "Tanggal tidak valid. Gunakan format dd/mm/yyyy."}
    berhenti = t + timedelta(days=1)
    if any(v["mulai"] == berhenti for v in snap.versi.get(gid, [])): return {"ok": False, "error": f"Guru ini sudah punya versi jadwal yang berlaku mulai {L.tgl_id(berhenti)}. Ubah langsung di sheet Jadwal bila perlu."}
    v = snap.versi_pada(gid, berhenti)
    if v is not None and not any(v["hari"]): return {"ok": False, "error": "Guru ini sudah tidak wajib hadir pada tanggal itu (jadwalnya semua Tidak). Tidak ada yang diubah."}
    sesudah = sum(1 for b in snap.by_guru.get(gid, []) if b["tanggal"] >= berhenti)
    out = {"ok": True, "id": gid, "nama": g["nama"], "berhenti": L.tgl_id(berhenti), "terakhir": L.tgl_id(t), "absensi_sesudah": sesudah, "disimpan": False}
    if konfirmasi:
        vid = db.tambah_versi(gid, berhenti, [0] * 6)
        cat = (g.get("catatan") or "").strip(); g["catatan"] = (cat + " | " if cat else "") + "Keluar mulai " + L.tgl_id(berhenti); db.simpan_guru(g)
        db.catat("guru-keluar", f"{gid} {g['nama']}: hari terakhir {L.tgl_id(t)}"); out.update(disimpan=True, versi_id=vid)
    return out

def batalkan_guru_keluar(db, gid, vid):
    """Menghapus versi 'semua Tidak' hasil guru keluar dan baris 'Keluar mulai ...' pada catatan."""
    db.hapus_versi(int(vid)); g = db.guru(gid)
    if g:
        g["catatan"] = re.sub(r"\s*\|?\s*Keluar mulai \d{2}/\d{2}/\d{4}", "", g.get("catatan") or "").strip(" |"); db.simpan_guru(g)
    db.catat("batal-guru-keluar", gid)
