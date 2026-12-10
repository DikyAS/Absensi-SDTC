"""Server lokal (hanya 127.0.0.1) dan halaman aplikasi. Tampilan dirender di server; interaksi memakai JSON."""
from __future__ import annotations
import html, json, os, re, secrets, tempfile, threading, time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse
from . import VERSION, actions as A, charts, importer, logic as L, pembaruan, reports

esc = html.escape
STATIC = os.path.abspath(os.path.join(os.path.dirname(__file__), "static"))
MENU = [("input", "Input Harian"), ("lihat", "Lihat Harian"), ("profil", "Profil Guru"), ("dashboard", "Dashboard"), ("rekap", "Rekap Bulanan"), ("tahunan", "Rekap Tahunan"), ("-", ""),
        ("guru", "Data Guru"), ("jadwal", "Jadwal"), ("cuti", "Cuti"), ("libur", "Libur"), ("pengaturan", "Pengaturan"), ("-", ""),
        ("laporan", "Laporan PDF"), ("backup", "Backup & Hapus"), ("impor", "Impor"), ("pembaruan", "Pembaruan"), ("log", "Log aktivitas")]

def pct(p): return "" if p is None else f"{p * 100:.1f}%".replace(".", ",")
def kelas_status(s):
    s = s or ""
    if s.startswith("Alpa"): return "s-alpa"
    if s == "Sakit": return "s-sakit"
    if s == "Dinas Luar": return "s-dl"
    if "Izin Telat" in s or "Izin Pulang Awal" in s: return "s-izint"
    if s == "Izin": return "s-izin"
    if s.startswith("Telat"): return "s-telat"
    if s.startswith("Cuti"): return "s-cuti"
    if s.startswith(("Libur", "Tidak wajib")) or s in ("Belum ada data", "Cek jam masuk"): return "s-netral"
    return ""

class Aplikasi:
    def __init__(self, db):
        self.db = db; self.token = secrets.token_urlsafe(16); self.ping = None; self.dibuka = time.time(); self.berhenti = threading.Event(); self.pembaruan = None; self.setelah_keluar = []

class Halaman(Exception):
    def __init__(self, status=404, pesan="Halaman tidak ditemukan"): self.status, self.pesan = status, pesan

# ------------------------------------------------------------------ kerangka halaman
def kerangka(app, aktif, judul, isi, skrip=""):
    nav = "".join('<div class="sep"></div>' if k == "-" else f'<a href="/{k}" class="{"aktif" if k == aktif else ""}">{esc(n)}</a>' for k, n in MENU)
    nama = esc(app.db.pengaturan().get("instansi") or "Absensi Guru")
    banner = (f'<div class="sep"></div><a href="/pembaruan" style="background:#f0b429;color:#1b1f27;font-weight:600">Pembaruan tersedia: v{esc(app.pembaruan["versi"])}</a>' if app.pembaruan else "")
    return (f'<!doctype html><html lang="id"><head><meta charset="utf-8"><title>{esc(judul)} - Absensi Guru</title><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="token" content="{app.token}"><link rel="icon" href="data:,"><link rel="stylesheet" href="/static/app.css"></head><body><nav><h1>Absensi Guru<br><small style="font-weight:400;font-size:12px;color:#b8c9e6">{nama}</small></h1>{nav}'
            f'{banner}<div class="sep"></div><a href="#" id="keluar">Keluar dari aplikasi</a><div style="padding:8px 16px;font-size:11px;color:#9fb3d6">versi {VERSION}</div></nav>'
            f'<main><h2>{esc(judul)}</h2>{isi}</main><script src="/static/app.js"></script>{skrip}'
            '<script>document.getElementById("keluar").onclick=async e=>{e.preventDefault();if(await tanya("Keluar","Tutup aplikasi? Backup otomatis akan dibuat.","Keluar")){await kirim("/api/keluar");document.body.innerHTML="<p style=\\"padding:40px;font-size:18px\\">Aplikasi sudah ditutup. Anda boleh menutup jendela ini.</p>";}}</script></body></html>')

def param_tgl(q, nama="tgl", default=None):
    d = L.parse_tgl((q.get(nama) or [""])[0]); return d or default or date.today()

def param_bulan(q, snap):
    m = re.fullmatch(r"(\d{4})-(\d{2})", (q.get("bulan") or [""])[0])
    if m and 1 <= int(m.group(2)) <= 12: return int(m.group(1)), int(m.group(2))
    t = max(snap.by_tanggal) if snap.by_tanggal else date.today(); return t.year, t.month

def pilih_bulan(url, y, m): return f'<label>Bulan: <input type="month" value="{y}-{m:02d}" onchange="location=\'{url}?bulan=\'+this.value"></label>'
def opsi_guru(gurus, pilih=None): return "".join(f'<option value="{esc(g["id"])}"{" selected" if g["id"] == pilih else ""}>{esc(g["id"])} - {esc(g["nama"])}</option>' for g in gurus)

# ------------------------------------------------------------------ halaman
def h_input(app, q):
    snap = app.db.snapshot(); tgl = param_tgl(q); pr = A.pratinjau_baris(snap, tgl, [{"guru_id": g["id"]} for g in snap.gurus]); ada = len(app.db.absensi_tanggal(tgl))
    baris = []
    for i, g in enumerate(snap.gurus, 1):
        x = pr["baris"][g["id"]]; opsi = '<option value=""></option>' + "".join(f'<option>{esc(k)}</option>' for k in L.KET_SAH)
        baris.append(f'<tr data-id="{esc(g["id"])}"><td class="c">{i}</td><td>{esc(g["id"])}</td><td>{esc(g["nama"])}</td><td class="c"><input class="jam jm" type="text" inputmode="numeric" placeholder="07:30"></td>'
                     f'<td class="c"><input class="jam jp" type="text" inputmode="numeric" placeholder="15:00"></td><td><select class="ket">{opsi}</select></td><td><input class="alasan" type="text"></td>'
                     f'<td class="status {kelas_status(x["status"])}">{esc(x["status"])}</td><td class="catatan">{esc(x["catatan"])}</td><td class="c jmasuk">{x["jadwal_masuk"]}</td><td class="c jpulang">{x["jadwal_pulang"]}</td></tr>')
    hari = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"][tgl.weekday()]
    isi = (f'<p class="sub">Isi jam masuk/pulang atau pilih keterangan (+ alasan). Dikosongkan = Alpa; guru tidak wajib / cuti / libur dilewati. Ketik jam seperti 0745 atau 07:45. Simpan: Ctrl+S.</p>'
           f'<div class="bar"><label>Tanggal: <input type="date" id="tgl" value="{tgl.isoformat()}"></label><b>{hari}</b><span class="kecil-t">Terisi: <b id="terisi"></b></span><span class="spasi"></span>'
           f'<button class="abu" id="b-muat">Muat data tanggal</button><button class="abu" id="b-kosong">Kosongkan</button><button class="merah" id="b-hapus">Hapus data tanggal</button><button id="b-simpan">Simpan hari ini</button></div>'
           + (f'<div class="info">Sudah ada <b>{ada}</b> baris tersimpan pada tanggal ini. Klik <b>Muat data tanggal</b> untuk melihat atau mengoreksinya.</div>' if ada else "")
           + '<div class="peringatan" id="draf" style="display:none">Isian yang belum disimpan dipulihkan. <button class="kecil abu" id="buang-draf">Buang draf</button></div>'
           + '<table id="tabel-input"><thead><tr><th class="c">No</th><th>ID</th><th>Nama</th><th class="c">Jam Masuk</th><th class="c">Jam Pulang</th><th>Keterangan</th><th>Alasan / Detail</th><th class="c">Status</th><th>Catatan hari ini</th><th class="c">Jadwal Masuk</th><th class="c">Jadwal Pulang</th></tr></thead><tbody>'
           + "".join(baris) + "</tbody></table>")
    isi += f'<script>const INPUT={{tgl:"{tgl.isoformat()}",tglId:"{L.tgl_id(tgl)}"}};</script>'      # harus sebelum app.js
    return "Input Harian", isi, ""

def h_lihat(app, q):
    snap = app.db.snapshot(); tgl = param_tgl(q); baris, rg = reports.data_harian(snap, tgl)
    rows = "".join(f'<tr><td class="c">{i}</td><td>{esc(b["nama"])}</td><td class="c">{b["jadwal_masuk"]}</td><td class="c">{b["jadwal_pulang"]}</td><td class="c">{b["jam_masuk"]}</td><td class="c">{b["jam_pulang"]}</td>'
                   f'<td class="c">{b["telat"]}</td><td class="c">{b["pa"]}</td><td class="status {kelas_status(b["status"])}">{esc(b["status"])}</td><td>{esc(b["alasan"])}</td></tr>' for i, b in enumerate(baris, 1))
    ring = f'Hadir {rg["hadir"]} | Telat {rg["telat"]} | Izin {rg["izin"]} | Sakit {rg["sakit"]} | Alpa {rg["alpa"]} | Dinas Luar {rg["dl"]} | Cuti/tidak wajib/libur {rg["tidak_wajib"]} | Belum ada data {rg["belum"]}'
    isi = (f'<div class="bar"><label>Tanggal: <input type="date" value="{tgl.isoformat()}" onchange="location=\'/lihat?tgl=\'+this.value"></label><span class="spasi"></span><a class="tombol abu" href="/pdf/harian?tgl={tgl.isoformat()}" target="_blank">Laporan PDF</a></div>'
           f'<p class="sub">{ring}</p><table><thead><tr><th class="c">No</th><th>Nama</th><th class="c">Jadwal Masuk</th><th class="c">Jadwal Pulang</th><th class="c">Jam Masuk</th><th class="c">Jam Pulang</th><th class="c">Telat (menit)</th><th class="c">Pulang Awal (menit)</th><th class="c">Status</th><th>Alasan / Detail</th></tr></thead><tbody>{rows}</tbody></table>')
    return "Lihat Harian", isi, ""

