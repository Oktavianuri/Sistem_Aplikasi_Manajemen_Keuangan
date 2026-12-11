import csv
import io
from datetime import date, datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, Response
from flask_login import login_required, current_user
from app import db
from app.models import Pengguna, Transaksi, TiketKeluhan, LaporanBulanan

tiket_laporan_bp = Blueprint("tiket_laporan", __name__)


def _buat_nomor_tiket():
    prefix = f"TKT-{datetime.now().strftime('%Y%m')}-"
    jumlah = TiketKeluhan.query.filter(TiketKeluhan.no_tiket.like(f"{prefix}%")).count()
    return f"{prefix}{jumlah + 1:03d}"


@tiket_laporan_bp.route("/keluhan", methods=["GET", "POST"])
@login_required
def keluhan():
    if request.method == "POST":
        kategori_kendala = request.form.get("kategori_kendala", "").strip()
        deskripsi_masalah = request.form.get("deskripsi_masalah", "").strip()

        if not kategori_kendala or not deskripsi_masalah:
            flash("Pilih kategori kendala dan tuliskan detail masalah Anda.", "warning")
            return redirect(url_for("tiket_laporan.keluhan"))

        tiket = TiketKeluhan(
            no_tiket=_buat_nomor_tiket(),
            id_pembuat=current_user.id_pengguna,
            kategori_kendala=kategori_kendala,
            deskripsi_masalah=deskripsi_masalah,
            status="Menunggu Respons",
        )
        db.session.add(tiket)
        db.session.commit()
        flash(f"Tiket keluhan {tiket.no_tiket} berhasil dikirim ke tim CS.", "success")
        return redirect(url_for("tiket_laporan.keluhan"))

    is_staf = current_user.tipe_pengguna in ("admin", "cs")
    if is_staf:
        tiket_list = TiketKeluhan.query.order_by(TiketKeluhan.tanggal_dibuat.desc()).all()
    else:
        tiket_list = (
            TiketKeluhan.query.filter_by(id_pembuat=current_user.id_pengguna)
            .order_by(TiketKeluhan.tanggal_dibuat.desc())
            .all()
        )

    pengguna_list = Pengguna.query.order_by(Pengguna.tanggal_daftar.desc()).all()
    user_map = {u.id_pengguna: u.nama_lengkap for u in pengguna_list}

    return render_template(
        "keluhan_admin.html",
        active_tab="keluhan",
        tiket_list=tiket_list,
        pengguna_list=pengguna_list if current_user.tipe_pengguna == "admin" else [],
        user_map=user_map,
    )


@tiket_laporan_bp.route("/keluhan/balas/<no_tiket>", methods=["POST"])
@login_required
def balas_keluhan(no_tiket):
    if current_user.tipe_pengguna not in ("admin", "cs"):
        flash("Hanya CS atau Admin yang dapat membalas tiket.", "danger")
        return redirect(url_for("tiket_laporan.keluhan"))

    tiket = db.session.get(TiketKeluhan, no_tiket)
    if not tiket:
        flash("Tiket keluhan tidak ditemukan.", "warning")
        return redirect(url_for("tiket_laporan.keluhan"))

    balasan = request.form.get("balasan_cs", "").strip()
    status_baru = request.form.get("status", "Diproses").strip()

    if balasan:
        tiket.balasan_cs = balasan
    if status_baru in ("Menunggu Respons", "Diproses", "Selesai"):
        tiket.status = status_baru
    tiket.id_penangan = current_user.id_pengguna

    db.session.commit()
    flash(f"Tiket {no_tiket} berhasil diperbarui ({tiket.status}).", "success")
    return redirect(url_for("tiket_laporan.keluhan"))


