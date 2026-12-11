"""Model basis data relasional (5 tabel fisik sesuai ERD Tahap 4) — Kompatibel dengan 12 Kategori NLP."""

from datetime import date, datetime
import uuid

from flask_login import UserMixin
from sqlalchemy import CheckConstraint, UniqueConstraint
from werkzeug.security import check_password_hash, generate_password_hash

from app import db

ROLE_LABELS = {
    "user": "PenggunaUmum",
    "cs": "CustomerService",
    "admin": "SystemAdministrator",
}

# 8 kategori bawaan asli dipertahankan verbatim (backward compatible) + 4 kategori harian baru
DEFAULT_SYSTEM_CATEGORIES = [
    ("Makanan & Minuman", "pengeluaran"),
    ("Transportasi", "pengeluaran"),
    ("Tagihan & Utilitas", "pengeluaran"),
    ("Belanja Kebutuhan", "pengeluaran"),
    ("Hiburan", "pengeluaran"),
    ("Pendidikan & Kerja", "pengeluaran"),
    ("Kesehatan", "pengeluaran"),
    ("Pemasukan", "pemasukan"),
    # Tambahan kategori harian hasil perbaikan NLP:
    ("Perawatan Diri & Fashion", "pengeluaran"),
    ("Sosial, Keluarga & Donasi", "pengeluaran"),
    ("Tabungan & Investasi", "pengeluaran"),
    ("Utang, Cicilan & Keuangan", "pengeluaran"),
]


def generate_uuid() -> str:
    return str(uuid.uuid4())


class Pengguna(UserMixin, db.Model):
    """Tabel fisik pengguna dengan pola Single Table Inheritance (user, cs, admin)."""

    __tablename__ = "pengguna"

    id_pengguna = db.Column(db.String(36), primary_key=True, default=generate_uuid)
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    nama_lengkap = db.Column(db.String(100), nullable=False)
    pekerjaan = db.Column(db.String(60), nullable=True)
    tipe_pengguna = db.Column(db.String(20), nullable=False, default="user")
    level_akses = db.Column(db.String(30), nullable=True)
    tanggal_daftar = db.Column(db.Date, nullable=False, default=date.today)

    transaksi_list = db.relationship(
        "Transaksi",
        backref="pengguna",
        lazy=True,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    kategori_kustom = db.relationship(
        "Kategori",
        backref="pemilik",
        lazy=True,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    laporan_list = db.relationship(
        "LaporanBulanan",
        backref="pengguna",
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
    def role_class_name(self) -> str:
        return ROLE_LABELS.get(self.tipe_pengguna, "PenggunaUmum")

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)


class Kategori(db.Model):
    """Tabel kategori bawaan sistem (id_pengguna=NULL) dan kategori personal user."""

    __tablename__ = "kategori"

    id_kategori = db.Column(db.String(36), primary_key=True, default=generate_uuid)
    nama_kategori = db.Column(db.String(60), nullable=False)
    jenis_default = db.Column(db.String(15), nullable=False)
    id_pengguna = db.Column(
        db.String(36),
        db.ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"),
        nullable=True,
    )

    transaksi_list = db.relationship(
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

    id_transaksi = db.Column(db.String(36), primary_key=True, default=generate_uuid)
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

    id_laporan = db.Column(db.String(36), primary_key=True, default=generate_uuid)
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
    """Mengisi 12 kategori bawaan sistem secara idempoten (aman untuk DB lama & baru)."""
    existing_bawaan = {
        k.nama_kategori.strip().lower()
        for k in Kategori.query.filter_by(id_pengguna=None).all()
    }
    ada_tambahan = False
    for nama, jenis in DEFAULT_SYSTEM_CATEGORIES:
        if nama.strip().lower() not in existing_bawaan:
            db.session.add(
                Kategori(id_pengguna=None, nama_kategori=nama, jenis_default=jenis)
            )
            ada_tambahan = True
    if ada_tambahan:
        db.session.commit()