KOL_TABEL = [("wajib", "Hari Wajib"), ("hadir", "Hadir"), ("dl", "Dinas Luar"), ("izin", "Izin"), ("sakit", "Sakit"), ("cuti", "Cuti"), ("alpa", "Alpa"), ("telat_kali", "Telat (kali)"), ("telat_menit", "Telat (menit)"),
             ("itelat_kali", "Izin Telat (kali)"), ("itelat_menit", "Izin Telat (menit)"), ("pa_kali", "Pulang Awal (kali)"), ("pa_menit", "Pulang Awal (menit)"), ("ipa_kali", "Izin P. Awal (kali)"), ("ipa_menit", "Izin P. Awal (menit)")]

def tabel_rekap(rk, aktif=None):
    rk = [r for r in rk if aktif is None or r["id"] in aktif]
    kepala = "<tr><th>ID</th><th>Nama</th>" + "".join(f'<th class="c">{n}</th>' for _, n in KOL_TABEL) + '<th class="c">% Hadir</th></tr>'
    ps = [r["persen"] for r in rk if r["persen"] is not None]
    tot = '<tr class="total"><td></td><td>TOTAL / RATA-RATA</td>' + "".join(f'<td class="c">{sum(r[k] for r in rk)}</td>' for k, _ in KOL_TABEL) + f'<td class="c">{pct(sum(ps) / len(ps)) if ps else ""}</td></tr>'
    body = "".join(f'<tr><td>{esc(r["id"])}</td><td style="white-space:nowrap">{esc(r["nama"])}</td>' + "".join(f'<td class="c">{r[k]}</td>' for k, _ in KOL_TABEL) + f'<td class="c">{pct(r["persen"])}</td></tr>' for r in rk)
    return f'<div style="overflow-x:auto"><table><thead>{kepala}</thead><tbody>{tot}{body}</tbody></table></div>'

def h_rekap(app, q):
    snap = app.db.snapshot(); y, m = param_bulan(q, snap); awal, akhir = L.jendela_bulan(snap, y, m)
    info = (f'Mulai hitung {L.tgl_id(awal)} | Data terakhir {L.tgl_id(akhir)}' if akhir else "Belum ada data pada bulan ini (hari wajib = 0).")
    isi = (f'<div class="bar">{pilih_bulan("/rekap", y, m)}<span class="spasi"></span><a class="tombol abu" href="/export/rekap.xlsx?bulan={y}-{m:02d}">Ekspor Excel</a><a class="tombol" href="/pdf/bulanan?bulan={y}-{m:02d}" target="_blank">Laporan PDF</a></div>'
           f'<p class="sub">{info}</p>' + tabel_rekap(L.rekap_bulanan(snap, y, m)))
    return "Rekap Bulanan - " + f"{L.BULAN[m - 1]} {y}", isi, ""

def h_tahunan(app, q):
    snap = app.db.snapshot(); y = int((q.get("tahun") or [str(param_bulan(q, snap)[0])])[0]); rt = L.rekap_tahunan(snap, y)
    mat = "".join(f'<tr><td>{esc(x["id"])}</td><td>{esc(x["nama"])}</td>' + "".join(f'<td class="c">{pct(v)}</td>' for v in x["bulan"]) + f'<td class="c">{pct(x["rata"])}</td></tr>' for x in rt["matriks"])
    tot = '<tr class="total"><td></td><td>SEMUA GURU</td>' + "".join(f'<td class="c">{pct(v)}</td>' for v in rt["total_bulan"]) + "<td></td></tr>"
    isi = (f'<div class="bar"><label>Tahun: <input type="number" value="{y}" style="width:90px" onchange="location=\'/tahunan?tahun=\'+this.value"></label><span class="spasi"></span>'
           f'<a class="tombol abu" href="/pdf/persen?tahun={y}" target="_blank">PDF % per bulan</a><a class="tombol" href="/pdf/tahunan?tahun={y}" target="_blank">PDF tahunan</a></div>'
           '<p class="sub">Total setahun per guru, dijumlahkan dari bulan-bulan yang sudah ada datanya.</p>' + tabel_rekap(rt["tabel"])
           + '<h3>% Kehadiran per bulan</h3><div style="overflow-x:auto"><table><thead><tr><th>ID</th><th>Nama</th>' + "".join(f'<th class="c">{b}</th>' for b in L.BULAN_PENDEK) + '<th class="c">Rata-rata</th></tr></thead><tbody>' + tot + mat + "</tbody></table></div>")
    return f"Rekap Tahunan - {y}", isi, ""

def h_dashboard(app, q):
    snap = app.db.snapshot(); y, m = param_bulan(q, snap); d = L.dashboard(snap, y, m)
    kartu = "".join(f'<div><b>{pct(v) if n == "Rata-rata Kehadiran" else v}</b><span>{esc(n)}</span></div>' for n, v in d["kartu"])
    def top(judul, lst): return f'<div><h3>{judul}</h3><table><thead><tr><th class="c" style="width:40px">#</th><th>Nama</th><th class="c">Jumlah</th></tr></thead><tbody>' + ("".join(f'<tr><td class="c">{i}</td><td>{esc(n)}</td><td class="c">{v}</td></tr>' for i, (n, v) in enumerate(lst, 1)) or '<tr><td colspan="3" class="c">-</td></tr>') + "</tbody></table></div>"
    isi = (f'<div class="bar">{pilih_bulan("/dashboard", y, m)}</div><div class="kartu">{kartu}</div><div class="tiga">{top("Top 5 paling sering telat (biasa)", d["top_telat"])}{top("Top 5 paling sering pulang awal (biasa)", d["top_pa"])}{top("Top 5 paling sering alpa", d["top_alpa"])}</div>'
           f'<div class="dua"><div><h3>Komposisi kehadiran bulan terpilih</h3>{charts.pie(d["komposisi"])}</div><div><h3>Tren kehadiran per bulan ({y})</h3>{charts.batang(d["tren"], L.BULAN_PENDEK)}</div></div>')
    return "Dashboard - " + f"{L.BULAN[m - 1]} {y}", isi, ""

def h_profil(app, q):
    snap = app.db.snapshot(); y, m = param_bulan(q, snap)
    if not snap.gurus: return "Profil Guru", '<p class="info">Belum ada data guru.</p>', ""
    gid = (q.get("id") or [snap.gurus[0]["id"]])[0]; g = app.db.guru(gid) or snap.gurus[0]; gid = g["id"]
    rb = next(r for r in L.rekap_bulanan(snap, y, m) if r["id"] == gid); rt_all = L.rekap_tahunan(snap, y); rt = next(r for r in rt_all["tabel"] if r["id"] == gid); mat = next(x for x in rt_all["matriks"] if x["id"] == gid)
    def kv(r): return "".join(f'<tr><td><b>{n}</b></td><td class="c">{r[k]}</td></tr>' for k, n in KOL_TABEL) + f'<tr><td><b>% Kehadiran</b></td><td class="c">{pct(r["persen"])}</td></tr>'
    data = "".join(f'<tr><td><b>{n}</b></td><td>{esc(g.get(k) or "-")}</td></tr>' for k, n in (("nama", "Nama"), ("id", "ID"), ("nip", "NIP"), ("status", "Status"), ("jabatan", "Jabatan"), ("mapel", "Mata pelajaran"), ("tgl_mulai", "Mulai bertugas"), ("catatan", "Catatan")))
    versi = "".join(f'<tr><td>{L.tgl_id(v["mulai"]) or "sejak awal"}</td><td>{", ".join(L.HARI[i] for i in range(6) if v["hari"][i]) or "(tidak wajib)"}</td></tr>' for v in snap.versi.get(gid, []))
    riw = sorted((b for b in snap.by_guru.get(gid, []) if b["ket"]), key=lambda b: b["tanggal"], reverse=True)[:10]
    riwh = "".join(f'<tr><td>{L.tgl_id(b["tanggal"])}</td><td class="status {kelas_status(L.hitung_baris(snap, gid, b["tanggal"], b["jam_masuk"], b["jam_pulang"], b["ket"])["status"])}">{esc(L.hitung_baris(snap, gid, b["tanggal"], b["jam_masuk"], b["jam_pulang"], b["ket"])["status"])}</td><td>{esc(b["alasan"])}</td></tr>' for b in riw)
    isi = (f'<div class="bar"><label>Guru: <select onchange="location=\'/profil?bulan={y}-{m:02d}&id=\'+this.value">{opsi_guru(snap.gurus, gid)}</select></label>{pilih_bulan("/profil", y, m).replace("?bulan=", "?id=" + quote(gid) + "&bulan=")}<span class="spasi"></span>'
           f'<a class="tombol" href="/pdf/guru?id={quote(gid)}&bulan={y}-{m:02d}" target="_blank">Laporan PDF guru</a></div><div class="tiga"><div><h3>Data guru</h3><table><tbody>{data}</tbody></table></div>'
           f'<div><h3>Rekap {L.BULAN[m - 1]} {y}</h3><table><tbody>{kv(rb)}</tbody></table></div><div><h3>Rekap tahun {y}</h3><table><tbody>{kv(rt)}</tbody></table></div></div>'
           f'<h3>% Kehadiran per bulan ({y})</h3>{charts.batang([v or 0 for v in mat["bulan"]], L.BULAN_PENDEK)}<div class="dua"><div><h3>Riwayat versi jadwal</h3><table><thead><tr><th>Berlaku mulai</th><th>Hari wajib hadir</th></tr></thead><tbody>{versi or "<tr><td colspan=2>Bawaan: Senin-Jumat</td></tr>"}</tbody></table></div>'
           f'<div><h3>10 keterangan/alasan terakhir</h3><table><thead><tr><th>Tanggal</th><th>Status</th><th>Alasan / Detail</th></tr></thead><tbody>{riwh or "<tr><td colspan=3>Belum ada.</td></tr>"}</tbody></table></div></div>')
    return "Profil Guru", isi, ""

