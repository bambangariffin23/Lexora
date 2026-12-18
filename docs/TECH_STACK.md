# Technology Stack dan Peralatan
## Asisten Belajar Bahasa Inggris

## 1. Rekomendasi utama

| Area | Teknologi | Kegunaan |
|---|---|---|
| Editor | Visual Studio Code | Menulis dan mengelola kode |
| Bahasa backend | Python | Logika aplikasi dan analitik |
| API | FastAPI | REST API |
| Database | PostgreSQL | Penyimpanan data utama |
| ORM | SQLAlchemy | Akses database |
| Migrasi | Alembic | Perubahan skema database |
| Validasi | Pydantic | Validasi request dan response |
| Database GUI | DBeaver | Melihat dan mengelola database |
| Frontend | HTML, CSS, JavaScript | Antarmuka web |
| CSS | Tailwind CSS | Styling responsif |
| PWA | Manifest + Service Worker | Instalasi dan dukungan offline bertahap |
| Analitik | Pandas, NumPy, Matplotlib | Pengolahan dan visualisasi data |
| Notebook | JupyterLab | Eksperimen analitik |
| Testing | pytest | Pengujian otomatis |
| Version control | Git + GitHub | Riwayat kode dan portofolio |
| API testing | FastAPI Swagger UI / Postman | Menguji endpoint |

## 2. Mengapa stack ini

- Python dapat digunakan untuk backend dan analitik sehingga mengurangi perpindahan bahasa.
- FastAPI menyediakan dokumentasi API interaktif.
- PostgreSQL mendukung relasi dan transaksi yang dibutuhkan SRS.
- Frontend HTML/JS ringan untuk tahap awal dan cocok dikembangkan menjadi PWA.
- Pandas dan Jupyter mendukung eksplorasi data untuk portofolio Data Science.

## 3. Versi Python

Gunakan versi Python stabil yang kompatibel dengan dependensi FastAPI, SQLAlchemy, driver PostgreSQL, dan library analitik. Sebelum memilih versi final, periksa dukungan paket yang digunakan. Jika lingkungan lokal sudah memiliki Python 3.14, jangan langsung menghapusnya; buat lingkungan virtual dan uji kompatibilitas paket. Python 3.12 atau 3.13 dapat dipilih jika ada dependensi yang belum mendukung 3.14.

## 4. Paket backend awal

Daftar awal, versi final dikunci setelah pengujian:

```text
fastapi
uvicorn[standard]
sqlalchemy
alembic
psycopg[binary]
pydantic-settings
python-multipart
pytest
httpx
```

Paket tambahan seperti autentikasi, hashing kata sandi, CORS, dan logging dipilih ketika rancangan keamanan API disepakati.

## 5. Peralatan yang perlu dipasang

1. VS Code.
2. Python.
3. PostgreSQL.
4. DBeaver (opsional tetapi disarankan).
5. Git.
6. Browser modern.
7. JupyterLab (dapat dipasang setelah data mulai tersedia).

Docker tidak wajib untuk MVP. Jalankan layanan lokal secara langsung terlebih dahulu agar penggunaan sumber daya laptop tetap ringan.

## 6. Struktur proyek

```text
english-learning-system/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── repositories/
│   │   ├── schemas/
│   │   ├── services/
│   │   │   ├── srs_engine.py
│   │   │   ├── grammar_engine.py
│   │   │   └── error_engine.py
│   │   └── main.py
│   ├── migrations/
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   ├── assets/
│   ├── css/
│   ├── js/
│   ├── index.html
│   ├── manifest.json
│   └── service-worker.js
├── data/
│   ├── imports/
│   └── exports/
├── analytics/
│   ├── notebooks/
│   ├── scripts/
│   └── reports/
├── docs/
├── .env.example
├── .gitignore
└── README.md
```

## 7. Konfigurasi lingkungan

Simpan rahasia dan konfigurasi lokal di `.env`, bukan di Git. Sediakan `.env.example` berisi nama variabel dan contoh nilai palsu.

Contoh nama variabel:
```env
APP_ENV=development
DATABASE_URL=postgresql+psycopg://username:password@localhost:5432/english_learning
SECRET_KEY=replace-this-with-a-long-random-secret
```

Jangan pernah mengunggah `.env`, kata sandi database, token, atau secret ke repositori publik.

## 8. Opsi deployment

- Jika hosting mendukung aplikasi ASGI/Python, FastAPI dapat digunakan.
- Jika hanya mendukung PHP pada shared hosting, evaluasi backend alternatif sebelum implementasi; jangan menganggap FastAPI dapat berjalan pada semua shared hosting.
- Database dan penyimpanan file harus dipilih berdasarkan dukungan hosting, backup, keamanan, dan batas penggunaan.
- PWA membutuhkan HTTPS pada deployment normal agar Service Worker dapat berjalan.

Keputusan deployment dibuat setelah memeriksa layanan hosting yang benar-benar akan digunakan.
