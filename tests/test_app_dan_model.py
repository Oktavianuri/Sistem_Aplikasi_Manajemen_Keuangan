"""Unit testing, Integration testing, dan pengujian komponen Data Science (Tahap 6)."""

from datetime import date, timedelta
from pathlib import Path
import sys
import time

import numpy as np
import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import analitik_service, create_app
from app.models import Kategori, LaporanBulanan, Pengguna, TiketKeluhan, Transaksi, db
from app.routes.tiket_laporan import generate_rekap_bulanan
from ml_models.train_nlp import MODEL_OUTPUT_PATH, train_and_evaluate


@pytest.fixture
def app(tmp_path):
    db_file = tmp_path / "test_keuangan.db"
    upload_dir = tmp_path / "uploads"
    test_app = create_app(
        {
            "TESTING": True,
            "ENABLE_SCHEDULER": False,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file}",
            "UPLOAD_FOLDER": str(upload_dir),
            "WTF_CSRF_ENABLED": False,
        }
    )
    yield test_app


@pytest.fixture
def client(app):
    return app.test_client()


def _login(client, identitas: str, password: str = "password123"):
    return client.post(
        "/login",
        data={"identitas": identitas, "password": password},
        follow_redirects=True,
    )


# ------------------------------------------------------------------
# 1. PENGUJIAN KOMPONEN DATA SAINS (NLP, ANOMALI, FORECASTING)
# ------------------------------------------------------------------
def test_nlp_model_accuracy_and_artifact(tmp_path):
    temp_model = tmp_path / "nlp_test.joblib"
    summary = train_and_evaluate(output_path=temp_model)
    assert summary["metrics"]["test_accuracy"] >= 0.80
    assert summary["metrics"]["f1_weighted"] >= 0.80
    assert temp_model.exists()
    assert MODEL_OUTPUT_PATH.exists()


def test_nlp_personal_per_user_adaptation():
    # Cold-start teks terlalu singkat
    pendek = analitik_service.prediksiKategoriNLP("a", jenis_transaksi="pengeluaran")
    assert pendek["sumber"] == "fallback"

    # Dua user berbeda mengkategorikan istilah yang sama secara berbeda
    riwayat_user_a = [
        {"deskripsi": "warkop kopi senja sambil nugas", "jenis_transaksi": "pengeluaran", "kategori": "Pendidikan & Kerja"},
        {"deskripsi": "ngopi warkop kerja kelompok", "jenis_transaksi": "pengeluaran", "kategori": "Pendidikan & Kerja"},
        {"deskripsi": "warkop kopi senja", "jenis_transaksi": "pengeluaran", "kategori": "Pendidikan & Kerja"},
    ]
    riwayat_user_b = [
        {"deskripsi": "warkop kopi senja nongkrong", "jenis_transaksi": "pengeluaran", "kategori": "Hiburan"},
        {"deskripsi": "ngopi warkop malam minggu", "jenis_transaksi": "pengeluaran", "kategori": "Hiburan"},
        {"deskripsi": "warkop kopi senja", "jenis_transaksi": "pengeluaran", "kategori": "Hiburan"},
    ]

    pred_a = analitik_service.prediksiKategoriNLP(
        "warkop kopi senja", riwayat_user=riwayat_user_a, jenis_transaksi="pengeluaran"
    )
    pred_b = analitik_service.prediksiKategoriNLP(
        "warkop kopi senja", riwayat_user=riwayat_user_b, jenis_transaksi="pengeluaran"
    )
    assert pred_a["kategori"] == "Pendidikan & Kerja"
    assert pred_a["sumber"] == "personal_user"
    assert pred_b["kategori"] == "Hiburan"
    assert pred_b["sumber"] == "personal_user"


