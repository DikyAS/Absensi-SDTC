"""Laporan PDF (ReportLab) satu halaman, ekspor Excel, dan ekspor CSV."""
from __future__ import annotations
import csv, io
from datetime import date
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, KeepInFrame
from . import logic as L

NAVY = colors.HexColor("#1F3864"); LIGHT = colors.HexColor("#D9E2F3"); ABU = colors.HexColor("#595959")

def pct(p): return "" if p is None else f"{p * 100:.1f}%".replace(".", ",")
def tgl_panjang(d): return f"{d.day} {L.BULAN[d.month - 1]} {d.year}"

def S(nama, **kw):
    dasar = dict(fontName="Helvetica", fontSize=9, leading=11); dasar.update(kw); return ParagraphStyle(nama, **dasar)

def kop(p, judul, baris_sub=()):
    out = []
    if p.get("instansi"): out.append(Paragraph(p["instansi"], S("i", fontName="Helvetica-Bold", fontSize=14, leading=17, textColor=NAVY, alignment=1)))
    if p.get("alamat"): out.append(Paragraph(p["alamat"], S("a", fontSize=8.5, textColor=ABU, alignment=1)))
    out += [Spacer(1, 4), Paragraph(judul, S("j", fontName="Helvetica-Bold", fontSize=12, leading=15, alignment=1))]
    for t in baris_sub: out.append(Paragraph(t, S("s", fontSize=9.5, alignment=1, textColor=ABU)))
    tb = Table([[""]], colWidths=["100%"], rowHeights=[3]); tb.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 1.5, NAVY)]))
    return out + [Spacer(1, 3), tb, Spacer(1, 6)]

def tanda_tangan(p, lebar):
    isi = []
    if p.get("kota") or True: isi.append(Paragraph(f"{p['kota'] + ', ' if p.get('kota') else ''}{tgl_panjang(date.today())}", S("t", fontSize=10, leading=13)))
    if p.get("jabatan_ttd"): isi.append(Paragraph(p["jabatan_ttd"], S("t2", fontSize=10, leading=13)))
    isi.append(Spacer(1, 34))
    if p.get("penandatangan"): isi.append(Paragraph(f"<u><b>{p['penandatangan']}</b></u>", S("t3", fontSize=10, leading=13)))
    if p.get("nip_ttd"): isi.append(Paragraph("NIP. " + p["nip_ttd"], S("t4", fontSize=10, leading=13)))
    blok = Table([[x] for x in isi], colWidths=[7 * cm]); blok.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    w = Table([["", blok]], colWidths=[lebar - 7.5 * cm, 7.5 * cm]); w.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")])); return [Spacer(1, 10), w]

def _tabel(data, lebar_kol, header_baris=1, total=False, warna_sel=None, font=8):
    judul_st = S("th", fontName="Helvetica-Bold", fontSize=7.2, leading=8.6, textColor=colors.white, alignment=1)
    data = [[Paragraph(str(c).replace("\n", "<br/>"), judul_st) if (i < header_baris and isinstance(c, str)) else c for c in row] if i < header_baris else row for i, row in enumerate(data)]
    t = Table(data, colWidths=lebar_kol, repeatRows=header_baris)
    st = [("FONTNAME", (0, 0), (-1, -1), "Helvetica"), ("FONTSIZE", (0, 0), (-1, -1), font), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BFBFBF")),
          ("BACKGROUND", (0, 0), (-1, header_baris - 1), NAVY), ("TEXTCOLOR", (0, 0), (-1, header_baris - 1), colors.white), ("FONTNAME", (0, 0), (-1, header_baris - 1), "Helvetica-Bold"),
          ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2)]
    for r in range(header_baris + (1 if total else 0), len(data)):
        if r % 2 == 0: st.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#F5F7FA")))
    if total: st += [("BACKGROUND", (0, header_baris), (-1, header_baris), LIGHT), ("FONTNAME", (0, header_baris), (-1, header_baris), "Helvetica-Bold"), ("TEXTCOLOR", (0, header_baris), (-1, header_baris), NAVY)]
    st += warna_sel or []; t.setStyle(TableStyle(st)); return t

