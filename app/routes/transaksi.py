"""Blueprint pengelolaan transaksi harian (CRUD) dan endpoint Live Auto-Kategorisasi NLP (Fiko)."""

from datetime import date, datetime

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from app import analitik_service
from app.models import Kategori, Transaksi, db
from app.routes.auth_kategori import role_required

transaksi_bp = Blueprint("transaksi", __name__)


def _daftar_kategori_pengguna(id_pengguna: str) -> list[Kategori]:
    return (
        Kategori.query.filter(
            or_(Kategori.id_pengguna.is_(None), Kategori.id_pengguna == id_pengguna)
        )
        .order_by(Kategori.id_pengguna.is_not(None), Kategori.nama_kategori.asc())
        .all()
    )


def _cari_id_kategori(nama_kategori: str, id_pengguna: str) -> str | None:
    kat = (
        Kategori.query.filter(
            func.lower(Kategori.nama_kategori) == nama_kategori.strip().lower(),
            or_(Kategori.id_pengguna == id_pengguna, Kategori.id_pengguna.is_(None)),
        )
        .order_by(Kategori.id_pengguna.is_(None))
        .first()
    )
    if kat:
        return kat.id_kategori
    fallback = Kategori.query.filter(Kategori.id_pengguna.is_(None)).first()
    return fallback.id_kategori if fallback else None


@transaksi_bp.route("/api/predict-category", methods=["POST"])
@login_required
def predict_category():
    """Endpoint Live NLP: memprediksi kategori dari deskripsi transaksi dengan adaptasi riwayat user."""
    payload = request.get_json(silent=True) or {}
    deskripsi = str(payload.get("deskripsi", "")).strip()
    jenis_transaksi = payload.get("jenis_transaksi")
    if jenis_transaksi not in ("pemasukan", "pengeluaran"):
        jenis_transaksi = None

    riwayat_user = (
        Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Transaksi.tanggal.desc())
        .limit(120)
        .all()
    )
    hasil = analitik_service.prediksiKategoriNLP(
        deskripsi=deskripsi,
        riwayat_user=riwayat_user,
        jenis_transaksi=jenis_transaksi,
    )
    id_kat = _cari_id_kategori(hasil["kategori"], current_user.id_pengguna)

    return jsonify(
        {
            "kategori": hasil["kategori"],
            "id_kategori": id_kat,
            "confidence": hasil["confidence"],
            "sumber": hasil["sumber"],
        }
    )


@transaksi_bp.route("/transaksi", methods=["GET"])
@role_required("user")
def daftar_transaksi():
    page = max(1, request.args.get("page", 1, type=int))
    per_page = 8
    jenis_filter = request.args.get("jenis", "").strip()

    query = Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna)
    if jenis_filter in ("pemasukan", "pengeluaran"):
        query = query.filter_by(jenis_transaksi=jenis_filter)

    pagination = query.order_by(
        Transaksi.tanggal.desc(), Transaksi.id_transaksi.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)

    kategori_list = _daftar_kategori_pengguna(current_user.id_pengguna)
    return render_template(
        "transaksi.html",
        pagination=pagination,
        transaksi_list=pagination.items,
        kategori_list=kategori_list,
        today_str=date.today().isoformat(),
        jenis_filter=jenis_filter,
    )


@transaksi_bp.route("/transaksi/tambah", methods=["POST"])
@role_required("user")
def tambah_transaksi():
    tanggal_raw = request.form.get("tanggal", "").strip()
    jenis = request.form.get("jenis_transaksi", "").strip().lower()
    id_kategori = request.form.get("id_kategori", "").strip()
    deskripsi = request.form.get("deskripsi", "").strip()
    nominal_raw = request.form.get("nominal", "").strip()

    try:
        nominal = float(nominal_raw)
    except ValueError:
        nominal = -1.0

    try:
        tanggal_val = datetime.strptime(tanggal_raw, "%Y-%m-%d").date()
    except ValueError:
        tanggal_val = None

    if (
        not tanggal_val
        or jenis not in ("pemasukan", "pengeluaran")
        or not id_kategori
        or not deskripsi
        or nominal <= 0
    ):
        flash(
            "Data transaksi belum lengkap atau nominal tidak valid (harus lebih dari 0).",
            "danger",
        )
        return redirect(url_for("transaksi.daftar_transaksi")), 400

    kat = db.session.get(Kategori, id_kategori)
    if not kat or (
        kat.id_pengguna is not None and kat.id_pengguna != current_user.id_pengguna
    ):
        flash("Kategori yang dipilih tidak valid untuk akun Anda.", "danger")
        return redirect(url_for("transaksi.daftar_transaksi")), 400

    riwayat_user = (
        Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Transaksi.tanggal.desc())
        .all()
    )

    hasil_nlp = analitik_service.prediksiKategoriNLP(
        deskripsi=deskripsi,
        riwayat_user=riwayat_user,
        jenis_transaksi=jenis,
    )
    kategori_prediksi = hasil_nlp["kategori"]

    is_anomali = False
    alasan_anomali = ""
    if jenis == "pengeluaran":
        hasil_anomali = analitik_service.evaluasi_anomali_detail(
            riwayat=riwayat_user,
            nominal_baru=nominal,
            kategori_konteks=kat.nama_kategori,
        )
        is_anomali = hasil_anomali["is_anomali"]
        alasan_anomali = hasil_anomali["alasan"]

    trx_baru = Transaksi(
        id_pengguna=current_user.id_pengguna,
        id_kategori=kat.id_kategori,
        jenis_transaksi=jenis,
        nominal=nominal,
        tanggal=tanggal_val,
        deskripsi=deskripsi,
        kategori_prediksi=kategori_prediksi,
        is_anomali=is_anomali,
    )
    db.session.add(trx_baru)
    db.session.commit()

    if is_anomali:
        flash(
            f"Transaksi tersimpan, namun terdeteksi ANOMALI (Overspending): {alasan_anomali}",
            "warning",
        )
    else:
        flash("Transaksi berhasil dicatat.", "success")

    return redirect(url_for("transaksi.daftar_transaksi"))


