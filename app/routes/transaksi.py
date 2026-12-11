"""Blueprint pengelolaan transaksi harian (CRUD) dan endpoint Live Auto-Kategorisasi NLP."""

from datetime import date, datetime

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from app import db
from app.models import Kategori, Transaksi, ensure_default_seed
from app.services.analitik_service import AnalitikService

transaksi_bp = Blueprint("transaksi", __name__)


def _daftar_kategori_pengguna(id_pengguna: str) -> list[Kategori]:
    ensure_default_seed()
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
    ensure_default_seed()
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
    hasil = AnalitikService.prediksiKategoriNLP(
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
            "is_low_confidence": hasil.get("is_low_confidence", False),
            "alternatif": hasil.get("top_k", []),
        }
    )


@transaksi_bp.route("/transaksi", methods=["GET", "POST"])
@login_required
def transaksi():
    """Halaman daftar & tambah transaksi harian (kompatibel dengan transaksi.html)."""
    if request.method == "POST":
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
            return redirect(url_for("transaksi.transaksi"))

        kat = db.session.get(Kategori, id_kategori)
        if not kat or (
            kat.id_pengguna is not None and kat.id_pengguna != current_user.id_pengguna
        ):
            flash("Kategori yang dipilih tidak valid untuk akun Anda.", "danger")
            return redirect(url_for("transaksi.transaksi"))

        riwayat_user = (
            Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna)
            .order_by(Transaksi.tanggal.desc())
            .all()
        )

        hasil_nlp = AnalitikService.prediksiKategoriNLP(
            deskripsi=deskripsi,
            riwayat_user=riwayat_user,
            jenis_transaksi=jenis,
        )
        kategori_prediksi = hasil_nlp["kategori"]

        is_anomali = False
        alasan_anomali = ""
        if jenis == "pengeluaran":
            hasil_anomali = AnalitikService.evaluasi_anomali_detail(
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

        return redirect(url_for("transaksi.transaksi"))

    kata_kunci = request.args.get("q", "").strip()
    filter_jenis = request.args.get("jenis", "").strip()
    filter_kat = request.args.get("kategori", "").strip()

    query = Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna)
    if kata_kunci:
        query = query.filter(Transaksi.deskripsi.ilike(f"%{kata_kunci}%"))
    if filter_jenis in ("pemasukan", "pengeluaran"):
        query = query.filter_by(jenis_transaksi=filter_jenis)
    if filter_kat:
        query = query.filter_by(id_kategori=filter_kat)

    riwayat = query.order_by(
        Transaksi.tanggal.desc(), Transaksi.id_transaksi.desc()
    ).all()
    daftar_kategori = _daftar_kategori_pengguna(current_user.id_pengguna)

    return render_template(
        "transaksi.html",
        riwayat=riwayat,
        daftar_kategori=daftar_kategori,
        hari_ini=date.today().isoformat(),
        kata_kunci=kata_kunci,
        filter_jenis=filter_jenis,
        filter_kat=filter_kat,
    )


@transaksi_bp.route("/transaksi/edit/<id_transaksi>", methods=["POST"])
@login_required
def edit_transaksi(id_transaksi: str):
    trx = db.session.get(Transaksi, id_transaksi)
    if not trx or trx.id_pengguna != current_user.id_pengguna:
        flash("Transaksi tidak ditemukan.", "danger")
        return redirect(url_for("transaksi.transaksi"))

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
        return redirect(url_for("transaksi.transaksi"))

    kat = db.session.get(Kategori, id_kategori)
    if not kat or (
        kat.id_pengguna is not None and kat.id_pengguna != current_user.id_pengguna
    ):
        flash("Kategori tidak valid.", "danger")
        return redirect(url_for("transaksi.transaksi"))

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
    trx.kategori_prediksi = AnalitikService.prediksiKategoriNLP(
        deskripsi=deskripsi, riwayat_user=riwayat_lain, jenis_transaksi=jenis
    )["kategori"]

    if jenis == "pengeluaran":
        trx.is_anomali = AnalitikService.deteksiAnomali(
            riwayat=riwayat_lain,
            nominal_baru=nominal,
            kategori_konteks=kat.nama_kategori,
        )
    else:
        trx.is_anomali = False

    db.session.commit()
    flash("Transaksi berhasil diperbarui.", "success")
    return redirect(url_for("transaksi.transaksi"))


@transaksi_bp.route("/transaksi/hapus/<id_transaksi>", methods=["POST"])
@login_required
def hapus_transaksi(id_transaksi: str):
    trx = db.session.get(Transaksi, id_transaksi)
    if not trx or trx.id_pengguna != current_user.id_pengguna:
        flash("Transaksi tidak ditemukan.", "danger")
        return redirect(url_for("transaksi.transaksi"))

    db.session.delete(trx)
    db.session.commit()
    flash("Transaksi berhasil dihapus.", "success")
    return redirect(url_for("transaksi.transaksi"))
