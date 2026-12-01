import os
import calendar
from datetime import datetime
import joblib
import numpy as np


class AnalitikService:
    _nlp_model = None
    _model_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "ml_models", "nlp_pipeline.joblib")
    )

    @classmethod
    def _load_nlp_model(cls):
        if cls._nlp_model is None and os.path.exists(cls._model_path):
            cls._nlp_model = joblib.load(cls._model_path)
        return cls._nlp_model

    @classmethod
    def prediksiKategoriNLP(cls, deskripsi: str) -> dict:
        if not deskripsi or not deskripsi.strip():
            return {"kategori": "Belanja Kebutuhan", "confidence": 0.0}

        model = cls._load_nlp_model()
        if model is None:
            return {"kategori": "Makanan & Minuman", "confidence": 0.0}

        pred = model.predict([deskripsi])[0]
        confidence = 0.0
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba([deskripsi])[0]
            confidence = round(float(np.max(proba)), 2)

        return {"kategori": str(pred), "confidence": confidence}

    @staticmethod
    def deteksiAnomali(riwayat_pengeluaran: list, nominal_baru: float) -> bool:
        if len(riwayat_pengeluaran) < 5:
            return False

        arr = np.array(riwayat_pengeluaran, dtype=float)
        q1 = np.percentile(arr, 25)
        q3 = np.percentile(arr, 75)
        iqr = q3 - q1
        batas_atas = q3 + 1.5 * iqr

        return bool(nominal_baru > batas_atas and batas_atas > 0)

    @staticmethod
    def hitungPrediksiSaldo(transaksi_bulan_ini: list) -> dict:
        sekarang = datetime.now()
        jumlah_hari_bulan = calendar.monthrange(sekarang.year, sekarang.month)[1]

        pemasukan = sum(t.nominal for t in transaksi_bulan_ini if t.jenis_transaksi == "pemasukan")
        pengeluaran = sum(t.nominal for t in transaksi_bulan_ini if t.jenis_transaksi == "pengeluaran")
        saldo_aktual = pemasukan - pengeluaran

        hari_aktif = sorted({t.tanggal.day for t in transaksi_bulan_ini})

        if len(hari_aktif) < 3:
            return {
                "status_risiko": "Belum Cukup Data",
                "prediksi_saldo_akhir": saldo_aktual,
                "burn_rate": 0.0,
                "saran_belanja_harian": 0.0,
                "chart_labels": [f"{d} {sekarang.strftime('%b')}" for d in hari_aktif],
                "chart_aktual": [saldo_aktual for _ in hari_aktif],
                "chart_prediksi": [None for _ in hari_aktif],
            }

        hari_terakhir = max(hari_aktif)
        delta_harian = {}
        for t in transaksi_bulan_ini:
            h = t.tanggal.day
            delta_harian[h] = delta_harian.get(h, 0.0) + (
                t.nominal if t.jenis_transaksi == "pemasukan" else -t.nominal
            )

        labels = []
        aktual_series = []
        prediksi_series = []

        saldo_berjalan = 0.0
        for h in range(1, hari_terakhir + 1):
            saldo_berjalan += delta_harian.get(h, 0.0)
            labels.append(f"{h} {sekarang.strftime('%b')}")
            aktual_series.append(round(saldo_berjalan, 2))
            prediksi_series.append(None)

        prediksi_series[-1] = aktual_series[-1]

        burn_rate = pengeluaran / max(hari_terakhir, 1)
        sisa_hari = max(jumlah_hari_bulan - hari_terakhir, 0)
        prediksi_saldo_akhir = saldo_aktual - (burn_rate * sisa_hari)

        for h in range(hari_terakhir + 1, jumlah_hari_bulan + 1):
            est = saldo_aktual - burn_rate * (h - hari_terakhir)
            labels.append(f"{h} {sekarang.strftime('%b')}")
            aktual_series.append(None)
            prediksi_series.append(round(est, 2))

        if prediksi_saldo_akhir < 0:
            status_risiko = "Kritis"
        elif pemasukan > 0 and prediksi_saldo_akhir >= 0.20 * pemasukan:
            status_risiko = "Aman"
        else:
            status_risiko = "Waspada"

        saran_belanja_harian = max(saldo_aktual, 0.0) / max(sisa_hari, 1)

        return {
            "status_risiko": status_risiko,
            "prediksi_saldo_akhir": round(prediksi_saldo_akhir, 2),
            "burn_rate": round(burn_rate, 2),
            "saran_belanja_harian": round(saran_belanja_harian, 2),
            "chart_labels": labels,
            "chart_aktual": aktual_series,
            "chart_prediksi": prediksi_series,
        }
