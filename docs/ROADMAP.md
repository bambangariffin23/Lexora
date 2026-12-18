# Roadmap Pengembangan
## Asisten Belajar Bahasa Inggris

Roadmap ini mengurutkan pekerjaan berdasarkan dependensi. Setiap tahap harus diuji sebelum berlanjut.

## Tahap 0 — Konfirmasi rancangan

- [ ] Tinjau PRD dan ERD.
- [ ] Putuskan apakah MVP satu pengguna atau multi-pengguna.
- [ ] Putuskan strategi ID, zona waktu, dan penghapusan data.
- [ ] Finalisasi format impor CSV/JSON.
- [ ] Finalisasi definisi rating dan aturan SM-2.
- [ ] Tandai semua keputusan yang belum didukung PRD sebagai pertanyaan terbuka.

**Hasil:** dokumen baseline disetujui.

## Tahap 1 — Persiapan lingkungan

- [ ] Pasang/periksa Python, VS Code, PostgreSQL, Git.
- [ ] Buat repositori Git.
- [ ] Buat struktur folder.
- [ ] Buat virtual environment.
- [ ] Pasang dependensi backend.
- [ ] Siapkan `.env` dan `.env.example`.
- [ ] Buat endpoint pemeriksaan kesehatan aplikasi.

**Hasil:** backend dapat dijalankan secara lokal dan terhubung ke database.

## Tahap 2 — Database dan model

- [ ] Buat model SQLAlchemy.
- [ ] Buat migrasi Alembic.
- [ ] Buat database pengujian.
- [ ] Uji constraint dan relasi.
- [ ] Uji kepemilikan data.
- [ ] Dokumentasikan keputusan yang belum final.

**Hasil:** skema database dapat dibuat ulang melalui migrasi.

## Tahap 3 — Kosakata dan Source Hub

- [ ] CRUD sumber belajar.
- [ ] CRUD kosakata.
- [ ] Kelola arti, bentuk kata, kolokasi, dan contoh.
- [ ] Hubungkan kosakata dengan sumber dan pola tenses.
- [ ] Tambahkan pencarian dan filter dasar.
- [ ] Uji validasi dan kepemilikan data.

**Hasil:** pengguna dapat membangun perpustakaan kosakata kontekstual.

## Tahap 4 — Import dan export

- [ ] Definisikan kontrak CSV.
- [ ] Implementasikan parser CSV.
- [ ] Implementasikan JSON bertingkat.
- [ ] Catat batch impor.
- [ ] Tampilkan laporan baris berhasil/gagal.
- [ ] Implementasikan ekspor.
- [ ] Uji data duplikat dan file tidak valid.

**Hasil:** data dapat dipindahkan masuk dan keluar dengan aman.

## Tahap 5 — SRS

- [ ] Implementasikan fungsi SM-2 sebagai fungsi terpisah.
- [ ] Buat pengujian unit untuk semua rating.
- [ ] Implementasikan antrean ulasan jatuh tempo.
- [ ] Implementasikan target harian fleksibel.
- [ ] Simpan histori ulasan secara append-only.
- [ ] Tambahkan perlindungan idempotensi.
- [ ] Uji transaksi dan pengiriman request berulang.

**Hasil:** pengulangan kosakata berjalan konsisten.

## Tahap 6 — Grammar dan Error Notebook

- [ ] Buat paket latihan dan butir soal.
- [ ] Dukung beberapa jawaban yang diterima.
- [ ] Implementasikan normalisasi jawaban.
- [ ] Tandai soal ambigu.
- [ ] Simpan percobaan jawaban.
- [ ] Simpan kesalahan dan kategorinya.
- [ ] Pastikan latihan grammar tidak mengubah SRS.

**Hasil:** latihan grammar dan catatan kesalahan berjalan secara independen.

## Tahap 7 — Frontend dan dashboard

- [ ] Buat dashboard.
- [ ] Buat halaman daftar dan detail kosakata.
- [ ] Buat antarmuka flashcard.
- [ ] Buat halaman latihan grammar.
- [ ] Buat Error Notebook.
- [ ] Buat halaman sumber belajar.
- [ ] Tambahkan tampilan responsif untuk ponsel dan laptop.

**Hasil:** fitur MVP dapat digunakan melalui antarmuka web.

## Tahap 8 — Analitik

- [ ] Ekspor snapshot data.
- [ ] Buat notebook Pandas.
- [ ] Hitung metrik berdasarkan definisi yang disepakati.
- [ ] Visualisasikan aktivitas dan retensi.
- [ ] Identifikasi kata sulit dan pola kesalahan.
- [ ] Dokumentasikan keterbatasan interpretasi metrik.

**Hasil:** proyek memiliki pipeline analitik yang dapat ditunjukkan sebagai portofolio.

## Tahap 9 — PWA dan deployment

- [ ] Tambahkan Web App Manifest.
- [ ] Tambahkan Service Worker.
- [ ] Tentukan data yang boleh diakses offline.
- [ ] Rancang sinkronisasi dan penanganan konflik.
- [ ] Uji keamanan konfigurasi.
- [ ] Siapkan backup database.
- [ ] Deploy ke hosting yang mendukung stack terpilih.
- [ ] Uji HTTPS dan perilaku aplikasi di perangkat nyata.

**Hasil:** aplikasi dapat diakses melalui deployment dan dipasang sebagai PWA jika dukungan hosting memadai.

## Definisi selesai MVP

MVP dapat dianggap selesai ketika seluruh kriteria penerimaan MVP pada [PRD.md](PRD.md) lulus pengujian, data tersimpan konsisten, dan tidak ada perubahan aturan bisnis atau skema yang belum disetujui.
