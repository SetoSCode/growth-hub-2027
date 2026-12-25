# Growth Hub 2027 — Living Portfolio & Personal Command Center

**Growth Hub 2027** adalah aplikasi web *hybrid* (publik–privat) yang dirancang untuk menggabungkan **etalase portofolio publik** dengan **pusat kendali produktivitas pribadi** (pelacakan kebiasaan harian, manajemen keuangan, pengelolaan konten, dan radar peluang karier/beasiswa).

Proyek ini dibangun dengan pendekatan **Security by Design** dan arsitektur **Dual-View** (satu basis data relasional yang memisahkan secara ketat data publik dan data privat di level *query*).

---

## Fitur Utama

### 1. Antarmuka Publik (*Editorial Bento UI*)
- **Beranda (`/`):** Menampilkan profil dinamis, daftar fokus skill, ringkasan statistik produktivitas, serta *activity heatmap* otomatis dari log harian tanpa membocorkan teks refleksi pribadi.
- **Portofolio & Panggung (`/portfolio`):** Menampilkan proyek IT, pengalaman *speaking/MC*, dan penghargaan lengkap dengan filter kategori.
- **Papan Peluang (`/opportunities`):** Membagikan informasi beasiswa, magang IT, dan lomba yang ditandai publik lengkap dengan hitung mundur *deadline*.
- **Etalase Social (`/social`):** Kurasi unggahan terpilih dari LinkedIn, GitHub, Instagram, dan platform lain.

### 2. Panel Privat (Terkunci Autentikasi)
- **Daily Check-in (`/admin`):** Pencatatan aktivitas harian & refleksi privat yang langsung memperbarui visualisasi *heatmap* publik.
- **Dompet & Keuangan (`/admin/finance`):** Pencatatan pemasukan dan pengeluaran bulanan beserta perhitungan saldo otomatis.
- **Content Management (`/admin/content`):** CRUD penuh untuk profil, fokus skill, portofolio (*toggle* status *In Progress* ↔ *Selesai*), dan etalase sosial.
- **Opportunity Radar (`/admin/opportunities`):**
  - Pelacakan *pipeline* lamaran privat (*Baru Dipantau → Disimpan → Daftar → Wawancara → Diterima/Belum Lolos*).
  - **Rule-Based Recommender:** Menghitung skor prioritas otomatis berdasarkan urgensi *deadline* dan persentase kecocokan kata kunci syarat terhadap daftar skill serta portofolio pengguna.
  - Saklar kontrol visibilitas **Publik ↔ Privat** per item.

---

## Arsitektur & Praktik Keamanan

- **Autentikasi & Otorisasi:** Hashing password menggunakan `werkzeug.security` dan proteksi seluruh route privat dengan decorator `@login_required`.
- **Proteksi CSRF:** Validasi token global pada seluruh permintaan `POST` menggunakan `Flask-WTF` (`CSRFProtect`) dengan custom error handler.
- **Proteksi SQL Injection:** Seluruh interaksi database menggunakan *parameterized queries* (`%s`).
- **Least-Privilege Query (Dual-View):** Route publik (`/opportunities`, `/`) hanya mengambil kolom publik di level SQL sehingga catatan pribadi, status lamaran, dan skor internal tidak pernah dikirim ke *template* publik.
- **Validasi & Normalisasi Input:** Validasi *whitelist* untuk kategori/status serta normalisasi URL (`urllib.parse`) untuk mencegah tautan rusak dan injeksi skema berbahaya (`javascript:`).
- **Secret Management & Cookie Hardening:** Kredensial database dan `SECRET_KEY` disimpan di `.env` (`python-dotenv`), disertai konfigurasi cookie `HttpOnly`, `SameSite=Lax`, dan `Secure` untuk mode produksi.

---

## Tech Stack

- **Backend:** Python 3, Flask, Flask-WTF, python-dotenv
- **Database:** MySQL (7 tabel relasional: `users`, `skills`, `daily_logs`, `portfolios`, `social_posts`, `finances`, `opportunities`)
- **Frontend:** HTML5, Jinja2 Templates, Tailwind CSS, Vanilla JavaScript

---

## Struktur Proyek

```text
growth-hub-2027/
├── app.py                 # Route utama, autentikasi, CRUD, & mesin rekomendasi
├── db.py                  # Koneksi MySQL berbasis environment variables
├── create_admin.py        # Skrip inisialisasi akun admin (password ter-hash)
├── schema.sql             # Struktur 7 tabel MySQL (tanpa data pribadi)
├── requirements.txt       # Daftar dependensi Python
├── .env.example           # Templat konfigurasi environment
├── .gitignore             # Pengecualian file rahasia & cache
└── templates/             # Template Jinja2 (Publik, Admin, Login, 404, 500)