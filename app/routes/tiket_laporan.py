"""Blueprint Ticketing Keluhan (User/CS) dan Rekapitulasi Laporan Bulanan Otomatis (Daffa)."""

import csv
import io
from datetime import date, datetime
from pathlib import Path
import uuid

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from werkzeug.utils import secure_filename

from app.models import LaporanBulanan, Pengguna, TiketKeluhan, Transaksi, db
from app.routes.auth_kategori import role_required

tiket_laporan_bp = Blueprint("tiket_laporan", __name__)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


def _allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def generate_rekap_bulanan(
    app_instance=None, periode_bulan: str | None = None, id_pengguna: str | None = None
) -> list[LaporanBulanan]:
    """Fungsi Aktor Waktu (Scheduler) untuk merekap pemasukan, pengeluaran, saldo akhir, dan anomali per akun."""
    target_periode = periode_bulan or date.today().strftime("%Y-%m")

    def _run_rekap() -> list[LaporanBulanan]:
        if id_pengguna:
            users = Pengguna.query.filter_by(id_pengguna=id_pengguna).all()
        else:
            users = Pengguna.query.filter_by(tipe_pengguna="user").all()

        hasil: list[LaporanBulanan] = []
        for user in users:
            trx_list = [
                t
                for t in Transaksi.query.filter_by(id_pengguna=user.id_pengguna).all()
                if t.tanggal.strftime("%Y-%m") == target_periode
            ]
            total_masuk = sum(
                t.nominal for t in trx_list if t.jenis_transaksi == "pemasukan"
            )
            total_keluar = sum(
                t.nominal for t in trx_list if t.jenis_transaksi == "pengeluaran"
            )
            saldo_akhir = total_masuk - total_keluar
            jumlah_anomali = sum(1 for t in trx_list if t.is_anomali)

            laporan = LaporanBulanan.query.filter_by(
                id_pengguna=user.id_pengguna, periode_bulan=target_periode
            ).first()
            if laporan is None:
                laporan = LaporanBulanan(
                    id_pengguna=user.id_pengguna,
                    periode_bulan=target_periode,
                )
                db.session.add(laporan)

            laporan.total_pemasukan = round(total_masuk, 2)
            laporan.total_pengeluaran = round(total_keluar, 2)
            laporan.saldo_akhir = round(saldo_akhir, 2)
            laporan.jumlah_anomali = int(jumlah_anomali)
            laporan.tanggal_cetak = date.today()
            hasil.append(laporan)

        db.session.commit()
        return hasil

    if app_instance is not None:
        with app_instance.app_context():
            return _run_rekap()
    return _run_rekap()


# ------------------------------------------------------------------
# LAYANAN KELUHAN / TICKETING (FR-07 & FR-08)
# ------------------------------------------------------------------
@tiket_laporan_bp.route("/keluhan", methods=["GET"])
@login_required
def keluhan():
    if current_user.tipe_pengguna in ("cs", "admin"):
        status_filter = request.args.get("status", "").strip()
        query = TiketKeluhan.query
        if status_filter in ("Menunggu Respons", "Diproses", "Selesai"):
            query = query.filter_by(status=status_filter)
        daftar_tiket = query.order_by(TiketKeluhan.tanggal_dibuat.desc()).all()
        return render_template(
            "keluhan_admin.html",
            mode="cs",
            daftar_tiket=daftar_tiket,
            status_filter=status_filter,
            daftar_pengguna=[],
            kategori_bawaan=[],
        )

    daftar_tiket = (
        TiketKeluhan.query.filter_by(id_pembuat=current_user.id_pengguna)
        .order_by(TiketKeluhan.tanggal_dibuat.desc())
        .all()
    )
    return render_template(
        "keluhan_admin.html",
        mode="user",
        daftar_tiket=daftar_tiket,
        status_filter="",
        daftar_pengguna=[],
        kategori_bawaan=[],
    )


