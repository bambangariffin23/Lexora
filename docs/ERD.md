# Entity Relationship Diagram (ERD)
## Asisten Belajar Bahasa Inggris

- Versi: 1.0
- Status: Baseline rancangan

## 1. Prinsip pemodelan

- Pisahkan kosakata dari arti, bentuk kata, kolokasi, dan contoh.
- Pisahkan status SRS terkini dari histori ulasan.
- Pisahkan latihan grammar dari penilaian SRS kosakata.
- Simpan target harian per tanggal secara terpisah dari pengaturan bawaan.
- Simpan sumber belajar agar materi dapat ditelusuri kembali.

## 2. Daftar entitas

| Entitas | Fungsi |
|---|---|
| `users` | Identitas akun |
| `user_settings` | Preferensi pengguna, termasuk zona waktu dan target bawaan |
| `daily_goals` | Target khusus per tanggal |
| `sources` | Sumber belajar |
| `tags` | Label pengelompokan |
| `source_tags` | Relasi banyak-ke-banyak sumber dan tag |
| `meanings` | Arti atau definisi |
| `vocabularies` | Entri kosakata utama |
| `vocabulary_meanings` | Relasi kosakata dengan arti |
| `vocabulary_forms` | Bentuk kata seperti V1/V2/V3/V-ing |
| `collocations` | Kolokasi dan penjelasannya |
| `examples` | Contoh kalimat dan terjemahan |
| `tense_patterns` | Pola atau label grammar/tenses |
| `vocabulary_tense_patterns` | Relasi kosakata dengan pola tenses |
| `srs_progress` | Status SRS terkini per kosakata |
| `review_logs` | Histori setiap ulasan |
| `drills` | Paket/kelompok latihan |
| `drill_items` | Butir soal latihan |
| `drill_attempts` | Jawaban dan hasil percobaan |
| `error_categories` | Kategori kesalahan |
| `error_logs` | Catatan kesalahan |
| `import_batches` | Riwayat proses impor |

## 3. Diagram relasi

```mermaid
erDiagram
    USERS ||--o| USER_SETTINGS : has
    USERS ||--o{ DAILY_GOALS : sets
    USERS ||--o{ SOURCES : owns
    USERS ||--o{ VOCABULARIES : owns
    USERS ||--o{ SRS_PROGRESS : tracks
    USERS ||--o{ DRILLS : creates
    USERS ||--o{ DRILL_ATTEMPTS : submits
    USERS ||--o{ ERROR_LOGS : records
    USERS ||--o{ IMPORT_BATCHES : imports

    SOURCES ||--o{ SOURCE_TAGS : tagged
    TAGS ||--o{ SOURCE_TAGS : labels
    SOURCES ||--o{ EXAMPLES : supports

    VOCABULARIES ||--o{ VOCABULARY_MEANINGS : has
    MEANINGS ||--o{ VOCABULARY_MEANINGS : describes
    VOCABULARIES ||--o{ VOCABULARY_FORMS : has
    VOCABULARIES ||--o{ COLLOCATIONS : uses
    VOCABULARIES ||--o{ EXAMPLES : illustrated_by
    VOCABULARIES ||--o{ VOCABULARY_TENSE_PATTERNS : linked
    TENSE_PATTERNS ||--o{ VOCABULARY_TENSE_PATTERNS : classifies

    VOCABULARIES ||--o| SRS_PROGRESS : has
    SRS_PROGRESS ||--o{ REVIEW_LOGS : records

    DRILLS ||--o{ DRILL_ITEMS : contains
    DRILL_ITEMS ||--o{ DRILL_ATTEMPTS : receives
    ERROR_CATEGORIES ||--o{ ERROR_LOGS : classifies
    DRILL_ATTEMPTS ||--o{ ERROR_LOGS : may_generate
```

## 4. Relasi dan kardinalitas

- Satu pengguna memiliki satu pengaturan utama.
- Satu pengguna dapat memiliki banyak target harian.
- Satu pengguna dapat memiliki banyak sumber dan kosakata.
- Satu kosakata dapat memiliki banyak arti; satu arti dapat digunakan oleh beberapa kosakata melalui tabel penghubung.
- Satu kosakata dapat memiliki banyak bentuk, kolokasi, dan contoh.
- Satu kosakata dapat memiliki satu status SRS aktif.
- Satu status SRS dapat memiliki banyak histori ulasan.
- Satu latihan memiliki banyak butir soal.
- Satu butir soal dapat memiliki banyak percobaan jawaban.
- Satu percobaan dapat menghasilkan nol atau lebih catatan kesalahan, sesuai desain pencatatan.
- Satu kategori kesalahan dapat digunakan oleh banyak catatan kesalahan.

## 5. Atribut inti yang disarankan

Atribut berikut merupakan rancangan tingkat konseptual. Tipe data, nullability, indeks, dan constraint final harus ditetapkan di migrasi setelah ditinjau.

### `users`
- `id`
- `email`
- `password_hash`
- `created_at`
- `updated_at`

### `user_settings`
- `id`
- `user_id`
- `timezone`
- `default_daily_new_word_goal`
- `created_at`
- `updated_at`

### `daily_goals`
- `id`
- `user_id`
- `goal_date`
- `new_word_goal`
- `created_at`
- `updated_at`