def _bangun(path, ukuran, isi, margin=1.0 * cm):
    doc = SimpleDocTemplate(path, pagesize=ukuran, leftMargin=margin, rightMargin=margin, topMargin=margin, bottomMargin=margin,
                            title="Laporan Absensi Guru", author="Aplikasi Absensi Guru")
    w, h = doc.width, doc.height
    doc.build([KeepInFrame(w, h, isi, mode="shrink", hAlign="CENTER", vAlign="TOP")])      # selalu satu halaman, tanda tangan ikut

HEAD_REKAP = ["No", "Nama Guru", "Hari\nWajib", "Hadir", "Dinas\nLuar", "Izin", "Sakit", "Cuti", "Alpa", "Telat\n(kali)", "Telat\n(menit)", "Izin Telat\n(kali)",
              "Pulang Awal\n(kali)", "Pulang Awal\n(menit)", "Izin Pulang\nAwal (kali)", "% Hadir"]
KEYS_REKAP = ["wajib", "hadir", "dl", "izin", "sakit", "cuti", "alpa", "telat_kali", "telat_menit", "itelat_kali", "pa_kali", "pa_menit", "ipa_kali"]

def _data_rekap(rk, aktif):
    rk = [r for r in rk if r["id"] in aktif]
    total = ["", "TOTAL / RATA-RATA"] + [sum(r[k] for r in rk) for k in KEYS_REKAP]
    ps = [r["persen"] for r in rk if r["persen"] is not None]; total.append(pct(sum(ps) / len(ps)) if ps else "")
    return [HEAD_REKAP, total] + [[i, r["nama"]] + [r[k] for k in KEYS_REKAP] + [pct(r["persen"])] for i, r in enumerate(rk, 1)]

def _lebar_rekap(lebar): return [0.9 * cm, 6.2 * cm] + [1.45 * cm] * 12 + [1.6 * cm, 1.7 * cm]

def pdf_bulanan(db, y, m, path):
    snap = db.snapshot(); p = db.pengaturan(); rk = L.rekap_bulanan(snap, y, m); aktif = L.guru_aktif_bulan(snap, y, m); awal, akhir = L.jendela_bulan(snap, y, m)
    sub = [f"Periode: {L.BULAN[m - 1]} {y}", f"Data diinput sampai {L.tgl_id(akhir)}" if akhir else "Belum ada data pada bulan ini"]
    data = _data_rekap(rk, aktif); tb = _tabel(data, _lebar_rekap(0), total=True)
    cat = Paragraph("Alpa = Hari Wajib - hadir - dinas luar - izin - sakit. Telat dan pulang awal 'biasa' dipisah dari yang berizin. % Hadir = (hadir + dinas luar) / hari wajib.", S("c", fontSize=7.5, textColor=ABU, fontName="Helvetica-Oblique"))
    _bangun(path, landscape(A4), kop(p, "LAPORAN KEHADIRAN GURU - BULANAN", sub) + [tb, Spacer(1, 3), cat] + tanda_tangan(p, landscape(A4)[0] - 2 * cm))

def pdf_tahunan(db, y, path):
    snap = db.snapshot(); p = db.pengaturan(); rt = L.rekap_tahunan(snap, y); aktif = L.guru_aktif_tahun(snap, y)
    data = _data_rekap(rt["tabel"], aktif); tb = _tabel(data, _lebar_rekap(0), total=True)
    cat = Paragraph("Dijumlahkan dari bulan-bulan yang sudah ada datanya. Alpa = Hari Wajib - hadir - dinas luar - izin - sakit.", S("c", fontSize=7.5, textColor=ABU, fontName="Helvetica-Oblique"))
    _bangun(path, landscape(A4), kop(p, "LAPORAN KEHADIRAN GURU - TAHUNAN", [f"Tahun: {y}"]) + [tb, Spacer(1, 3), cat] + tanda_tangan(p, landscape(A4)[0] - 2 * cm))

