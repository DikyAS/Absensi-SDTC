# Absensi Guru - versi desktop

Aplikasi absensi guru untuk komputer Windows yang berjalan **tanpa internet** (internet hanya dipakai bila Anda menekan *Periksa pembaruan*). Petugas hanya mencatat jam datang/pulang atau alasan tidak hadir;
aplikasi menghitung sendiri telat, pulang awal, izin, sakit, cuti, dan alpa, lalu menampilkan rekap bulanan dan tahunan, dashboard,
dan laporan PDF satu halaman (tanda tangan selalu ikut). Aturan hitungnya **sama persis** dengan versi Google Spreadsheet.

![Input Harian](docs/input_harian.png)

## Cara menjalankan

**A. Dari installer (paling mudah).** Jalankan `AbsensiGuru-Setup.exe`, ikuti langkahnya, lalu buka "Absensi Guru" dari Start Menu.
Cara membuat installer ada di bagian *Membangun untuk Windows* di bawah.

**B. Tanpa installer (perlu Python).**
1. Pasang Python 3.10 atau lebih baru dari python.org (centang **Add python.exe to PATH**).
2. Klik dua kali **`jalankan_absensi.bat`**. Pertama kali ia memasang dua pustaka (reportlab, openpyxl), lalu membuka jendela aplikasi.

Program membuka jendela sendiri (Edge atau Chrome dalam mode aplikasi). **Menutup jendela itu menghentikan program** dan membuat backup otomatis.
Anda juga bisa memakai menu **Keluar dari aplikasi** di kiri bawah.

## Pertama kali memakai

1. **Pengaturan**: isi jam masuk/pulang bawaan, toleransi telat, dan identitas laporan (nama instansi, kota, penandatangan).
2. **Memindahkan data dari versi Google Spreadsheet**: menu **Impor → Impor dari file lama**, pilih berkas `.xlsx` hasil unduhan spreadsheet lama (pilih *Semua*).
   Untuk mencoba, tersedia `contoh/Sistem_Absensi_Contoh_2025.xlsx` (data dummy satu tahun) dan `contoh/Template_Kosong.xlsx`.
3. Tanpa file lama: **Data Guru → Tambah guru baru** untuk setiap guru, lalu atur **Jadwal**, **Libur**, dan **Cuti** bila perlu.
4. **Input Harian**: ketik jam (`0745` otomatis menjadi 07:45) atau pilih keterangan, lalu **Simpan hari ini** (Ctrl+S).

## Aturan penting

- **Dikosongkan = Alpa**, kecuali guru yang tidak wajib hadir (di luar jadwal), cuti, atau libur: baris itu dilewati.
- Menyimpan ulang tanggal yang sama **memperbarui** data. Baris kosong tidak menimpa data yang sudah tersimpan.
- **Dinas Luar** dihitung hadir. **Izin Telat / Izin Pulang Awal** dihitung terpisah dari telat/pulang awal biasa.
- **Jadwal bertanggal**: mengubah jadwal = membuat versi baru; data lama tetap dihitung dengan jadwal lamanya.
- **Guru keluar**: jangan dihapus. Gunakan *Data Guru → Guru keluar* (hari terakhir bekerja); namanya tetap ada agar riwayat tidak hilang.
- **Libur semester**: satu periode (dari-sampai) di menu **Libur**.
- Hari sebelum **tanggal mulai pakai** (Pengaturan) tidak dihitung alpa. Kosongkan untuk otomatis (absensi pertama).

## Data dan backup

