"""Suite pengujian khusus Perbaikan Sistem NLP (12 Kategori Harian & Kompatibilitas Repo)."""

import importlib.util
from pathlib import Path
import sys
import time

import joblib
import pandas as pd
import pytest

PERBAIKAN_DIR = Path(__file__).resolve().parents[1]
if str(PERBAIKAN_DIR) not in sys.path:
    sys.path.insert(0, str(PERBAIKAN_DIR))

from app.services.analitik_service import AnalitikService
from app.services.text_utils import bersihkan_teks
from ml_models.train_nlp import DATASET_PATH, MODEL_OUTPUT_PATH, train_and_evaluate


def test_dataset_struktur_dan_keseimbangan():
    df = pd.read_csv(DATASET_PATH)
    assert len(df) >= 1500
    assert df["deskripsi_transaksi"].isna().sum() == 0
    assert df["kategori"].isna().sum() == 0
    assert df["kategori"].nunique() == 12

    # Pastikan 8 kategori asli tetap ada verbatim + 4 kategori harian baru
    expected_classes = {
        "Makanan & Minuman",
        "Transportasi",
        "Tagihan & Utilitas",
        "Belanja Kebutuhan",
        "Hiburan",
        "Pendidikan & Kerja",
        "Kesehatan",
        "Pemasukan",
        "Perawatan Diri & Fashion",
        "Sosial, Keluarga & Donasi",
        "Tabungan & Investasi",
        "Utang, Cicilan & Keuangan",
    }
    assert set(df["kategori"].unique()) == expected_classes

    # Pastikan tiap kelas punya minimal 100 sampel dan variasi input singkat (1-2 kata) serta panjang (4+ kata)
    wc = df["deskripsi_transaksi"].str.split().str.len()
    for kat, grp in df.groupby("kategori"):
        assert len(grp) >= 100, f"Kelas {kat} terlalu sedikit: {len(grp)}"
        wc_k = wc.loc[grp.index]
        assert (wc_k <= 2).sum() >= 20, f"Kelas {kat} kurang sampel singkat (1-2 kata)"
        assert (wc_k >= 4).sum() >= 40, f"Kelas {kat} kurang sampel deskriptif (4+ kata)"


def test_text_utils_normalisasi_harian():
    assert bersihkan_teks("bensin 20k") == "bensin"
    assert bersihkan_teks("parkir 2rb") == "parkir"
    assert bersihkan_teks("bayar kos Rp 950.000") == "bayar kos"
    assert "k24" in bersihkan_teks("k24")
    assert "p3k" in bersihkan_teks("p3k")
    assert "jnt" in bersihkan_teks("kirim paket j&t")
    assert "3kg" in bersihkan_teks("gas 3kg")
    # '500 ml' harus dianggap satuan volume, BUKAN Mobile Legends
    assert "mobile" not in bersihkan_teks("beli susu 500 ml")
    assert "mobile legends" in bersihkan_teks("topup ml 50k")
    assert bersihkan_teks("a") == ""


def test_train_nlp_accuracy_dan_arsitektur_sama(tmp_path):
    temp_model = tmp_path / "nlp_perbaikan_test.joblib"
    summary = train_and_evaluate(dataset_path=DATASET_PATH, output_path=temp_model)
    assert summary["metrics"]["test_accuracy"] >= 0.85
    assert summary["metrics"]["f1_weighted"] >= 0.85
    assert summary["metrics"]["f1_macro"] >= 0.85
    assert summary["metrics"]["cv_accuracy_mean"] >= 0.82
    assert len(summary["classes"]) == 12
    assert temp_model.exists()

    # Pastikan arsitektur pipeline tetap identik: FeatureUnion (word+char) + MultinomialNB/LogisticRegression
    pipe = joblib.load(temp_model)
    assert "tfidf" in pipe.named_steps
    assert "clf" in pipe.named_steps
    assert type(pipe.named_steps["clf"]).__name__ in (
        "LogisticRegression",
        "MultinomialNB",
    )


