import json
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for
from flask_login import login_required, login_user, current_user
from app.models import Pengguna, Transaksi
from app.services.analitik_service import AnalitikService

dashboard_bp = Blueprint("dashboard", __name__)

NAMA_BULAN = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember"
]


@dashboard_bp.route("/demo")
def demo_preview():
    user = Pengguna.query.filter_by(username="hida").first()
    if user:
        login_user(user)
    return redirect(url_for("dashboard.dashboard"))


@dashboard_bp.route("/dashboard")
@login_required
def dashboard():
    sekarang = datetime.now()
    label_bulan = f"{NAMA_BULAN[sekarang.month]} {sekarang.year}"

    riwayat = (
        Transaksi.query
        .filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Transaksi.tanggal.asc())
        .all()
    )

    transaksi_bulan_ini = [
        t for t in riwayat
        if t.tanggal.month == sekarang.month and t.tanggal.year == sekarang.year
    ]

    pemasukan = sum(t.nominal for t in transaksi_bulan_ini if t.jenis_transaksi == "pemasukan")
    pengeluaran = sum(t.nominal for t in transaksi_bulan_ini if t.jenis_transaksi == "pengeluaran")
    saldo_aktual = pemasukan - pengeluaran

    hasil_prediksi = AnalitikService.hitungPrediksiSaldo(transaksi_bulan_ini)
    status_risiko = hasil_prediksi.get("status_risiko", "Belum Cukup Data")
    prediksi_saldo = hasil_prediksi.get("prediksi_saldo_akhir", saldo_aktual)
    burn_rate = hasil_prediksi.get("burn_rate", 0)
    saran_belanja = hasil_prediksi.get("saran_belanja_harian", 0)

    anomali_list = [
        {
            "tanggal": t.tanggal.strftime("%d %b"),
            "deskripsi": t.deskripsi,
            "nominal": t.nominal,
            "kategori": t.kategori.nama_kategori if t.kategori else "Lainnya",
        }
        for t in reversed(transaksi_bulan_ini)
        if t.jenis_transaksi == "pengeluaran" and t.is_anomali
    ][:3]

    nlp_logs = []
    for t in reversed(transaksi_bulan_ini):
        if t.kategori_prediksi:
            nlp_logs.append({
                "deskripsi": t.deskripsi,
                "kategori": t.kategori_prediksi,
                "confidence": 95,
            })
        if len(nlp_logs) == 4:
            break

    transaksi_terakhir = list(reversed(transaksi_bulan_ini))[:5]

    return render_template(
        "dashboard.html",
        label_bulan=label_bulan,
        pemasukan=pemasukan,
        pengeluaran=pengeluaran,
        saldo_aktual=saldo_aktual,
        status_risiko=status_risiko,
        prediksi_saldo=prediksi_saldo,
        burn_rate=burn_rate,
        saran_belanja=saran_belanja,
        anomali_list=anomali_list,
        nlp_logs=nlp_logs,
        transaksi_terakhir=transaksi_terakhir,
        chart_labels=json.dumps(hasil_prediksi.get("chart_labels", [])),
        chart_aktual=json.dumps(hasil_prediksi.get("chart_aktual", [])),
        chart_prediksi=json.dumps(hasil_prediksi.get("chart_prediksi", [])),
    )
