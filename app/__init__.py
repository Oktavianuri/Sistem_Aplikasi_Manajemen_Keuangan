"""Inisialisasi aplikasi Flask, SQLAlchemy, Flask-Login, APScheduler, dan AnalitikService."""

from pathlib import Path
import os
import tempfile

from apscheduler.schedulers.background import BackgroundScheduler
from flask import Flask
from flask_login import LoginManager
from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.models import Pengguna, db, ensure_default_seed
from app.services.analitik_service import AnalitikService

login_manager = LoginManager()
analitik_service = AnalitikService()
scheduler = BackgroundScheduler(daemon=True)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    """Mengaktifkan PRAGMA foreign_keys=ON pada SQLite agar ON DELETE CASCADE/RESTRICT/SET NULL bekerja."""
    if type(dbapi_connection).__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


@login_manager.user_loader
def load_user(user_id: str):
    return db.session.get(Pengguna, user_id)


def create_app(test_config: dict | None = None) -> Flask:
    """Application factory untuk backend KeuanganPrediktif."""
    root_dir = Path(__file__).resolve().parents[1]
    is_vercel = bool(os.environ.get("VERCEL"))
    if is_vercel:
        tmp_root = Path(tempfile.gettempdir())
        instance_dir = tmp_root / "keuangan_instance"
        upload_dir = tmp_root / "keuangan_uploads"
    else:
        instance_dir = root_dir / "instance"
        upload_dir = root_dir / "app" / "static" / "uploads"
    instance_dir.mkdir(parents=True, exist_ok=True)
    upload_dir.mkdir(parents=True, exist_ok=True)

    database_uri = os.environ.get("DATABASE_URL") or f"sqlite:///{instance_dir / 'keuangan.db'}"
    if database_uri.startswith("postgres://"):
        database_uri = database_uri.replace("postgres://", "postgresql://", 1)

    app = Flask(
        __name__,
        template_folder=str(root_dir / "app" / "templates"),
        static_folder=str(root_dir / "app" / "static"),
    )
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-keuangan-prediktif-secret-2026"),
        SQLALCHEMY_DATABASE_URI=database_uri,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        UPLOAD_FOLDER=str(upload_dir),
        MAX_CONTENT_LENGTH=4 * 1024 * 1024,
        ENABLE_SCHEDULER=not is_vercel,
    )

    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth_kategori.login"
    login_manager.login_message = "Silakan masuk terlebih dahulu untuk mengakses sistem."
    login_manager.login_message_category = "warning"

    from app.routes.auth_kategori import auth_kategori_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.tiket_laporan import generate_rekap_bulanan, tiket_laporan_bp
    from app.routes.transaksi import transaksi_bp

    app.register_blueprint(auth_kategori_bp)
    app.register_blueprint(transaksi_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(tiket_laporan_bp)

    @app.template_filter("rupiah")
    def format_rupiah(value) -> str:
        try:
            angka = float(value or 0)
            tanda = "-" if angka < 0 else ""
            return f"{tanda}Rp {abs(angka):,.0f}".replace(",", ".")
        except (TypeError, ValueError):
            return "Rp 0"

    with app.app_context():
        db.create_all()
        ensure_default_seed()

    # [NOTE: Konfigurasi APScheduler sebagai implementasi Aktor Waktu akhir bulan.]
    if app.config.get("ENABLE_SCHEDULER") and not app.config.get("TESTING"):
        if not scheduler.running:
            scheduler.add_job(
                func=lambda: generate_rekap_bulanan(app),
                trigger="cron",
                day="last",
                hour=23,
                minute=55,
                id="rekap_bulanan_otomatis",
                replace_existing=True,
            )
            scheduler.start()

    return app