# ------------------------------------------------------------------ data induk
def jam_tampil(v): return v or ""

def keluar_info(snap):
    """Guru yang versi jadwal terakhirnya 'semua Tidak' dengan tanggal berlaku: [(guru, mulai, vid)]."""
    hasil = []
    for g in snap.gurus:
        lst = snap.versi.get(g["id"], [])
        if lst and lst[-1]["mulai"] and not any(lst[-1]["hari"]): hasil.append((g, lst[-1]["mulai"], lst[-1]["id"]))
    return hasil

def h_guru(app, q):
    snap = app.db.snapshot(); gurus = snap.gurus; ubah = (q.get("ubah") or [""])[0]
    keluar = {g["id"]: (m, v) for g, m, v in keluar_info(snap)}
    baris = "".join(f'<tr><td>{esc(g["id"])}</td><td>{esc(g["nama"])}</td><td>{esc(g["jabatan"] or "")}</td><td>{esc(g["mapel"] or "")}</td><td>{esc(g["status"] or "")}</td>'
                    f'<td>{("Keluar mulai " + L.tgl_id(keluar[g["id"]][0])) if g["id"] in keluar else "Aktif"}</td><td class="catatan">{esc(g["catatan"] or "")}</td>'
                    f'<td><a class="tombol kecil abu" href="/guru?ubah={quote(g["id"])}">Ubah</a>' + (f' <button class="kecil abu" onclick="batalKeluar(\'{esc(g["id"])}\',{keluar[g["id"]][1]})">Batalkan keluar</button>' if g["id"] in keluar else "") + "</td></tr>" for g in gurus)
    isi = f'<table><thead><tr><th>ID</th><th>Nama</th><th>Jabatan</th><th>Mata pelajaran</th><th>Status</th><th>Keaktifan</th><th>Catatan</th><th></th></tr></thead><tbody>{baris}</tbody></table>'
    if ubah and app.db.guru(ubah):
        g = app.db.guru(ubah); lab = [("nama", "Nama"), ("jabatan", "Jabatan"), ("nip", "NIP"), ("nik", "NIK"), ("jk", "Jenis kelamin"), ("tempat_lahir", "Tempat lahir"), ("tgl_lahir", "Tanggal lahir"), ("status", "Status"), ("mapel", "Mata pelajaran"),
                                      ("tgl_mulai", "Tanggal mulai bertugas"), ("email", "Email"), ("hp", "No HP"), ("alamat", "Alamat"), ("kontak_darurat", "Kontak darurat"), ("hp_darurat", "HP darurat"), ("catatan", "Catatan")]
        f = "".join(f'<label>{n}</label><input type="{"date" if k in ("tgl_lahir", "tgl_mulai") else "text"}" name="{k}" value="{esc(g.get(k) or "")}">' for k, n in lab)
        isi += f'<h3>Ubah data {esc(g["nama"])} ({esc(ubah)})</h3><form class="form" id="f-guru" data-id="{esc(ubah)}">{f}</form><p class="kecil-t">NIP, NIK, dan no HP disimpan sebagai teks (angka nol di depan tidak hilang).</p><div class="bar"><button id="b-guru">Simpan perubahan</button><a class="tombol abu" href="/guru">Batal</a></div>'
    else:
        isi += ('<div class="dua"><div><h3>Tambah guru baru</h3><p class="kecil-t">ID dibuat otomatis. Hari sebelum tanggal mulai bertugas tidak dihitung alpa.</p><form class="form" id="f-baru"><label>Nama lengkap</label><input type="text" name="nama" required><label>Mulai bertugas</label><input type="date" name="mulai" value="' + date.today().isoformat() + '">'
                '<label>Mata pelajaran / tugas</label><input type="text" name="mapel"></form><div class="bar"><button id="b-baru">Tambah guru</button></div></div>'
                '<div><h3>Guru keluar</h3><p class="kecil-t">Mulai sehari setelah hari terakhir bekerja, guru tidak wajib hadir dan tidak dihitung alpa. Data lama tetap utuh.</p><form class="form" id="f-keluar"><label>Guru</label><select name="id">' + opsi_guru(gurus) + '</select>'
                '<label>Hari terakhir bekerja</label><input type="date" name="terakhir" value="' + date.today().isoformat() + '"></form><div class="bar"><button class="merah" id="b-keluar">Tandai keluar</button></div></div></div>')
    skrip = """<script>
async function simpanGuru(){const f=document.getElementById('f-guru');const d={id:f.dataset.id};f.querySelectorAll('input').forEach(i=>d[i.name]=i.value);const r=await kirim('/api/guru_simpan',d);
 if(!r.ok){await info('Belum bisa disimpan',r.error);return;} if(r.peringatan.length)await info('Tersimpan, dengan catatan',r.peringatan.join('\\n'));location.href='/guru';}
async function tambahBaru(){const d=ambilForm(document.getElementById('f-baru'));let r=await kirim('/api/guru_baru',Object.assign(d,{konfirmasi:false}));if(!r.ok){await info('Belum bisa ditambahkan',r.error);return;}
 let t='Tambah guru baru?\\nID: '+r.id+'\\nNama: '+d.nama+'\\nMulai bertugas: '+d.mulai.split('-').reverse().join('/')+'\\n'+(r.perlu_versi?'Jadwal: Senin-Jumat wajib hadir mulai tanggal itu; hari sebelumnya tidak dihitung.':'Jadwal: Senin-Jumat wajib hadir (jadwal awal bawaan).');
 if(r.kembar.length)t+='\\nPerhatian: nama yang sama sudah ada ('+r.kembar.join(', ')+').'; if(!(await tanya('Tambah guru baru',t,'Tambah')))return;
 r=await kirim('/api/guru_baru',Object.assign(d,{konfirmasi:true}));await info('Guru ditambahkan',r.id+' - '+d.nama+' ditambahkan. Lengkapi NIP, NIK, dan data lain lewat tombol Ubah; atur jam kerja khusus di menu Jadwal.');location.reload();}
async function tandaiKeluar(){const d=ambilForm(document.getElementById('f-keluar'));let r=await kirim('/api/guru_keluar',Object.assign(d,{konfirmasi:false}));if(!r.ok){await info('Belum bisa diproses',r.error);return;}
 let t='Guru keluar: '+r.id+' - '+r.nama+'\\nHari terakhir bekerja: '+r.terakhir+'.\\nMulai '+r.berhenti+' guru ini tidak wajib hadir dan tidak dihitung alpa. Data sebelum tanggal itu tidak berubah.';
 if(r.absensi_sesudah>0)t+='\\nPerhatian: sudah ada '+r.absensi_sesudah+' baris absensi guru ini sejak '+r.berhenti+' (tetap tersimpan, tetapi tidak dihitung hari wajib).';
 if(!(await tanya('Guru keluar',t,'Tandai keluar')))return;r=await kirim('/api/guru_keluar',Object.assign(d,{konfirmasi:true}));await info('Selesai',r.nama+' ditandai keluar mulai '+r.berhenti+'. Namanya tetap ada agar riwayatnya tidak hilang.');location.reload();}
async function batalKeluar(id,vid){if(!(await tanya('Batalkan guru keluar','Hapus penandaan keluar untuk '+id+'? Guru kembali wajib hadir sesuai jadwal sebelumnya.','Batalkan')))return;await kirim('/api/guru_batal',{id:id,vid:vid});location.reload();}
const e1=document.getElementById('b-guru');if(e1)e1.onclick=simpanGuru;const e2=document.getElementById('b-baru');if(e2)e2.onclick=tambahBaru;const e3=document.getElementById('b-keluar');if(e3)e3.onclick=tandaiKeluar;
</script>"""
    return "Data Guru", isi, skrip

