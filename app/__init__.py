import os
import tempfile
from datetime import date, timedelta
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, current_user
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

db = SQLAlchemy()
login_manager = LoginManager()


def _seed_demo_if_empty(models) -> None:
    """Inisialisasi akun & transaksi demo otomatis saat DB kosong (mis. cold-start Vercel)."""
    if models.Pengguna.query.count() > 0:
        return

    hida = models.Pengguna(
        username="hida",
        email="hida@example.com",
        password_hash=generate_password_hash("password123"),
        nama_lengkap="Ulum Hidayah Suryani",
        pekerjaan="Mahasiswa / Analis Data",
        tipe_pengguna="user",
    )
    admin = models.Pengguna(
        username="admin",
        email="admin@example.com",
        password_hash=generate_password_hash("password123"),
        nama_lengkap="Administrator Sistem",
        pekerjaan="System Administrator",
        tipe_pengguna="admin",
        level_akses="Super Admin",
    )
    cs = models.Pengguna(
        username="cs",
        email="cs@example.com",
        password_hash=generate_password_hash("password123"),
        nama_lengkap="Petugas Layanan CS",
        pekerjaan="Customer Service",
        tipe_pengguna="cs",
        level_akses="CS Support",
    )
    db.session.add_all([hida, admin, cs])
    db.session.flush()

    kategori_map = {
        k.nama_kategori: k.id_kategori
        for k in models.Kategori.query.filter(models.Kategori.id_pengguna.is_(None)).all()
    }
    today = date.today()
    awal_bulan = today.replace(day=1)
    sample_trx = [
        (0, "pemasukan", "Pemasukan", 4500000, "gaji bulanan karyawan kantor masuk", False),
        (0, "pengeluaran", "Tagihan & Utilitas", 950000, "bayar sewa kamar kos bulanan", False),
        (1, "pengeluaran", "Makanan & Minuman", 25000, "makan siang di warteg bahari", False),
        (1, "pengeluaran", "Transportasi", 25000, "isi bensin pertalite spbu motor", False),
        (2, "pengeluaran", "Tabungan & Investasi", 400000, "nabung dana darurat di bibit", False),
        (3, "pengeluaran", "Makanan & Minuman", 28000, "beli nasi padang lauk rendang siang", False),
        (4, "pengeluaran", "Tagihan & Utilitas", 145000, "bayar token listrik pln prabayar", False),
        (5, "pengeluaran", "Belanja Kebutuhan", 185000, "belanja bulanan indomaret sabun deterjen", False),
        (6, "pengeluaran", "Makanan & Minuman", 420000, "traktir makan malam kafe bersama teman", True),
        (7, "pengeluaran", "Hiburan", 520000, "belanja impulsif tiket konser akhir pekan", True),
    ]
    for offset, jenis, kat_nama, nominal, desk, is_anomali in sample_trx:
        kat_id = kategori_map.get(kat_nama)
        if not kat_id:
            continue
        tgl = min(awal_bulan + timedelta(days=offset), today)
        db.session.add(
            models.Transaksi(
                id_pengguna=hida.id_pengguna,
                id_kategori=kat_id,
                jenis_transaksi=jenis,
                nominal=nominal,
                tanggal=tgl,
                deskripsi=desk,
                kategori_prediksi=kat_nama,
                is_anomali=is_anomali,
            )
        )

    db.session.add(
        models.TiketKeluhan(
            no_tiket="TKT-DEMO-001",
            id_pembuat=hida.id_pengguna,
            kategori_kendala="Pertanyaan Prediksi Kategori",
            deskripsi_masalah="Deskripsi warung lokal sempat terbaca kategori umum sebelum koreksi manual.",
            status="Menunggu Respons",
        )
    )
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()


def create_app(test_config=None):
    app = Flask(__name__)
    base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    is_vercel = bool(os.environ.get("VERCEL"))

    database_uri = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if database_uri:
        if database_uri.startswith("postgres://"):
            database_uri = database_uri.replace("postgres://", "postgresql://", 1)
    elif is_vercel:
        db_path = os.path.join(tempfile.gettempdir(), "keuangan_prediktif.db")
        database_uri = f"sqlite:///{db_path}"
    else:
        database_uri = f"sqlite:///{os.path.join(base_path, 'keuangan_prediktif.db')}"

    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-kelompok5")
    app.config["SQLALCHEMY_DATABASE_URI"] = database_uri
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    if database_uri.startswith("postgresql://"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "pool_pre_ping": True,
            "pool_recycle": 300,
        }

    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth_kategori.login"

    from app import models  # noqa: F401

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(models.Pengguna, user_id)

    @app.context_processor
    def inject_notifikasi_tiket():
        jumlah_menunggu = 0
        if current_user.is_authenticated and current_user.tipe_pengguna in ("admin", "cs"):
            jumlah_menunggu = models.TiketKeluhan.query.filter_by(
                status="Menunggu Respons"
            ).count()
        return {"jumlah_tiket_baru": jumlah_menunggu}

    from app.routes.auth_kategori import auth_kategori_bp
    from app.routes.transaksi import transaksi_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.tiket_laporan import tiket_laporan_bp

    app.register_blueprint(auth_kategori_bp)
    app.register_blueprint(transaksi_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(tiket_laporan_bp)

    with app.app_context():
        db.create_all()
        if not app.config.get("TESTING"):
            models.ensure_default_seed()
            if is_vercel:
                _seed_demo_if_empty(models)

    return app