"""Blueprint autentikasi, kontrol akses peran, kategori personal, dan panel admin (Muhyi)."""

from functools import wraps

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

from app.models import Kategori, Pengguna, Transaksi, db

auth_kategori_bp = Blueprint("auth_kategori", __name__)


def role_required(*allowed_roles: str):
    """Membatasi akses rute sesuai peran akun (user, cs, admin)."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped_view(*args, **kwargs):
            if not current_user.is_aktif:
                logout_user()
                flash("Akun Anda sedang dinonaktifkan oleh administrator.", "danger")
                return redirect(url_for("auth_kategori.login"))
            if current_user.tipe_pengguna not in allowed_roles:
                flash("Anda tidak memiliki hak akses untuk halaman tersebut.", "danger")
                return redirect(url_for("auth_kategori.index"))
            return view_func(*args, **kwargs)

        return wrapped_view

    return decorator


def _redirect_beranda_peran(user: Pengguna):
    if user.tipe_pengguna == "cs":
        return redirect(url_for("tiket_laporan.keluhan"))
    if user.tipe_pengguna == "admin":
        return redirect(url_for("auth_kategori.admin_pengguna"))
    return redirect(url_for("dashboard.index"))


@auth_kategori_bp.route("/")
def index():
    if current_user.is_authenticated:
        return _redirect_beranda_peran(current_user)
    return redirect(url_for("auth_kategori.login"))


@auth_kategori_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return _redirect_beranda_peran(current_user)

    if request.method == "POST":
        identitas = request.form.get("identitas", "").strip()
        password = request.form.get("password", "")

        if not identitas or not password:
            flash("Username/email dan kata sandi wajib diisi.", "danger")
            return render_template("login_register.html", active_tab="login"), 400

        pengguna = Pengguna.query.filter(
            or_(Pengguna.username == identitas, Pengguna.email == identitas)
        ).first()

        if not pengguna or not pengguna.check_password(password):
            flash("Kredensial tidak valid. Periksa username/email dan kata sandi.", "danger")
            return render_template("login_register.html", active_tab="login"), 401

        if not pengguna.is_aktif:
            flash("Akun Anda dinonaktifkan. Hubungi System Administrator.", "danger")
            return render_template("login_register.html", active_tab="login"), 403

        login_user(pengguna)
        flash(f"Selamat datang kembali, {pengguna.nama_lengkap}!", "success")
        return _redirect_beranda_peran(pengguna)

    return render_template("login_register.html", active_tab="login")


@auth_kategori_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return _redirect_beranda_peran(current_user)

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        nama_lengkap = request.form.get("nama_lengkap", "").strip()
        pekerjaan = request.form.get("pekerjaan", "").strip() or None
        password = request.form.get("password", "")
        konfirmasi = request.form.get("konfirmasi_password", "")

        if not username or not email or not nama_lengkap or not password:
            flash("Username, email, nama lengkap, dan kata sandi wajib diisi.", "danger")
            return render_template("login_register.html", active_tab="register"), 400

        if len(password) < 6:
            flash("Kata sandi minimal 6 karakter.", "danger")
            return render_template("login_register.html", active_tab="register"), 400

        if konfirmasi and password != konfirmasi:
            flash("Konfirmasi kata sandi tidak cocok.", "danger")
            return render_template("login_register.html", active_tab="register"), 400

        duplikat = Pengguna.query.filter(
            or_(Pengguna.username == username, Pengguna.email == email)
        ).first()
        if duplikat:
            flash("Username atau email sudah terdaftar.", "danger")
            return render_template("login_register.html", active_tab="register"), 409

        pengguna_baru = Pengguna(
            username=username,
            email=email,
            nama_lengkap=nama_lengkap,
            pekerjaan=pekerjaan,
            tipe_pengguna="user",
            is_aktif=True,
        )
        pengguna_baru.set_password(password)
        db.session.add(pengguna_baru)
        db.session.commit()

        flash("Registrasi berhasil! Silakan masuk dengan akun baru Anda.", "success")
        return redirect(url_for("auth_kategori.login"))

    return render_template("login_register.html", active_tab="register")


@auth_kategori_bp.route("/logout", methods=["GET", "POST"])
@login_required
def logout():
    logout_user()
    flash("Anda telah keluar dari sistem.", "info")
    return redirect(url_for("auth_kategori.login"))


@auth_kategori_bp.route("/kategori", methods=["GET", "POST"])
@role_required("user")
def kelola_kategori():
    if request.method == "POST":
        nama = request.form.get("nama_kategori", "").strip()
        jenis = request.form.get("jenis_default", "").strip().lower()

        if not nama or jenis not in ("pemasukan", "pengeluaran"):
            flash("Nama kategori dan jenis arus kas wajib valid.", "danger")
            return redirect(url_for("auth_kategori.kelola_kategori"))

        duplikat = Kategori.query.filter(
            func.lower(Kategori.nama_kategori) == nama.lower(),
            or_(
                Kategori.id_pengguna.is_(None),
                Kategori.id_pengguna == current_user.id_pengguna,
            ),
        ).first()
        if duplikat:
            flash(f"Kategori '{nama}' sudah tersedia.", "warning")
            return redirect(url_for("auth_kategori.kelola_kategori"))

        kat_baru = Kategori(
            id_pengguna=current_user.id_pengguna,
            nama_kategori=nama,
            jenis_default=jenis,
        )
        db.session.add(kat_baru)
        db.session.commit()
        flash(f"Kategori personal '{nama}' berhasil ditambahkan.", "success")
        return redirect(url_for("auth_kategori.kelola_kategori"))

    kategori_bawaan = (
        Kategori.query.filter(Kategori.id_pengguna.is_(None))
        .order_by(Kategori.jenis_default.desc(), Kategori.nama_kategori.asc())
        .all()
    )
    kategori_kustom = (
        Kategori.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Kategori.nama_kategori.asc())
        .all()
    )
    pemakaian_counts = dict(
        db.session.query(Transaksi.id_kategori, func.count(Transaksi.id_transaksi))
        .filter(Transaksi.id_pengguna == current_user.id_pengguna)
        .group_by(Transaksi.id_kategori)
        .all()
    )

    return render_template(
        "kategori.html",
        kategori_bawaan=kategori_bawaan,
        kategori_kustom=kategori_kustom,
        pemakaian_counts=pemakaian_counts,
    )


@auth_kategori_bp.route("/kategori/ubah/<id_kategori>", methods=["POST"])
@role_required("user")
def ubah_kategori(id_kategori: str):
    kat = db.session.get(Kategori, id_kategori)
    if not kat or kat.id_pengguna != current_user.id_pengguna:
        flash("Kategori kustom tidak ditemukan atau tidak boleh diubah.", "danger")
        return redirect(url_for("auth_kategori.kelola_kategori"))

    nama = request.form.get("nama_kategori", "").strip()
    jenis = request.form.get("jenis_default", "").strip().lower()
    if not nama or jenis not in ("pemasukan", "pengeluaran"):
        flash("Input kategori tidak valid.", "danger")
        return redirect(url_for("auth_kategori.kelola_kategori"))

    duplikat = Kategori.query.filter(
        Kategori.id_kategori != kat.id_kategori,
        func.lower(Kategori.nama_kategori) == nama.lower(),
        or_(
            Kategori.id_pengguna.is_(None),
            Kategori.id_pengguna == current_user.id_pengguna,
        ),
    ).first()
    if duplikat:
        flash(f"Nama kategori '{nama}' sudah digunakan.", "warning")
        return redirect(url_for("auth_kategori.kelola_kategori"))

    kat.nama_kategori = nama
    kat.jenis_default = jenis
    db.session.commit()
    flash("Kategori personal berhasil diperbarui.", "success")
    return redirect(url_for("auth_kategori.kelola_kategori"))


@auth_kategori_bp.route("/kategori/hapus/<id_kategori>", methods=["POST"])
@role_required("user")
def hapus_kategori(id_kategori: str):
    kat = db.session.get(Kategori, id_kategori)
    if not kat or kat.id_pengguna != current_user.id_pengguna:
        flash("Kategori bawaan sistem tidak dapat dihapus oleh pengguna.", "danger")
        return redirect(url_for("auth_kategori.kelola_kategori"))

    dipakai = Transaksi.query.filter_by(id_kategori=kat.id_kategori).first()
    if dipakai:
        flash(
            f"Kategori '{kat.nama_kategori}' tidak dapat dihapus karena masih digunakan oleh transaksi aktif.",
            "danger",
        )
        return redirect(url_for("auth_kategori.kelola_kategori"))

    try:
        db.session.delete(kat)
        db.session.commit()
        flash(f"Kategori '{kat.nama_kategori}' berhasil dihapus.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Penghapusan ditolak oleh integritas basis data.", "danger")

    return redirect(url_for("auth_kategori.kelola_kategori"))


@auth_kategori_bp.route("/admin/pengguna", methods=["GET", "POST"])
@role_required("admin")
def admin_pengguna():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        nama_lengkap = request.form.get("nama_lengkap", "").strip()
        pekerjaan = request.form.get("pekerjaan", "").strip() or None
        tipe_pengguna = request.form.get("tipe_pengguna", "user").strip()
        level_akses = request.form.get("level_akses", "").strip() or None
        password = request.form.get("password", "")

        if (
            not username
            or not email
            or not nama_lengkap
            or not password
            or tipe_pengguna not in ("user", "cs", "admin")
        ):
            flash("Lengkapi seluruh data akun dengan peran yang valid.", "danger")
            return redirect(url_for("auth_kategori.admin_pengguna"))

        duplikat = Pengguna.query.filter(
            or_(Pengguna.username == username, Pengguna.email == email)
        ).first()
        if duplikat:
            flash("Username atau email sudah terdaftar.", "warning")
            return redirect(url_for("auth_kategori.admin_pengguna"))

        akun = Pengguna(
            username=username,
            email=email,
            nama_lengkap=nama_lengkap,
            pekerjaan=pekerjaan,
            tipe_pengguna=tipe_pengguna,
            level_akses=level_akses if tipe_pengguna == "admin" else None,
            is_aktif=True,
        )
        akun.set_password(password)
        db.session.add(akun)
        db.session.commit()
        flash(f"Akun {username} ({tipe_pengguna}) berhasil ditambahkan.", "success")
        return redirect(url_for("auth_kategori.admin_pengguna"))

    daftar_pengguna = Pengguna.query.order_by(Pengguna.tanggal_daftar.desc()).all()
    kategori_bawaan = (
        Kategori.query.filter(Kategori.id_pengguna.is_(None))
        .order_by(Kategori.nama_kategori.asc())
        .all()
    )
    return render_template(
        "keluhan_admin.html",
        mode="admin",
        daftar_pengguna=daftar_pengguna,
        kategori_bawaan=kategori_bawaan,
        daftar_tiket=[],
    )


@auth_kategori_bp.route("/admin/pengguna/ubah/<id_pengguna>", methods=["POST"])
@role_required("admin")
def admin_ubah_pengguna(id_pengguna: str):
    akun = db.session.get(Pengguna, id_pengguna)
    if not akun:
        flash("Akun pengguna tidak ditemukan.", "danger")
        return redirect(url_for("auth_kategori.admin_pengguna"))

    akun.nama_lengkap = request.form.get("nama_lengkap", akun.nama_lengkap).strip()
    akun.pekerjaan = request.form.get("pekerjaan", "").strip() or None
    peran_baru = request.form.get("tipe_pengguna", akun.tipe_pengguna).strip()
    if peran_baru in ("user", "cs", "admin"):
        akun.tipe_pengguna = peran_baru
    status_aktif = request.form.get("is_aktif")
    if status_aktif is not None:
        if akun.id_pengguna == current_user.id_pengguna and status_aktif != "1":
            flash("Anda tidak dapat menonaktifkan akun Anda sendiri.", "warning")
        else:
            akun.is_aktif = status_aktif == "1"

    password_baru = request.form.get("password", "").strip()
    if password_baru:
        akun.set_password(password_baru)

    db.session.commit()
    flash(f"Data akun {akun.username} berhasil diperbarui.", "success")
    return redirect(url_for("auth_kategori.admin_pengguna"))


@auth_kategori_bp.route("/admin/pengguna/hapus/<id_pengguna>", methods=["POST"])
@role_required("admin")
def admin_hapus_pengguna(id_pengguna: str):
    akun = db.session.get(Pengguna, id_pengguna)
    if not akun:
        flash("Akun tidak ditemukan.", "danger")
        return redirect(url_for("auth_kategori.admin_pengguna"))
    if akun.id_pengguna == current_user.id_pengguna:
        flash("Anda tidak dapat menghapus akun yang sedang aktif masuk.", "danger")
        return redirect(url_for("auth_kategori.admin_pengguna"))

    db.session.delete(akun)
    db.session.commit()
    flash(f"Akun {akun.username} beserta data terkait berhasil dihapus.", "success")
    return redirect(url_for("auth_kategori.admin_pengguna"))


@auth_kategori_bp.route("/admin/kategori/tambah", methods=["POST"])
@role_required("admin")
def admin_tambah_kategori():
    nama = request.form.get("nama_kategori", "").strip()
    jenis = request.form.get("jenis_default", "pengeluaran").strip().lower()
    if not nama or jenis not in ("pemasukan", "pengeluaran"):
        flash("Nama kategori bawaan dan jenis arus kas wajib valid.", "danger")
        return redirect(url_for("auth_kategori.admin_pengguna"))

    duplikat = Kategori.query.filter(
        Kategori.id_pengguna.is_(None),
        func.lower(Kategori.nama_kategori) == nama.lower(),
    ).first()
    if duplikat:
        flash(f"Kategori bawaan '{nama}' sudah ada.", "warning")
        return redirect(url_for("auth_kategori.admin_pengguna"))

    db.session.add(
        Kategori(id_pengguna=None, nama_kategori=nama, jenis_default=jenis)
    )
    db.session.commit()
    flash(f"Kategori bawaan '{nama}' berhasil ditambahkan.", "success")
    return redirect(url_for("auth_kategori.admin_pengguna"))


@auth_kategori_bp.route("/admin/kategori/hapus/<id_kategori>", methods=["POST"])
@role_required("admin")
def admin_hapus_kategori(id_kategori: str):
    kat = db.session.get(Kategori, id_kategori)
    if not kat or kat.id_pengguna is not None:
        flash("Kategori bawaan tidak ditemukan.", "danger")
        return redirect(url_for("auth_kategori.admin_pengguna"))

    if Transaksi.query.filter_by(id_kategori=kat.id_kategori).first():
        flash(
            f"Kategori bawaan '{kat.nama_kategori}' masih dipakai oleh transaksi pengguna.",
            "danger",
        )
        return redirect(url_for("auth_kategori.admin_pengguna"))

    db.session.delete(kat)
    db.session.commit()
    flash(f"Kategori bawaan '{kat.nama_kategori}' dihapus.", "success")
    return redirect(url_for("auth_kategori.admin_pengguna"))