def h_jadwal(app, q):
    snap = app.db.snapshot()
    if not snap.gurus: return "Jadwal", '<p class="info">Belum ada data guru.</p>', ""
    gid = (q.get("id") or [snap.gurus[0]["id"]])[0]; jd, jp = snap.p["jam_masuk"], snap.p["jam_pulang"]
    def baris(v):
        hari = "".join(f'<label><input type="checkbox" name="h{i}" {"checked" if v["hari"][i] else ""}>{L.HARI[i][:3]}</label>' for i in range(6))
        jam = "".join(f'<div class="kecil-t">{L.HARI[i][:3]} <input class="jam" style="width:58px" name="m{i}" placeholder="{jd}" value="{esc(v["masuk"][i])}"> - <input class="jam" style="width:58px" name="p{i}" placeholder="{jp}" value="{esc(v["pulang"][i])}"></div>' for i in range(6))
        mulai = v["mulai"].isoformat() if v["mulai"] else ""
        aksi = (f'<button class="kecil" onclick="simpanVersi(this)">Simpan</button> <button class="kecil merah" onclick="hapusVersi(this)">Hapus</button>' if v["id"] else '<button class="kecil" onclick="tambahVersi(this)">Tambah versi</button>')
        return f'<tr data-vid="{v["id"] or ""}"><td><input type="date" name="mulai" value="{mulai}"><div class="kecil-t">kosong = sejak awal</div></td><td class="hari">{hari}</td><td>{jam}</td><td>{aksi}</td></tr>'
    baru = {"id": None, "mulai": None, "hari": [1, 1, 1, 1, 1, 0], "masuk": [""] * 6, "pulang": [""] * 6}
    isi = (f'<p class="sub">Satu baris = satu versi jadwal. Versi berlaku mulai tanggalnya sampai ada versi berikutnya; data lama dihitung dengan jadwal lamanya. Jam kosong = jam bawaan ({jd}-{jp}).</p>'
           f'<div class="bar"><label>Guru: <select onchange="location=\'/jadwal?id=\'+this.value">{opsi_guru(snap.gurus, gid)}</select></label></div><table data-guru="{esc(gid)}"><thead><tr><th>Berlaku mulai</th><th>Hari wajib hadir</th><th>Jam masuk - pulang per hari</th><th></th></tr></thead><tbody>'
           + "".join(baris(v) for v in snap.versi.get(gid, [])) + baris(baru) + '</tbody></table>'
           '<h3>Buat versi jadwal baru untuk banyak guru</h3><p class="kecil-t">Menyalin jadwal yang berlaku pada tanggal itu menjadi versi baru; ubah jam atau hari di versi baru itu sesudahnya.</p>'
           '<div class="bar"><label>Berlaku mulai <input type="date" id="vm-tgl" value="' + date.today().isoformat() + '"></label><label>Guru <input type="text" id="vm-ids" value="SEMUA" style="width:170px" title="SEMUA atau ID dipisah koma"></label><button id="vm-b">Buat versi baru</button></div>')
    skrip = """<script>
function bacaBaris(tr){const d={mulai:tr.querySelector('[name=mulai]').value,hari:[],masuk:[],pulang:[]};for(let i=0;i<6;i++){d.hari.push(tr.querySelector('[name=h'+i+']').checked);d.masuk.push(tr.querySelector('[name=m'+i+']').value);d.pulang.push(tr.querySelector('[name=p'+i+']').value);}return d;}
async function simpanVersi(b){const tr=b.closest('tr');const d=bacaBaris(tr);d.id=tr.dataset.vid;const r=await kirim('/api/versi_simpan',d);if(!r.ok){await info('Belum bisa disimpan',r.error);return;}await info('Tersimpan','Versi jadwal disimpan.');location.reload();}
async function tambahVersi(b){const tr=b.closest('tr');const d=bacaBaris(tr);d.guru_id=document.querySelector('table').dataset.guru;const r=await kirim('/api/versi_tambah',d);if(!r.ok){await info('Belum bisa ditambahkan',r.error);return;}location.reload();}
async function hapusVersi(b){const tr=b.closest('tr');if(!(await tanya('Hapus versi jadwal','Hapus versi jadwal ini? Perhitungan data pada periodenya akan memakai versi sebelumnya.','Hapus')))return;await kirim('/api/versi_hapus',{id:tr.dataset.vid});location.reload();}
document.getElementById('vm-b').onclick=async()=>{const d={tgl:document.getElementById('vm-tgl').value,ids:document.getElementById('vm-ids').value,konfirmasi:false};let r=await kirim('/api/versi_massal',d);if(!r.ok){await info('Belum bisa dibuat',r.error);return;}
 if(!(await tanya('Buat versi jadwal baru','Buat versi baru untuk '+r.dibuat.length+' guru ('+r.dibuat.join(', ')+')'+(r.dilewati.length?'\\nDilewati karena sudah punya versi pada tanggal itu: '+r.dilewati.join(', '):'')+'?','Buat')))return;
 d.konfirmasi=true;r=await kirim('/api/versi_massal',d);await info('Selesai',r.dibuat.length+' versi jadwal dibuat. Ubah jam atau hari di menu Jadwal.');location.reload();};
</script>"""
    return "Jadwal", isi, skrip

def h_cuti(app, q):
    snap = app.db.snapshot(); nama = {g["id"]: g["nama"] for g in snap.gurus}
    baris = "".join(f'<tr><td>{esc(c["guru_id"])}</td><td>{esc(nama.get(c["guru_id"], ""))}</td><td>{esc(c["jenis"])}</td><td class="c">{L.tgl_id(c["mulai"])}</td><td class="c">{L.tgl_id(c["selesai"])}</td><td>{esc(c["ket"])}</td><td class="c">{(c["selesai"] - c["mulai"]).days + 1}</td><td><button class="kecil merah" onclick="hapus({c["id"]})">Hapus</button></td></tr>' for c in app.db.cuti_list())
    isi = ('<p class="sub">Satu baris untuk seluruh periode cuti; tanggal selesai ikut dihitung. "Tidak Wajib Hadir" untuk pengecualian tanggal tertentu (bukan cuti).</p><table><thead><tr><th>ID</th><th>Nama</th><th>Jenis</th><th class="c">Mulai</th><th class="c">Selesai</th><th>Keterangan</th><th class="c">Hari</th><th></th></tr></thead><tbody>' + (baris or '<tr><td colspan="8" class="c">Belum ada cuti.</td></tr>') + '</tbody></table>'
           '<h3>Tambah cuti</h3><form class="form" id="f"><label>Guru</label><select name="guru_id">' + opsi_guru(snap.gurus) + '</select><label>Jenis</label><select name="jenis">' + "".join(f"<option>{j}</option>" for j in L.JENIS_CUTI) + '</select>'
           '<label>Mulai</label><input type="date" name="mulai"><label>Selesai (ikut)</label><input type="date" name="selesai"><label>Keterangan</label><input type="text" name="ket"></form><div class="bar"><button id="b">Tambah cuti</button></div>')
    skrip = """<script>
document.getElementById('b').onclick=async()=>{const d=ambilForm(document.getElementById('f'));let r=await kirim('/api/cuti_tambah',d);if(!r.ok){await info('Belum bisa disimpan',r.error);return;}
 if(r.konfirmasi){if(!(await tanya('Periode tumpang tindih',r.konfirmasi,'Tetap simpan')))return;d.lanjut=true;r=await kirim('/api/cuti_tambah',d);}location.reload();};
async function hapus(id){if(!(await tanya('Hapus cuti','Hapus periode cuti ini?','Hapus')))return;await kirim('/api/cuti_hapus',{id:id});location.reload();}
</script>"""
    return "Cuti", isi, skrip

def h_libur(app, q):
    lib = app.db.libur_list(); sem = app.db.semester_list()
    bl = "".join(f'<tr><td class="c">{L.tgl_id(x["tanggal"])}</td><td>{esc(x["ket"])}</td><td><button class="kecil merah" onclick="hapusL(\'{x["tanggal"].isoformat()}\')">Hapus</button></td></tr>' for x in lib)
    bs = "".join(f'<tr><td>{esc(x["nama"])}</td><td class="c">{L.tgl_id(x["mulai"])}</td><td class="c">{L.tgl_id(x["selesai"])}</td><td class="c">{(x["selesai"] - x["mulai"]).days + 1}</td><td><button class="kecil merah" onclick="hapusS({x["id"]})">Hapus</button></td></tr>' for x in sem)
    isi = ('<div class="dua"><div><h3>Libur per tanggal</h3><table><thead><tr><th class="c">Tanggal</th><th>Keterangan</th><th></th></tr></thead><tbody>' + (bl or '<tr><td colspan="3" class="c">Belum ada.</td></tr>') + '</tbody></table>'
           '<div class="bar"><input type="date" id="lt"><input type="text" id="lk" placeholder="Keterangan" style="flex:1"><button id="lb">Tambah</button></div></div>'
           '<div><h3>Libur semester / libur panjang</h3><p class="kecil-t">Satu baris per periode; tanggal selesai ikut libur (maks. 20 periode). Pada hari libur semua guru tidak wajib hadir.</p><table><thead><tr><th>Nama</th><th class="c">Mulai</th><th class="c">Selesai</th><th class="c">Hari</th><th></th></tr></thead><tbody>' + (bs or '<tr><td colspan="5" class="c">Belum ada.</td></tr>') + '</tbody></table>'
           '<div class="bar"><input type="text" id="sn" placeholder="Nama (mis. Libur Semester Ganjil)" style="flex:1"><label>Dari <input type="date" id="sd"></label><label>Sampai <input type="date" id="ss"></label><button id="sb">Tambah periode</button></div></div></div>')
    skrip = """<script>
document.getElementById('lb').onclick=async()=>{const r=await kirim('/api/libur_tambah',{tanggal:document.getElementById('lt').value,ket:document.getElementById('lk').value});if(!r.ok){await info('Belum bisa disimpan',r.error);return;}location.reload();};
async function hapusL(t){if(!(await tanya('Hapus libur','Hapus tanggal libur ini?','Hapus')))return;await kirim('/api/libur_hapus',{tanggal:t});location.reload();}
async function hapusS(id){if(!(await tanya('Hapus libur semester','Hapus periode libur ini?','Hapus')))return;await kirim('/api/semester_hapus',{id:id});location.reload();}
document.getElementById('sb').onclick=async()=>{const d={nama:document.getElementById('sn').value,dari:document.getElementById('sd').value,sampai:document.getElementById('ss').value,konfirmasi:false};let r=await kirim('/api/semester_tambah',d);if(!r.ok){await info('Belum bisa ditambahkan',r.error);return;}
 let t='Tambahkan libur "'+d.nama+'" dari '+d.dari.split('-').reverse().join('/')+' sampai '+d.sampai.split('-').reverse().join('/')+'?\\n'+r.hari_kalender+' hari kalender, '+r.hari_kerja+' hari kerja (Senin-Jumat).\\nPada periode ini semua guru tidak wajib hadir dan tidak dihitung alpa.';
 if(r.tumpang.length)t+='\\nPerhatian: periode ini tumpang tindih dengan '+r.tumpang.join('; ')+'.'; if(!(await tanya('Tambah libur semester',t,'Tambah')))return;d.konfirmasi=true;await kirim('/api/semester_tambah',d);location.reload();};
</script>"""
    return "Libur", isi, skrip