- Data ada di **Dokumen\AbsensiGuru\absensi_guru.db** (satu berkas). Backup otomatis di **Dokumen\AbsensiGuru\Backup Absensi Guru** saat program dibuka dan ditutup (30 terbaru).
- Menu **Backup & Hapus**: backup sekarang, pulihkan, ekspor CSV, dan hapus data per rentang tanggal (selalu membuat backup dulu; lebih dari 100 baris wajib mengetik HAPUS).
- Berkas backup, CSV, dan ekspor memuat **data pribadi guru**; simpan dengan hati-hati. Aplikasi tidak memakai internet, kecuali menu Pembaruan (hanya saat Anda menekan Periksa pembaruan atau mengaktifkannya).
- Satu komputer saja. Jangan membuka berkas `absensi.db` dari beberapa komputer lewat folder jaringan secara bersamaan.

## Pemecahan masalah

| Masalah | Penyebab dan solusi |
|---|---|
| Tidak ada yang muncul / jendela hitam langsung menutup | Jalankan `jalankan_absensi.bat` dari Command Prompt (ketik `cmd` di kotak alamat folder, lalu `jalankan_absensi.bat`) agar pesan galat tetap terbaca. Penyebab tersering: Python belum terpasang, atau pustaka gagal terpasang karena tidak ada internet saat pertama kali. |
| Jendela aplikasi putih/kosong | Tunggu 15 detik: program otomatis membuka peramban biasa. Atau klik dua kali `jalankan_di_peramban.bat`, atau buka alamat yang tertulis di jendela hitam (mis. `http://127.0.0.1:xxxxx/`) di Chrome/Edge. Alamat `.../tes` menampilkan teks sederhana bila server berjalan. |
| Pesan "Terjadi kesalahan" | Data tidak berubah. Catatan teknis ada di `Dokumen\AbsensiGuru\galat.log`. |
| Alpa terlalu banyak | Periksa **Tanggal mulai pakai**, hari libur/libur semester yang belum diisi, dan jadwal guru. |
| Salah menghapus data | Menu **Backup & Hapus → Pulihkan** dari salinan terbaru. |
| Jendela tertutup mendadak | Isian yang belum disimpan dipulihkan otomatis (draf) saat membuka tanggal yang sama. |

## Membangun untuk Windows (AbsensiGuru.exe)

Lihat **`BUILD_EXE.md`** (langkah lengkap untuk pengguna awam): klik dua kali `bangun_windows.bat` di komputer Windows, atau pakai GitHub Actions (`build-windows.yml`).
Hasil build diuji otomatis dengan `AbsensiGuru.exe --uji`.

> Catatan jujur: proyek ini dibangun dan diuji di Linux. Skrip pengemasan Windows (PyInstaller, Inno Setup, GitHub Actions) belum pernah dijalankan.
> Jika langkah build gagal, kirim pesan galatnya agar bisa diperbaiki.

## Memperbarui aplikasi

Menu **Pembaruan** memeriksa Rilis GitHub repositori Anda (hanya saat Anda menekan tombol atau bila diaktifkan saat dibuka), mengunduh pemasang, memverifikasi checksum, membuat backup, memasang, dan membuka aplikasi lagi. Tidak ada data guru yang dikirim. Data ada di `Dokumen\\AbsensiGuru`, terpisah dari program. Langkah lengkap membuat rilis dan memasang pembaruan ada di **`BUILD_EXE.md`**.

## Pengujian (pengembang)

```
python -m unittest tests.test_logic_golden tests.test_actions tests.test_import_real tests.test_db_asing   # logika, operasi, kunci jawaban skala penuh
python -m unittest tests.test_web                                                    # tampilan (perlu: pip install playwright; python -m playwright install chromium)
```
- `test_logic_golden`: data uji kecil (5 guru) dengan hasil yang dicocokkan ke sistem spreadsheet.
- `test_import_real`: mengimpor `contoh/Sistem_Absensi_Contoh_2025.xlsx` dan mencocokkan **seluruh angka** Rekap, Rekap Tahunan, Dashboard, dan status setiap baris absensi (16.000+ angka).

## Yang belum ada

Login dan peran pengguna (admin/operator/pimpinan), dan dukungan beberapa komputer sekaligus. Semua pengguna aplikasi ini setara.
