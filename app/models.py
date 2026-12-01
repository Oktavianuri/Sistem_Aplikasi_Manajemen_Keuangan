import uuid
from datetime import date, datetime
from flask_login import UserMixin
from app import db


def generate_uuid():
    return str(uuid.uuid4())


class Pengguna(UserMixin, db.Model):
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

    transaksi_list = db.relationship("Transaksi", backref="pengguna", cascade="all, delete-orphan")
    laporan_list = db.relationship("LaporanBulanan", backref="pengguna", cascade="all, delete-orphan")
    kategori_kustom = db.relationship("Kategori", backref="pemilik", cascade="all, delete-orphan")

    def get_id(self):
        return self.id_pengguna


class Kategori(db.Model):
    __tablename__ = "kategori"

    id_kategori = db.Column(db.String(36), primary_key=True, default=generate_uuid)
    nama_kategori = db.Column(db.String(60), nullable=False)
    jenis_default = db.Column(db.String(15), nullable=False)
    id_pengguna = db.Column(db.String(36), db.ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"), nullable=True)

    transaksi_list = db.relationship("Transaksi", backref="kategori")


class Transaksi(db.Model):
    __tablename__ = "transaksi"

    id_transaksi = db.Column(db.String(36), primary_key=True, default=generate_uuid)
    id_pengguna = db.Column(db.String(36), db.ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"), nullable=False)
    id_kategori = db.Column(db.String(36), db.ForeignKey("kategori.id_kategori", ondelete="RESTRICT"), nullable=False)
    jenis_transaksi = db.Column(db.String(15), nullable=False)
    nominal = db.Column(db.Float, nullable=False)
    tanggal = db.Column(db.Date, nullable=False, default=date.today)
    deskripsi = db.Column(db.String(255), nullable=False)
    kategori_prediksi = db.Column(db.String(60), nullable=True)
    is_anomali = db.Column(db.Boolean, nullable=False, default=False)


class TiketKeluhan(db.Model):
    __tablename__ = "tiket_keluhan"

    no_tiket = db.Column(db.String(30), primary_key=True)
    id_pembuat = db.Column(db.String(36), db.ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"), nullable=False)
    id_penangan = db.Column(db.String(36), db.ForeignKey("pengguna.id_pengguna", ondelete="SET NULL"), nullable=True)
    kategori_kendala = db.Column(db.String(60), nullable=False)
    deskripsi_masalah = db.Column(db.Text, nullable=False)
    balasan_cs = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(25), nullable=False, default="Menunggu Respons")
    file_lampiran = db.Column(db.String(255), nullable=True)
    tanggal_dibuat = db.Column(db.DateTime, nullable=False, default=datetime.now)


class LaporanBulanan(db.Model):
    __tablename__ = "laporan_bulanan"

    id_laporan = db.Column(db.String(36), primary_key=True, default=generate_uuid)
    id_pengguna = db.Column(db.String(36), db.ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"), nullable=False)
    periode_bulan = db.Column(db.String(7), nullable=False)
    total_pemasukan = db.Column(db.Float, nullable=False, default=0.0)
    total_pengeluaran = db.Column(db.Float, nullable=False, default=0.0)
    saldo_akhir = db.Column(db.Float, nullable=False, default=0.0)
    jumlah_anomali = db.Column(db.Integer, nullable=False, default=0)
    tanggal_cetak = db.Column(db.Date, nullable=False, default=date.today)