def h_pengaturan(app, q):
    p = app.db.pengaturan(); snap = app.db.snapshot()
    def f(k, label, tipe="text", ket=""): return f'<label>{label}</label><div><input type="{tipe}" name="{k}" value="{esc(p.get(k, ""))}" style="width:100%">{("<div class=kecil-t>" + ket + "</div>") if ket else ""}</div>'
    isi = ('<form class="form" id="f"><h3 style="grid-column:1/-1;margin:4px 0">Jam kerja</h3>' + f("jam_masuk", "Jam masuk (bawaan)", "text", "Dipakai bila jam kerja guru di menu Jadwal dikosongkan, mis. 07:30") + f("jam_pulang", "Jam pulang (bawaan)")
           + f("toleransi_telat", "Toleransi telat (menit)", "number", "Keterlambatan sampai sekian menit tidak dihitung telat. Isi 0 bila tidak ada toleransi.")
           + f("tanggal_mulai_pakai", "Tanggal mulai pakai", "date", f"Kosong = otomatis (tanggal absensi pertama: {L.tgl_id(snap._tmin) or '-'}). Hari sebelum tanggal ini tidak dihitung alpa.")
           + '<h3 style="grid-column:1/-1;margin:14px 0 4px">Identitas laporan</h3>' + f("instansi", "Nama instansi") + f("alamat", "Alamat") + f("kota", "Kota (tanda tangan)") + f("penandatangan", "Nama penandatangan") + f("jabatan_ttd", "Jabatan penandatangan") + f("nip_ttd", "NIP penandatangan")
           + '<h3 style="grid-column:1/-1;margin:14px 0 4px">Folder</h3>' + f("folder_backup", "Folder backup", "text", "Kosong = folder Backup di samping database.") + f"<label>Folder data</label><div class='kecil-t'>{esc(os.path.dirname(os.path.abspath(app.db.path)))}</div>"
           + '</form><div class="bar"><button id="b">Simpan pengaturan</button></div>')
    skrip = """<script>document.getElementById('b').onclick=async()=>{const r=await kirim('/api/pengaturan',ambilForm(document.getElementById('f')));if(!r.ok){await info('Belum bisa disimpan',r.error);return;}await info('Tersimpan','Pengaturan disimpan.');location.reload();};</script>"""
    return "Pengaturan", isi, skrip

def h_laporan(app, q):
    snap = app.db.snapshot(); y, m = param_bulan(q, snap); hari = (max(snap.by_tanggal) if snap.by_tanggal else date.today()).isoformat()
    isi = (f'<p class="sub">Semua laporan dibuat satu halaman (tanda tangan selalu ikut). Isi identitas instansi dan penandatangan di menu Pengaturan.</p>'
           f'<div class="tiga"><div class="kartu" style="display:block"><h3 style="margin-top:0">Per bulan</h3><label>Bulan <input type="month" id="bln" value="{y}-{m:02d}"></label><div class="bar"><a class="tombol" id="a1" target="_blank">Laporan bulanan</a></div></div>'
           f'<div class="kartu" style="display:block"><h3 style="margin-top:0">Per tahun</h3><label>Tahun <input type="number" id="thn" value="{y}" style="width:90px"></label><div class="bar"><a class="tombol" id="a2" target="_blank">Laporan tahunan</a><a class="tombol abu" id="a3" target="_blank">% per bulan</a></div></div>'
           f'<div class="kartu" style="display:block"><h3 style="margin-top:0">Harian</h3><label>Tanggal <input type="date" id="tg" value="{hari}"></label><div class="bar"><a class="tombol" id="a4" target="_blank">Laporan harian</a></div></div></div>'
           f'<div class="kartu" style="display:block"><h3 style="margin-top:0">Per guru</h3><label>Guru <select id="gr">{opsi_guru(snap.gurus)}</select></label> <span class="kecil-t">(bulan di kotak "Per bulan")</span><div class="bar"><a class="tombol" id="a5" target="_blank">Laporan per guru</a></div></div>')
    skrip = """<script>function sambung(){const b=document.getElementById('bln').value,t=document.getElementById('thn').value;document.getElementById('a1').href='/pdf/bulanan?bulan='+b;document.getElementById('a2').href='/pdf/tahunan?tahun='+t;
document.getElementById('a3').href='/pdf/persen?tahun='+t;document.getElementById('a4').href='/pdf/harian?tgl='+document.getElementById('tg').value;document.getElementById('a5').href='/pdf/guru?id='+document.getElementById('gr').value+'&bulan='+b;}
document.querySelectorAll('input,select').forEach(e=>e.addEventListener('input',sambung));sambung();</script>"""
    return "Laporan PDF", isi, skrip

def h_backup(app, q):
    daftar = app.db.daftar_backup()
    baris = "".join(f'<tr><td>{esc(n)}</td><td><button class="kecil abu" onclick="pulihkan(\'{esc(n)}\')">Pulihkan</button></td></tr>' for n in daftar[:40])
    isi = (f'<p class="sub">Backup otomatis dibuat saat aplikasi dibuka dan ditutup (30 salinan terbaru disimpan). Folder: {esc(app.db.folder_backup())}</p><div class="bar"><button id="b-backup">Backup sekarang</button><a class="tombol abu" href="/export/absensi.csv">Ekspor data absensi (CSV)</a></div>'
           f'<h3>Salinan backup</h3><table><thead><tr><th>Berkas</th><th></th></tr></thead><tbody>{baris or "<tr><td colspan=2>Belum ada backup.</td></tr>"}</tbody></table>'
           '<h3>Hapus data absensi per rentang tanggal</h3><p class="kecil-t">Menghapus absensi dari tanggal A sampai B (kedua tanggal ikut). Backup dibuat otomatis lebih dulu. Hanya data absensi yang dihapus.</p>'
           '<div class="bar"><label>Dari <input type="date" id="hd"></label><label>Sampai <input type="date" id="hs"></label><label>Guru <input type="text" id="hg" value="SEMUA" style="width:170px" title="SEMUA atau ID dipisah koma"></label><button class="merah" id="hb">Hapus rentang</button></div>')
    skrip = """<script>
document.getElementById('b-backup').onclick=async()=>{const r=await kirim('/api/backup');await info('Backup selesai','Salinan dibuat:\\n'+r.berkas);location.reload();};
async function pulihkan(n){if(!(await tanya('Pulihkan backup','Seluruh data akan diganti dengan isi backup ini:\\n'+n+'\\nBackup pengaman dibuat lebih dulu. Lanjutkan?','Pulihkan')))return;const r=await kirim('/api/pulihkan',{berkas:n});if(!r.ok){await info('Gagal',r.error);return;}await info('Selesai','Data dipulihkan. Backup pengaman: '+r.pengaman);location.reload();}
document.getElementById('hb').onclick=async()=>{const d={dari:document.getElementById('hd').value,sampai:document.getElementById('hs').value,guru:document.getElementById('hg').value,konfirmasi:false};let r=await kirim('/api/hapus_rentang',d);if(!r.ok){await info('Belum bisa diproses',r.error);return;}
 if(r.pesan){await info('Hapus data rentang',r.pesan);return;} const h=r.ringkas;let t='Hapus '+h.baris+' baris absensi dari '+d.dari.split('-').reverse().join('/')+' sampai '+d.sampai.split('-').reverse().join('/')+'?\\n('+h.tanggal+' tanggal, '+h.guru+' guru)\\nBackup dibuat otomatis sebelum menghapus.';
 if(!(await tanya('Hapus data rentang',t,'Hapus')))return; if(r.perlu_ketik_hapus){const k=prompt('Ini menghapus lebih dari 100 baris. Ketik HAPUS (huruf besar) untuk melanjutkan:');if(k===null)return;d.kata_hapus=k;}
 d.konfirmasi=true;r=await kirim('/api/hapus_rentang',d);if(!r.ok){await info('Dibatalkan',r.error);return;}await info('Selesai',r.dihapus+' baris dihapus.\\nBackup: '+r.backup);location.reload();};
</script>"""
    return "Backup & Hapus Data", isi, skrip

