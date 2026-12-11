import hashlib
import hmac
from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from app import db
from app.models import Pengguna, Kategori, Transaksi, TiketKeluhan

auth_kategori_bp = Blueprint("auth_kategori", __name__)


def _verify_password(stored_hash: str, password: str) -> bool:
    """Verifikasi password hash yang kompatibel lintas Werkzeug 2.x (pbkdf2) dan 3.x (scrypt)."""
    if not stored_hash:
        return False
    if stored_hash.startswith("scrypt:"):
        try:
            method_part, salt, hashval = stored_hash.split("$", 2)
            _, n_str, r_str, p_str = method_part.split(":")
            n, r, p = int(n_str), int(r_str), int(p_str)
            derived = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt.encode("utf-8"),
                n=n,
                r=r,
                p=p,
                maxmem=132 * n * r * p,
            ).hex()
            return hmac.compare_digest(derived, hashval)
        except Exception:
            return False
    try:
        return check_password_hash(stored_hash, password)
    except ValueError:
        return False


@auth_kategori_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    return redirect(url_for("auth_kategori.login"))


@auth_kategori_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))

    if request.method == "POST":
        identitas = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = Pengguna.query.filter(
            (Pengguna.username == identitas) | (Pengguna.email == identitas)
        ).first()

        if user and _verify_password(user.password_hash, password):
            login_user(user)
            next_page = request.args.get("next")
            if next_page:
                return redirect(next_page)
            if user.tipe_pengguna == "cs":
                return redirect(url_for("tiket_laporan.keluhan"))
            if user.tipe_pengguna == "admin":
                return redirect(url_for("auth_kategori.admin_pengguna"))
            return redirect(url_for("dashboard.dashboard"))

        flash("Username/email atau kata sandi tidak sesuai.", "danger")

    return render_template("login_register.html", mode="login")



@auth_kategori_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))

    if request.method == "POST":
        nama_lengkap = request.form.get("nama_lengkap", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        pekerjaan = request.form.get("pekerjaan", "").strip()
        password = request.form.get("password", "")

        if Pengguna.query.filter_by(username=username).first():
            flash("Username sudah digunakan, silakan pilih yang lain.", "warning")
            return render_template("login_register.html", mode="register")

        if Pengguna.query.filter_by(email=email).first():
            flash("Email sudah terdaftar.", "warning")
            return render_template("login_register.html", mode="register")

        user_baru = Pengguna(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            nama_lengkap=nama_lengkap,
            pekerjaan=pekerjaan or "Pengguna Umum",
            tipe_pengguna="user",
        )
        db.session.add(user_baru)
        db.session.commit()

        login_user(user_baru)
        flash(f"Akun berhasil dibuat! Selamat datang, {nama_lengkap}.", "success")
        return redirect(url_for("dashboard.dashboard"))

    return render_template("login_register.html", mode="register")


@auth_kategori_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Anda telah keluar dari sesi.", "info")
    return redirect(url_for("auth_kategori.login"))


@auth_kategori_bp.route("/kategori", methods=["GET", "POST"])
@login_required
def kategori():
    if request.method == "POST":
        nama = request.form.get("nama_kategori", "").strip()
        jenis = request.form.get("jenis_default", "pengeluaran").strip()

        if not nama:
            flash("Nama kategori tidak boleh kosong.", "warning")
            return redirect(url_for("auth_kategori.kategori"))

        duplikat = Kategori.query.filter(
            Kategori.nama_kategori.ilike(nama),
            (Kategori.id_pengguna.is_(None)) | (Kategori.id_pengguna == current_user.id_pengguna),
        ).first()

        if duplikat:
            flash(f"Kategori '{nama}' sudah tersedia.", "warning")
            return redirect(url_for("auth_kategori.kategori"))

        kat_baru = Kategori(
            nama_kategori=nama,
            jenis_default=jenis if jenis in ("pemasukan", "pengeluaran") else "pengeluaran",
            id_pengguna=current_user.id_pengguna,
        )
        db.session.add(kat_baru)
        db.session.commit()
        flash(f"Kategori personal '{nama}' berhasil ditambahkan.", "success")
        return redirect(url_for("auth_kategori.kategori"))

    kategori_bawaan = (
        Kategori.query.filter(Kategori.id_pengguna.is_(None))
        .order_by(Kategori.jenis_default.asc(), Kategori.nama_kategori.asc())
        .all()
    )
    kategori_personal = (
        Kategori.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Kategori.nama_kategori.asc())
        .all()
    )

    return render_template(
        "kategori.html",
        kategori_bawaan=kategori_bawaan,
        kategori_personal=kategori_personal,
    )