def generate_rekap_bulanan(id_pengguna=None, periode=None):
    """Merekap transaksi bulanan ke tabel LaporanBulanan (manual atau APScheduler)."""
    periode_target = periode or datetime.now().strftime("%Y-%m")
    tahun, bulan = map(int, periode_target.split("-"))

    if id_pengguna:
        daftar_user = [db.session.get(Pengguna, id_pengguna)]
        daftar_user = [u for u in daftar_user if u]
    else:
        daftar_user = Pengguna.query.all()

    for user in daftar_user:
        trx_list = [
            t
            for t in Transaksi.query.filter_by(id_pengguna=user.id_pengguna).all()
            if t.tanggal.year == tahun and t.tanggal.month == bulan
        ]
        pemasukan = sum(t.nominal for t in trx_list if t.jenis_transaksi == "pemasukan")
        pengeluaran = sum(t.nominal for t in trx_list if t.jenis_transaksi == "pengeluaran")
        saldo_akhir = pemasukan - pengeluaran
        jumlah_anomali = sum(1 for t in trx_list if t.jenis_transaksi == "pengeluaran" and t.is_anomali)

        laporan = LaporanBulanan.query.filter_by(
            id_pengguna=user.id_pengguna, periode_bulan=periode_target
        ).first()

        if laporan:
            laporan.total_pemasukan = pemasukan
            laporan.total_pengeluaran = pengeluaran
            laporan.saldo_akhir = saldo_akhir
            laporan.jumlah_anomali = jumlah_anomali
            laporan.tanggal_cetak = date.today()
        else:
            laporan = LaporanBulanan(
                id_pengguna=user.id_pengguna,
                periode_bulan=periode_target,
                total_pemasukan=pemasukan,
                total_pengeluaran=pengeluaran,
                saldo_akhir=saldo_akhir,
                jumlah_anomali=jumlah_anomali,
                tanggal_cetak=date.today(),
            )
            db.session.add(laporan)

    db.session.commit()


@tiket_laporan_bp.route("/laporan", methods=["GET"])
@login_required
def laporan():
    periode_aktif = request.args.get("periode", datetime.now().strftime("%Y-%m")).strip()

    try:
        tahun, bulan = map(int, periode_aktif.split("-"))
    except ValueError:
        sekarang = datetime.now()
        tahun, bulan = sekarang.year, sekarang.month
        periode_aktif = sekarang.strftime("%Y-%m")

    trx_periode = [
        t
        for t in Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Transaksi.tanggal.asc())
        .all()
        if t.tanggal.year == tahun and t.tanggal.month == bulan
    ]

    total_pemasukan = sum(t.nominal for t in trx_periode if t.jenis_transaksi == "pemasukan")
    total_pengeluaran = sum(t.nominal for t in trx_periode if t.jenis_transaksi == "pengeluaran")
    saldo_akhir = total_pemasukan - total_pengeluaran
    jumlah_anomali = sum(1 for t in trx_periode if t.jenis_transaksi == "pengeluaran" and t.is_anomali)

    arsip_list = (
        LaporanBulanan.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(LaporanBulanan.periode_bulan.desc())
        .all()
    )

    return render_template(
        "laporan.html",
        periode_aktif=periode_aktif,
        trx_periode=trx_periode,
        total_pemasukan=total_pemasukan,
        total_pengeluaran=total_pengeluaran,
        saldo_akhir=saldo_akhir,
        jumlah_anomali=jumlah_anomali,
        arsip_list=arsip_list,
    )


@tiket_laporan_bp.route("/laporan/generate", methods=["POST"])
@login_required
def buat_rekap():
    periode = request.form.get("periode", datetime.now().strftime("%Y-%m")).strip()
    generate_rekap_bulanan(id_pengguna=current_user.id_pengguna, periode=periode)
    flash(f"Arsip laporan periode {periode} berhasil dibuat/diperbarui.", "success")
    return redirect(url_for("tiket_laporan.laporan", periode=periode))


@tiket_laporan_bp.route("/laporan/export-csv", methods=["GET"])
@login_required
def export_csv():
    periode = request.args.get("periode", datetime.now().strftime("%Y-%m")).strip()
    try:
        tahun, bulan = map(int, periode.split("-"))
    except ValueError:
        sekarang = datetime.now()
        tahun, bulan = sekarang.year, sekarang.month
        periode = sekarang.strftime("%Y-%m")

    trx_list = [
        t
        for t in Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Transaksi.tanggal.asc())
        .all()
        if t.tanggal.year == tahun and t.tanggal.month == bulan
    ]

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Tanggal", "Deskripsi", "Jenis", "Kategori", "Nominal", "Anomali"])
    for t in trx_list:
        writer.writerow([
            t.tanggal.strftime("%Y-%m-%d"),
            t.deskripsi,
            t.jenis_transaksi,
            t.kategori.nama_kategori if t.kategori else (t.kategori_prediksi or "Umum"),
            int(t.nominal),
            "Ya" if t.is_anomali else "Tidak",
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=laporan_{periode}.csv"},
    )