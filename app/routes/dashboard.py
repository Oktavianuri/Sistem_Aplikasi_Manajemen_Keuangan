import json
from datetime import date, datetime
from flask import Blueprint, render_template, redirect, url_for, request
from flask_login import login_required, login_user, current_user
from app.models import Pengguna, Transaksi
from app.services.analitik_service import AnalitikService

dashboard_bp = Blueprint("dashboard", __name__)

NAMA_BULAN = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember"
]


def _geser_bulan(tahun: int, bulan: int, delta: int) -> tuple[int, int]:
    total = tahun * 12 + (bulan - 1) + delta
    return total // 12, (total % 12) + 1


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
    bulan_param = request.args.get("bulan", "").strip()
    tahun_aktif, bulan_aktif = sekarang.year, sekarang.month
    if bulan_param:
        try:
            parts = bulan_param.split("-")
            if len(parts) == 2:
                t_val, b_val = int(parts[0]), int(parts[1])
                if 2000 <= t_val <= 2100 and 1 <= b_val <= 12:
                    tahun_aktif, bulan_aktif = t_val, b_val
        except ValueError:
            pass

    prev_t, prev_b = _geser_bulan(tahun_aktif, bulan_aktif, -1)
    next_t, next_b = _geser_bulan(tahun_aktif, bulan_aktif, 1)
    bulan_aktif_str = f"{tahun_aktif:04d}-{bulan_aktif:02d}"
    prev_bulan_str = f"{prev_t:04d}-{prev_b:02d}"
    next_bulan_str = f"{next_t:04d}-{next_b:02d}"
    is_bulan_ini = (tahun_aktif == sekarang.year and bulan_aktif == sekarang.month)

    label_bulan = f"{NAMA_BULAN[bulan_aktif]} {tahun_aktif}"

    riwayat = (
        Transaksi.query
        .filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Transaksi.tanggal.asc())
        .all()
    )

    transaksi_bulan_ini = [
        t for t in riwayat
        if t.tanggal.month == bulan_aktif and t.tanggal.year == tahun_aktif
    ]

    pemasukan = sum(t.nominal for t in transaksi_bulan_ini if t.jenis_transaksi == "pemasukan")
    pengeluaran = sum(t.nominal for t in transaksi_bulan_ini if t.jenis_transaksi == "pengeluaran")
    saldo_aktual = pemasukan - pengeluaran

    ref_date = date.today() if is_bulan_ini else date(tahun_aktif, bulan_aktif, 1)
    hasil_prediksi = AnalitikService.hitungPrediksiSaldo(
        transaksi_bulan_ini, tanggal_referensi=date.today() if not is_bulan_ini and (tahun_aktif, bulan_aktif) < (sekarang.year, sekarang.month) else ref_date
    )
    status_risiko = hasil_prediksi.get("status_risiko", "Belum Cukup Data")
    prediksi_saldo = hasil_prediksi.get("prediksi_saldo_akhir", saldo_aktual)
    burn_rate = hasil_prediksi.get("burn_rate", 0)
    saran_belanja = hasil_prediksi.get("saran_belanja_harian", 0)

    anomali_list = []
    for idx, t in enumerate(reversed(transaksi_bulan_ini)):
        if t.jenis_transaksi == "pengeluaran" and t.is_anomali:
            anomali_list.append({
                "tanggal": t.tanggal.strftime("%d %b"),
                "deskripsi": t.deskripsi,
                "nominal": t.nominal,
                "kategori": t.kategori.nama_kategori if t.kategori else "Lainnya",
                "tingkat": "warning" if idx % 2 == 0 else "danger",
            })
        if len(anomali_list) == 3:
            break

    nlp_logs = []
    for t in reversed(transaksi_bulan_ini):
        pred_info = AnalitikService.prediksiKategoriNLP(
            t.deskripsi, jenis_transaksi=t.jenis_transaksi
        )
        conf_pct = int(round((pred_info.get("confidence") or 0.0) * 100))
        nlp_logs.append({
            "deskripsi": t.deskripsi,
            "kategori": pred_info.get("kategori") or t.kategori_prediksi or "Belanja Kebutuhan",
            "confidence": conf_pct,
        })
        if len(nlp_logs) == 4:
            break

    transaksi_terakhir = list(reversed(transaksi_bulan_ini))[:5]
    chart_aktual = hasil_prediksi.get("chart_aktual", [])
    indeks_batas_aktual = next(
        (i for i in range(len(chart_aktual) - 1, -1, -1) if chart_aktual[i] is not None),
        -1
    )

    chart_payload = json.dumps({
        "labels": hasil_prediksi.get("chart_labels", []),
        "aktual": chart_aktual,
        "prediksi": hasil_prediksi.get("chart_prediksi", []),
        "batas": indeks_batas_aktual,
    })

    return render_template(
        "dashboard.html",
        label_bulan=label_bulan,
        bulan_aktif=bulan_aktif_str,
        prev_bulan=prev_bulan_str,
        next_bulan=next_bulan_str,
        is_bulan_ini=is_bulan_ini,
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
        chart_payload=chart_payload,
    )