def h_impor(app, q):
    isi = ('<h3>Impor absensi massal (Excel atau CSV)</h3><p class="kecil-t">Kolom: Tanggal, ID, Jam Masuk, Jam Pulang, Keterangan, Alasan (maksimal 1.000 baris). Baris hanya berisi tanggal + ID dicatat sebagai Alpa. Tanggal dd/mm/yyyy atau yyyy-mm-dd; jam 07:30 atau 07.30.</p>'
           '<div class="bar"><input type="file" id="fm" accept=".csv,.xlsx"><label><input type="radio" name="dup" value="lewati" checked> Lewati yang sudah ada</label><label><input type="radio" name="dup" value="timpa"> Timpa</label><button id="bm">Impor</button></div><div id="hasil"></div>'
           '<h3>Impor dari file lama (Sistem_Absensi*.xlsx versi spreadsheet)</h3><p class="kecil-t">Memindahkan data guru, jadwal (termasuk versi bertanggal), cuti, libur, libur semester, pengaturan, dan absensi. Backup pengaman dibuat otomatis.</p>'
           '<div class="bar"><input type="file" id="fl" accept=".xlsx"><select id="ml"><option value="semua">Semua</option><option value="absensi">Hanya absensi</option><option value="guru">Hanya data guru dan pengaturan</option></select><button id="bl">Impor file lama</button></div>')
    skrip = """<script>
async function unggah(url,f){const r=await fetch(url,{method:'POST',headers:{'X-Token':TOKEN,'X-Filename':encodeURIComponent(f.name)},body:f});return r.json();}
document.getElementById('bm').onclick=async()=>{const f=document.getElementById('fm').files[0];if(!f){await info('Impor','Pilih berkas dulu.');return;}const dup=document.querySelector('input[name=dup]:checked').value;
 if(dup==='timpa'&&!(await tanya('Impor','Data yang sudah ada dengan tanggal dan ID yang sama akan ditimpa. Backup pengaman dibuat otomatis. Lanjutkan?','Timpa')))return;
 const r=await unggah('/api/impor_massal?dup='+dup,f);if(!r.ok){await info('Impor gagal',r.error);return;}let ok=0,lw=0,er=0;r.hasil.forEach(h=>{if(h.hasil.startsWith('OK'))ok++;else if(h.hasil.startsWith('Dilewati'))lw++;else er++;});
 document.getElementById('hasil').innerHTML='<div class="info">'+ok+' berhasil, '+lw+' dilewati, '+er+' error.</div><table><thead><tr><th>Baris</th><th>Hasil</th></tr></thead><tbody>'+r.hasil.map(h=>'<tr><td class="c">'+h.baris+'</td><td>'+h.hasil.replace(/</g,'&lt;')+'</td></tr>').join('')+'</tbody></table>';};
document.getElementById('bl').onclick=async()=>{const f=document.getElementById('fl').files[0];if(!f){await info('Impor','Pilih berkas dulu.');return;}const mode=document.getElementById('ml').value;
 if(!(await tanya('Impor file lama',(mode==='absensi'?'Absensi dari file ini akan ditambahkan (yang sudah ada dilewati).':'Data guru, jadwal, cuti, libur, dan pengaturan akan DIGANTI dengan isi file ini.')+'\\nBackup pengaman dibuat otomatis. Lanjutkan?','Impor')))return;
 const r=await unggah('/api/impor_lama?mode='+mode,f);if(!r.ok){await info('Impor gagal',r.error);return;}const l=r.lap;await info('Impor selesai','Guru '+l.guru+', versi jadwal '+l.versi+', cuti '+l.cuti+', libur '+l.libur+', libur semester '+l.semester+'\\nAbsensi baru '+l.absensi_baru+', dilewati '+l.absensi_dilewati+'\\nBackup pengaman: '+l.pengaman);location.href='/input';};
</script>"""
    return "Impor", isi, skrip


def h_pembaruan(app, q):
    p = app.db.pengaturan(); jenis = pembaruan.jenis_pemasangan(); nama = {"terpasang": "Terpasang (lewat installer): dapat diperbarui otomatis", "portabel": "Portabel (dari zip): berkas pembaruan diunduh, pemasangan manual", "sumber": "Dijalankan dari kode Python: berkas pembaruan diunduh, pemasangan manual"}[jenis]
    isi = (f'<p class="sub">Aplikasi memeriksa Rilis GitHub repositori Anda <b>hanya saat Anda menekan tombol</b> (atau saat dibuka, bila Anda mengaktifkannya). Tidak ada data guru yang dikirim. Berkas unduhan diverifikasi dengan checksum SHA256, dan backup dibuat sebelum memasang.</p>'
           f'<table style="max-width:760px"><tbody><tr><td><b>Versi saat ini</b></td><td>{esc(VERSION)}</td></tr><tr><td><b>Jenis pemasangan</b></td><td>{esc(nama)}</td></tr></tbody></table>'
           f'<h3>Pengaturan</h3><form class="form" id="f"><label>Repositori pembaruan</label><div><input type="text" name="repo" value="{esc(p.get("repo_pembaruan", ""))}" placeholder="pemilik/nama-repo, mis. sekolah/absensi-guru" style="width:100%"><div class="kecil-t">Alamat repositori GitHub tempat rilis dipublikasikan (harus publik).</div></div>'
           f'<label>Periksa saat dibuka</label><div><label><input type="checkbox" name="otomatis" {"checked" if p.get("pembaruan_otomatis") == "1" else ""}> Periksa pembaruan otomatis setiap aplikasi dibuka (membutuhkan internet)</label></div></form>'
           '<div class="bar"><button class="abu" id="b-simpan">Simpan</button><button id="b-periksa">Periksa pembaruan</button></div><div id="hasil"></div>')
    skrip = """<script>
async function simpan(){const f=document.getElementById('f');const r=await kirim('/api/pembaruan_simpan',{repo:f.querySelector('[name=repo]').value,otomatis:f.querySelector('[name=otomatis]').checked});if(!r.ok){await info('Belum bisa disimpan',r.error);return false;}return true;}
document.getElementById('b-simpan').onclick=async()=>{if(await simpan())await info('Tersimpan','Pengaturan pembaruan disimpan.');};
document.getElementById('b-periksa').onclick=async()=>{if(!(await simpan()))return;const box=document.getElementById('hasil');box.textContent='Memeriksa...';const r=await kirim('/api/pembaruan_periksa',{});box.textContent='';
 if(!r.ok){const d=document.createElement('div');d.className='galat';d.textContent=r.error;box.appendChild(d);return;}
 const d=document.createElement('div');d.className=r.ada?'peringatan':'info';d.textContent=r.ada?('Versi '+r.versi+' tersedia'+(r.tanggal?' (dirilis '+r.tanggal+')':'')+'. Anda memakai versi '+r.sekarang+'.'):('Anda sudah memakai versi terbaru ('+r.sekarang+').');box.appendChild(d);
 if(r.ada){if(r.catatan){const h=document.createElement('h3');h.textContent='Yang baru';box.appendChild(h);const pre=document.createElement('pre');pre.style.whiteSpace='pre-wrap';pre.textContent=r.catatan;box.appendChild(pre);}
  const b=document.createElement('button');b.textContent='Unduh dan pasang versi '+r.versi;b.onclick=pasang;box.appendChild(b);}};
async function pasang(){if(!(await tanya('Pasang pembaruan','Backup dibuat otomatis lebih dulu.\\nBerkas pembaruan diunduh dan diverifikasi.\\n'+(JENIS==='terpasang'?'Aplikasi lalu menutup, memasang versi baru, dan terbuka lagi sendiri (Windows dapat meminta izin).':'Karena aplikasi ini tidak dipasang lewat installer, berkas hanya diunduh; pemasangan dilakukan manual.')+'\\nLanjutkan?','Pasang')))return;
 const box=document.getElementById('hasil');box.textContent='Mengunduh... mohon tunggu.';const r=await kirim('/api/pembaruan_pasang',{});box.textContent='';
 if(!r.ok){await info('Pembaruan dibatalkan',r.error);return;}
 if(r.mode==='otomatis'){document.body.innerHTML='<p style="padding:40px;font-size:18px">Memasang versi '+r.versi+'... Aplikasi akan terbuka lagi sendiri setelah selesai.</p>';}
 else{await info('Berkas siap','Versi '+r.versi+' diunduh dan terverifikasi:\\n'+r.berkas+'\\n\\nTutup aplikasi, ekstrak zip itu, lalu timpa folder program lama. Data Anda aman di Dokumen\\\\AbsensiGuru.');}}
</script>"""
    skrip = f'<script>const JENIS="{jenis}";</script>' + skrip
    return "Pembaruan", isi, skrip

def h_log(app, q):
    baris = "".join(f'<tr><td>{esc(r["waktu"])}</td><td>{esc(r["pengguna"])}</td><td>{esc(r["aksi"])}</td><td>{esc(r["ringkasan"])}</td></tr>' for r in app.db.log_terbaru())
    return "Log aktivitas", f'<table><thead><tr><th>Waktu</th><th>Pengguna</th><th>Aksi</th><th>Ringkasan</th></tr></thead><tbody>{baris or "<tr><td colspan=4>Belum ada aktivitas.</td></tr>"}</tbody></table>', ""

