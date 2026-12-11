"""Generator data simulasi transaksi 1-3 bulan (sinkron dengan 12 kategori NLP perbaikan)."""

from datetime import date, timedelta
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app, db
from app.models import Kategori, Pengguna, TiketKeluhan, Transaksi, ensure_default_seed
from app.routes.tiket_laporan import generate_rekap_bulanan
from app.services.analitik_service import AnalitikService


def seed_simulasi(username: str = "hida", reset_user_trx: bool = True) -> dict:
    """Mengisi data simulasi realistis mencakup 12 kategori harian & outlier terkontrol."""
    app = create_app()
    with app.app_context():
        ensure_default_seed()

        user = Pengguna.query.filter_by(username=username).first()
        if not user:
            user = Pengguna.query.filter_by(tipe_pengguna="user").first()
        if not user:
            raise RuntimeError(f"Akun demo '{username}' tidak ditemukan.")

        if reset_user_trx:
            Transaksi.query.filter_by(id_pengguna=user.id_pengguna).delete()
            db.session.commit()

        kategori_map = {
            k.nama_kategori: k.id_kategori
            for k in Kategori.query.filter(Kategori.id_pengguna.is_(None)).all()
        }

        today = date.today()
        bulan_ini_awal = today.replace(day=1)
        bulan_lalu_akhir = bulan_ini_awal - timedelta(days=1)
        bulan_lalu_awal = bulan_lalu_akhir.replace(day=1)
        dua_bulan_lalu_akhir = bulan_lalu_awal - timedelta(days=1)
        dua_bulan_lalu_awal = dua_bulan_lalu_akhir.replace(day=1)
        tiga_bulan_lalu_akhir = dua_bulan_lalu_awal - timedelta(days=1)
        tiga_bulan_lalu_awal = tiga_bulan_lalu_akhir.replace(day=1)

        if today.day < 5:
            awal_utama = bulan_lalu_awal
            batas_akhir_utama = bulan_lalu_akhir
            awal_pembanding = dua_bulan_lalu_awal
            awal_historis = tiga_bulan_lalu_awal
        else:
            awal_utama = bulan_ini_awal
            batas_akhir_utama = today
            awal_pembanding = bulan_lalu_awal
            awal_historis = dua_bulan_lalu_awal

        data_historis = [
            (awal_historis, "pemasukan", "Pemasukan", 4000000, "gaji bulanan karyawan kantor masuk"),
            (awal_historis + timedelta(days=1), "pengeluaran", "Tagihan & Utilitas", 950000, "bayar sewa kamar kos bulanan"),
            (awal_historis + timedelta(days=2), "pengeluaran", "Tabungan & Investasi", 500000, "top up reksadana bibit dana darurat"),
            (awal_historis + timedelta(days=3), "pengeluaran", "Tagihan & Utilitas", 175000, "bayar langganan internet wifi indihome"),
            (awal_historis + timedelta(days=5), "pengeluaran", "Tagihan & Utilitas", 140000, "bayar token listrik pln prabayar"),
            (awal_historis + timedelta(days=8), "pengeluaran", "Makanan & Minuman", 25000, "makan siang di warteg bahari"),
            (awal_historis + timedelta(days=10), "pengeluaran", "Sosial, Keluarga & Donasi", 300000, "kirim uang bulanan ke orang tua"),
            (awal_historis + timedelta(days=12), "pengeluaran", "Belanja Kebutuhan", 190000, "belanja kebutuhan rumah tangga bulanan"),
            (awal_historis + timedelta(days=15), "pengeluaran", "Transportasi", 28000, "isi bensin pertalite spbu motor"),
            (awal_historis + timedelta(days=18), "pengeluaran", "Perawatan Diri & Fashion", 45000, "potong rambut di barbershop"),
            (awal_historis + timedelta(days=20), "pengeluaran", "Utang, Cicilan & Keuangan", 250000, "bayar cicilan spaylater bulanan"),
        ]

        data_pembanding = [
            (awal_pembanding, "pemasukan", "Pemasukan", 4200000, "gaji pokok bulanan masuk rekening"),
            (awal_pembanding + timedelta(days=1), "pengeluaran", "Tagihan & Utilitas", 950000, "bayar sewa kamar kos bulanan"),
            (awal_pembanding + timedelta(days=2), "pengeluaran", "Tagihan & Utilitas", 180000, "bayar langganan internet wifi indihome"),
            (awal_pembanding + timedelta(days=3), "pengeluaran", "Tabungan & Investasi", 500000, "beli emas antam dan reksadana bibit"),
            (awal_pembanding + timedelta(days=4), "pengeluaran", "Tagihan & Utilitas", 150000, "bayar token listrik pln prabayar"),
            (awal_pembanding + timedelta(days=5), "pengeluaran", "Makanan & Minuman", 25000, "makan siang di warteg bahari"),
            (awal_pembanding + timedelta(days=7), "pengeluaran", "Transportasi", 30000, "bensin 30k pertalite"),
            (awal_pembanding + timedelta(days=10), "pengeluaran", "Makanan & Minuman", 32000, "beli ayam geprek sambal bawang"),
            (awal_pembanding + timedelta(days=12), "pengeluaran", "Sosial, Keluarga & Donasi", 150000, "amplop kondangan nikahan teman"),
            (awal_pembanding + timedelta(days=14), "pengeluaran", "Belanja Kebutuhan", 185000, "belanja bulanan indomaret sabun deterjen"),
            (awal_pembanding + timedelta(days=16), "pengeluaran", "Perawatan Diri & Fashion", 120000, "beli skincare sunscreen dan facial wash"),
            (awal_pembanding + timedelta(days=18), "pengeluaran", "Hiburan", 85000, "nonton film bioskop xxi akhir pekan"),
            (awal_pembanding + timedelta(days=20), "pengeluaran", "Utang, Cicilan & Keuangan", 220000, "bayar cicilan kredivo bulan ini"),
            (awal_pembanding + timedelta(days=22), "pengeluaran", "Kesehatan", 65000, "beli vitamin c dan suplemen daya tahan"),
        ]

        data_utama_mentah = [
            (0, "pemasukan", "Pemasukan", 4500000, "gaji bulanan karyawan kantor masuk"),
            (0, "pengeluaran", "Tagihan & Utilitas", 950000, "bayar sewa kamar kos bulanan"),
            (1, "pengeluaran", "Makanan & Minuman", 24000, "makan siang di warteg bahari"),
            (1, "pengeluaran", "Transportasi", 25000, "isi bensin pertalite spbu motor"),
            (2, "pengeluaran", "Makanan & Minuman", 27000, "beli nasi padang lauk rendang siang"),
            (2, "pengeluaran", "Tabungan & Investasi", 400000, "nabung dana darurat di bibit"),
            (3, "pengeluaran", "Makanan & Minuman", 22000, "sarapan bubur ayam komplit pagi"),
            (4, "pengeluaran", "Tagihan & Utilitas", 145000, "bayar token listrik pln prabayar"),
            (5, "pengeluaran", "Makanan & Minuman", 26000, "makan mie ayam pangsit ceker"),
            (5, "pengeluaran", "Belanja Kebutuhan", 35000, "bayar laundry kiloan cuci baju"),
            (6, "pengeluaran", "Makanan & Minuman", 29000, "pesan bakso urat dan es teh manis"),
            (7, "pengeluaran", "Transportasi", 22000, "naik ojek online gojek pulang kerja"),
            (8, "pengeluaran", "Pendidikan & Kerja", 120000, "beli buku referensi pemrograman python"),
            (9, "pengeluaran", "Makanan & Minuman", 25000, "makan siang nasi rames warteg"),
            (9, "pengeluaran", "Sosial, Keluarga & Donasi", 100000, "sedekah jumat dan donasi kitabisa"),
            (10, "pengeluaran", "Belanja Kebutuhan", 210000, "belanja bulanan indomaret sabun deterjen"),
            (10, "pengeluaran", "Perawatan Diri & Fashion", 50000, "potong rambut barbershop"),
            (11, "pengeluaran", "Tagihan & Utilitas", 175000, "bayar langganan internet wifi indihome"),
            (11, "pengeluaran", "Utang, Cicilan & Keuangan", 200000, "bayar tagihan spaylater jatuh tempo"),
            (12, "pengeluaran", "Kesehatan", 75000, "tebus resep obat dokter di apotek k24"),
            (13, "pengeluaran", "Makanan & Minuman", 420000, "traktir makan malam kafe dan restoran bersama teman"),
            (15, "pengeluaran", "Hiburan", 520000, "belanja impulsif tiket konser dan game akhir pekan"),
        ]

        data_utama = [
            (min(awal_utama + timedelta(days=offset), batas_akhir_utama), jns, kat, nom, desk)
            for offset, jns, kat, nom, desk in data_utama_mentah
        ]

        for tgl, jenis, kat_nama, nominal, desk in data_historis + data_pembanding + data_utama:
            riwayat_sebelumnya = Transaksi.query.filter_by(
                id_pengguna=user.id_pengguna
            ).all()
            pred = AnalitikService.prediksiKategoriNLP(
                desk, riwayat_user=riwayat_sebelumnya, jenis_transaksi=jenis
            )["kategori"]
            is_anomali = False
            if jenis == "pengeluaran":
                is_anomali = AnalitikService.deteksiAnomali(
                    riwayat=riwayat_sebelumnya,
                    nominal_baru=nominal,
                    kategori_konteks=kat_nama,
                )

            db.session.add(
                Transaksi(
                    id_pengguna=user.id_pengguna,
                    id_kategori=kategori_map[kat_nama],
                    jenis_transaksi=jenis,
                    nominal=nominal,
                    tanggal=tgl,
                    deskripsi=desk,
                    kategori_prediksi=pred,
                    is_anomali=is_anomali,
                )
            )

        db.session.commit()

        for p_awal in (awal_historis, awal_pembanding, awal_utama):
            generate_rekap_bulanan(
                id_pengguna=user.id_pengguna,
                periode=p_awal.strftime("%Y-%m"),
            )

        if TiketKeluhan.query.count() == 0:
            db.session.add(
                TiketKeluhan(
                    no_tiket="TKT-20261201-DEMO",
                    id_pembuat=user.id_pengguna,
                    kategori_kendala="Pertanyaan Prediksi Kategori",
                    deskripsi_masalah="Deskripsi warung lokal sempat terbaca kategori umum sebelum koreksi manual.",
                    status="Menunggu Respons",
                )
            )
            db.session.commit()

        total_trx = Transaksi.query.filter_by(id_pengguna=user.id_pengguna).count()
        total_anomali = Transaksi.query.filter_by(
            id_pengguna=user.id_pengguna, is_anomali=True
        ).count()
        return {
            "user": user.username,
            "periode_utama": awal_utama.strftime("%Y-%m"),
            "total_transaksi": total_trx,
            "total_anomali": total_anomali,
        }


if __name__ == "__main__":
    hasil = seed_simulasi()
    print(f"Seed simulasi selesai untuk {hasil['user']}: {hasil}")
