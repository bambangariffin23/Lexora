# Product Requirements Document (PRD)
## Asisten Belajar Bahasa Inggris

- Versi: 1.0
- Status: Baseline rancangan
- Bahasa dokumentasi: Indonesia

## 1. Ringkasan produk

Asisten Belajar Bahasa Inggris adalah aplikasi pembelajaran pribadi yang menggabungkan pengelolaan kosakata kontekstual, latihan grammar/tenses, pengulangan terjadwal (*spaced repetition*), pencatatan kesalahan, dan analitik belajar.

Aplikasi ditujukan untuk membantu pengguna belajar secara konsisten dengan target harian yang fleksibel. Sistem tidak mengharuskan pengguna menambahkan jumlah kata yang sama setiap hari.

## 2. Masalah yang ingin diselesaikan

1. Kosakata yang dipelajari sering terlupakan karena tidak diulang pada waktu yang tepat.
2. Daftar kata tanpa contoh kalimat membuat pengguna kesulitan memahami pemakaian kata.
3. Bentuk kata kerja, kolokasi, dan konteks tenses sering tidak terdokumentasi.
4. Kesalahan grammar yang berulang sulit dilacak.
5. Kemajuan belajar sulit diukur hanya dari jumlah kata yang pernah ditambahkan.

## 3. Tujuan dan indikator keberhasilan

### Tujuan

- Menyediakan basis data kosakata yang terstruktur dan kaya konteks.
- Menjadwalkan pengulangan kosakata menggunakan SM-2.
- Menyediakan latihan grammar/tenses dan rekam kesalahan.
- Menampilkan perkembangan retensi dan kebiasaan belajar.
- Menjadi proyek portofolio yang menggabungkan rekayasa perangkat lunak dan analitik data.

### Indikator

- Pengguna dapat menambah, mengubah, mencari, mengarsipkan, dan mengimpor kosakata.
- Sistem dapat menampilkan kartu ulasan yang jatuh tempo.
- Penilaian kartu memperbarui status SRS dan membuat satu catatan histori.
- Kesalahan latihan grammar tersimpan tanpa mengubah status SRS kosakata.
- Pengguna dapat melihat ringkasan aktivitas dan hasil belajar berdasarkan data yang tercatat.

Target numerik seperti persentase retensi atau jumlah kata per hari ditetapkan setelah tersedia data penggunaan; jangan menganggap angka contoh sebagai target resmi.

## 4. Pengguna dan kebutuhan

### Pengguna utama

Pembelajar bahasa Inggris yang ingin mengembangkan kosakata, pemahaman konteks, dan grammar secara bertahap.

### Kebutuhan utama

- Mengatur target kata baru harian sesuai waktu dan energi.
- Meninjau kata yang sudah waktunya diulang.
- Memahami arti dan pemakaian kata melalui contoh.
- Berlatih tenses dengan soal yang dapat menerima lebih dari satu jawaban benar jika memang sesuai.
- Mengetahui kesalahan yang sering dilakukan.
- Mengekspor data untuk analisis lebih lanjut.

## 5. Ruang lingkup

### MVP

1. Pengaturan akun dan preferensi dasar.
2. Pengelolaan sumber belajar (*Source Hub*).
3. Pengelolaan kosakata, arti, bentuk kata, kolokasi, dan contoh.
4. Impor dan ekspor CSV/JSON.
5. Flashcard dan SRS SM-2.
6. Target kosakata harian yang fleksibel.
7. Latihan grammar/tenses dasar.
8. Error Notebook.
9. Dashboard ringkasan sederhana.

### V1.5

- PWA yang dapat dipasang.
- Dukungan penggunaan offline secara bertahap.
- Filter dan pencarian lebih lengkap.
- Analitik retensi, kata sulit (*leech*), dan pola kesalahan.
- Pengelolaan materi berdasarkan tag dan sumber.

### V2

- Analitik lanjutan dan visualisasi kurva lupa.
- Rekomendasi materi berdasarkan riwayat kesalahan.
- Bantuan AI opsional untuk umpan balik jawaban, setelah kebijakan evaluasi dan biaya ditentukan.

Fitur V1.5 dan V2 bukan prasyarat untuk menyatakan MVP selesai.

