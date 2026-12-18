# Definisi Metrik dan Formula Analitik Lexora

Dokumen ini mendefinisikan setiap metrik yang ditampilkan pada Dashboard Utama, Halaman Analitik, serta Data Science Pipeline. Sesuai [PRD.md](file:///c:/penting/Tugas/Latihan/Asisten-Inggris/docs/PRD.md#L198) dan keputusan Tahap 0, metrik SRS kosakata dan metrik latihan grammar/error dipisahkan secara ketat, dan tidak ada formula penguasaan atau ambang *leech* yang dikarang tanpa persetujuan.

---

## 1. Metrik Dashboard Utama & Aktivitas

| Nama Metrik | Sumber Tabel & Kolom | Formula / Metode Perhitungan | Periode Waktu | Batasan Interpretasi & Status |
|---|---|---|---|---|
| **Total Kosakata** | `vocabularies(id, user_id)` | `COUNT(id)` milik `user_id` | Seluruh waktu | Mencakup kata `active` dan `archived`. Status: **Final**. |
| **Kosakata Sudah Dipelajari** | `srs_progress(id, user_id)` | `COUNT(id)` milik `user_id` | Seluruh waktu | Menandakan kata yang pernah diulas minimal satu kali (termasuk rating `Again`), bukan bukti penguasaan permanen. Status: **Final**. |
| **Kosakata Baru Tersedia** | `vocabularies`, `srs_progress` | `COUNT(vocabularies.id)` berstatus `active` yang belum memiliki baris `srs_progress` | Saat ini | Menunjukkan stok kata siap dipelajari di luar kuota harian. Status: **Final**. |
| **Ulasan Jatuh Tempo** | `srs_progress(next_review_at)`, `vocabularies(status)` | `COUNT(srs_progress.id)` dengan `status = 'active'` dan `next_review_at <= now_utc` | Saat ini | Tidak dipengaruhi penurunan target harian. Status: **Final**. |
| **Review Selesai Hari Ini** | `review_logs(reviewed_at)` | `COUNT(id)` dengan `reviewed_at` pada rentang `[awal_hari_lokal_utc, akhir_hari_lokal_utc)` sesuai `user_settings.timezone` | Hari lokal pengguna | Menghitung seluruh aksi ulasan hari ini (termasuk penilaian ulang kartu `Again`). Status: **Final**. |
| **Pencapaian Target Kata Baru Hari Ini** | `srs_progress(created_at)`, `daily_goals`, `user_settings` | `COUNT(srs_progress.id)` yang dibuat hari lokal ini dibandingkan terhadap `daily_goals.new_word_goal` (atau `default_daily_new_word_goal`) | Hari lokal pengguna | Hanya menghitung kata yang pertama kali diulas hari ini. Status: **Final**. |

---

## 2. Metrik Kosakata & SRS

| Nama Metrik | Sumber Tabel & Kolom | Formula / Metode Perhitungan | Periode Waktu | Batasan Interpretasi & Status |
|---|---|---|---|---|
| **Total Review** | `review_logs(id, user_id)` | `COUNT(id)` milik `user_id` | Seluruh waktu | Mencerminkan volume ulasan historis (*append-only*). Status: **Final**. |
| **Review Berhasil vs Gagal** | `review_logs(quality, rating)` | Berhasil: `COUNT` dengan `quality >= 3` (`Hard`, `Good`, `Easy`); Gagal: `COUNT` dengan `quality < 3` (`Again`) | Seluruh waktu & harian | Sesuai desain SM-2 Lexora, `Hard = 3` dihitung berhasil dengan kesulitan. Status: **Final**. |
| **Tingkat Keberhasilan Ulasan (Factual Pass Rate)** | `review_logs(quality)` | `(COUNT(quality >= 3) / COUNT(*)) * 100` | Seluruh waktu | Mengukur proporsi keberhasilan pada sesi ulasan aktual; **bukan** model kurva lupa (*forgetting curve*) atau retensi jangka panjang. Status: **Deskriptif (Retensi Jangka Panjang Menunggu Keputusan Tahap 8)**. |
| **Distribusi Interval Pengulangan** | `srs_progress(interval_days)` | Pengelompokan deskriptif kartu aktif: `1 hari`, `2-6 hari`, `7-21 hari`, `>21 hari` | Saat ini | Bersifat deskriptif; **bukan** definisi resmi "kosakata dikuasai". Status: **Deskriptif (Formula Penguasaan Menunggu Keputusan)**. |
| **Perubahan Easiness Factor (EF)** | `review_logs(ef_before, ef_after)`, `srs_progress(easiness_factor)` | Rata-rata delta `AVG(ef_after - ef_before)` dari `review_logs`, serta `AVG`, `MIN`, `MAX` `easiness_factor` kartu aktif | Seluruh waktu | Nilai positif berarti rata-rata ulasan meningkatkan/menjaga EF (`Good`/`Easy`), negatif berarti banyak `Hard`/`Again` (EF dibatasi minimal `1.30`). Status: **Final (Deskriptif)**. |
| **Kandidat Kata Sulit (*Leech Candidates*)** | `review_logs(quality)`, `srs_progress`, `vocabularies` | `COUNT(quality == 0)` per kosakata (`HAVING count > 0`), diurutkan menurun | Seluruh waktu | **Tidak menetapkan ambang batas leech resmi** (mis. 4x atau 8x) sebelum disepakati pada Tahap 8. Status: **Deskriptif (Threshold Leech Menunggu Keputusan Tahap 8)**. |

---

## 3. Metrik Grammar & Error Notebook (Domain Terpisah)

| Nama Metrik | Sumber Tabel & Kolom | Formula / Metode Perhitungan | Periode Waktu | Batasan Interpretasi & Status |
|---|---|---|---|---|
| **Total Percobaan Grammar** | `drill_attempts(id, is_correct)` | `COUNT(id)`, dirinci menjadi `benar` (`is_correct = true`), `salah` (`false`), dan `menunggu self-grade` (`NULL`) | Seluruh waktu & 14 hari | Terpisah penuh dari skor SRS kosakata. Status: **Final**. |
| **Tingkat Keberhasilan Grammar** | `drill_attempts(is_correct)` | `(COUNT(is_correct = true) / COUNT(is_correct IS NOT NULL)) * 100` | Seluruh waktu & harian | Hanya menghitung soal yang sudah memiliki nilai `true`/`false`. Status: **Final**. |
| **Materi / Latihan dengan Kesalahan Terbanyak** | `drill_attempts(is_correct)`, `drill_items`, `drills(title)` | `COUNT(drill_attempts.id)` dengan `is_correct = false` dikelompokkan per `drills.title` | Seluruh waktu | Menunjukkan paket latihan dengan frekuensi jawaban salah tertinggi secara faktual; tidak mencerminkan bobot kesulitan soal. Status: **Final (Deskriptif)**. |
| **Total & Distribusi Error Notebook** | `error_logs(error_category_id)`, `error_categories(name)` | `COUNT(error_logs.id)` total dan per kategori sistem | Seluruh waktu | Hanya mencakup kesalahan yang dikonfirmasi pengguna atau dicatat manual. Status: **Final**. |
| **Perbandingan Kesalahan Antarperiode** | `error_logs(created_at)` | Jumlah catatan pada 7 hari lokal terakhir (`[H-6, H]`) vs 7 hari lokal sebelumnya (`[H-13, H-7]`) | 14 hari lokal | Jika periode pembanding sebelumnya bernilai `0` atau total catatan `< 2`, sistem menandai data **belum memadai** dan tidak membuat klaim membaik/memburuk. Status: **Deskriptif**. |
