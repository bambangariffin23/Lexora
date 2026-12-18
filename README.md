# Asisten Belajar Bahasa Inggris

Sistem pembelajaran bahasa Inggris pribadi berbasis web/PWA yang membantu pengguna membangun kosakata, memahami penggunaan kata dalam konteks, berlatih tata bahasa dan tenses, serta mempertahankan materi melalui *spaced repetition*.

## Tujuan proyek

- Menyimpan kosakata beserta arti, bentuk kata, kolokasi, contoh kalimat, dan sumber belajar.
- Membantu pengguna mengingat kosakata melalui algoritma SM-2.
- Menyediakan latihan tata bahasa dan tenses secara terpisah dari penilaian SRS kosakata.
- Mencatat kesalahan belajar ke dalam Error Notebook.
- Menyediakan analitik kemajuan belajar sebagai bagian dari portofolio Software Engineering dan Data Science.

## Prinsip utama

1. PRD dan ERD dalam repositori ini menjadi acuan utama implementasi.
2. Jangan menambahkan aturan bisnis atau struktur data yang tidak didukung dokumentasi tanpa peninjauan dan persetujuan.
3. Skor SRS kosakata dan hasil latihan tata bahasa harus dipisahkan.
4. Pengurangan target kosakata harian tidak boleh menghapus atau menghilangkan antrean ulasan yang sudah jatuh tempo.
5. Riwayat ulasan disimpan sebagai histori; jangan mengubah histori lama ketika status SRS diperbarui.

## Dokumentasi

| Dokumen | Isi |
|---|---|
| [PRD.md](docs/PRD.md) | Kebutuhan produk dan kriteria penerimaan |
| [ERD.md](docs/ERD.md) | Entitas, atribut, relasi, dan diagram |
| [DATABASE.md](docs/DATABASE.md) | Rancangan PostgreSQL dan aturan integritas |
| [TECH_STACK.md](docs/TECH_STACK.md) | Teknologi, alat, dan struktur proyek |
| [ROADMAP.md](docs/ROADMAP.md) | Tahapan pengembangan |

## Teknologi yang direncanakan

- Backend: Python + FastAPI
- Database: PostgreSQL
- ORM dan migrasi: SQLAlchemy + Alembic
- Validasi: Pydantic
- Frontend: HTML, CSS, JavaScript, Tailwind CSS
- PWA: Web App Manifest + Service Worker
- Analitik: Pandas, NumPy, Matplotlib, Jupyter
- Pengujian: pytest
- Version control: Git

Detail dan alternatif teknologi tercantum di [TECH_STACK.md](docs/TECH_STACK.md).

## Struktur repositori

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
│   ├── PRD.md
│   ├── ERD.md
│   ├── DATABASE.md
│   ├── TECH_STACK.md
│   └── ROADMAP.md
├── .env.example
├── .gitignore
└── README.md
```

## Status dokumen

Dokumen ini merupakan baseline rancangan. Sebelum implementasi database produksi, lakukan peninjauan skema, batasan kepemilikan data, kebijakan penghapusan akun, zona waktu, dan perilaku offline. Catat setiap perubahan yang disetujui di dokumentasi.
