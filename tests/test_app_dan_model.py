from app.services.analitik_service import AnalitikService


def test_deteksi_anomali_cold_start():
    assert AnalitikService.deteksiAnomali([20000, 25000, 30000], 500000) is False


def test_deteksi_anomali_outlier():
    riwayat = [20000, 25000, 30000, 22000, 28000, 26000]
    assert AnalitikService.deteksiAnomali(riwayat, 500000) is True
    assert AnalitikService.deteksiAnomali(riwayat, 27000) is False