# ------------------------------------------------------------------ API (JSON)
def api_ping(app, b, raw=None): app.ping = time.time(); return {"ok": True}
def api_preview(app, b, raw=None):
    tgl = L.parse_tgl(b.get("tgl")) or date.today(); return A.pratinjau_baris(app.db.snapshot(), tgl, b.get("baris", []))
def api_simpan(app, b, raw=None): return A.simpan_harian(app.db, b.get("tgl"), b.get("baris", []), bool(b.get("konfirmasi")))
def api_muat(app, b, raw=None):
    tgl = L.parse_tgl(b.get("tgl")); data = app.db.absensi_tanggal(tgl) if tgl else {}
    return {"ok": True, "jumlah": len(data), "baris": {k: {"jam_masuk": v["jam_masuk"], "jam_pulang": v["jam_pulang"], "ket": v["ket"], "alasan": v["alasan"]} for k, v in data.items()}}
def api_hapus_tanggal(app, b, raw=None): return A.hapus_tanggal(app.db, b.get("tgl"), bool(b.get("konfirmasi")))
def api_hapus_rentang(app, b, raw=None): return A.hapus_rentang(app.db, b.get("dari"), b.get("sampai"), b.get("guru", ""), bool(b.get("konfirmasi")), b.get("kata_hapus", ""))
def api_guru_baru(app, b, raw=None): return A.tambah_guru(app.db, b.get("nama"), b.get("mulai"), b.get("mapel", ""), bool(b.get("konfirmasi")))
def api_guru_keluar(app, b, raw=None): return A.guru_keluar(app.db, b.get("id"), b.get("terakhir"), bool(b.get("konfirmasi")))
def api_guru_batal(app, b, raw=None): A.batalkan_guru_keluar(app.db, b.get("id"), b.get("vid")); return {"ok": True}
def api_versi_massal(app, b, raw=None): return A.buat_versi_jadwal(app.db, b.get("tgl"), b.get("ids", "SEMUA"), bool(b.get("konfirmasi")))
def api_semester_tambah(app, b, raw=None): return A.tambah_libur_semester(app.db, b.get("nama"), b.get("dari"), b.get("sampai"), bool(b.get("konfirmasi")))
def api_semester_hapus(app, b, raw=None): app.db.hapus_semester(int(b["id"])); app.db.catat("hapus-libur-semester", str(b["id"])); return {"ok": True}

def api_guru_simpan(app, b, raw=None):
    g = app.db.guru(b.get("id") or "")
    if not g: return {"ok": False, "error": "Guru tidak ditemukan."}
    if not (b.get("nama") or "").strip(): return {"ok": False, "error": "Nama guru tidak boleh kosong."}
    for k in ("nama", "jabatan", "nip", "nik", "jk", "tempat_lahir", "tgl_lahir", "status", "mapel", "tgl_mulai", "email", "hp", "alamat", "kontak_darurat", "hp_darurat", "catatan"): g[k] = (b.get(k) or "").strip()
    per = []
    if g["nip"] and not re.fullmatch(r"\d{18}", g["nip"]): per.append("NIP biasanya 18 digit angka (data tetap disimpan).")
    if g["nik"] and not re.fullmatch(r"\d{16}", g["nik"]): per.append("NIK biasanya 16 digit angka (data tetap disimpan).")
    if g["email"] and "@" not in g["email"]: per.append("Email tampaknya tidak memuat tanda @ (data tetap disimpan).")
    app.db.simpan_guru(g); app.db.catat("ubah-guru", g["id"]); return {"ok": True, "peringatan": per}

def _hari(b): return [1 if x else 0 for x in b.get("hari", [])]
def _jam_list(lst):
    out = []
    for x in lst:
        j = L.parse_jam(x)
        if j is None: raise ValueError(f"Jam '{x}' tidak valid. Contoh yang benar: 07:30.")
        out.append(j)
    return out
def api_versi_simpan(app, b, raw=None):
    try: masuk, pulang = _jam_list(b["masuk"]), _jam_list(b["pulang"])
    except ValueError as e: return {"ok": False, "error": str(e)}
    mulai = L.parse_tgl(b.get("mulai")) if b.get("mulai") else None
    if b.get("mulai") and not mulai: return {"ok": False, "error": "Tanggal mulai tidak valid."}
    app.db.ubah_versi(int(b["id"]), mulai, _hari(b), masuk, pulang); app.db.catat("ubah-jadwal", f"versi {b['id']}"); return {"ok": True}
def api_versi_tambah(app, b, raw=None):
    try: masuk, pulang = _jam_list(b["masuk"]), _jam_list(b["pulang"])
    except ValueError as e: return {"ok": False, "error": str(e)}
    mulai = L.parse_tgl(b.get("mulai")) if b.get("mulai") else None
    if b.get("mulai") and not mulai: return {"ok": False, "error": "Tanggal mulai tidak valid."}
    app.db.tambah_versi(b["guru_id"], mulai, _hari(b), masuk, pulang); app.db.catat("tambah-jadwal", b["guru_id"]); return {"ok": True}
def api_versi_hapus(app, b, raw=None): app.db.hapus_versi(int(b["id"])); app.db.catat("hapus-jadwal", f"versi {b['id']}"); return {"ok": True}

def api_cuti_tambah(app, b, raw=None):
    g = app.db.guru(b.get("guru_id") or ""); a, z = L.parse_tgl(b.get("mulai")), L.parse_tgl(b.get("selesai"))
    if not g: return {"ok": False, "error": "Pilih guru."}
    if b.get("jenis") not in L.JENIS_CUTI: return {"ok": False, "error": "Jenis cuti tidak dikenal."}
    if not a or not z: return {"ok": False, "error": "Tanggal mulai dan selesai harus diisi (dd/mm/yyyy)."}
    if z < a: return {"ok": False, "error": "Tanggal selesai lebih awal dari tanggal mulai."}
    tumpang = [c for c in app.db.cuti_list() if c["guru_id"] == g["id"] and c["mulai"] <= z and c["selesai"] >= a]
    if tumpang and not b.get("lanjut"): return {"ok": True, "disimpan": False, "konfirmasi": "Periode ini tumpang tindih dengan cuti lain milik guru yang sama: " + "; ".join(f"{c['jenis']} ({L.tgl_id(c['mulai'])} - {L.tgl_id(c['selesai'])})" for c in tumpang) + "."}
    app.db.tambah_cuti(g["id"], b["jenis"], a, z, (b.get("ket") or "").strip()); app.db.catat("tambah-cuti", f"{g['id']} {b['jenis']} {L.tgl_id(a)}-{L.tgl_id(z)}"); return {"ok": True, "disimpan": True}
def api_cuti_hapus(app, b, raw=None): app.db.hapus_cuti(int(b["id"])); app.db.catat("hapus-cuti", str(b["id"])); return {"ok": True}
def api_libur_tambah(app, b, raw=None):
    d = L.parse_tgl(b.get("tanggal"))
    if not d: return {"ok": False, "error": "Tanggal tidak valid. Gunakan format dd/mm/yyyy."}
    app.db.tambah_libur(d, (b.get("ket") or "").strip()); app.db.catat("tambah-libur", L.tgl_id(d)); return {"ok": True}
def api_libur_hapus(app, b, raw=None):
    d = L.parse_tgl(b.get("tanggal"))
    if d: app.db.hapus_libur(d); app.db.catat("hapus-libur", L.tgl_id(d))
    return {"ok": True}

def api_pengaturan(app, b, raw=None):
    jm, jp = L.parse_jam(b.get("jam_masuk")), L.parse_jam(b.get("jam_pulang"))
    if not jm: return {"ok": False, "error": "Jam masuk tidak valid. Contoh yang benar: 07:30."}
    if not jp: return {"ok": False, "error": "Jam pulang tidak valid. Contoh yang benar: 15:00."}
    try: tol = int(float(b.get("toleransi_telat") or 0)); assert tol >= 0
    except Exception: return {"ok": False, "error": "Toleransi telat harus berupa angka menit (0 atau lebih)."}
    mp = (b.get("tanggal_mulai_pakai") or "").strip()
    if mp and not L.parse_tgl(mp): return {"ok": False, "error": "Tanggal mulai pakai tidak valid."}
    fb = (b.get("folder_backup") or "").strip()
    if fb:
        try: os.makedirs(fb, exist_ok=True)
        except OSError: return {"ok": False, "error": "Folder backup tidak bisa dibuat. Periksa nama folder."}
    simpan = {k: (b.get(k) or "").strip() for k in ("instansi", "alamat", "kota", "penandatangan", "jabatan_ttd", "nip_ttd")}
    simpan.update(jam_masuk=jm, jam_pulang=jp, toleransi_telat=str(tol), tanggal_mulai_pakai=L.iso(L.parse_tgl(mp)) if mp else "", folder_backup=fb)
    app.db.set_pengaturan(simpan); app.db.catat("pengaturan", "diubah"); return {"ok": True}

def api_backup(app, b, raw=None): p = app.db.backup("manual"); app.db.catat("backup", os.path.basename(p)); return {"ok": True, "berkas": p}
def api_pulihkan(app, b, raw=None):
    try: p = app.db.pulihkan(b.get("berkas", ""))
    except (FileNotFoundError, ValueError) as e: return {"ok": False, "error": str(e)}
    app.db.catat("pulihkan", b.get("berkas", "")); return {"ok": True, "pengaman": p}