def _warna_persen(v):
    if v is None: return None
    a = (0.5, (0xF8, 0xCB, 0xAD)); b = (0.8, (0xFF, 0xF2, 0xCC)); c = (1.0, (0xC6, 0xE0, 0xB4))
    if v <= a[0]: rgb = a[1]
    elif v <= b[0]: t = (v - a[0]) / (b[0] - a[0]); rgb = tuple(int(a[1][i] + (b[1][i] - a[1][i]) * t) for i in range(3))
    else: t = min(1, (v - b[0]) / (c[0] - b[0])); rgb = tuple(int(b[1][i] + (c[1][i] - b[1][i]) * t) for i in range(3))
    return colors.Color(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)

def pdf_persen(db, y, path):
    snap = db.snapshot(); p = db.pengaturan(); rt = L.rekap_tahunan(snap, y); aktif = L.guru_aktif_tahun(snap, y)
    mat = [m for m in rt["matriks"] if m["id"] in aktif]
    data = [["No", "Nama Guru"] + L.BULAN_PENDEK + ["Rata-rata"], ["", "SEMUA GURU"] + [pct(v) for v in rt["total_bulan"]] + [""]]
    warna = []
    for i, m in enumerate(mat, 1):
        data.append([i, m["nama"]] + [pct(v) for v in m["bulan"]] + [pct(m["rata"])])
        for j, v in enumerate(m["bulan"] + [m["rata"]]):
            c = _warna_persen(v)
            if c: warna.append(("BACKGROUND", (2 + j, i + 1), (2 + j, i + 1), c))
    tb = _tabel(data, [0.9 * cm, 6.2 * cm] + [1.55 * cm] * 12 + [1.8 * cm], total=True, warna_sel=warna)
    cat = Paragraph("% per bulan = (hadir + dinas luar) / hari wajib pada bulan itu. Bulan tanpa data dikosongkan. Warna: merah muda rendah, kuning sekitar 80%, hijau mendekati 100%.", S("c", fontSize=7.5, textColor=ABU, fontName="Helvetica-Oblique"))
    _bangun(path, landscape(A4), kop(p, "LAPORAN KEHADIRAN GURU - PERSENTASE PER BULAN", [f"Tahun: {y}"]) + [tb, Spacer(1, 3), cat] + tanda_tangan(p, landscape(A4)[0] - 2 * cm))

def data_harian(snap, tgl):
    """Baris Lihat Harian + ringkasan. Dipakai layar dan PDF."""
    baris, rg = [], {"hadir": 0, "telat": 0, "izin": 0, "sakit": 0, "alpa": 0, "dl": 0, "tidak_wajib": 0, "belum": 0}
    for g in snap.gurus:
        gid = g["id"]; jm, jp = snap.jadwal_jam(gid, tgl); r = snap.absensi.get((tgl, gid)); cat = snap.catatan_hari(gid, tgl)
        if r:
            h = L.hitung_baris(snap, gid, tgl, r["jam_masuk"], r["jam_pulang"], r["ket"]); st = h["status"]; telat, pa = h["telat"], h["pa"]; alasan = r["alasan"]
            if r["jam_masuk"]: rg["hadir"] += 1
            if telat > 0 and r["ket"] not in L.KET_IZIN_TELAT: rg["telat"] += 1
            if st == "Izin": rg["izin"] += 1
            elif st == "Sakit": rg["sakit"] += 1
            elif st == "Alpa": rg["alpa"] += 1
            elif st == "Dinas Luar": rg["dl"] += 1
        elif cat:
            st, telat, pa, alasan = cat if cat != "Libur" else "Libur", "", "", (snap.nama_libur(tgl) if cat == "Libur" else ""); rg["tidak_wajib"] += 1
            if cat.startswith("Cuti"): st = cat
        else: st, telat, pa, alasan = "Belum ada data", "", "", ""; rg["belum"] += 1
        baris.append({"id": gid, "nama": g["nama"], "jadwal_masuk": jm, "jadwal_pulang": jp, "jam_masuk": r["jam_masuk"] if r else "", "jam_pulang": r["jam_pulang"] if r else "",
                      "telat": telat, "pa": pa, "status": st, "alasan": alasan})
    return baris, rg

