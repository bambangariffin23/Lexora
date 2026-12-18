# Database Design
## Asisten Belajar Bahasa Inggris

- Database target: PostgreSQL
- Status: Panduan desain; bukan migrasi final siap produksi

## 1. Konvensi

- Gunakan primary key yang konsisten (misalnya UUID atau BIGINT); pilih satu sebelum migrasi pertama.
- Gunakan `TIMESTAMPTZ` untuk waktu kejadian.
- Gunakan `DATE` hanya untuk tanggal kalender yang memang dihitung berdasarkan zona waktu pengguna.
- Gunakan `JSONB` hanya untuk data fleksibel yang memang memerlukan struktur bertingkat.
- Tambahkan `created_at` dan `updated_at` pada tabel yang memerlukan audit perubahan.
- Nama tabel dan kolom menggunakan `snake_case`.

## 2. Entitas

Skema konseptual dijabarkan di [ERD.md](ERD.md). Daftar tabel baseline:
`users`, `user_settings`, `daily_goals`, `sources`, `tags`, `source_tags`, `meanings`, `vocabularies`, `vocabulary_meanings`, `vocabulary_forms`, `collocations`, `examples`, `tense_patterns`, `vocabulary_tense_patterns`, `srs_progress`, `review_logs`, `drills`, `drill_items`, `drill_attempts`, `error_categories`, `error_logs`, dan `import_batches`.

## 3. Aturan SM-2

### Pemetaan penilaian

| Tombol | Quality |
|---|---:|
| Again | 0 |
| Hard | 3 |
| Good | 4 |
| Easy | 5 |

### Perhitungan EF

Rumus:

`EF_new = EF_old + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))`

Dengan batas minimum EF `1.30`.

### Interval

- Jika `q < 3`: repetition kembali ke 0 dan interval menjadi 1 hari.
- Jika `q >= 3`: repetition bertambah.
- Keberhasilan pertama: interval 1 hari.
- Keberhasilan kedua: interval 6 hari.
- Keberhasilan berikutnya: interval sebelumnya dikalikan EF.

Nilai awal EF, pembulatan interval, perilaku untuk kartu baru, dan aturan tanggal jatuh tempo harus ditetapkan secara konsisten dalam implementasi. Hard bernilai 3 berarti berhasil dengan kesulitan, bukan gagal, sesuai pemetaan di atas.

## 4. Transaksi ulasan

Alur konseptual:

1. Validasi pengguna dan kepemilikan kosakata.
2. Pastikan request belum pernah diproses (idempotensi).
3. Kunci baris status SRS saat diperlukan untuk mencegah race condition.
4. Ambil nilai sebelum perubahan.
5. Hitung hasil SM-2.
6. Perbarui `srs_progress`.
7. Tambahkan satu baris `review_logs`.
8. Simpan hasil idempotensi.
9. Commit transaksi.

Jika salah satu langkah gagal, transaksi harus rollback agar status dan histori tidak berbeda.

## 5. Antrean dan target harian

- Ambil kartu yang `next_review_at` sudah jatuh tempo berdasarkan waktu lokal pengguna.
- Ulasan jatuh tempo diprioritaskan sebelum kata baru.
- `default_daily_new_word_goal` berada pada pengaturan pengguna.
- `daily_goals` menyimpan override per tanggal.
- Menurunkan target hanya memengaruhi penambahan kata baru, bukan menghapus kartu yang tertunda.

## 6. Impor CSV dan JSON

### CSV

Cocok untuk satu baris per entri sederhana. Kolom contoh:

```csv
word,part_of_speech,meaning_en,meaning_id,v1,v2,v3,v_ing,is_stative,collocation,collocation_meaning,example_en,example_id,tense_label,source_title,source_type,source_url,level
go,verb,to move from one place to another,pergi,go,went,gone,going,false,go home,pulang, I go home every day.,Saya pulang setiap hari.,Simple Present,Daily English,article,https://example.com,beginner
write,verb,to form letters or words,menulis,write,wrote,written,writing,false,write a report,menulis laporan,She has written a report.,Dia telah menulis laporan.,Present Perfect,Grammar Notes,note,,beginner
know,verb,to have information,mengetahui,know,knew,known,knowing,true,know the answer,mengetahui jawabannya,I know the answer.,Saya tahu jawabannya.,Simple Present,Daily English,article,https://example.com,beginner
```

URL `example.com` hanya placeholder contoh, bukan rekomendasi sumber.

### JSON

Gunakan JSON untuk satu kata dengan beberapa arti, contoh, kolokasi, atau pola tenses. Bentuk payload final harus ditentukan bersama kontrak API.

### Validasi impor

- Periksa kolom wajib dan tipe data.
- Normalisasi spasi tanpa mengubah makna teks.
- Laporkan baris yang gagal dan alasannya.
- Jangan menggabungkan duplikat secara diam-diam.
- Catat proses di `import_batches`.
- Tentukan apakah impor bersifat atomik per file atau per baris; dokumentasikan sebelum implementasi.

## 7. Retensi dan penghapusan data

Sebelum produksi, tentukan:
- Penghapusan akun.
- Penghapusan atau anonimisasi histori.
- Pengarsipan kosakata.
- Retensi file impor dan laporan kesalahan.
- Ekspor data pengguna.

Jangan menerapkan cascade delete yang dapat menghapus histori penting tanpa keputusan produk yang jelas.

## 8. Migrasi

Gunakan Alembic untuk:
- Membuat migrasi skema.
- Meninjau SQL hasil migrasi.
- Menguji upgrade dan downgrade pada database pengujian.
- Menjaga migrasi tetap berurutan dan dapat direproduksi.

Jangan mengubah database produksi secara manual tanpa migrasi yang tercatat.
