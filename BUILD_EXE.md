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

## Memperbarui aplikasi di kemudian hari (pembaru bawaan)

**Prinsip utama:** data tersimpan di `Dokumen\AbsensiGuru`, **bukan** di folder program. Memasang versi baru tidak menghapus data.

Aplikasi punya menu **Pembaruan**. Aplikasi memeriksa **Rilis GitHub** repositori Anda, mengunduh pemasang, memverifikasinya dengan checksum SHA256, membuat backup, lalu memasang dan membuka dirinya lagi.

### Satu kali: syarat awal
1. Repositori GitHub harus **publik** (agar rilis bisa diunduh tanpa kata sandi). Pastikan hanya berisi kode dan data contoh (dummy), **tidak ada data guru sebenarnya**.
2. Versi yang memiliki menu Pembaruan (1.1.0 ke atas) harus dipasang **sekali secara manual**. Versi lama (1.0.0) belum punya pembaru.
3. Di aplikasi: menu **Pembaruan**, isi **Repositori pembaruan** dengan `pemilik/nama-repo` (contoh `sekolah/absensi-guru`), klik **Simpan**. Opsional: centang periksa otomatis saat aplikasi dibuka.

### Membuat versi baru (admin)
1. Terapkan perubahan kode di GitHub (**Add file -> Upload files**, nama sama = menimpa, atau ikon pensil untuk mengedit), lalu **Commit changes**.
2. Buka **Actions -> Bangun aplikasi Windows -> Run workflow**. Pada kotak **versi** ketik nomor baru, misalnya `v1.1.1`, lalu **Run workflow**. (Nomor versi di dalam program disamakan otomatis dengan nomor ini. Kosongkan kotak itu bila hanya ingin menguji build tanpa rilis.)
3. Setelah tanda centang hijau, buka tab **Releases** di repositori: rilis baru berisi `AbsensiGuru-Setup.exe`, `AbsensiGuru-portabel.zip`, dan `SHA256SUMS.txt`. Anda bisa menulis catatan perubahan di halaman rilis; catatan itu tampil di aplikasi.

### Memasang di komputer pengguna
1. Buka menu **Pembaruan**, klik **Periksa pembaruan**. Bila ada versi lebih baru, tampil nomor versi dan catatannya.
2. Klik **Unduh dan pasang**. Aplikasi membuat backup, mengunduh dan memverifikasi berkas, menutup diri, memasang versi baru, lalu terbuka lagi sendiri. Windows mungkin meminta izin (UAC); klik **Yes**.
3. Cek nomor versi di kiri bawah menu.

Aplikasi yang dijalankan dari **zip portabel** atau **kode Python** tidak dapat memasang dirinya sendiri; aplikasi hanya mengunduh dan memverifikasi berkasnya, lalu Anda mengekstrak dan menimpa folder program secara manual.

### Pengaman
- Aplikasi hanya menghubungi GitHub saat Anda menekan **Periksa pembaruan** (atau bila Anda mengaktifkan pemeriksaan saat dibuka). **Tidak ada data guru yang dikirim.**
- Hanya alamat github.com dan layanan unduhan GitHub yang dipercaya. Berkas yang tidak cocok dengan checksum ditolak dan dihapus; versi Anda tidak berubah.
- Backup `...-sebelum-pembaruan.db` dibuat sebelum memasang. Bila versi baru mengubah **struktur database**, dibuat juga `...-sebelum-migrasi-vN.db` sebelum data diubah.
- Data yang dibuat versi **lebih baru** tidak dibuka oleh program yang lebih lama (ditolak tanpa mengubah data).
- **Kembali ke versi lama:** pasang `AbsensiGuru-Setup.exe` versi lama dari halaman Releases. Jika struktur data sudah berubah, pulihkan backup `sebelum-migrasi` lewat **Backup & Hapus -> Pulihkan** (data yang diinput sesudah pembaruan tidak ikut).

### Catatan
- Pembaru dan pemasangan senyap diuji dengan GitHub tiruan di komputer lokal (periksa, unduh, checksum, penolakan alamat asing, dan alur di aplikasi). **Pemasangan senyap Inno Setup dan pembukaan ulang aplikasi belum pernah dijalankan di Windows**; kemungkinan perlu penyesuaian kecil pada percobaan pertama.
- Kerangka pembaruan struktur data diuji dengan migrasi simulasi. Versi saat ini belum punya perubahan struktur nyata.
- Untuk meminta perubahan, sampaikan kebutuhannya; hasilnya berupa berkas kode yang diubah (beserta tes) yang tinggal Anda unggah lalu bangun lewat langkah di atas.

## Jujur soal status

Skrip build ini belum pernah dijalankan di Windows. Kodenya diuji di Linux (35 tes lulus dan `--uji` lulus dari kode sumber), tetapi PyInstaller dan Inno Setup baru terbukti bila Anda menjalankannya. Jika gagal, kirim pesan galatnya.