def test_anomali_cold_start_dan_per_user_kategori():
    # Cold-start (< 5 transaksi) harus mengembalikan False
    riwayat_sedikit = [25000, 26000, 24000, 25000]
    assert analitik_service.deteksiAnomali(riwayat_sedikit, 500000) is False

    # Guard data seragam (IQR == 0): fluktuasi kecil normal, lonjakan besar anomali
    riwayat_seragam = [15000, 15000, 15000, 15000, 15000]
    assert analitik_service.deteksiAnomali(riwayat_seragam, 16000) is False
    assert analitik_service.deteksiAnomali(riwayat_seragam, 120000) is True

    # Kontekstual per user + per kategori (Note Dosen):
    # Tagihan rutin ~950rb tetap normal, sedangkan makan 400rb anomali dibanding histori makan ~25rb
    riwayat_kompleks = [
        {"jenis_transaksi": "pengeluaran", "nominal": 24000, "kategori": "Makanan & Minuman"},
        {"jenis_transaksi": "pengeluaran", "nominal": 26000, "kategori": "Makanan & Minuman"},
        {"jenis_transaksi": "pengeluaran", "nominal": 25000, "kategori": "Makanan & Minuman"},
        {"jenis_transaksi": "pengeluaran", "nominal": 28000, "kategori": "Makanan & Minuman"},
        {"jenis_transaksi": "pengeluaran", "nominal": 23000, "kategori": "Makanan & Minuman"},
        {"jenis_transaksi": "pengeluaran", "nominal": 950000, "kategori": "Tagihan & Utilitas"},
        {"jenis_transaksi": "pengeluaran", "nominal": 940000, "kategori": "Tagihan & Utilitas"},
        {"jenis_transaksi": "pengeluaran", "nominal": 960000, "kategori": "Tagihan & Utilitas"},
        {"jenis_transaksi": "pengeluaran", "nominal": 955000, "kategori": "Tagihan & Utilitas"},
        {"jenis_transaksi": "pengeluaran", "nominal": 945000, "kategori": "Tagihan & Utilitas"},
    ]

    cek_tagihan = analitik_service.evaluasi_anomali_detail(
        riwayat_kompleks, 975000, kategori_konteks="Tagihan & Utilitas"
    )
    assert cek_tagihan["is_anomali"] is False
    assert cek_tagihan["basis"].startswith("per_user_kategori")

    cek_makan = analitik_service.evaluasi_anomali_detail(
        riwayat_kompleks, 400000, kategori_konteks="Makanan & Minuman"
    )
    assert cek_makan["is_anomali"] is True
    assert cek_makan["basis"].startswith("per_user_kategori")


def test_anomali_precision_recall_simulasi():
    riwayat_normal = [22000, 25000, 27000, 24000, 26000, 23000, 25000, 28000]
    uji_kasus = [
        (24000, False),
        (29000, False),
        (21000, False),
        (250000, True),
        (450000, True),
    ]
    tp = fp = fn = 0
    for nilai, label in uji_kasus:
        pred = analitik_service.deteksiAnomali(riwayat_normal, nilai)
        if pred and label:
            tp += 1
        elif pred and not label:
            fp += 1
        elif not pred and label:
            fn += 1

    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    assert precision == 1.0
    assert recall == 1.0


