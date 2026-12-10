"""Lapisan database SQLite: skema, migrasi, akses data, backup, dan pembuatan Snapshot untuk logika bisnis."""
from __future__ import annotations
import json, os, shutil, sqlite3, threading
from datetime import date, datetime
from . import logic as L

SKEMA_VERSI = 1
APP_ID = 0x41425347                    # penanda "ABSG": berkas database ini milik Absensi Guru
TABEL_KITA = {"pengaturan", "guru", "jadwal_versi", "cuti", "libur", "libur_semester", "absensi", "log"}

MIGRASI = {}      # {versi_tujuan: fungsi(con)}; contoh nanti: {2: lambda c: c.execute("ALTER TABLE guru ADD COLUMN foto TEXT")}

class DatabaseLebihBaru(Exception):
    """Data dibuat oleh versi aplikasi yang lebih baru daripada yang sedang dijalankan. Tidak pernah diubah."""

class DatabaseAsing(Exception):
    """Berkas database ada tetapi bukan milik Absensi Guru (mis. dibuat program lain). Tidak pernah diubah."""

def periksa_berkas(con):
    """'kosong' (baru), 'kita', atau 'asing'. Hanya membaca, tidak menulis apa pun."""
    tabel = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    if not tabel: return "kosong"
    if con.execute("PRAGMA application_id").fetchone()[0] == APP_ID: return "kita"
    if TABEL_KITA <= tabel and [r[1] for r in con.execute("PRAGMA table_info(pengaturan)")] == ["kunci", "nilai"]: return "kita"     # berkas dari versi awal
    return "asing"
KOLOM_GURU = ["id", "nama", "jabatan", "nip", "nik", "jk", "tempat_lahir", "tgl_lahir", "status", "mapel", "tgl_mulai", "email", "hp", "alamat",
              "kontak_darurat", "hp_darurat", "catatan"]
DEFAULT_P = {"jam_masuk": "07:30", "jam_pulang": "15:00", "toleransi_telat": "0", "tanggal_mulai_pakai": "", "instansi": "", "alamat": "", "kota": "",
             "penandatangan": "", "jabatan_ttd": "", "nip_ttd": "", "folder_backup": "", "repo_pembaruan": "", "pembaruan_otomatis": "0"}