## 6. Modul dan kebutuhan fungsional

### 6.1 Source Hub

Pengguna dapat menyimpan sumber belajar seperti artikel, video, catatan, atau materi grammar.

Data sumber minimal:
- Judul
- Jenis sumber
- URL (opsional sesuai jenis sumber)
- Catatan
- Tanggal dibuat

Sumber dapat diberi tag dan dihubungkan ke contoh atau kosakata melalui relasi yang sesuai.

### 6.2 Pengelolaan kosakata

Pengguna dapat:
- Menambahkan kata dan kelas kata.
- Menambahkan satu atau lebih arti.
- Menambahkan bentuk V1, V2, V3, dan V-ing jika relevan.
- Menandai kata sebagai *stative verb* jika relevan.
- Menambahkan kolokasi dan artinya.
- Menambahkan contoh kalimat bahasa Inggris dan terjemahan.
- Mengaitkan contoh dengan pola/tenses dan sumber.
- Mengarsipkan kata tanpa menghilangkan histori ulasan.

Satu kosakata dapat memiliki beberapa arti, bentuk, kolokasi, dan contoh.

### 6.3 Impor dan ekspor

- Mendukung impor CSV untuk format datar yang disepakati.
- Mendukung JSON untuk data bertingkat seperti banyak arti dan contoh.
- Menyimpan catatan proses impor melalui `import_batches`.
- Menampilkan jumlah baris berhasil dan gagal serta alasan kegagalan.
- Validasi duplikasi harus transparan; jangan menggabungkan data secara diam-diam.
- Ekspor harus menyediakan data yang dapat diproses kembali.

### 6.4 Flashcard dan SRS

Pilihan penilaian:
- Again
- Hard
- Good
- Easy

Pemetaan kualitas SM-2:
- Again = 0
- Hard = 3
- Good = 4
- Easy = 5

Pemetaan ini merupakan keputusan desain produk. Pada SM-2 klasik, nilai 3 masih termasuk jawaban berhasil, meskipun sulit. Karena itu Hard tidak diperlakukan sebagai kegagalan kecuali keputusan produk diubah secara eksplisit.

Setiap penilaian menyimpan:
- Nilai penilaian
- Waktu respons dalam milidetik jika tersedia
- Waktu ulasan
- Status SRS setelah perhitungan

Pembaruan status SRS dan penyimpanan histori ulasan harus berlangsung dalam satu transaksi database.

### 6.5 Target harian fleksibel dan antrean ulasan

- Pengguna dapat mengatur target kata baru per hari.
- Target dapat memiliki nilai bawaan dan nilai khusus per tanggal.
- Jika target diturunkan, ulasan yang sudah jatuh tempo tetap berada dalam antrean.
- Ulasan jatuh tempo diprioritaskan sebelum penambahan kata baru.
- Target kata baru tidak boleh digunakan untuk membatasi atau menghapus backlog ulasan.
- Zona waktu pengguna digunakan untuk menentukan tanggal belajar.

### 6.6 Latihan grammar dan tenses

Jenis latihan yang direncanakan:
- Melengkapi bagian kosong (*cloze*).
- Mengisi slot berdasarkan pola kalimat.
- Memilih atau menulis bentuk kata.
- Penilaian mandiri untuk soal yang tidak dapat dinilai secara pasti.

Sistem perlu mendukung lebih dari satu jawaban yang diterima apabila soal memang memiliki variasi yang benar. Soal yang ambigu harus ditandai dan ditinjau, bukan dipaksakan memiliki satu jawaban.

Validasi dapat dilakukan bertingkat:
1. Normalisasi jawaban, misalnya spasi dan kapitalisasi.
2. Pemeriksaan pola atau komponen grammar.
3. Penilaian mandiri atau bantuan AI opsional untuk kasus yang tidak dapat dipastikan.

### 6.7 Error Notebook

Kesalahan dari latihan dapat dicatat berdasarkan kategori, misalnya:
- Auxiliary atau kata bantu.
- Bentuk kata kerja.
- Penggunaan tenses.
- Penggunaan *stative verb* dalam bentuk continuous.
- Ejaan.
- Susunan kata.

Kategori di atas adalah contoh kategori awal, bukan daftar tertutup. Penambahan kategori perlu mengikuti kebutuhan nyata dan konsistensi data.

