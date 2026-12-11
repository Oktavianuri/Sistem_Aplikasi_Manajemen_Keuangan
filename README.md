# Sistem Manajemen Keuangan Berbasis Analitik Prediktif (`KeuanganPrediktif`)

Aplikasi web manajemen keuangan pribadi berbasis **Python + Flask + SQLite** yang mengintegrasikan tiga komponen Data Science langsung di *backend*:
1. **Auto-Kategorisasi Transaksi (NLP):** `TfidfVectorizer` (word + char n-gram) & `LogisticRegression` (`ml_models/nlp_pipeline.joblib`) + adaptasi memori historis per-user.
2. **Deteksi Anomali Pengeluaran (*Overspending Detector*):** Evaluasi statistik berbasis IQR & guardrail MAD/median yang terisolasi **per pengguna dan kontekstual per kategori hasil NLP** (dengan batas *cold-start* minimal 5 transaksi).
3. **Prediksi Sisa Saldo & Status Risiko (*Forecasting + Alert*):** Proyeksi *weighted daily burn rate* + regresi linear saldo akhir bulan (`Aman`, `Waspada`, `Kritis`, dan `Belum Cukup Data` jika `< 3` hari transaksi aktif).

## Struktur Proyek
- `app/__init__.py` — Inisialisasi Flask, SQLAlchemy (`PRAGMA foreign_keys=ON`), Flask-Login, dan APScheduler.
- `app/models.py` — 5 tabel fisik relasional (`pengguna`, `kategori`, `transaksi`, `tiket_keluhan`, `laporan_bulanan`).
- `app/services/analitik_service.py` — Service layer terpisah untuk NLP, Deteksi Anomali, dan Forecasting.
- `app/routes/` — `auth_kategori.py` (FR-01, FR-04, FR-09), `transaksi.py` (FR-02, FR-03, FR-05), `dashboard.py` (FR-05, FR-06), `tiket_laporan.py` (FR-07, FR-08, FR-10).
- `app/templates/` & `app/static/` — Antarmuka responsif *White-Dominant Liquid Glass* + Chart.js + Lenis + GSAP ScrollTrigger/SplitText + Motion.
- `data/dataset_transaksi_nlp.csv` — 480 baris deskripsi transaksi bahasa Indonesia (8 kelas baku).
- `ml_models/train_nlp.py` — Skrip training & evaluasi offline (menghasilkan `ml_models/nlp_pipeline.joblib`).
- `data/seed_dummy.py` — Generator simulasi transaksi multi-bulan & outlier terkontrol.
- `tests/test_app_dan_model.py` — Unit test, integration test, dan evaluasi komponen Data Science (`pytest`).

## Cara Menjalankan
1. Instal dependensi:
   ```bash
   pip install -r requirements.txt
   ```
2. Latih model NLP (jika ingin melatih ulang `.joblib`):
   ```bash
   python ml_models/train_nlp.py
   ```
3. Isi data simulasi demo (opsional):
   ```bash
   python data/seed_dummy.py
   ```
4. Jalankan server lokal:
   ```bash
   python run.py
   ```
   Buka `http://127.0.0.1:5000`. Akun demo tersedia (password `password123`):
   - User: `daffa_user`
   - Customer Service: `cs_bantuan`
   - System Administrator: `admin_sistem`

5. Jalankan pengujian otomatis:
   ```bash
   pytest -v --cov=app
   ```