def pdf_harian(db, tgl, path):
    snap = db.snapshot(); p = db.pengaturan(); baris, rg = data_harian(snap, tgl)
    hari = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"][tgl.weekday()]
    sub = [f"{hari}, {tgl_panjang(tgl)}", f"Hadir {rg['hadir']}  |  Telat {rg['telat']}  |  Izin {rg['izin']}  |  Sakit {rg['sakit']}  |  Alpa {rg['alpa']}  |  Dinas Luar {rg['dl']}  |  Tidak wajib/Cuti/Libur {rg['tidak_wajib']}  |  Belum ada data {rg['belum']}"]
    data = [["No", "Nama Guru", "Jadwal\nMasuk", "Jadwal\nPulang", "Jam\nMasuk", "Jam\nPulang", "Telat\n(menit)", "Pulang Awal\n(menit)", "Status", "Alasan / Detail"]]
    for i, b in enumerate(baris, 1): data.append([i, b["nama"], b["jadwal_masuk"], b["jadwal_pulang"], b["jam_masuk"], b["jam_pulang"], b["telat"], b["pa"], b["status"], Paragraph(b["alasan"] or "", S("al", fontSize=7.5, leading=9))])
    tb = _tabel(data, [0.9 * cm, 6 * cm, 1.6 * cm, 1.6 * cm, 1.5 * cm, 1.5 * cm, 1.5 * cm, 2 * cm, 5 * cm, 5.5 * cm])
    _bangun(path, landscape(A4), kop(p, "LAPORAN KEHADIRAN GURU - HARIAN", sub) + [tb] + tanda_tangan(p, landscape(A4)[0] - 2 * cm))