class DB:
    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.lock = threading.RLock()
        self._buka()
        self._snap = None

    def _buka(self):
        self.con = sqlite3.connect(self.path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self._migrasi()

    def tutup(self):
        with self.lock: self.con.close()

    # ---------------------------------------------------------------- migrasi
    def _migrasi(self):
        c = self.con
        if periksa_berkas(c) == "asing":
            c.close(); raise DatabaseAsing(f"Berkas {self.path} bukan milik Absensi Guru (dibuat program lain) dan tidak diubah.")
        v = c.execute("PRAGMA user_version").fetchone()[0]
        if v > SKEMA_VERSI:
            c.close(); raise DatabaseLebihBaru(f"Data ini dibuat oleh versi Absensi Guru yang lebih baru (skema {v}, program ini skema {SKEMA_VERSI}). Perbarui aplikasi ke versi terbaru. Data tidak diubah.")
        baru = v < 1
        if v < 1:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS pengaturan(kunci TEXT PRIMARY KEY, nilai TEXT);
            CREATE TABLE IF NOT EXISTS guru(id TEXT PRIMARY KEY, urut INTEGER, nama TEXT, jabatan TEXT, nip TEXT, nik TEXT, jk TEXT, tempat_lahir TEXT,
                tgl_lahir TEXT, status TEXT, mapel TEXT, tgl_mulai TEXT, email TEXT, hp TEXT, alamat TEXT, kontak_darurat TEXT, hp_darurat TEXT, catatan TEXT);
            CREATE TABLE IF NOT EXISTS jadwal_versi(id INTEGER PRIMARY KEY AUTOINCREMENT, guru_id TEXT, mulai TEXT, hari TEXT, masuk TEXT, pulang TEXT);
            CREATE TABLE IF NOT EXISTS cuti(id INTEGER PRIMARY KEY AUTOINCREMENT, guru_id TEXT, jenis TEXT, mulai TEXT, selesai TEXT, ket TEXT);
            CREATE TABLE IF NOT EXISTS libur(tanggal TEXT PRIMARY KEY, ket TEXT);
            CREATE TABLE IF NOT EXISTS libur_semester(id INTEGER PRIMARY KEY AUTOINCREMENT, nama TEXT, mulai TEXT, selesai TEXT);
            CREATE TABLE IF NOT EXISTS absensi(tanggal TEXT, guru_id TEXT, jam_masuk TEXT, jam_pulang TEXT, ket TEXT, alasan TEXT, dibuat TEXT, diubah TEXT,
                PRIMARY KEY(tanggal, guru_id));
            CREATE INDEX IF NOT EXISTS ix_abs_guru ON absensi(guru_id);
            CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY AUTOINCREMENT, waktu TEXT, pengguna TEXT, aksi TEXT, ringkasan TEXT);
            """)
            for k, val in DEFAULT_P.items(): c.execute("INSERT OR IGNORE INTO pengaturan VALUES(?,?)", (k, val))
            c.execute(f"PRAGMA application_id={APP_ID}"); c.execute("PRAGMA user_version=1"); c.commit(); v = 1
        while v < SKEMA_VERSI:                                   # pembaruan skema bertahap, selalu didahului backup pengaman
            tujuan = v + 1
            if tujuan not in MIGRASI: raise RuntimeError(f"Migrasi ke skema {tujuan} belum tersedia pada program ini.")
            if not baru: self._cadangan_sebelum_migrasi(tujuan)
            MIGRASI[tujuan](c); c.execute(f"PRAGMA user_version={tujuan}"); c.commit(); v = tujuan

    def _cadangan_sebelum_migrasi(self, tujuan):
        folder = os.path.join(os.path.dirname(os.path.abspath(self.path)), "Backup Absensi Guru"); os.makedirs(folder, exist_ok=True)
        dst = sqlite3.connect(os.path.join(folder, f"absensiguru-{datetime.now().strftime('%Y%m%d-%H%M%S')}-sebelum-migrasi-v{tujuan}.db")); self.con.backup(dst); dst.close()

    def _ubah(self): self._snap = None

    # ---------------------------------------------------------------- pengaturan
    def pengaturan(self):
        with self.lock:
            p = dict(DEFAULT_P); p.update({r["kunci"]: r["nilai"] for r in self.con.execute("SELECT * FROM pengaturan")}); return p

    def set_pengaturan(self, d):
        with self.lock:
            for k, v in d.items(): self.con.execute("INSERT OR REPLACE INTO pengaturan VALUES(?,?)", (k, "" if v is None else str(v)))
            self.con.commit(); self._ubah()

    # ---------------------------------------------------------------- guru
    def gurus(self):
        with self.lock: return [dict(r) for r in self.con.execute("SELECT * FROM guru ORDER BY urut, id")]

    def guru(self, gid):
        with self.lock:
            r = self.con.execute("SELECT * FROM guru WHERE id=?", (gid,)).fetchone(); return dict(r) if r else None

    def simpan_guru(self, g):
        with self.lock:
            ada = self.con.execute("SELECT urut FROM guru WHERE id=?", (g["id"],)).fetchone()
            urut = ada["urut"] if ada else (self.con.execute("SELECT COALESCE(MAX(urut),0)+1 FROM guru").fetchone()[0])
            vals = [g.get(k, "") or "" for k in KOLOM_GURU]
            self.con.execute("INSERT OR REPLACE INTO guru(" + ",".join(KOLOM_GURU) + ",urut) VALUES(" + ",".join("?" * (len(KOLOM_GURU) + 1)) + ")", vals + [urut])
            self.con.commit(); self._ubah()

    # ---------------------------------------------------------------- jadwal
    @staticmethod
    def _versi_row(r):
        return {"id": r["id"], "guru_id": r["guru_id"], "mulai": L.parse_tgl(r["mulai"]) if r["mulai"] else None, "hari": json.loads(r["hari"]),
                "masuk": json.loads(r["masuk"]), "pulang": json.loads(r["pulang"])}

    def versi_list(self, gid=None):
        with self.lock:
            q = "SELECT * FROM jadwal_versi" + (" WHERE guru_id=?" if gid else "") + " ORDER BY guru_id, COALESCE(mulai,''), id"
            return [self._versi_row(r) for r in self.con.execute(q, (gid,) if gid else ())]

    def tambah_versi(self, gid, mulai, hari, masuk=None, pulang=None):
        with self.lock:
            cur = self.con.execute("INSERT INTO jadwal_versi(guru_id,mulai,hari,masuk,pulang) VALUES(?,?,?,?,?)",
                                   (gid, L.iso(mulai) if mulai else None, json.dumps([1 if x else 0 for x in hari]), json.dumps(masuk or [""] * 6), json.dumps(pulang or [""] * 6)))
            self.con.commit(); self._ubah(); return cur.lastrowid

    def ubah_versi(self, vid, mulai, hari, masuk, pulang):
        with self.lock:
            self.con.execute("UPDATE jadwal_versi SET mulai=?,hari=?,masuk=?,pulang=? WHERE id=?",
                             (L.iso(mulai) if mulai else None, json.dumps([1 if x else 0 for x in hari]), json.dumps(masuk), json.dumps(pulang), vid))
            self.con.commit(); self._ubah()

    def hapus_versi(self, vid):
        with self.lock: self.con.execute("DELETE FROM jadwal_versi WHERE id=?", (vid,)); self.con.commit(); self._ubah()

    # ---------------------------------------------------------------- cuti, libur, libur semester
    def cuti_list(self):
        with self.lock:
            return [{"id": r["id"], "guru_id": r["guru_id"], "jenis": r["jenis"], "mulai": L.parse_tgl(r["mulai"]), "selesai": L.parse_tgl(r["selesai"]), "ket": r["ket"] or ""}
                    for r in self.con.execute("SELECT * FROM cuti ORDER BY mulai, id")]

    def tambah_cuti(self, gid, jenis, mulai, selesai, ket=""):
        with self.lock:
            self.con.execute("INSERT INTO cuti(guru_id,jenis,mulai,selesai,ket) VALUES(?,?,?,?,?)", (gid, jenis, L.iso(mulai), L.iso(selesai), ket)); self.con.commit(); self._ubah()

    def hapus_cuti(self, cid):
        with self.lock: self.con.execute("DELETE FROM cuti WHERE id=?", (cid,)); self.con.commit(); self._ubah()

    def libur_list(self):
        with self.lock: return [{"tanggal": L.parse_tgl(r["tanggal"]), "ket": r["ket"] or ""} for r in self.con.execute("SELECT * FROM libur ORDER BY tanggal")]

    def tambah_libur(self, tgl, ket):
        with self.lock: self.con.execute("INSERT OR REPLACE INTO libur VALUES(?,?)", (L.iso(tgl), ket)); self.con.commit(); self._ubah()

    def hapus_libur(self, tgl):
        with self.lock: self.con.execute("DELETE FROM libur WHERE tanggal=?", (L.iso(tgl),)); self.con.commit(); self._ubah()

    def semester_list(self):
        with self.lock:
            return [{"id": r["id"], "nama": r["nama"], "mulai": L.parse_tgl(r["mulai"]), "selesai": L.parse_tgl(r["selesai"])}
                    for r in self.con.execute("SELECT * FROM libur_semester ORDER BY mulai, id")]

    def tambah_semester(self, nama, mulai, selesai):
        with self.lock: self.con.execute("INSERT INTO libur_semester(nama,mulai,selesai) VALUES(?,?,?)", (nama, L.iso(mulai), L.iso(selesai))); self.con.commit(); self._ubah()

    def hapus_semester(self, sid):
        with self.lock: self.con.execute("DELETE FROM libur_semester WHERE id=?", (sid,)); self.con.commit(); self._ubah()

    # ---------------------------------------------------------------- absensi
    @staticmethod
    def _abs_row(r):
        return {"tanggal": L.parse_tgl(r["tanggal"]), "guru_id": r["guru_id"], "jam_masuk": r["jam_masuk"] or "", "jam_pulang": r["jam_pulang"] or "", "ket": r["ket"] or "", "alasan": r["alasan"] or ""}

    def absensi_tanggal(self, tgl):
        with self.lock: return {r["guru_id"]: self._abs_row(r) for r in self.con.execute("SELECT * FROM absensi WHERE tanggal=?", (L.iso(tgl),))}

    def absensi_semua(self):
        with self.lock: return [self._abs_row(r) for r in self.con.execute("SELECT * FROM absensi")]

    def upsert_absensi(self, tgl, gid, jm, jp, ket, alasan, commit=True):
        """Mengembalikan 'baru' atau 'diperbarui'."""
        with self.lock:
            now = datetime.now().isoformat(timespec="seconds")
            ada = self.con.execute("SELECT 1 FROM absensi WHERE tanggal=? AND guru_id=?", (L.iso(tgl), gid)).fetchone()
            if ada: self.con.execute("UPDATE absensi SET jam_masuk=?,jam_pulang=?,ket=?,alasan=?,diubah=? WHERE tanggal=? AND guru_id=?", (jm, jp, ket, alasan, now, L.iso(tgl), gid))
            else: self.con.execute("INSERT INTO absensi VALUES(?,?,?,?,?,?,?,?)", (L.iso(tgl), gid, jm, jp, ket, alasan, now, now))
            if commit: self.con.commit(); self._ubah()
            return "diperbarui" if ada else "baru"

    def selesai_tulis(self):
        with self.lock: self.con.commit(); self._ubah()

    def hapus_absensi(self, dari, sampai, ids=None):
        with self.lock:
            q = "DELETE FROM absensi WHERE tanggal>=? AND tanggal<=?"; a = [L.iso(dari), L.iso(sampai)]
            if ids: q += " AND guru_id IN (%s)" % ",".join("?" * len(ids)); a += list(ids)
            n = self.con.execute(q, a).rowcount; self.con.commit(); self._ubah(); return n

    def hitung_absensi(self, dari, sampai, ids=None):
        with self.lock:
            q = "SELECT COUNT(*), COUNT(DISTINCT tanggal), COUNT(DISTINCT guru_id) FROM absensi WHERE tanggal>=? AND tanggal<=?"; a = [L.iso(dari), L.iso(sampai)]
            if ids: q += " AND guru_id IN (%s)" % ",".join("?" * len(ids)); a += list(ids)
            r = self.con.execute(q, a).fetchone(); return {"baris": r[0], "tanggal": r[1], "guru": r[2]}

    # ---------------------------------------------------------------- log
    def catat(self, aksi, ringkasan, pengguna="admin"):
        with self.lock:
            self.con.execute("INSERT INTO log(waktu,pengguna,aksi,ringkasan) VALUES(?,?,?,?)", (datetime.now().isoformat(sep=" ", timespec="seconds"), pengguna, aksi, ringkasan)); self.con.commit()

    def log_terbaru(self, n=200):
        with self.lock: return [dict(r) for r in self.con.execute("SELECT * FROM log ORDER BY id DESC LIMIT ?", (n,))]

    # ---------------------------------------------------------------- snapshot
    def snapshot(self):
        with self.lock:
            if self._snap is None:
                self._snap = L.Snapshot({"jam_masuk": self.pengaturan()["jam_masuk"], "jam_pulang": self.pengaturan()["jam_pulang"],
                                         "toleransi_telat": self.pengaturan()["toleransi_telat"], "tanggal_mulai_pakai": self.pengaturan()["tanggal_mulai_pakai"]},
                                        self.gurus(), self.versi_list(), self.cuti_list(), self.libur_list(), self.semester_list(), self.absensi_semua())
            return self._snap

    # ---------------------------------------------------------------- backup dan pemulihan
    def folder_backup(self):
        p = self.pengaturan().get("folder_backup") or os.path.join(os.path.dirname(os.path.abspath(self.path)), "Backup Absensi Guru")
        os.makedirs(p, exist_ok=True); return p

    def backup(self, label="manual", simpan=30):
        """Salinan database yang konsisten (API backup SQLite). Mengembalikan path berkas."""
        with self.lock:
            nama = f"absensiguru-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{label}.db"; tujuan = os.path.join(self.folder_backup(), nama)
            dst = sqlite3.connect(tujuan); self.con.backup(dst); dst.close()
            semua = sorted(f for f in os.listdir(self.folder_backup()) if f.startswith("absensiguru-") and f.endswith(".db"))
            for lama in semua[:-simpan]: os.remove(os.path.join(self.folder_backup(), lama))
            return tujuan

    def daftar_backup(self):
        f = self.folder_backup()
        return sorted((x for x in os.listdir(f) if x.startswith("absensiguru-") and x.endswith(".db")), reverse=True)

    def pulihkan(self, nama_berkas):
        """Mengganti seluruh data dengan isi backup. Selalu membuat backup pengaman lebih dulu."""
        sumber = os.path.join(self.folder_backup(), os.path.basename(nama_berkas))
        if not os.path.isfile(sumber): raise FileNotFoundError("Berkas backup tidak ditemukan.")
        cek = sqlite3.connect(sumber)
        try: cek.execute("SELECT COUNT(*) FROM absensi").fetchone(); cek.execute("SELECT COUNT(*) FROM guru").fetchone()
        except sqlite3.DatabaseError: raise ValueError("Berkas itu bukan backup Absensi Guru yang valid.")
        finally: cek.close()
        with self.lock:
            pengaman = self.backup("sebelum-pulihkan")
            self.con.close(); shutil.copyfile(sumber, self.path); self._buka(); self._ubah()
            return pengaman

def tanggal_ke_id(d): return L.tgl_id(d)