@auth_kategori_bp.route("/kategori/hapus/<id_kategori>", methods=["POST"])
@login_required
def hapus_kategori(id_kategori):
    kat = Kategori.query.filter_by(
        id_kategori=id_kategori, id_pengguna=current_user.id_pengguna
    ).first()

    if not kat:
        flash("Kategori tidak ditemukan atau merupakan kategori bawaan sistem.", "danger")
        return redirect(url_for("auth_kategori.kategori"))

    dipakai = Transaksi.query.filter_by(id_kategori=kat.id_kategori).first()
    if dipakai:
        flash("Kategori tidak dapat dihapus karena masih digunakan pada transaksi.", "warning")
        return redirect(url_for("auth_kategori.kategori"))

    db.session.delete(kat)
    db.session.commit()
    flash(f"Kategori '{kat.nama_kategori}' berhasil dihapus.", "success")
    return redirect(url_for("auth_kategori.kategori"))


@auth_kategori_bp.route("/admin/pengguna", methods=["GET"])
@login_required
def admin_pengguna():
    if current_user.tipe_pengguna != "admin":
        flash("Akses ditolak. Halaman ini khusus Administrator.", "danger")
        return redirect(url_for("dashboard.dashboard"))

    pengguna_list = Pengguna.query.order_by(Pengguna.tanggal_daftar.desc()).all()
    tiket_list = TiketKeluhan.query.order_by(TiketKeluhan.tanggal_dibuat.desc()).all()
    user_map = {u.id_pengguna: u.nama_lengkap for u in pengguna_list}

    return render_template(
        "keluhan_admin.html",
        active_tab="admin",
        pengguna_list=pengguna_list,
        tiket_list=tiket_list,
        user_map=user_map,
    )


@auth_kategori_bp.route("/admin/pengguna/role/<id_pengguna>", methods=["POST"])
@login_required
def admin_ubah_role(id_pengguna):
    if current_user.tipe_pengguna != "admin":
        flash("Akses ditolak.", "danger")
        return redirect(url_for("dashboard.dashboard"))

    target = db.session.get(Pengguna, id_pengguna)
    role_baru = request.form.get("tipe_pengguna", "user")

    if not target:
        flash("Pengguna tidak ditemukan.", "warning")
    elif target.id_pengguna == current_user.id_pengguna:
        flash("Tidak dapat mengubah peran akun Anda sendiri.", "warning")
    elif role_baru in ("user", "cs", "admin"):
        target.tipe_pengguna = role_baru
        target.level_akses = "Penuh" if role_baru == "admin" else ("Layanan CS" if role_baru == "cs" else None)
        db.session.commit()
        flash(f"Peran '{target.username}' berhasil diubah menjadi {role_baru.upper()}.", "success")

    return redirect(url_for("auth_kategori.admin_pengguna"))


@auth_kategori_bp.route("/admin/pengguna/hapus/<id_pengguna>", methods=["POST"])
@login_required
def admin_hapus_pengguna(id_pengguna):
    if current_user.tipe_pengguna != "admin":
        flash("Akses ditolak.", "danger")
        return redirect(url_for("dashboard.dashboard"))

    target = db.session.get(Pengguna, id_pengguna)
    if not target:
        flash("Pengguna tidak ditemukan.", "warning")
    elif target.id_pengguna == current_user.id_pengguna:
        flash("Tidak dapat menghapus akun yang sedang aktif.", "warning")
    else:
        db.session.delete(target)
        db.session.commit()
        flash(f"Akun '{target.username}' berhasil dihapus.", "success")

    return redirect(url_for("auth_kategori.admin_pengguna"))