def pdf_guru(db, gid, y, m, path):
    snap = db.snapshot(); p = db.pengaturan(); g = db.guru(gid)
    if not g: raise ValueError("Guru tidak ditemukan.")
    rb = {r["id"]: r for r in L.rekap_bulanan(snap, y, m)}[gid]; rt = {r["id"]: r for r in L.rekap_tahunan(snap, y)["tabel"]}[gid]
    mat = [x for x in L.rekap_tahunan(snap, y)["matriks"] if x["id"] == gid][0]
    lebar = A4[0] - 2 * cm
    def sekat(judul, rows, kol):
        d = [[Paragraph(f"<b>{judul}</b>", S("h", textColor=colors.white))] + [""] * (len(kol) - 1)] + rows
        t = Table(d, colWidths=kol); t.setStyle(TableStyle([("SPAN", (0, 0), (-1, 0)), ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("GRID", (0, 1), (-1, -1), 0.4, colors.HexColor("#BFBFBF")),
                                                           ("FONTSIZE", (0, 1), (-1, -1), 8.5), ("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6)])); return [t, Spacer(1, 4)]
    def pasangan(daftar):   # daftar [(label, nilai)] -> 4 kolom (label, nilai, label, nilai)
        rows = []
        for i in range(0, len(daftar), 2):
            a = daftar[i]; b = daftar[i + 1] if i + 1 < len(daftar) else ("", "")
            rows.append([Paragraph(f"<b>{a[0]}</b>", S("l", fontSize=8)), str(a[1]), Paragraph(f"<b>{b[0]}</b>", S("l", fontSize=8)), str(b[1])])
        return rows
    def rekap_kv(r): return [("Hari Wajib", r["wajib"]), ("Hadir (Kantor)", r["hadir"]), ("Dinas Luar", r["dl"]), ("Izin", r["izin"]), ("Sakit", r["sakit"]), ("Cuti (hari)", r["cuti"]), ("Alpa", r["alpa"]),
                            ("Telat (kali)", r["telat_kali"]), ("Telat (menit)", r["telat_menit"]), ("Izin Telat (kali)", r["itelat_kali"]), ("Izin Telat (menit)", r["itelat_menit"]), ("Pulang Awal (kali)", r["pa_kali"]),
                            ("Pulang Awal (menit)", r["pa_menit"]), ("Izin P. Awal (kali)", r["ipa_kali"]), ("Izin P. Awal (menit)", r["ipa_menit"]), ("% Kehadiran", pct(r["persen"]))]
    kol4 = [3.4 * cm, 5.1 * cm, 3.4 * cm, 5.1 * cm]
    isi = kop(p, "LAPORAN KEHADIRAN GURU - PER GURU", [f"Bulan: {L.BULAN[m - 1]} {y}  |  Tahun: {y}"])
    isi += sekat("DATA GURU", pasangan([("Nama", g["nama"]), ("ID", g["id"]), ("NIP", g.get("nip") or "-"), ("Status", g.get("status") or "-"), ("Jabatan", g.get("jabatan") or "-"), ("Mata pelajaran", g.get("mapel") or "-")]), kol4)
    isi += sekat(f"REKAP BULAN {L.BULAN[m - 1].upper()} {y}", pasangan(rekap_kv(rb)), kol4) + sekat(f"REKAP TAHUN {y}", pasangan(rekap_kv(rt)), kol4)
    isi += sekat("% KEHADIRAN PER BULAN (tahun terpilih)", [L.BULAN_PENDEK[:6], [pct(v) for v in mat["bulan"][:6]], L.BULAN_PENDEK[6:], [pct(v) for v in mat["bulan"][6:]]], [lebar / 6] * 6)
    riw = sorted((b for b in snap.by_guru.get(gid, []) if b["ket"]), key=lambda b: b["tanggal"], reverse=True)[:10]
    rows = [["Tanggal", "Status", "Alasan / Detail"]] + [[L.tgl_id(b["tanggal"]), L.hitung_baris(snap, gid, b["tanggal"], b["jam_masuk"], b["jam_pulang"], b["ket"])["status"], Paragraph(b["alasan"] or "", S("al", fontSize=8, leading=9.5))] for b in riw]
    isi += sekat("RIWAYAT KETERANGAN / ALASAN (10 TERAKHIR)", rows if riw else [["Belum ada keterangan.", "", ""]], [3 * cm, 5.5 * cm, lebar - 8.5 * cm])
    _bangun(path, A4, isi + tanda_tangan(p, lebar))

# ---------------------------------------------------------------- ekspor
def csv_absensi(db):
    out = io.StringIO(); w = csv.writer(out); w.writerow(["Tanggal", "ID", "Jam Masuk", "Jam Pulang", "Keterangan", "Alasan / Detail"])
    for r in sorted(db.absensi_semua(), key=lambda r: (r["tanggal"], r["guru_id"])): w.writerow([L.tgl_id(r["tanggal"]), r["guru_id"], r["jam_masuk"], r["jam_pulang"], r["ket"], r["alasan"]])
    return out.getvalue().encode("utf-8-sig")

def xlsx_rekap(db, y, m):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    snap = db.snapshot(); wb = Workbook(); ws = wb.active; ws.title = "Rekap Bulanan"
    judul = ["ID", "Nama", "Hari Wajib", "Hadir", "Dinas Luar", "Izin", "Sakit", "Cuti", "Alpa", "Telat (kali)", "Telat (menit)", "Izin Telat (kali)", "Izin Telat (menit)",
             "Pulang Awal (kali)", "Pulang Awal (menit)", "Izin Pulang Awal (kali)", "Izin Pulang Awal (menit)", "% Kehadiran"]
    def tulis(ws, rk):
        ws.append(judul)
        for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F3864"); c.alignment = Alignment(wrap_text=True, horizontal="center")
        for r in rk:
            ws.append([r["id"], r["nama"]] + [r[k] for k in L.KOLOM_REKAP] + [r["persen"]]); ws.cell(ws.max_row, 18).number_format = "0.0%"
        ws.column_dimensions["B"].width = 30; ws.freeze_panes = "C2"
    tulis(ws, L.rekap_bulanan(snap, y, m)); ws2 = wb.create_sheet("Rekap Tahunan"); tulis(ws2, L.rekap_tahunan(snap, y)["tabel"])
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()