def api_pembaruan_simpan(app, b, raw=None):
    repo = (b.get("repo") or "").strip()
    if repo and not pembaruan.repo_valid(repo): return {"ok": False, "error": "Nama repositori harus berbentuk pemilik/nama-repo, contoh: sekolah/absensi-guru."}
    app.db.set_pengaturan({"repo_pembaruan": repo, "pembaruan_otomatis": "1" if b.get("otomatis") else "0"}); return {"ok": True}

def api_pembaruan_periksa(app, b, raw=None):
    repo = app.db.pengaturan().get("repo_pembaruan", "")
    if not repo: return {"ok": False, "error": "Isi dulu nama repositori pembaruan (pemilik/nama-repo)."}
    try: info = pembaruan.periksa(repo)
    except pembaruan.PembaruanError as e: return {"ok": False, "error": str(e)}
    app.pembaruan = {"versi": info["versi"]} if info["ada"] else None
    return {"ok": True, "ada": info["ada"], "versi": info["versi"], "sekarang": VERSION, "catatan": info["catatan"][:2000], "tanggal": info["tanggal"]}

def api_pembaruan_pasang(app, b, raw=None):
    repo = app.db.pengaturan().get("repo_pembaruan", "")
    try:
        info = pembaruan.periksa(repo)
        if not info["ada"]: return {"ok": False, "error": "Anda sudah memakai versi terbaru."}
        jenis = pembaruan.jenis_pemasangan(); folder = os.path.join(os.path.dirname(os.path.abspath(app.db.path)), "Unduhan Pembaruan")
        path = pembaruan.siapkan_pemasangan(info["rilis"], jenis, folder)
    except pembaruan.PembaruanError as e: return {"ok": False, "error": str(e)}
    app.db.backup("sebelum-pembaruan"); app.db.catat("pembaruan", f"v{info['versi']} diunduh dan diverifikasi ({jenis})")
    if jenis == "terpasang":
        app.setelah_keluar.append(lambda: pembaruan.jalankan_terpisah(pembaruan.perintah_pemasang(path))); app.berhenti.set()
        return {"ok": True, "mode": "otomatis", "versi": info["versi"]}
    return {"ok": True, "mode": "manual", "berkas": path, "folder": folder, "versi": info["versi"], "jenis": jenis}

def api_keluar(app, b, raw=None): app.berhenti.set(); return {"ok": True}

def api_impor_massal(app, b, raw=None, nama="", q=None):
    try: rows = importer.baca_berkas_massal(nama, raw); return {"ok": True, "hasil": importer.impor_massal(app.db, rows, (q.get("dup") or ["lewati"])[0])}
    except Exception as e: return {"ok": False, "error": f"Berkas tidak bisa dibaca: {e}"}
def api_impor_lama(app, b, raw=None, nama="", q=None):
    fd, p = tempfile.mkstemp(suffix=".xlsx")
    try:
        with os.fdopen(fd, "wb") as f: f.write(raw)
        return {"ok": True, "lap": importer.impor_xlsx_lama(app.db, p, (q.get("mode") or ["semua"])[0])}
    except Exception as e: return {"ok": False, "error": str(e)}
    finally: os.remove(p)

# ------------------------------------------------------------------ HTTP
HALAMAN = {"input": h_input, "lihat": h_lihat, "profil": h_profil, "dashboard": h_dashboard, "rekap": h_rekap, "tahunan": h_tahunan, "guru": h_guru, "jadwal": h_jadwal, "cuti": h_cuti,
           "libur": h_libur, "pengaturan": h_pengaturan, "laporan": h_laporan, "backup": h_backup, "impor": h_impor, "pembaruan": h_pembaruan, "log": h_log}
UNGGAH = {"impor_massal": api_impor_massal, "impor_lama": api_impor_lama}

class Handler(BaseHTTPRequestHandler):
    app = None
    def log_message(self, *a): pass
    def _kirim(self, kode, tipe, data, tambahan=None):
        if isinstance(data, str): data = data.encode("utf-8")
        self.send_response(kode); self.send_header("Content-Type", tipe); self.send_header("Content-Length", str(len(data))); self.send_header("Cache-Control", "no-store")
        for k, v in (tambahan or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(data)
    def _host_ok(self):
        port = self.server.server_address[1]; return (self.headers.get("Host") or "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if not self._host_ok(): return self._kirim(403, "text/plain", "Akses ditolak")
        u = urlparse(self.path); q = parse_qs(u.query); path = u.path.rstrip("/") or "/"; app = self.app
        try:
            if path == "/": self.send_response(302); self.send_header("Location", "/input"); self.end_headers(); return
            if path == "/api/ping": return self._kirim(200, "application/json", json.dumps(api_ping(app, {})))
            if path == "/tes": return self._kirim(200, "text/plain; charset=utf-8", f"Absensi Guru versi {VERSION} berjalan. Jika Anda membaca ini, server berfungsi.")
            if path.startswith("/static/"):
                f = os.path.normpath(os.path.join(STATIC, path[8:]))
                if not f.startswith(STATIC) or not os.path.isfile(f): raise Halaman()
                tipe = "text/css" if f.endswith(".css") else "application/javascript" if f.endswith(".js") else "application/octet-stream"
                with open(f, "rb") as fh: isi = fh.read()
                return self._kirim(200, tipe + "; charset=utf-8" if tipe != "application/octet-stream" else tipe, isi)
            if path.startswith("/pdf/") or path.startswith("/export/"): return self._berkas(path, q)
            fn = HALAMAN.get(path.lstrip("/"))
            if not fn: raise Halaman()
            judul, isi, skrip = fn(app, q); return self._kirim(200, "text/html; charset=utf-8", kerangka(app, path.lstrip("/"), judul, isi, skrip))
        except Halaman as e: return self._kirim(e.status, "text/html; charset=utf-8", kerangka(app, "", "Tidak ditemukan", f"<p>{esc(e.pesan)}</p>"))
        except Exception as e:
            import traceback; traceback.print_exc(); return self._kirim(500, "text/html; charset=utf-8", kerangka(app, "", "Terjadi kesalahan", f'<div class="galat">Maaf, terjadi kesalahan: {esc(str(e))}\nData Anda tidak berubah. Coba muat ulang halaman.</div>'))

    def _berkas(self, path, q):
        app = self.app; snap = app.db.snapshot(); tmp = tempfile.mktemp(suffix=".pdf")
        try:
            if path == "/export/absensi.csv": return self._kirim(200, "text/csv; charset=utf-8", reports.csv_absensi(app.db), {"Content-Disposition": 'attachment; filename="absensi.csv"'})
            if path == "/export/rekap.xlsx":
                y, m = param_bulan(q, snap); return self._kirim(200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", reports.xlsx_rekap(app.db, y, m), {"Content-Disposition": f'attachment; filename="rekap-{y}-{m:02d}.xlsx"'})
            jenis = path.split("/")[-1]
            if jenis == "bulanan": y, m = param_bulan(q, snap); reports.pdf_bulanan(app.db, y, m, tmp)
            elif jenis == "tahunan": reports.pdf_tahunan(app.db, int((q.get("tahun") or [param_bulan(q, snap)[0]])[0]), tmp)
            elif jenis == "persen": reports.pdf_persen(app.db, int((q.get("tahun") or [param_bulan(q, snap)[0]])[0]), tmp)
            elif jenis == "harian": reports.pdf_harian(app.db, param_tgl(q), tmp)
            elif jenis == "guru": y, m = param_bulan(q, snap); reports.pdf_guru(app.db, (q.get("id") or [""])[0], y, m, tmp)
            else: raise Halaman()
            with open(tmp, "rb") as fh: data = fh.read()
            return self._kirim(200, "application/pdf", data, {"Content-Disposition": f'inline; filename="laporan-{jenis}.pdf"'})
        except ValueError as e: return self._kirim(400, "text/html; charset=utf-8", kerangka(app, "", "Laporan", f'<div class="galat">{esc(str(e))}</div>'))
        finally:
            if os.path.exists(tmp): os.remove(tmp)

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Token") != self.app.token: return self._kirim(403, "application/json", json.dumps({"ok": False, "error": "Akses ditolak. Muat ulang halaman."}))
        u = urlparse(self.path); nama = u.path.rsplit("/", 1)[-1]; q = parse_qs(u.query); n = int(self.headers.get("Content-Length") or 0); badan = self.rfile.read(n) if n else b""
        try:
            if nama in UNGGAH:
                hasil = UNGGAH[nama](self.app, {}, raw=badan, nama=__import__("urllib.parse").parse.unquote(self.headers.get("X-Filename") or ""), q=q)
            else:
                fn = globals().get("api_" + nama)
                if not fn or not u.path.startswith("/api/"): return self._kirim(404, "application/json", json.dumps({"ok": False, "error": "Tidak dikenal"}))
                hasil = fn(self.app, json.loads(badan.decode("utf-8") or "{}"))
            return self._kirim(200, "application/json", json.dumps(hasil, default=str))
        except Exception as e:
            import traceback; traceback.print_exc(); return self._kirim(200, "application/json", json.dumps({"ok": False, "error": f"Terjadi kesalahan: {e}. Data Anda tidak berubah."}))

def buat_server(db, port=0):
    app = Aplikasi(db); H = type("H", (Handler,), {"app": app}); srv = ThreadingHTTPServer(("127.0.0.1", port), H); srv.daemon_threads = True; return srv, app