### `sources`
- `id`
- `user_id`
- `title`
- `source_type`
- `url`
- `notes`
- `created_at`
- `updated_at`

### `tags`
- `id`
- `user_id`
- `name`

### `source_tags`
- `source_id`
- `tag_id`

### `meanings`
- `id`
- `meaning_en`
- `meaning_id`
- `created_at`

### `vocabularies`
- `id`
- `user_id`
- `word`
- `part_of_speech`
- `is_stative`
- `status` (misalnya aktif/arsip, nilai final ditentukan saat implementasi)
- `created_at`
- `updated_at`

### `vocabulary_meanings`
- `vocabulary_id`
- `meaning_id`
- `display_order`

### `vocabulary_forms`
- `id`
- `vocabulary_id`
- `form_type` (misalnya V1, V2, V3, V_ING)
- `form_value`

### `collocations`
- `id`
- `vocabulary_id`
- `phrase`
- `meaning`
- `notes`

### `examples`
- `id`
- `vocabulary_id`
- `source_id` (opsional)
- `example_en`
- `example_id`
- `notes`

### `tense_patterns`
- `id`
- `name`
- `description`
- `pattern`

### `vocabulary_tense_patterns`
- `vocabulary_id`
- `tense_pattern_id`

### `srs_progress`
- `id`
- `user_id`
- `vocabulary_id`
- `repetition`
- `easiness_factor`
- `interval_days`
- `next_review_at`
- `last_reviewed_at`
- `created_at`
- `updated_at`

### `review_logs`
- `id`
- `user_id`
- `srs_progress_id`
- `rating`
- `quality`
- `response_time_ms`
- `reviewed_at`
- `interval_before`
- `interval_after`
- `ef_before`
- `ef_after`

### `drills`
- `id`
- `user_id`
- `title`
- `description`
- `created_at`
- `updated_at`

### `drill_items`
- `id`
- `drill_id`
- `prompt`
- `question_type`
- `accepted_answers` (format JSON atau tabel terpisah harus diputuskan)
- `explanation`
- `ambiguity_flag`

### `drill_attempts`
- `id`
- `user_id`
- `drill_item_id`
- `submitted_answer`
- `is_correct`
- `feedback`
- `attempted_at`

### `error_categories`
- `id`
- `name`
- `description`

### `error_logs`
- `id`
- `user_id`
- `drill_attempt_id` (opsional)
- `error_category_id`
- `incorrect_answer`
- `corrected_answer`
- `notes`
- `created_at`

### `import_batches`
- `id`
- `user_id`
- `file_name`
- `file_type`
- `status`
- `total_rows`
- `success_rows`
- `failed_rows`
- `error_report`
- `created_at`
- `completed_at`

## 6. Constraint dan indeks yang perlu ditinjau

- `users.email` unik.
- `user_settings.user_id` unik.
- `daily_goals(user_id, goal_date)` unik.
- `srs_progress(user_id, vocabulary_id)` unik.
- `source_tags(source_id, tag_id)` unik.
- `vocabulary_tense_patterns(vocabulary_id, tense_pattern_id)` unik.
- `vocabulary_meanings(vocabulary_id, meaning_id)` unik.
- `vocabulary_forms(vocabulary_id, form_type)` dapat unik jika satu bentuk per jenis memang menjadi aturan; jika perlu variasi bentuk, jangan terapkan constraint tersebut.
- Indeks pada kolom pencarian kosakata dan tanggal ulasan.
- Indeks pada foreign key yang sering dipakai untuk join.
- Validasi nilai rating, EF, interval, dan response time.

## 7. Catatan integritas penting

1. **Kepemilikan data:** foreign key biasa belum tentu menjamin bahwa `user_id` pada dua tabel terkait adalah pemilik yang sama. Backend harus memvalidasi kepemilikan; constraint komposit dapat dipertimbangkan setelah desain final.
2. **Histori:** `review_logs` sebaiknya append-only pada operasi normal.
3. **Penghapusan:** kebijakan penghapusan akun dan relasi histori perlu ditetapkan sebelum memilih `CASCADE`, `RESTRICT`, atau anonimisasi.
4. **Zona waktu:** simpan timestamp dengan strategi yang konsisten, dan hitung tanggal belajar berdasarkan zona waktu pengguna.
5. **Transaksi:** update `srs_progress` dan insert `review_logs` harus berada dalam satu transaksi.
6. **Duplikasi request:** endpoint penilaian perlu perlindungan idempotensi agar pengiriman ulang tidak membuat histori ganda.
7. **Grammar vs SRS:** tabel `drill_attempts` dan `error_logs` tidak boleh memutasi `srs_progress`.
8. **Jawaban diterima:** format `accepted_answers` perlu mendukung beberapa jawaban dan normalisasi; soal ambigu harus dapat ditandai.

## 8. Hal yang belum final

- Kebijakan penghapusan akun dan histori.
- Apakah arti (`meanings`) bersifat global atau selalu dimiliki pengguna.
- Apakah `accepted_answers` disimpan sebagai JSONB atau tabel anak.
- Aturan unik bentuk kata.
- Definisi status kosakata dan pengarsipan.
- Apakah satu kosakata dapat mempunyai lebih dari satu status SRS (rancangan saat ini: satu status aktif per pengguna-kosakata).
- Strategi sinkronisasi offline.
