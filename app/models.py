"""Model basis data relasional (5 tabel fisik sesuai ERD Tahap 4)."""

from datetime import date, datetime
import uuid

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, UniqueConstraint
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

# [NOTE: Menyeragamkan nilai tipe_pengguna menjadi 'user'/'cs'/'admin' sesuai Dokumen 1 & 3,
# sekaligus menyediakan pemetaan label OOP dari Class Diagram Tabel 4.1.]
ROLE_LABELS = {
    "user": "PenggunaUmum",
    "cs": "CustomerService",
    "admin": "SystemAdministrator",
}

DEFAULT_SYSTEM_CATEGORIES = [
    ("Makanan & Minuman", "pengeluaran"),
    ("Transportasi", "pengeluaran"),
    ("Tagihan & Utilitas", "pengeluaran"),
    ("Belanja Kebutuhan", "pengeluaran"),
    ("Hiburan", "pengeluaran"),
    ("Pendidikan & Kerja", "pengeluaran"),
    ("Kesehatan", "pengeluaran"),
    ("Pemasukan", "pemasukan"),
]


class Pengguna(UserMixin, db.Model):
    """Tabel fisik pengguna dengan pola Single Table Inheritance (user, cs, admin)."""

    __tablename__ = "pengguna"

    id_pengguna = db.Column(
        db.String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    nama_lengkap = db.Column(db.String(100), nullable=False)
    pekerjaan = db.Column(db.String(60), nullable=True)
    tipe_pengguna = db.Column(db.String(20), nullable=False, default="user")
    level_akses = db.Column(db.String(30), nullable=True)
    # [NOTE: Penambahan flag is_aktif untuk mendukung fitur FR-09 SysAdmin menonaktifkan akun tanpa menghapus data.]
    is_aktif = db.Column(db.Boolean, nullable=False, default=True)
    tanggal_daftar = db.Column(db.Date, nullable=False, default=date.today)

    transaksi_list = db.relationship(
        "Transaksi",
        backref="pemilik",
        lazy=True,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    kategori_kustom = db.relationship(
        "Kategori",
        backref="pembuat",
        lazy=True,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    laporan_list = db.relationship(
        "LaporanBulanan",
        backref="pemilik_laporan",
        lazy=True,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    tiket_dibuat = db.relationship(
        "TiketKeluhan",
        foreign_keys="TiketKeluhan.id_pembuat",
        backref="pelapor",
        lazy=True,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    tiket_ditangani = db.relationship(
        "TiketKeluhan",
        foreign_keys="TiketKeluhan.id_penangan",
        backref="petugas_cs",
        lazy=True,
        passive_deletes=True,
    )

    def get_id(self) -> str:
        return self.id_pengguna

    @property
    def is_active(self) -> bool:
        return bool(self.is_aktif)

    @property
    def role_class_name(self) -> str:
        return ROLE_LABELS.get(self.tipe_pengguna, "PenggunaUmum")

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)


class Kategori(db.Model):
    """Tabel kategori bawaan sistem (id_pengguna=NULL) dan kategori personal user."""

    __tablename__ = "kategori"

    id_kategori = db.Column(
        db.String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    id_pengguna = db.Column(
        db.String(36),
        db.ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"),
        nullable=True,
    )
    nama_kategori = db.Column(db.String(60), nullable=False)
    jenis_default = db.Column(db.String(15), nullable=False)

    transaksi_items = db.relationship(
        "Transaksi",
        backref="kategori",
        lazy=True,
        passive_deletes=True,
    )

    @property
    def is_bawaan(self) -> bool:
        return self.id_pengguna is None


class Transaksi(db.Model):
    """Tabel transaksi harian dengan kolom output Data Science (kategori_prediksi & is_anomali)."""

    __tablename__ = "transaksi"
    __table_args__ = (
        CheckConstraint("nominal > 0", name="ck_transaksi_nominal_positif"),
    )

    id_transaksi = db.Column(
        db.String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    id_pengguna = db.Column(
        db.String(36),
        db.ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"),
        nullable=False,
    )
    id_kategori = db.Column(
        db.String(36),
        db.ForeignKey("kategori.id_kategori", ondelete="RESTRICT"),
        nullable=False,
    )
    jenis_transaksi = db.Column(db.String(15), nullable=False)
    nominal = db.Column(db.Float, nullable=False)
    tanggal = db.Column(db.Date, nullable=False, default=date.today)
    deskripsi = db.Column(db.String(255), nullable=False)
    kategori_prediksi = db.Column(db.String(60), nullable=True)
    is_anomali = db.Column(db.Boolean, nullable=False, default=False)


class TiketKeluhan(db.Model):
    """Tabel laporan kendala pengguna & tindak lanjut Customer Service."""

    __tablename__ = "tiket_keluhan"

    no_tiket = db.Column(db.String(30), primary_key=True)
    id_pembuat = db.Column(
        db.String(36),
        db.ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"),
        nullable=False,
    )
    id_penangan = db.Column(
        db.String(36),
        db.ForeignKey("pengguna.id_pengguna", ondelete="SET NULL"),
        nullable=True,
    )
    kategori_kendala = db.Column(db.String(60), nullable=False)
    deskripsi_masalah = db.Column(db.Text, nullable=False)
    balasan_cs = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(25), nullable=False, default="Menunggu Respons")
    file_lampiran = db.Column(db.String(255), nullable=True)
    tanggal_dibuat = db.Column(db.DateTime, nullable=False, default=datetime.now)


class LaporanBulanan(db.Model):
    """Tabel arsip rekapitulasi keuangan akhir bulan otomatis."""

    __tablename__ = "laporan_bulanan"
    __table_args__ = (
        UniqueConstraint(
            "id_pengguna", "periode_bulan", name="uq_laporan_pengguna_periode"
        ),
    )

    id_laporan = db.Column(
        db.String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    id_pengguna = db.Column(
        db.String(36),
        db.ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"),
        nullable=False,
    )
    periode_bulan = db.Column(db.String(7), nullable=False)
    total_pemasukan = db.Column(db.Float, nullable=False, default=0.0)
    total_pengeluaran = db.Column(db.Float, nullable=False, default=0.0)
    saldo_akhir = db.Column(db.Float, nullable=False, default=0.0)
    jumlah_anomali = db.Column(db.Integer, nullable=False, default=0)
    tanggal_cetak = db.Column(db.Date, nullable=False, default=date.today)


def ensure_default_seed() -> None:
    """Mengisi 8 kategori bawaan sistem & akun demo awal jika belum tersedia."""
    if Kategori.query.filter_by(id_pengguna=None).count() == 0:
        for nama, jenis in DEFAULT_SYSTEM_CATEGORIES:
            db.session.add(
                Kategori(id_pengguna=None, nama_kategori=nama, jenis_default=jenis)
            )
        db.session.commit()

    if Pengguna.query.count() == 0:
        demo_user = Pengguna(
            username="daffa_user",
            email="daffa@keuangan.local",
            nama_lengkap="Daffa Oktavianuri R.",
            pekerjaan="Mahasiswa Sains Data",
            tipe_pengguna="user",
            is_aktif=True,
        )
        demo_user.set_password("password123")

        demo_cs = Pengguna(
            username="cs_bantuan",
            email="cs@keuangan.local",
            nama_lengkap="Petugas Customer Service",
            tipe_pengguna="cs",
            is_aktif=True,
        )
        demo_cs.set_password("password123")

        demo_admin = Pengguna(
            username="admin_sistem",
            email="admin@keuangan.local",
            nama_lengkap="System Administrator",
            tipe_pengguna="admin",
            level_akses="SUPER_ADMIN",
            is_aktif=True,
        )
        demo_admin.set_password("password123")

        db.session.add_all([demo_user, demo_cs, demo_admin])
        db.session.commit()