def test_forecasting_cold_start_dan_status_risiko():
    ref = date(2026, 11, 15)

    # 1. Cold-Start (< 3 hari aktif)
    trx_cold = [
        {"tanggal": date(2026, 11, 1), "jenis_transaksi": "pemasukan", "nominal": 3000000},
        {"tanggal": date(2026, 11, 2), "jenis_transaksi": "pengeluaran", "nominal": 50000},
    ]
    res_cold = analitik_service.hitungPrediksiSaldo(trx_cold, tanggal_referensi=ref)
    assert res_cold["status_risiko"] == "Belum Cukup Data"
    assert res_cold["is_cold_start"] is True

    # 2. Status Aman (>= 20% pemasukan)
    trx_aman = [
        {"tanggal": date(2026, 11, 1), "jenis_transaksi": "pemasukan", "nominal": 5000000},
        {"tanggal": date(2026, 11, 2), "jenis_transaksi": "pengeluaran", "nominal": 50000},
        {"tanggal": date(2026, 11, 6), "jenis_transaksi": "pengeluaran", "nominal": 50000},
        {"tanggal": date(2026, 11, 12), "jenis_transaksi": "pengeluaran", "nominal": 50000},
    ]
    res_aman = analitik_service.hitungPrediksiSaldo(trx_aman, tanggal_referensi=ref)
    assert res_aman["status_risiko"] == "Aman"
    assert res_aman["proyeksi_saldo_akhir"] >= 0.20 * 5000000

    # 3. Status Waspada (0% s.d. < 20% pemasukan)
    # Pemasukan 3.000.000, pengeluaran steady ~90.000/hari hingga tgl 15 (total 1.350.000)
    # -> sisa saldo aktual 1.650.000, proyeksi akhir bulan ~300.000 (10% pemasukan => Waspada)
    trx_waspada = [
        {"tanggal": date(2026, 11, 1), "jenis_transaksi": "pemasukan", "nominal": 3000000},
        {"tanggal": date(2026, 11, 5), "jenis_transaksi": "pengeluaran", "nominal": 450000},
        {"tanggal": date(2026, 11, 10), "jenis_transaksi": "pengeluaran", "nominal": 450000},
        {"tanggal": date(2026, 11, 15), "jenis_transaksi": "pengeluaran", "nominal": 450000},
    ]
    res_waspada = analitik_service.hitungPrediksiSaldo(trx_waspada, tanggal_referensi=ref)
    assert res_waspada["status_risiko"] == "Waspada"
    assert 0 <= res_waspada["proyeksi_saldo_akhir"] < 0.20 * 3000000

    # Evaluasi MAE & RMSE pada skenario laju belanja konstan (100rb/hari selama 30 hari dari 4jt -> saldo akhir 1jt)
    trx_mae = [{"tanggal": date(2026, 11, 1), "jenis_transaksi": "pemasukan", "nominal": 4000000}]
    for d in range(1, 16):
        trx_mae.append(
            {"tanggal": date(2026, 11, d), "jenis_transaksi": "pengeluaran", "nominal": 100000}
        )
    res_mae = analitik_service.hitungPrediksiSaldo(trx_mae, tanggal_referensi=ref)
    target_aktual_akhir = 4000000 - (30 * 100000)
    mae = abs(res_mae["proyeksi_saldo_akhir"] - target_aktual_akhir)
    rmse = float(np.sqrt((res_mae["proyeksi_saldo_akhir"] - target_aktual_akhir) ** 2))
    assert mae < 50000
    assert rmse < 50000

    # 4. Status Kritis (proyeksi defisit < 0)
    trx_kritis = [
        {"tanggal": date(2026, 11, 1), "jenis_transaksi": "pemasukan", "nominal": 2000000},
        {"tanggal": date(2026, 11, 3), "jenis_transaksi": "pengeluaran", "nominal": 600000},
        {"tanggal": date(2026, 11, 8), "jenis_transaksi": "pengeluaran", "nominal": 600000},
        {"tanggal": date(2026, 11, 14), "jenis_transaksi": "pengeluaran", "nominal": 600000},
    ]
    res_kritis = analitik_service.hitungPrediksiSaldo(trx_kritis, tanggal_referensi=ref)
    assert res_kritis["status_risiko"] == "Kritis"
    assert res_kritis["proyeksi_saldo_akhir"] < 0


def test_performa_analitik_dibawah_2_detik():
    start = time.perf_counter()
    analitik_service.prediksiKategoriNLP("beli nasi padang lauk ayam siang")
    analitik_service.deteksiAnomali([25000, 26000, 24000, 25000, 27000], 300000)
    analitik_service.hitungPrediksiSaldo(
        [
            {"tanggal": date(2026, 11, 1), "jenis_transaksi": "pemasukan", "nominal": 4000000},
            {"tanggal": date(2026, 11, 2), "jenis_transaksi": "pengeluaran", "nominal": 50000},
            {"tanggal": date(2026, 11, 5), "jenis_transaksi": "pengeluaran", "nominal": 50000},
            {"tanggal": date(2026, 11, 10), "jenis_transaksi": "pengeluaran", "nominal": 50000},
        ],
        tanggal_referensi=date(2026, 11, 15),
    )
    elapsed = time.perf_counter() - start
    assert elapsed < 2.0


