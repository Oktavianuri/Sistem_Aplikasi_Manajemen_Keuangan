import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager

db = SQLAlchemy()
login_manager = LoginManager()


def create_app(test_config=None):
    app = Flask(__name__)
    base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-kelompok5")
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        f"sqlite:///{os.path.join(base_path, 'keuangan_prediktif.db')}"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth_kategori.login"

    from app import models  # noqa: F401

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(models.Pengguna, user_id)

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

    return app
