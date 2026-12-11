"""Blueprint Dashboard Prediksi Saldo, Status Risiko, dan Alert Anomali (Hida)."""

from collections import defaultdict
from datetime import date, datetime

from flask import Blueprint, render_template, request
from flask_login import current_user

from app import analitik_service
from app.models import Transaksi
from app.routes.auth_kategori import role_required

dashboard_bp = Blueprint("dashboard", __name__)


def _periode_sebelumnya(periode: str) -> str:
    tahun, bulan = map(int, periode.split("-"))
    if bulan == 1:
        return f"{tahun - 1}-12"
    return f"{tahun}-{bulan - 1:02d}"


@dashboard_bp.route("/dashboard")
@role_required("user")
def index():
    semua_trx = (
        Transaksi.query.filter_by(id_pengguna=current_user.id_pengguna)
        .order_by(Transaksi.tanggal.desc(), Transaksi.id_transaksi.desc())
        .all()
    )

    periode_berisi = sorted(
        {t.tanggal.strftime("%Y-%m") for t in semua_trx}, reverse=True
    )
    bulan_ini = date.today().strftime("%Y-%m")
    daftar_periode = list(periode_berisi)
    if bulan_ini not in daftar_periode:
        daftar_periode.insert(0, bulan_ini)

    periode_aktif = request.args.get("periode", "").strip()
    if not periode_aktif:
        # Jika bulan kalender sekarang kosong namun user punya histori transaksi, tampilkan periode terisi terkini
        trx_bulan_ini = [
            t for t in semua_trx if t.tanggal.strftime("%Y-%m") == bulan_ini
        ]
        if trx_bulan_ini or not periode_berisi:
            periode_aktif = bulan_ini
        else:
            periode_aktif = periode_berisi[0]

    trx_periode = [
        t for t in semua_trx if t.tanggal.strftime("%Y-%m") == periode_aktif
    ]
    ref_prediksi = date.today()
    if trx_periode and periode_aktif < bulan_ini:
        max_tgl = max(t.tanggal for t in trx_periode)
        if max_tgl.day <= 24:
            ref_prediksi = max_tgl

    prediksi = analitik_service.hitungPrediksiSaldo(
        trx_periode, tanggal_referensi=ref_prediksi
    )

    # Hitung perbandingan pemasukan bulan sebelumnya secara jujur (hanya jika tersedia)
    periode_lalu = _periode_sebelumnya(periode_aktif)
    pemasukan_lalu = sum(
        t.nominal
        for t in semua_trx
        if t.tanggal.strftime("%Y-%m") == periode_lalu
        and t.jenis_transaksi == "pemasukan"
    )
    delta_pemasukan_pct = None
    if pemasukan_lalu > 0 and prediksi["total_pemasukan"] > 0:
        delta_pemasukan_pct = round(
            ((prediksi["total_pemasukan"] - pemasukan_lalu) / pemasukan_lalu) * 100, 1
        )

    # Daftar anomali pada periode aktif beserta penjelasan deviasi per user/kategori
    anomali_list = []
    for trx in trx_periode:
        if trx.is_anomali:
            riwayat_pembanding = [
                item for item in semua_trx if item.id_transaksi != trx.id_transaksi
            ]
            kat_nama = trx.kategori.nama_kategori if trx.kategori else "Umum"
            detail = analitik_service.evaluasi_anomali_detail(
                riwayat=riwayat_pembanding,
                nominal_baru=trx.nominal,
                kategori_konteks=kat_nama,
            )
            anomali_list.append(
                {
                    "transaksi": trx,
                    "kategori": kat_nama,
                    "alasan": detail["alasan"],
                    "basis": detail["basis"],
                }
            )

    # [NOTE: Sorotan Kategori Pengeluaran Terbesar (mendukung Tabel 2.5 & konteks catatan dosen).]
    total_keluar_per_kat: dict[str, float] = defaultdict(float)
    for trx in trx_periode:
        if trx.jenis_transaksi == "pengeluaran":
            kat_nama = trx.kategori.nama_kategori if trx.kategori else "Lainnya"
            total_keluar_per_kat[kat_nama] += trx.nominal

    total_pengeluaran = max(prediksi["total_pengeluaran"], 1.0)
    sorotan_kategori = [
        {
            "nama": nama,
            "total": round(nominal, 2),
            "persen": round((nominal / total_pengeluaran) * 100, 1),
        }
        for nama, nominal in sorted(
            total_keluar_per_kat.items(), key=lambda x: x[1], reverse=True
        )[:4]
    ]

    transaksi_terbaru = trx_periode[:5]

    return render_template(
        "dashboard.html",
        periode_aktif=periode_aktif,
        daftar_periode=daftar_periode,
        prediksi=prediksi,
        delta_pemasukan_pct=delta_pemasukan_pct,
        anomali_list=anomali_list,
        sorotan_kategori=sorotan_kategori,
        transaksi_terbaru=transaksi_terbaru,
        nama_depan=current_user.nama_lengkap.split()[0],
    )