Kesalahan grammar tidak boleh mengubah EF, interval, repetition, atau tanggal ulasan SRS kosakata.

### 6.8 Analitik

Analitik yang direncanakan:
- Jumlah kosakata tersimpan dan dipelajari.
- Jumlah ulasan per periode.
- Tingkat keberhasilan ulasan berdasarkan histori.
- Kata yang sering gagal diingat (*leech*).
- Perkiraan retensi berdasarkan data yang tersedia.
- Pola kesalahan grammar.
- Perkembangan latihan dari waktu ke waktu.

Definisi matematis metrik harus didokumentasikan sebelum digunakan untuk mengambil kesimpulan. Jangan menyamakan tingkat jawaban benar pada sesi latihan dengan retensi jangka panjang tanpa penjelasan.

## 7. Alur penggunaan utama

1. Pengguna membuka dashboard.
2. Sistem menampilkan ulasan yang jatuh tempo dan target kata baru.
3. Pengguna menyelesaikan ulasan terlebih dahulu.
4. Pengguna menambahkan kata baru sesuai target dan kapasitas hari itu.
5. Pengguna mempelajari contoh, bentuk kata, dan kolokasi.
6. Pengguna mengerjakan latihan grammar/tenses.
7. Kesalahan latihan dicatat ke Error Notebook.
8. Dashboard memperbarui ringkasan berdasarkan aktivitas yang tersimpan.

## 8. Kebutuhan nonfungsional

- Validasi input dilakukan di backend.
- Kata sandi tidak disimpan dalam bentuk teks biasa.
- Endpoint yang mengubah data harus memeriksa autentikasi dan kepemilikan data.
- Perubahan status SRS dan histori harus konsisten secara transaksional.
- Impor harus memberikan laporan kesalahan yang dapat dipahami.
- Aplikasi harus responsif untuk laptop dan ponsel.
- Ekspor data harus tersedia agar pengguna tidak terkunci pada aplikasi.
- PWA/offline dikembangkan bertahap; konflik sinkronisasi harus ditangani secara eksplisit.

## 9. Aturan bisnis dan batasan

1. SRS kosakata dan skor grammar merupakan dua domain penilaian terpisah.
2. Ulasan jatuh tempo tidak dihapus ketika target kata baru dikurangi.
3. Histori ulasan bersifat append-only dalam operasi normal.
4. Kosakata yang memiliki histori sebaiknya diarsipkan, bukan dihapus permanen.
5. Satu aksi ulasan tidak boleh menghasilkan histori ganda akibat pengiriman ulang request.
6. Jadwal tanggal harus mempertimbangkan zona waktu pengguna.
7. Kepemilikan data antar pengguna harus diverifikasi di backend.
8. Aturan yang belum didefinisikan di PRD harus ditandai untuk keputusan, bukan ditebak saat implementasi.

## 10. Kriteria penerimaan MVP

- Pengguna dapat membuat dan mengelola kosakata beserta konteksnya.
- Pengguna dapat menyimpan sumber belajar.
- CSV/JSON dapat diimpor dengan laporan hasil.
- Kartu yang jatuh tempo dapat ditinjau dan dinilai.
- Perhitungan SM-2 menghasilkan status baru sesuai aturan yang disepakati.
- Setiap penilaian menghasilkan histori yang konsisten dan tidak ganda.
- Penurunan target kata baru tidak menghilangkan ulasan tertunda.
- Latihan grammar menyimpan jawaban dan hasilnya secara terpisah dari SRS.
- Kesalahan grammar dapat dilihat kembali.
- Dashboard menampilkan ringkasan berdasarkan data aktual.

## 11. Hal yang perlu diputuskan sebelum produksi

- Kebijakan penghapusan akun dan retensi data.
- Apakah aplikasi MVP hanya untuk satu pengguna atau mendukung banyak akun.
- Definisi final metrik retensi dan kriteria *leech*.
- Aturan deteksi duplikasi kosakata saat impor.
- Perilaku sinkronisasi saat offline dan konflik perubahan.
- Apakah AI digunakan, untuk fitur apa, dan bagaimana jawaban yang meragukan ditangani.
- Detail autentikasi dan pemulihan akun.
