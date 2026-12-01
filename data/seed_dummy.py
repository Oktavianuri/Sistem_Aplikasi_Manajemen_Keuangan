from datetime import date, timedelta
from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import Pengguna, Kategori, Transaksi

KATEGORI_BAKU = [
    ("Makanan & Minuman", "pengeluaran"),
    ("Transportasi", "pengeluaran"),
    ("Tagihan & Utilitas", "pengeluaran"),
    ("Belanja Kebutuhan", "pengeluaran"),
    ("Hiburan", "pengeluaran"),
    ("Pendidikan & Kerja", "pengeluaran"),
    ("Kesehatan", "pengeluaran"),
    ("Pemasukan", "pemasukan"),
]


def seed():
    app = create_app()
    with app.app_context():
        kat_map = {}
        for nama, jenis in KATEGORI_BAKU:
            kat = Kategori.query.filter_by(nama_kategori=nama, id_pengguna=None).first()
            if not kat:
                kat = Kategori(nama_kategori=nama, jenis_default=jenis, id_pengguna=None)
                db.session.add(kat)
                db.session.flush()
            kat_map[nama] = kat

        user = Pengguna.query.filter_by(username="hida").first()
        if not user:
            user = Pengguna(
                username="hida",
                email="hida@example.com",
                password_hash=generate_password_hash("password123"),
                nama_lengkap="Ulum Hidayah Suryani",
                pekerjaan="Mahasiswa",
                tipe_pengguna="user",
            )
            db.session.add(user)
            db.session.flush()

            hari_ini = date.today()
            awal_bulan = hari_ini.replace(day=1)
            contoh_transaksi = [
                (awal_bulan, "Pemasukan", "pemasukan", 4500000, "Kiriman bulanan & proyek freelance", False),
                (awal_bulan + timedelta(days=1), "Makanan & Minuman", "pengeluaran", 35000, "Makan siang di warteg", False),
                (awal_bulan + timedelta(days=2), "Transportasi", "pengeluaran", 50000, "Isi bensin pertalite", False),
                (awal_bulan + timedelta(days=3), "Tagihan & Utilitas", "pengeluaran", 150000, "Bayar token listrik", False),
                (awal_bulan + timedelta(days=4), "Makanan & Minuman", "pengeluaran", 40000, "Beli nasi padang", False),
                (awal_bulan + timedelta(days=5), "Belanja Kebutuhan", "pengeluaran", 65000, "Belanja sabun & kebutuhan bulanan", False),
                (awal_bulan + timedelta(days=6), "Hiburan", "pengeluaran", 500000, "Belanja impulsif kafe & hiburan", True),
            ]
            for tgl, nama_kat, jenis, nom, desk, anom in contoh_transaksi:
                if tgl <= hari_ini:
                    db.session.add(Transaksi(
                        id_pengguna=user.id_pengguna,
                        id_kategori=kat_map[nama_kat].id_kategori,
                        jenis_transaksi=jenis,
                        nominal=nom,
                        tanggal=tgl,
                        deskripsi=desk,
                        kategori_prediksi=nama_kat,
                        is_anomali=anom,
                    ))

        db.session.commit()
        print("Seed data berhasil dijalankan! Login demo -> username: hida | password: password123")


if __name__ == "__main__":
    seed()