@pytest.mark.parametrize(
    "deskripsi,expected",
    [
        # Transportasi & BBM (termasuk contoh eksplisit user: bensin)
        ("bensin", "Transportasi"),
        ("isi bensin", "Transportasi"),
        ("bensin 20k", "Transportasi"),
        ("isi bnsin 25k di spbu", "Transportasi"),
        ("pertalite", "Transportasi"),
        ("pertamax", "Transportasi"),
        ("spbu", "Transportasi"),
        ("mrt", "Transportasi"),
        ("indrive", "Transportasi"),
        ("tiket pesawat balik kampung", "Transportasi"),
        ("ganti oli matic di ahass", "Transportasi"),
        ("kirim paket j&t ke jakarta", "Transportasi"),
        ("perpanjang sim a samsat", "Transportasi"),
        # Makanan & Minuman
        ("makan warteg 15k", "Makanan & Minuman"),
        ("jajan mixue 18rb", "Makanan & Minuman"),
        ("beli nasgor pinggir jalan", "Makanan & Minuman"),
        ("pesan grabfood ayam geprek", "Makanan & Minuman"),
        ("ngopi kopken gula aren", "Makanan & Minuman"),
        ("beli aqua galon isi ulang", "Makanan & Minuman"),
        ("makan kfc paket super besar", "Makanan & Minuman"),
        # Tagihan & Utilitas
        ("beli token listrik pln", "Tagihan & Utilitas"),
        ("bayar kosan bulan desember", "Tagihan & Utilitas"),
        ("bayar wifi indihome rumah", "Tagihan & Utilitas"),
        ("isi kuota telkomsel 50rb", "Tagihan & Utilitas"),
        ("bayar bpjs kesehatan bulan ini", "Tagihan & Utilitas"),
        ("perpanjang icloud 50gb", "Tagihan & Utilitas"),
        # Belanja Kebutuhan
        ("bayar londri 5kg", "Belanja Kebutuhan"),
        ("beli gas lpg 3kg di warung", "Belanja Kebutuhan"),
        ("beli odol dan sabun mandi", "Belanja Kebutuhan"),
        ("beli pampers ukuran m", "Belanja Kebutuhan"),
        ("beli whiskas buat kucing", "Belanja Kebutuhan"),
        ("servis ac kamar bocor", "Belanja Kebutuhan"),
        ("ganti tempered glass hp", "Belanja Kebutuhan"),
        # Perawatan Diri & Fashion
        ("cukur rambut di barber 35k", "Perawatan Diri & Fashion"),
        ("beli skinker sunscreen wardah", "Perawatan Diri & Fashion"),
        ("creambath di salon dekat kos", "Perawatan Diri & Fashion"),
        ("beli hijab pashmina", "Perawatan Diri & Fashion"),
        ("beli sepatu sneakers nike baru", "Perawatan Diri & Fashion"),
        # Hiburan
        ("nonton xxi malam minggu", "Hiburan"),
        ("topup diamond mlbb 50k", "Hiburan"),
        ("bayar member gym bulan ini", "Hiburan"),
        ("booking reddoorz buat staycation", "Hiburan"),
        ("beli rokok surya sebungkus", "Hiburan"),
        ("beli game ps5 baru", "Hiburan"),
        # Pendidikan & Kerja
        ("fotocopy makalah dan jilid", "Pendidikan & Kerja"),
        ("bayar ukt semester 5", "Pendidikan & Kerja"),
        ("langganan chatgpt plus 300rb", "Pendidikan & Kerja"),
        ("daftar bimbel persiapan utbk", "Pendidikan & Kerja"),
        ("servis laptop ganti ssd", "Pendidikan & Kerja"),
        # Kesehatan
        ("beli obat di k24", "Kesehatan"),
        ("beli tolak angin masuk angin", "Kesehatan"),
        ("konsultasi dokter halodoc", "Kesehatan"),
        ("periksa ke rsud poli gigi", "Kesehatan"),
        ("beli kotak obat p3k", "Kesehatan"),
        ("buat kacamata minus di optik", "Kesehatan"),
        # Sosial, Keluarga & Donasi
        ("sedekah jumat di masjid", "Sosial, Keluarga & Donasi"),
        ("tf uang bulanan ke mama 500rb", "Sosial, Keluarga & Donasi"),
        ("amplop kondangan teman sma", "Sosial, Keluarga & Donasi"),
        ("beli kado ultah buat sahabat", "Sosial, Keluarga & Donasi"),
        ("donasi banjir lewat kitabisa", "Sosial, Keluarga & Donasi"),
        ("bayar arisan rt bulanan", "Sosial, Keluarga & Donasi"),
        # Tabungan & Investasi
        ("nabung dana darurat 500k", "Tabungan & Investasi"),
        ("topup bibit reksadana pasar uang", "Tabungan & Investasi"),
        ("beli saham bbca di stockbit", "Tabungan & Investasi"),
        ("beli emas antam 1 gram", "Tabungan & Investasi"),
        ("beli bitcoin di pintu", "Tabungan & Investasi"),
        # Utang, Cicilan & Keuangan
        ("bayar spaylater bulan ini 300rb", "Utang, Cicilan & Keuangan"),
        ("bayar hutang ke teman 100k", "Utang, Cicilan & Keuangan"),
        ("bayar cicilan kredivo hp", "Utang, Cicilan & Keuangan"),
        ("tagihan cc mandiri bulan ini", "Utang, Cicilan & Keuangan"),
        ("biaya admin bank bca 15rb", "Utang, Cicilan & Keuangan"),
        ("beli e-materai 10rb buat kontrak", "Utang, Cicilan & Keuangan"),
    ],
)
def test_prediksi_kebutuhan_harian_meluas(deskripsi, expected):
    svc = AnalitikService(model_path=MODEL_OUTPUT_PATH)
    hasil = svc.prediksiKategoriNLP(deskripsi, jenis_transaksi="pengeluaran")
    assert hasil["kategori"] == expected, f"Input '{deskripsi}' -> {hasil}"
    assert hasil["confidence"] >= 0.45
    assert isinstance(hasil.get("top_k"), list)