@tiket_laporan_bp.route("/keluhan/buat", methods=["POST"])
@role_required("user")
def buat_keluhan():
    kategori_kendala = request.form.get("kategori_kendala", "").strip()
    deskripsi_masalah = request.form.get("deskripsi_masalah", "").strip()

    if not kategori_kendala or not deskripsi_masalah:
        flash("Kategori kendala dan deskripsi masalah wajib diisi.", "danger")
        return redirect(url_for("tiket_laporan.keluhan")), 400

    file_lampiran_path = None
    file_obj = request.files.get("file_lampiran")
    if file_obj and file_obj.filename:
        if not _allowed_file(file_obj.filename):
            flash("Format lampiran hanya mendukung PNG, JPG, JPEG, atau WEBP.", "danger")
            return redirect(url_for("tiket_laporan.keluhan")), 400
        nama_aman = secure_filename(file_obj.filename)
        nama_unik = f"{uuid.uuid4().hex[:8]}_{nama_aman}"
        upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
        upload_dir.mkdir(parents=True, exist_ok=True)
        file_obj.save(upload_dir / nama_unik)
        file_lampiran_path = f"uploads/{nama_unik}"

    no_tiket = f"TKT-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    tiket = TiketKeluhan(
        no_tiket=no_tiket,
        id_pembuat=current_user.id_pengguna,
        kategori_kendala=kategori_kendala,
        deskripsi_masalah=deskripsi_masalah,
        status="Menunggu Respons",
        file_lampiran=file_lampiran_path,
    )
    db.session.add(tiket)
    db.session.commit()

    flash(f"Tiket keluhan {no_tiket} berhasil dikirim.", "success")
    return redirect(url_for("tiket_laporan.keluhan"))


@tiket_laporan_bp.route("/cs/tiket/<no_tiket>", methods=["POST"])
@role_required("cs", "admin")
def respons_tiket(no_tiket: str):
    tiket = db.session.get(TiketKeluhan, no_tiket)
    if not tiket:
        flash("Tiket keluhan tidak ditemukan.", "danger")
        return redirect(url_for("tiket_laporan.keluhan")), 404

    balasan_cs = request.form.get("balasan_cs", "").strip()
    status_baru = request.form.get("status", "").strip()
    if status_baru not in ("Menunggu Respons", "Diproses", "Selesai"):
        flash("Status tiket tidak valid.", "danger")
        return redirect(url_for("tiket_laporan.keluhan")), 400

    if balasan_cs:
        tiket.balasan_cs = balasan_cs
    tiket.status = status_baru
    tiket.id_penangan = current_user.id_pengguna
    db.session.commit()

    flash(f"Tiket {no_tiket} diperbarui menjadi '{status_baru}'.", "success")
    return redirect(url_for("tiket_laporan.keluhan"))


# ------------------------------------------------------------------
# ARSIP & EKSPOR LAPORAN BULANAN (FR-10)
# ------------------------------------------------------------------
@tiket_laporan_bp.route("/laporan", methods=["GET"])
@role_required("user")
def laporan():
    semua_trx = Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna).all()
    semua_arsip = (
        LaporanBulanan.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(LaporanBulanan.periode_bulan.desc())
        .all()
    )

    daftar_periode = sorted(
        {t.tanggal.strftime("%Y-%m") for t in semua_trx}
        | {a.periode_bulan for a in semua_arsip}
        | {date.today().strftime("%Y-%m")},
        reverse=True,
    )

    periode_aktif = request.args.get("periode", "").strip() or daftar_periode[0]
    arsip_aktif = LaporanBulanan.query.filter_by(
        id_pengguna=current_user.id_pengguna, periode_bulan=periode_aktif
    ).first()

    if arsip_aktif is None:
        arsip_aktif = generate_rekap_bulanan(
            periode_bulan=periode_aktif, id_pengguna=current_user.id_pengguna
        )[0]

    trx_periode = [
        t
        for t in sorted(semua_trx, key=lambda x: x.tanggal, reverse=True)
        if t.tanggal.strftime("%Y-%m") == periode_aktif
    ]

    return render_template(
        "laporan.html",
        periode_aktif=periode_aktif,
        daftar_periode=daftar_periode,
        arsip=arsip_aktif,
        transaksi_list=trx_periode,
    )


@tiket_laporan_bp.route("/laporan/generate", methods=["POST"])
@role_required("user")
def trigger_rekap_manual():
    periode = request.form.get("periode", "").strip() or date.today().strftime("%Y-%m")
    generate_rekap_bulanan(
        periode_bulan=periode, id_pengguna=current_user.id_pengguna
    )
    flash(f"Rekapitulasi laporan periode {periode} berhasil diperbarui.", "success")
    return redirect(url_for("tiket_laporan.laporan", periode=periode))