@transaksi_bp.route("/transaksi/ubah/<id_transaksi>", methods=["POST"])
@role_required("user")
def ubah_transaksi(id_transaksi: str):
    trx = db.session.get(Transaksi, id_transaksi)
    if not trx or trx.id_pengguna != current_user.id_pengguna:
        flash("Transaksi tidak ditemukan.", "danger")
        return redirect(url_for("transaksi.daftar_transaksi")), 404

    tanggal_raw = request.form.get("tanggal", "").strip()
    jenis = request.form.get("jenis_transaksi", "").strip().lower()
    id_kategori = request.form.get("id_kategori", "").strip()
    deskripsi = request.form.get("deskripsi", "").strip()
    nominal_raw = request.form.get("nominal", "").strip()

    try:
        nominal = float(nominal_raw)
    except ValueError:
        nominal = -1.0

    try:
        tanggal_val = datetime.strptime(tanggal_raw, "%Y-%m-%d").date()
    except ValueError:
        tanggal_val = None

    if (
        not tanggal_val
        or jenis not in ("pemasukan", "pengeluaran")
        or not id_kategori
        or not deskripsi
        or nominal <= 0
    ):
        flash("Perubahan ditolak: pastikan seluruh kolom valid dan nominal > 0.", "danger")
        return redirect(url_for("transaksi.daftar_transaksi")), 400

    kat = db.session.get(Kategori, id_kategori)
    if not kat or (
        kat.id_pengguna is not None and kat.id_pengguna != current_user.id_pengguna
    ):
        flash("Kategori tidak valid.", "danger")
        return redirect(url_for("transaksi.daftar_transaksi")), 400

    riwayat_lain = (
        Transaksi.query.filter(
            Transaksi.id_pengguna == current_user.id_pengguna,
            Transaksi.id_transaksi != trx.id_transaksi,
        )
        .order_by(Transaksi.tanggal.desc())
        .all()
    )

    trx.tanggal = tanggal_val
    trx.jenis_transaksi = jenis
    trx.id_kategori = kat.id_kategori
    trx.deskripsi = deskripsi
    trx.nominal = nominal
    trx.kategori_prediksi = analitik_service.prediksiKategoriNLP(
        deskripsi=deskripsi, riwayat_user=riwayat_lain, jenis_transaksi=jenis
    )["kategori"]

    if jenis == "pengeluaran":
        trx.is_anomali = analitik_service.deteksiAnomali(
            riwayat=riwayat_lain,
            nominal_baru=nominal,
            kategori_konteks=kat.nama_kategori,
        )
    else:
        trx.is_anomali = False

    db.session.commit()
    flash("Transaksi berhasil diperbarui.", "success")
    return redirect(url_for("transaksi.daftar_transaksi"))


@transaksi_bp.route("/transaksi/hapus/<id_transaksi>", methods=["POST"])
@role_required("user")
def hapus_transaksi(id_transaksi: str):
    trx = db.session.get(Transaksi, id_transaksi)
    if not trx or trx.id_pengguna != current_user.id_pengguna:
        flash("Transaksi tidak ditemukan.", "danger")
        return redirect(url_for("transaksi.daftar_transaksi")), 404

    db.session.delete(trx)
    db.session.commit()
    flash("Transaksi berhasil dihapus.", "success")
    return redirect(url_for("transaksi.daftar_transaksi"))