# ------------------------------------------------------------------
# 2. PENGUJIAN INTEGRASI WEB, RBAC, ISOLASI DATA & INTEGRITAS DB
# ------------------------------------------------------------------
def test_registrasi_login_hashing_dan_rbac(app, client):
    # Registrasi pengguna baru
    resp_reg = client.post(
        "/register",
        data={
            "username": "user_baru_test",
            "email": "baru@test.local",
            "nama_lengkap": "User Baru",
            "pekerjaan": "Freelancer",
            "password": "rahasia123",
            "konfirmasi_password": "rahasia123",
        },
        follow_redirects=True,
    )
    assert resp_reg.status_code == 200
    with app.app_context():
        u = Pengguna.query.filter_by(username="user_baru_test").first()
        assert u is not None
        assert u.password_hash != "rahasia123"
        assert u.check_password("rahasia123")

    # Login gagal dengan password salah
    resp_fail = client.post(
        "/login", data={"identitas": "user_baru_test", "password": "salah"}
    )
    assert resp_fail.status_code == 401

    # Login user biasa lalu mencoba akses panel admin (harus ditolak / redirect)
    _login(client, "user_baru_test", "rahasia123")
    resp_admin = client.get("/admin/pengguna")
    assert resp_admin.status_code in (302, 403)


def test_crud_transaksi_live_nlp_dan_isolasi_user(app, client):
    _login(client, "daffa_user")

    # Endpoint Live NLP (/api/predict-category)
    resp_api = client.post(
        "/api/predict-category",
        json={"deskripsi": "beli token listrik pln", "jenis_transaksi": "pengeluaran"},
    )
    assert resp_api.status_code == 200
    payload = resp_api.get_json()
    assert payload["kategori"] == "Tagihan & Utilitas"
    assert payload["id_kategori"] is not None

    # Validasi nominal <= 0 wajib ditolak (NFR-06)
    resp_neg = client.post(
        "/transaksi/tambah",
        data={
            "tanggal": "2026-11-10",
            "jenis_transaksi": "pengeluaran",
            "id_kategori": payload["id_kategori"],
            "deskripsi": "nominal tidak valid",
            "nominal": "-5000",
        },
    )
    assert resp_neg.status_code == 400

    # Tambah transaksi valid
    resp_add = client.post(
        "/transaksi/tambah",
        data={
            "tanggal": "2026-11-10",
            "jenis_transaksi": "pengeluaran",
            "id_kategori": payload["id_kategori"],
            "deskripsi": "bayar token listrik pln prabayar",
            "nominal": "100000",
        },
        follow_redirects=True,
    )
    assert resp_add.status_code == 200

    with app.app_context():
        trx_daffa = Transaksi.query.first()
        assert trx_daffa is not None
        trx_id = trx_daffa.id_transaksi

    # Buat user kedua dan pastikan tidak bisa menghapus/mengubah transaksi user pertama (NFR-01)
    client.get("/logout")
    client.post(
        "/register",
        data={
            "username": "user_lain",
            "email": "lain@test.local",
            "nama_lengkap": "User Lain",
            "password": "password123",
            "konfirmasi_password": "password123",
        },
    )
    _login(client, "user_lain", "password123")
    resp_hapus_ilegal = client.post(f"/transaksi/hapus/{trx_id}")
    assert resp_hapus_ilegal.status_code == 404


