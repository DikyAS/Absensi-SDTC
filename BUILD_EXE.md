# Membuat AbsensiGuru.exe (program Windows tanpa Python)

Hasilnya: folder `AbsensiGuru` berisi **AbsensiGuru.exe**. Folder itu bisa disalin ke komputer lain dan dijalankan **tanpa memasang Python**.
Build harus dilakukan di Windows (atau di server Windows milik GitHub, lihat Cara B). Tidak bisa dibuat dari Linux/macOS.

## Cara A: di komputer Windows sendiri (paling mudah)

1. Pasang Python 3.10 atau lebih baru dari python.org (centang **Add python.exe to PATH**). Pastikan komputer terhubung internet.
2. Ekstrak zip proyek, buka foldernya.
3. Klik dua kali **`bangun_windows.bat`**. Skrip akan, berurutan: memasang pustaka, menjalankan tes, membangun .exe, **menguji .exe hasil build**, lalu membuat zip portabel. Lama sekitar 3-8 menit.
4. Bila muncul tulisan **SELESAI**:
   - Program ada di `dist\AbsensiGuru\AbsensiGuru.exe` (klik dua kali untuk mencoba).
   - `AbsensiGuru-portabel.zip` bisa disalin ke komputer lain: ekstrak lalu klik `AbsensiGuru.exe`.
5. Opsional, installer: pasang Inno Setup (jrsoftware.org), buka `installer.iss`, klik **Compile**. Hasil: `installer\AbsensiGuru-Setup.exe`.

Bila ada langkah yang gagal, skrip berhenti dan menampilkan pesannya. **Salin seluruh pesan itu** untuk diperbaiki.

## Cara B: tanpa memasang apa pun, lewat GitHub (gratis)

1. Buat akun di github.com, lalu buat repositori baru (boleh Private).
2. Unggah isi proyek: **Add file -> Upload files**, tarik semua isi folder proyek (termasuk folder `absensi`, `tests`, `contoh`).
3. Buat berkas alur kerja: **Add file -> Create new file**, pada kotak nama ketik `.github/workflows/build-windows.yml`, lalu tempel isi berkas **build-windows.yml** yang ada di folder proyek. Klik **Commit changes**.
4. Buka tab **Actions** -> **Bangun aplikasi Windows** -> **Run workflow**.
5. Tunggu sekitar 5-10 menit sampai tanda centang hijau. Buka proses itu, bagian **Artifacts**, unduh **AbsensiGuru-windows** (berisi installer dan zip portabel).

Bila hasilnya tanda silang merah, buka langkah yang merah dan salin pesannya.

## Setelah punya .exe

- Windows mungkin menampilkan **"Windows protected your PC"** karena program ini belum bertanda tangan digital: klik **More info -> Run anyway**.
- Sebagian antivirus bisa memberi peringatan palsu pada program buatan PyInstaller. Bila terjadi, izinkan program itu di antivirus.
- Data tetap disimpan di `Dokumen\AbsensiGuru` (tidak di folder program), jadi memperbarui program tidak menghapus data.
- Aplikasi memeriksa dirinya: `AbsensiGuru.exe --uji` menjalankan uji cepat (server, tampilan, PDF, Excel) dan menulis hasilnya ke `%TEMP%\absensi_uji.txt`.

## Memperbarui aplikasi di kemudian hari

**Prinsip utama:** data tersimpan di `Dokumen\AbsensiGuru`, **bukan** di folder program. Memasang versi baru tidak menghapus data.

### Langkah untuk admin (membuat versi baru)
1. Terapkan perubahan kode. Di GitHub: **Add file -> Upload files** dan tarik berkas yang berubah (nama sama = menimpa), atau buka berkasnya dan klik ikon pensil untuk mengedit. Lalu **Commit changes**.
2. Naikkan nomor versi: `VERSION` di `absensi/__init__.py` (mis. `1.1.0`) dan `AppVersion` di `installer.iss`.
3. Buka **Actions -> Bangun aplikasi Windows -> Run workflow**. (Alternatif: buat *tag* bernama `v1.1.0`; build berjalan otomatis.)
4. Unduh hasil dari **Artifacts**. Simpan juga installer versi lama, untuk berjaga-jaga.

### Langkah untuk pengguna komputer (memasang versi baru)
1. Tutup aplikasi lewat **Keluar dari aplikasi**. Buka dulu **Backup & Hapus -> Backup sekarang** bila ingin ekstra aman, dan salin folder `Backup Absensi Guru` ke flashdisk.
2. Jalankan `AbsensiGuru-Setup.exe` yang baru. Installer menimpa versi lama di tempat yang sama. (Zip portabel: ekstrak ke folder baru atau timpa folder lama.)
3. Buka aplikasinya. Nomor versi tampil di kiri bawah menu. Periksa beberapa data seperti biasa.

### Pengaman data saat pembaruan
- Aplikasi membuat backup otomatis setiap kali dibuka dan ditutup.
- Bila versi baru perlu mengubah **struktur database**, aplikasi lebih dulu membuat backup khusus `absensiguru-...-sebelum-migrasi-vN.db` di folder `Backup Absensi Guru`, baru kemudian mengubah data.
- Bila data dibuat oleh versi yang **lebih baru** daripada program yang dibuka, program menolak membukanya dan meminta diperbarui, tanpa mengubah data sedikit pun.
- **Kembali ke versi lama:** pasang installer lama. Jika versi baru sudah mengubah struktur data, pulihkan backup `sebelum-migrasi` lewat **Backup & Hapus -> Pulihkan** (data yang diinput setelah pembaruan tidak ikut, jadi lakukan hanya bila perlu).

### Catatan
- Aplikasi **tidak memeriksa pembaruan sendiri** (sengaja offline); pembaruan dipasang manual.
- Kerangka pembaruan struktur data sudah diuji dengan migrasi simulasi. Versi 1.0.0 belum punya perubahan struktur nyata, sehingga jalur ini baru teruji penuh saat ada pembaruan yang benar-benar mengubah struktur.
- Untuk meminta perubahan, sampaikan kebutuhannya; hasilnya berupa berkas kode yang diubah (beserta tes) yang tinggal Anda unggah ke GitHub lalu dibangun lewat langkah di atas.

## Jujur soal status

Skrip build ini belum pernah dijalankan di Windows. Kodenya diuji di Linux (35 tes lulus dan `--uji` lulus dari kode sumber), tetapi PyInstaller dan Inno Setup baru terbukti bila Anda menjalankannya. Jika gagal, kirim pesan galatnya.