@tiket_laporan_bp.route("/laporan/ekspor/csv", methods=["GET"])
@role_required("user")
def ekspor_csv():
    periode = request.args.get("periode", "").strip() or date.today().strftime("%Y-%m")
    arsip = LaporanBulanan.query.filter_by(
        id_pengguna=current_user.id_pengguna, periode_bulan=periode
    ).first()
    if arsip is None:
        arsip = generate_rekap_bulanan(
            periode_bulan=periode, id_pengguna=current_user.id_pengguna
        )[0]

    trx_list = [
        t
        for t in Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Transaksi.tanggal.asc())
        .all()
        if t.tanggal.strftime("%Y-%m") == periode
    ]

    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(["LAPORAN KEUANGAN BULANAN - KEUANGANPREDIKTIF"])
    writer.writerow(["Pemilik Akun", current_user.nama_lengkap])
    writer.writerow(["Periode", periode])
    writer.writerow(["Total Pemasukan", arsip.total_pemasukan])
    writer.writerow(["Total Pengeluaran", arsip.total_pengeluaran])
    writer.writerow(["Saldo Akhir", arsip.saldo_akhir])
    writer.writerow(["Jumlah Transaksi Anomali", arsip.jumlah_anomali])
    writer.writerow([])
    writer.writerow(
        [
            "Tanggal",
            "Jenis Transaksi",
            "Kategori",
            "Deskripsi",
            "Nominal (IDR)",
            "Prediksi NLP",
            "Status Anomali",
        ]
    )
    for t in trx_list:
        writer.writerow(
            [
                t.tanggal.isoformat(),
                t.jenis_transaksi,
                t.kategori.nama_kategori if t.kategori else "-",
                t.deskripsi,
                t.nominal,
                t.kategori_prediksi or "-",
                "Anomali" if t.is_anomali else "Normal",
            ]
        )

    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=laporan_keuangan_{periode}.csv"
        },
    )


@tiket_laporan_bp.route("/laporan/ekspor/pdf", methods=["GET"])
@role_required("user")
def ekspor_pdf():
    periode = request.args.get("periode", "").strip() or date.today().strftime("%Y-%m")
    arsip = LaporanBulanan.query.filter_by(
        id_pengguna=current_user.id_pengguna, periode_bulan=periode
    ).first()
    if arsip is None:
        arsip = generate_rekap_bulanan(
            periode_bulan=periode, id_pengguna=current_user.id_pengguna
        )[0]

    trx_list = [
        t
        for t in Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Transaksi.tanggal.asc())
        .all()
        if t.tanggal.strftime("%Y-%m") == periode
    ]

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(
        0,
        10,
        "Laporan Keuangan Bulanan - KeuanganPrediktif",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        6,
        f"Pemilik Akun   : {current_user.nama_lengkap}",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.cell(
        0,
        6,
        f"Periode Bulan  : {periode}",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.cell(
        0,
        6,
        f"Tanggal Cetak  : {arsip.tanggal_cetak.isoformat()}",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "Ringkasan Arus Kas", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        6,
        f"Total Pemasukan  : Rp {arsip.total_pemasukan:,.0f}".replace(",", "."),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.cell(
        0,
        6,
        f"Total Pengeluaran: Rp {arsip.total_pengeluaran:,.0f}".replace(",", "."),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.cell(
        0,
        6,
        f"Saldo Akhir      : Rp {arsip.saldo_akhir:,.0f}".replace(",", "."),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.cell(
        0,
        6,
        f"Transaksi Anomali: {arsip.jumlah_anomali} transaksi",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(26, 7, "Tanggal", border=1)
    pdf.cell(26, 7, "Jenis", border=1)
    pdf.cell(40, 7, "Kategori", border=1)
    pdf.cell(52, 7, "Deskripsi", border=1)
    pdf.cell(28, 7, "Nominal", border=1)
    pdf.cell(18, 7, "Anomali", border=1, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_font("Helvetica", "", 9)
    if not trx_list:
        pdf.cell(
            190,
            8,
            "Tidak ada transaksi tercatat pada periode ini (Nihil).",
            border=1,
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
    else:
        for t in trx_list:
            kat_nama = (t.kategori.nama_kategori if t.kategori else "-")[:19]
            desk = (t.deskripsi or "")[:25]
            nom_txt = f"Rp {t.nominal:,.0f}".replace(",", ".")
            pdf.cell(26, 7, t.tanggal.isoformat(), border=1)
            pdf.cell(26, 7, t.jenis_transaksi.capitalize(), border=1)
            pdf.cell(40, 7, kat_nama, border=1)
            pdf.cell(52, 7, desk, border=1)
            pdf.cell(28, 7, nom_txt, border=1)
            pdf.cell(
                18,
                7,
                "Ya" if t.is_anomali else "Tidak",
                border=1,
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )

    pdf_bytes = bytes(pdf.output())
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"laporan_keuangan_{periode}.pdf",
    )