def test_proteksi_kategori_aktif_dan_referential_integrity(app, client):
    _login(client, "daffa_user")

    # Buat kategori personal
    client.post(
        "/kategori",
        data={"nama_kategori": "Kopi Harian", "jenis_default": "pengeluaran"},
        follow_redirects=True,
    )
    with app.app_context():
        kat = Kategori.query.filter_by(nama_kategori="Kopi Harian").first()
        user = Pengguna.query.filter_by(username="daffa_user").first()
        assert kat is not None
        trx = Transaksi(
            id_pengguna=user.id_pengguna,
            id_kategori=kat.id_kategori,
            jenis_transaksi="pengeluaran",
            nominal=20000,
            tanggal=date(2026, 11, 5),
            deskripsi="kopi harian",
        )
        db.session.add(trx)
        db.session.commit()
        kat_id = kat.id_kategori

    # Hapus kategori yang masih dipakai transaksi harus ditolak (FR-04 / ON DELETE RESTRICT)
    resp_del = client.post(f"/kategori/hapus/{kat_id}", follow_redirects=True)
    assert b"tidak dapat dihapus" in resp_del.data
    with app.app_context():
        assert db.session.get(Kategori, kat_id) is not None

        # Uji ON DELETE SET NULL: buat tiket ditangani CS lalu hapus akun CS -> tiket tetap ada dengan id_penangan NULL
        cs_user = Pengguna.query.filter_by(username="cs_bantuan").first()
        pelapor = Pengguna.query.filter_by(username="daffa_user").first()
        tiket = TiketKeluhan(
            no_tiket="TKT-REF-001",
            id_pembuat=pelapor.id_pengguna,
            id_penangan=cs_user.id_pengguna,
            kategori_kendala="Uji Integritas",
            deskripsi_masalah="Uji SET NULL",
            status="Diproses",
        )
        db.session.add(tiket)
        db.session.commit()

        db.session.delete(cs_user)
        db.session.commit()
        tiket_after = db.session.get(TiketKeluhan, "TKT-REF-001")
        assert tiket_after is not None
        assert tiket_after.id_penangan is None


def test_ticketing_cs_scheduler_dan_ekspor_laporan(app, client):
    # 1. User ajukan tiket keluhan
    _login(client, "daffa_user")
    client.post(
        "/keluhan/buat",
        data={
            "kategori_kendala": "Kendala Teknis Aplikasi",
            "deskripsi_masalah": "Grafik butuh refresh",
        },
        follow_redirects=True,
    )
    with app.app_context():
        tiket = TiketKeluhan.query.first()
        assert tiket is not None
        no_tiket = tiket.no_tiket

    # 2. CS merespons dan mengubah status tiket
    client.get("/logout")
    _login(client, "cs_bantuan")
    resp_cs = client.post(
        f"/cs/tiket/{no_tiket}",
        data={"status": "Selesai", "balasan_cs": "Sudah diperbaiki pada update terbaru."},
        follow_redirects=True,
    )
    assert resp_cs.status_code == 200
    with app.app_context():
        tiket_updated = db.session.get(TiketKeluhan, no_tiket)
        assert tiket_updated.status == "Selesai"
        assert "Sudah diperbaiki" in tiket_updated.balasan_cs

    # 3. Scheduler rekap bulanan (termasuk bulan nihil tanpa transaksi)
    generate_rekap_bulanan(app_instance=app, periode_bulan="2026-01")
    with app.app_context():
        user = Pengguna.query.filter_by(username="daffa_user").first()
        arsip = LaporanBulanan.query.filter_by(
            id_pengguna=user.id_pengguna, periode_bulan="2026-01"
        ).first()
        assert arsip is not None
        assert arsip.total_pemasukan == 0.0
        assert arsip.saldo_akhir == 0.0

    # 4. Ekspor CSV dan PDF
    client.get("/logout")
    _login(client, "daffa_user")
    resp_csv = client.get("/laporan/ekspor/csv?periode=2026-01")
    assert resp_csv.status_code == 200
    assert b"LAPORAN KEUANGAN BULANAN" in resp_csv.data

    resp_pdf = client.get("/laporan/ekspor/pdf?periode=2026-01")
    assert resp_pdf.status_code == 200
    assert resp_pdf.data.startswith(b"%PDF")

    # 4b. Ekspor PDF/CSV untuk bulan yang berisi transaksi (non-nihil)
    with app.app_context():
        user = Pengguna.query.filter_by(username="daffa_user").first()
        kat = Kategori.query.filter(Kategori.id_pengguna.is_(None)).first()
        db.session.add(
            Transaksi(
                id_pengguna=user.id_pengguna,
                id_kategori=kat.id_kategori,
                jenis_transaksi="pengeluaran",
                nominal=45000,
                tanggal=date(2026, 11, 12),
                deskripsi="makan siang di warteg",
            )
        )
        db.session.commit()
    resp_pdf_isi = client.get("/laporan/ekspor/pdf?periode=2026-11")
    assert resp_pdf_isi.status_code == 200
    assert resp_pdf_isi.data.startswith(b"%PDF")

    # 5. Smoke test seluruh halaman utama merender UI White Liquid Glass
    for route in ("/dashboard", "/transaksi", "/kategori", "/laporan", "/keluhan"):
        r = client.get(route)
        assert r.status_code == 200
        assert b"KeuanganPrediktif" in r.data