def test_kompatibilitas_raw_model_github_starter():
    """Memastikan nlp_pipeline.joblib bisa langsung dipakai repo GitHub starter tanpa text_utils."""
    pipe = joblib.load(MODEL_OUTPUT_PATH)
    uji_raw = [
        ("isi bensin pertalite motor", "Transportasi"),
        ("beli nasi padang dan es teh", "Makanan & Minuman"),
        ("bayar token listrik pln kos", "Tagihan & Utilitas"),
        ("beli sabun mandi dan detergen", "Belanja Kebutuhan"),
        ("nonton bioskop akhir pekan", "Hiburan"),
        ("beli buku tulis dan print tugas", "Pendidikan & Kerja"),
        ("beli obat flu di apotek", "Kesehatan"),
        ("terima uang saku bulanan", "Pemasukan"),
        ("potong rambut barbershop", "Perawatan Diri & Fashion"),
        ("sedekah jumat di masjid", "Sosial, Keluarga & Donasi"),
        ("nabung reksadana bibit", "Tabungan & Investasi"),
        ("bayar cicilan spaylater", "Utang, Cicilan & Keuangan"),
    ]
    for teks, exp in uji_raw:
        pred = pipe.predict([teks])[0]
        assert pred == exp, f"Raw predict gagal untuk '{teks}': dapat '{pred}', harap '{exp}'"


def test_adaptasi_personal_per_user_dan_fallback():
    svc = AnalitikService(model_path=MODEL_OUTPUT_PATH)

    # Cold-start teks terlalu singkat
    pendek = svc.prediksiKategoriNLP("a", jenis_transaksi="pengeluaran")
    assert pendek["sumber"] == "fallback"
    assert pendek["is_low_confidence"] is True

    # Dua user berbeda mengkategorikan istilah sama secara berbeda (Lapis 1 personal_user)
    riwayat_a = [
        {"deskripsi": "warkop kopi senja sambil nugas", "jenis_transaksi": "pengeluaran", "kategori": "Pendidikan & Kerja"},
        {"deskripsi": "ngopi warkop kerja kelompok", "jenis_transaksi": "pengeluaran", "kategori": "Pendidikan & Kerja"},
        {"deskripsi": "warkop kopi senja", "jenis_transaksi": "pengeluaran", "kategori": "Pendidikan & Kerja"},
    ]
    riwayat_b = [
        {"deskripsi": "warkop kopi senja nongkrong", "jenis_transaksi": "pengeluaran", "kategori": "Hiburan"},
        {"deskripsi": "ngopi warkop malam minggu", "jenis_transaksi": "pengeluaran", "kategori": "Hiburan"},
        {"deskripsi": "warkop kopi senja", "jenis_transaksi": "pengeluaran", "kategori": "Hiburan"},
    ]
    pred_a = svc.prediksiKategoriNLP("warkop kopi senja", riwayat_user=riwayat_a, jenis_transaksi="pengeluaran")
    pred_b = svc.prediksiKategoriNLP("warkop kopi senja", riwayat_user=riwayat_b, jenis_transaksi="pengeluaran")
    assert pred_a["kategori"] == "Pendidikan & Kerja"
    assert pred_a["sumber"] == "personal_user"
    assert pred_b["kategori"] == "Hiburan"
    assert pred_b["sumber"] == "personal_user"


def test_seed_12_kategori_idempoten_untuk_db_lama(tmp_path):
    """Memastikan upgrade dari DB lama (8 kategori) ke 12 kategori berjalan idempoten tanpa duplikasi."""
    from flask import Flask
    import app.models as perb_models

    app_test = Flask(__name__)
    app_test.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{tmp_path / 'upgrade_test.db'}"
    app_test.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    perb_models.db.init_app(app_test)

    with app_test.app_context():
        perb_models.db.create_all()
        # Simulasikan DB lama yang baru berisi 8 kategori awal saja
        for nama, jenis in perb_models.DEFAULT_SYSTEM_CATEGORIES[:8]:
            perb_models.db.session.add(
                perb_models.Kategori(
                    id_pengguna=None, nama_kategori=nama, jenis_default=jenis
                )
            )
        perb_models.db.session.commit()
        assert perb_models.Kategori.query.filter_by(id_pengguna=None).count() == 8

        # Jalankan ensure_default_seed() dua kali -> harus menjadi tepat 12 kategori unik
        perb_models.ensure_default_seed()
        perb_models.ensure_default_seed()
        bawaan = perb_models.Kategori.query.filter_by(id_pengguna=None).all()
        assert len(bawaan) == 12
        assert len({k.nama_kategori for k in bawaan}) == 12


def test_performa_inferensi_dibawah_2_detik():
    svc = AnalitikService(model_path=MODEL_OUTPUT_PATH)
    start = time.perf_counter()
    for teks in [
        "bensin 20k",
        "makan siang warteg",
        "token pln 100k",
        "laundry 3kg",
        "potong rambut",
        "nonton bioskop",
        "print skripsi",
        "obat apotek k24",
        "sedekah masjid",
        "nabung bibit",
        "cicilan spaylater",
        "gaji bulanan",
    ]:
        svc.prediksiKategoriNLP(teks, jenis_transaksi="pengeluaran")
    elapsed = time.perf_counter() - start
    assert elapsed < 2.0