def test_ubah_transaksi_kategori_dan_panel_admin(app, client):
    _login(client, "daffa_user")

    # Tambah & ubah kategori personal
    client.post("/kategori", data={"nama_kategori": "Hobi Lama", "jenis_default": "pengeluaran"})
    with app.app_context():
        kat = Kategori.query.filter_by(nama_kategori="Hobi Lama").first()
        kat_id = kat.id_kategori

    resp_edit_kat = client.post(
        f"/kategori/ubah/{kat_id}",
        data={"nama_kategori": "Hobi Baru", "jenis_default": "pengeluaran"},
        follow_redirects=True,
    )
    assert resp_edit_kat.status_code == 200
    assert b"Hobi Baru" in resp_edit_kat.data

    # Tambah & ubah transaksi
    client.post(
        "/transaksi/tambah",
        data={
            "tanggal": "2026-11-10",
            "jenis_transaksi": "pengeluaran",
            "id_kategori": kat_id,
            "deskripsi": "beli alat gambar",
            "nominal": "50000",
        },
    )
    with app.app_context():
        trx = Transaksi.query.filter_by(id_kategori=kat_id).first()
        trx_id = trx.id_transaksi

    resp_edit_trx = client.post(
        f"/transaksi/ubah/{trx_id}",
        data={
            "tanggal": "2026-11-11",
            "jenis_transaksi": "pengeluaran",
            "id_kategori": kat_id,
            "deskripsi": "beli alat gambar revisi",
            "nominal": "65000",
        },
        follow_redirects=True,
    )
    assert resp_edit_trx.status_code == 200
    assert b"beli alat gambar revisi" in resp_edit_trx.data

    # Panel Admin: kelola pengguna (tambah, nonaktifkan, & cek blokir login akun nonaktif)
    client.get("/logout")
    _login(client, "admin_sistem")
    resp_admin_page = client.get("/admin/pengguna")
    assert resp_admin_page.status_code == 200

    client.post(
        "/admin/pengguna",
        data={
            "username": "user_nonaktif",
            "email": "nonaktif@test.local",
            "nama_lengkap": "Akun Nonaktif",
            "tipe_pengguna": "user",
            "password": "password123",
        },
    )
    with app.app_context():
        akun = Pengguna.query.filter_by(username="user_nonaktif").first()
        assert akun is not None
        akun_id = akun.id_pengguna

    client.post(
        f"/admin/pengguna/ubah/{akun_id}",
        data={
            "nama_lengkap": "Akun Nonaktif",
            "tipe_pengguna": "user",
            "is_aktif": "0",
        },
    )
    client.get("/logout")
    resp_blocked = client.post(
        "/login", data={"identitas": "user_nonaktif", "password": "password123"}
    )
    assert resp_blocked.status_code == 403
