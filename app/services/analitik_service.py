"""Data Science Service Layer (NLP Auto-Kategorisasi, Deteksi Anomali, Forecasting)."""

import calendar
from datetime import date, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.text_utils import bersihkan_teks

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_PATH = ROOT_DIR / "ml_models" / "nlp_pipeline.joblib"


class AnalitikService:
    """Layanan analitik stateless yang terhubung langsung ke backend Flask."""

    MIN_TRANSAKSI_ANOMALI = 5
    MIN_HARI_FORECASTING = 3

    def __init__(self, model_path: str | Path | None = None) -> None:
        self.model_path = Path(model_path) if model_path else DEFAULT_MODEL_PATH
        self.model_nlp = self._load_model()

    def _load_model(self):
        if self.model_path.exists():
            return joblib.load(self.model_path)
        return None

    def reload_model(self) -> None:
        self.model_nlp = self._load_model()

    # ------------------------------------------------------------------
    # 1. AUTO-KATEGORISASI TRANSAKSI (NLP) + ADAPTASI PERSONAL PER USER
    # ------------------------------------------------------------------
    def _ekstrak_item_riwayat_nlp(
        self, riwayat_user: list[Any], jenis_transaksi: str | None = None
    ) -> list[tuple[str, str]]:
        hasil: list[tuple[str, str]] = []
        for item in riwayat_user or []:
            if isinstance(item, dict):
                desk = str(item.get("deskripsi", ""))
                jenis = item.get("jenis_transaksi")
                kat = item.get("kategori") or item.get("nama_kategori")
            else:
                desk = str(getattr(item, "deskripsi", ""))
                jenis = getattr(item, "jenis_transaksi", None)
                kat_obj = getattr(item, "kategori", None)
                kat = getattr(kat_obj, "nama_kategori", None) or getattr(
                    item, "kategori_prediksi", None
                )
            if jenis_transaksi and jenis and jenis != jenis_transaksi:
                continue
            teks = bersihkan_teks(desk)
            if teks and kat:
                hasil.append((teks, str(kat)))
        return hasil

    def prediksiKategoriNLP(
        self,
        deskripsi: str,
        riwayat_user: list[Any] | None = None,
        jenis_transaksi: str | None = None,
    ) -> dict[str, Any]:
        """Memprediksi kategori transaksi dengan prioritas histori personal user lalu model global .joblib."""
        teks_bersih = bersihkan_teks(deskripsi or "")
        if len(teks_bersih) < 2:
            kategori_default = (
                "Pemasukan" if jenis_transaksi == "pemasukan" else "Belanja Kebutuhan"
            )
            return {
                "kategori": kategori_default,
                "confidence": 0.0,
                "sumber": "fallback",
            }

        # [NOTE: Penyesuaian Note Dosen - Lapis 1: Adaptasi pola kategori dari histori terkonfirmasi milik user.]
        if riwayat_user:
            pasangan = self._ekstrak_item_riwayat_nlp(riwayat_user, jenis_transaksi)
            if pasangan:
                exact_counts: dict[str, int] = {}
                for teks_lama, kat_lama in pasangan:
                    if teks_lama == teks_bersih:
                        exact_counts[kat_lama] = exact_counts.get(kat_lama, 0) + 1
                if exact_counts:
                    kat_terpilih = max(exact_counts, key=exact_counts.get)
                    return {
                        "kategori": kat_terpilih,
                        "confidence": 0.99,
                        "sumber": "personal_user",
                    }

                if len(pasangan) >= 3:
                    korpus = [t for t, _ in pasangan]
                    labels = [k for _, k in pasangan]
                    vec = TfidfVectorizer(ngram_range=(1, 2))
                    mat = vec.fit_transform(korpus + [teks_bersih])
                    sims = cosine_similarity(mat[-1], mat[:-1]).flatten()
                    idx_terbaik = int(np.argmax(sims))
                    skor_terbaik = float(sims[idx_terbaik])
                    if skor_terbaik >= 0.70:
                        return {
                            "kategori": labels[idx_terbaik],
                            "confidence": round(min(0.99, skor_terbaik), 2),
                            "sumber": "personal_user",
                        }

        # Lapis 2: Model global .joblib yang dimuat di memori
        if self.model_nlp is None:
            kategori_default = (
                "Pemasukan" if jenis_transaksi == "pemasukan" else "Belanja Kebutuhan"
            )
            return {
                "kategori": kategori_default,
                "confidence": 0.0,
                "sumber": "fallback",
            }

        probs = self.model_nlp.predict_proba([teks_bersih])[0]
        classes = list(self.model_nlp.classes_)

        kandidat = list(zip(classes, probs))
        if jenis_transaksi == "pemasukan":
            return {"kategori": "Pemasukan", "confidence": 0.95, "sumber": "global_model"}
        if jenis_transaksi == "pengeluaran":
            kandidat = [(c, p) for c, p in kandidat if c != "Pemasukan"]

        label_terbaik, prob_terbaik = max(kandidat, key=lambda x: x[1])
        return {
            "kategori": str(label_terbaik),
            "confidence": round(float(prob_terbaik), 2),
            "sumber": "global_model",
        }

    # ------------------------------------------------------------------
    # 2. DETEKSI ANOMALI PENGELUARAN (PER USER + KONTEKS KATEGORI NLP)
    # ------------------------------------------------------------------
    def _ekstrak_pengeluaran(
        self, riwayat: list[Any], kategori_konteks: str | None = None
    ) -> tuple[list[float], list[float]]:
        semua_pengeluaran: list[float] = []
        kategori_pengeluaran: list[float] = []

        for item in riwayat or []:
            if isinstance(item, (int, float)):
                val = float(item)
                if val > 0:
                    semua_pengeluaran.append(val)
                continue

            if isinstance(item, dict):
                jenis = item.get("jenis_transaksi", "pengeluaran")
                nominal = float(item.get("nominal", 0) or 0)
                kat = item.get("kategori") or item.get("nama_kategori")
            else:
                jenis = getattr(item, "jenis_transaksi", "pengeluaran")
                nominal = float(getattr(item, "nominal", 0) or 0)
                kat_obj = getattr(item, "kategori", None)
                kat = getattr(kat_obj, "nama_kategori", None) or getattr(
                    item, "kategori_prediksi", None
                )

            if jenis == "pengeluaran" and nominal > 0:
                semua_pengeluaran.append(nominal)
                if (
                    kategori_konteks
                    and kat
                    and str(kat).strip().lower() == str(kategori_konteks).strip().lower()
                ):
                    kategori_pengeluaran.append(nominal)

        return semua_pengeluaran, kategori_pengeluaran

    def evaluasi_anomali_detail(
        self,
        riwayat: list[Any],
        nominal_baru: float,
        kategori_konteks: str | None = None,
    ) -> dict[str, Any]:
        """Mengevaluasi anomali pengeluaran per user (prioritas per kategori NLP, fallback global user)."""
        nominal_baru = float(nominal_baru)
        semua_pengeluaran, kategori_pengeluaran = self._ekstrak_pengeluaran(
            riwayat, kategori_konteks
        )

        # [NOTE: Penyesuaian Note Dosen - Segmentasi anomali per user + per kategori hasil NLP.]
        if len(kategori_pengeluaran) >= self.MIN_TRANSAKSI_ANOMALI:
            sampel = np.array(kategori_pengeluaran, dtype=float)
            basis = f"per_user_kategori:{kategori_konteks}"
        elif len(semua_pengeluaran) >= self.MIN_TRANSAKSI_ANOMALI:
            sampel = np.array(semua_pengeluaran, dtype=float)
            basis = "per_user_global"
        else:
            return {
                "is_anomali": False,
                "skor_deviasi": 0.0,
                "batas_wajar": 0.0,
                "basis": "cold_start",
                "alasan": (
                    f"Belum cukup data historis pengeluaran "
                    f"({len(semua_pengeluaran)}/{self.MIN_TRANSAKSI_ANOMALI} transaksi)."
                ),
            }

        q1 = float(np.percentile(sampel, 25))
        q3 = float(np.percentile(sampel, 75))
        median = float(np.median(sampel))
        iqr = q3 - q1

        batas_iqr = q3 + 1.5 * iqr
        # Guard agar data seragam (IQR=0) tidak menandai fluktuasi kecil sebagai anomali
        batas_wajar = max(batas_iqr, median * 1.5) if iqr > 0 else median * 1.5

        mad = float(np.median(np.abs(sampel - median)))
        if mad > 0:
            skor_deviasi = 0.6745 * (nominal_baru - median) / mad
        else:
            std = float(np.std(sampel))
            if std > 0:
                skor_deviasi = (nominal_baru - float(np.mean(sampel))) / std
            else:
                skor_deviasi = (nominal_baru - median) / max(median, 1.0)

        is_anomali = bool(nominal_baru > batas_wajar)
        rasio_median = nominal_baru / max(median, 1.0)
        if is_anomali:
            konteks_txt = (
                f"kategori {kategori_konteks}"
                if basis.startswith("per_user_kategori")
                else "kebiasaan pengeluaran Anda"
            )
            alasan = (
                f"Nominal Rp {nominal_baru:,.0f} melebihi batas wajar "
                f"Rp {batas_wajar:,.0f} ({rasio_median:.1f}x median pada {konteks_txt})."
            ).replace(",", ".")
        else:
            alasan = "Nominal masih dalam rentang kebiasaan normal akun."

        return {
            "is_anomali": is_anomali,
            "skor_deviasi": round(float(skor_deviasi), 2),
            "batas_wajar": round(float(batas_wajar), 2),
            "basis": basis,
            "alasan": alasan,
        }

    def deteksiAnomali(
        self,
        riwayat: list[Any],
        nominal_baru: float,
        kategori_konteks: str | None = None,
    ) -> bool:
        """Antarmuka kontrak Boolean sesuai Class Diagram & Tabel 3.1."""
        return self.evaluasi_anomali_detail(
            riwayat=riwayat,
            nominal_baru=nominal_baru,
            kategori_konteks=kategori_konteks,
        )["is_anomali"]

    # ------------------------------------------------------------------
    # 3. PREDIKSI SISA SALDO & STATUS RISIKO (FORECASTING + COLD-START)
    # ------------------------------------------------------------------
    def _parse_transaksi_for_forecast(
        self, riwayat: list[Any]
    ) -> list[tuple[date, str, float]]:
        parsed: list[tuple[date, str, float]] = []
        for item in riwayat or []:
            if isinstance(item, dict):
                tgl = item.get("tanggal")
                jenis = item.get("jenis_transaksi")
                nominal = float(item.get("nominal", 0) or 0)
            else:
                tgl = getattr(item, "tanggal", None)
                jenis = getattr(item, "jenis_transaksi", None)
                nominal = float(getattr(item, "nominal", 0) or 0)

            if isinstance(tgl, str):
                tgl = datetime.strptime(tgl, "%Y-%m-%d").date()
            elif isinstance(tgl, datetime):
                tgl = tgl.date()

            if isinstance(tgl, date) and jenis in ("pemasukan", "pengeluaran"):
                parsed.append((tgl, jenis, nominal))
        return parsed

    def hitungPrediksiSaldo(
        self, riwayat: list[Any], tanggal_referensi: date | None = None
    ) -> dict[str, Any]:
        """Menghitung burn rate, proyeksi sisa saldo akhir bulan, status risiko, dan titik Chart.js."""
        ref_date = tanggal_referensi or date.today()
        transaksi_valid = self._parse_transaksi_for_forecast(riwayat)

        if transaksi_valid:
            # Gunakan bulan dari data yang diteruskan bila berbeda dengan today (untuk filter periode)
            sample_date = transaksi_valid[0][0]
            tahun_periode, bulan_periode = sample_date.year, sample_date.month
        else:
            tahun_periode, bulan_periode = ref_date.year, ref_date.month

        total_hari_bulan = calendar.monthrange(tahun_periode, bulan_periode)[1]
        if (ref_date.year, ref_date.month) == (tahun_periode, bulan_periode):
            hari_berjalan = max(
                ref_date.day, max((t[0].day for t in transaksi_valid), default=1)
            )
        elif (tahun_periode, bulan_periode) < (ref_date.year, ref_date.month):
            hari_berjalan = total_hari_bulan
        else:
            hari_berjalan = max((t[0].day for t in transaksi_valid), default=1)

        hari_berjalan = min(hari_berjalan, total_hari_bulan)

        pemasukan_harian = np.zeros(total_hari_bulan + 1, dtype=float)
        pengeluaran_harian = np.zeros(total_hari_bulan + 1, dtype=float)
        hari_unik = set()

        for tgl, jenis, nominal in transaksi_valid:
            if tgl.year == tahun_periode and tgl.month == bulan_periode:
                hari_unik.add(tgl)
                if jenis == "pemasukan":
                    pemasukan_harian[tgl.day] += nominal
                else:
                    pengeluaran_harian[tgl.day] += nominal

        total_pemasukan = float(np.sum(pemasukan_harian))
        total_pengeluaran = float(np.sum(pengeluaran_harian))
        saldo_aktual = total_pemasukan - total_pengeluaran
        jumlah_hari_aktif = len(hari_unik)

        # Deret saldo kumulatif harian sampai hari berjalan (hari tanpa transaksi diisi 0)
        saldo_kumulatif: list[float] = []
        running = 0.0
        for d in range(1, hari_berjalan + 1):
            running += float(pemasukan_harian[d] - pengeluaran_harian[d])
            saldo_kumulatif.append(round(running, 2))

        labels = [f"Tgl {d}" for d in range(1, total_hari_bulan + 1)]

        # Cek batas minimum cold-start (< 3 hari transaksi aktif)
        if jumlah_hari_aktif < self.MIN_HARI_FORECASTING:
            aktual_chart = saldo_kumulatif + [None] * (total_hari_bulan - hari_berjalan)
            return {
                "is_cold_start": True,
                "jumlah_hari_aktif": jumlah_hari_aktif,
                "total_pemasukan": round(total_pemasukan, 2),
                "total_pengeluaran": round(total_pengeluaran, 2),
                "saldo_aktual": round(saldo_aktual, 2),
                "proyeksi_saldo_akhir": None,
                "burn_rate_harian": 0.0,
                "batas_belanja_harian": 0.0,
                "status_risiko": "Belum Cukup Data",
                "estimasi_hari_habis": None,
                "pesan_status": (
                    f"Baru tercatat {jumlah_hari_aktif} hari transaksi aktif "
                    f"(minimal {self.MIN_HARI_FORECASTING} hari untuk proyeksi saldo)."
                ),
                "chart_data": {
                    "labels": labels,
                    "aktual": aktual_chart,
                    "proyeksi": [None] * total_hari_bulan,
                    "hemat": [None] * total_hari_bulan,
                    "hari_berjalan": hari_berjalan,
                },
            }

        # Hitung laju pengeluaran harian (kombinasi rata-rata berjalan & bobot 7 hari terakhir + regresi linear)
        avg_burn_rate = total_pengeluaran / max(hari_berjalan, 1)
        recent_window = pengeluaran_harian[max(1, hari_berjalan - 6) : hari_berjalan + 1]
        recent_burn_rate = float(np.mean(recent_window))

        x_days = np.arange(1, hari_berjalan + 1, dtype=float)
        kum_pengeluaran = np.cumsum(pengeluaran_harian[1 : hari_berjalan + 1])
        if len(x_days) >= 2:
            slope_regresi, _ = np.polyfit(x_days, kum_pengeluaran, 1)
            slope_regresi = max(0.0, float(slope_regresi))
        else:
            slope_regresi = avg_burn_rate

        burn_rate_efektif = round(
            0.40 * avg_burn_rate + 0.35 * recent_burn_rate + 0.25 * slope_regresi, 2
        )

        sisa_hari = max(0, total_hari_bulan - hari_berjalan)
        proyeksi_saldo_akhir = round(saldo_aktual - (burn_rate_efektif * sisa_hari), 2)

        # Hitung perkiraan tanggal saldo habis bila negatif/menuju nol sebelum akhir bulan
        estimasi_hari_habis = None
        if saldo_aktual <= 0:
            estimasi_hari_habis = hari_berjalan
        elif burn_rate_efektif > 0:
            hari_tahan = saldo_aktual / burn_rate_efektif
            if hari_tahan < sisa_hari:
                estimasi_hari_habis = min(
                    total_hari_bulan, int(np.ceil(hari_berjalan + hari_tahan))
                )

        # Klasifikasi status risiko mengacu pada Tabel 2.5 & Tabel 3.1
        if (
            proyeksi_saldo_akhir < 0
            or saldo_aktual <= 0
            or estimasi_hari_habis is not None
        ):
            status_risiko = "Kritis"
            if estimasi_hari_habis:
                pesan_status = (
                    f"Risiko defisit! Saldo diprediksi habis sekitar tanggal {estimasi_hari_habis}. "
                    f"Kurangi pengeluaran di pos terbesar."
                )
            else:
                pesan_status = (
                    "Proyeksi akhir bulan defisit. Segera rem pengeluaran tidak rutin."
                )
        elif total_pemasukan <= 0 or proyeksi_saldo_akhir < 0.20 * total_pemasukan:
            status_risiko = "Waspada"
            batas_harian = (
                round(max(0.0, saldo_aktual / sisa_hari), 0)
                if sisa_hari > 0
                else round(max(0.0, saldo_aktual), 0)
            )
            pesan_status = (
                f"Saldo menipis (< 20% pemasukan). Batas aman belanja harian Anda: "
                f"Rp {batas_harian:,.0f}/hari."
            ).replace(",", ".")
        else:
            status_risiko = "Aman"
            pesan_status = (
                "Arus kas terkendali. Proyeksi sisa saldo akhir bulan masih di atas 20% pemasukan."
            )

        batas_belanja_harian = (
            round(max(0.0, saldo_aktual / sisa_hari), 2)
            if sisa_hari > 0
            else round(max(0.0, saldo_aktual), 2)
        )

        # Bangun data grafik Chart.js (historis solid + proyeksi & skenario hemat putus-putus)
        aktual_chart = saldo_kumulatif + [None] * sisa_hari
        proyeksi_chart: list[float | None] = [None] * total_hari_bulan
        hemat_chart: list[float | None] = [None] * total_hari_bulan

        if hari_berjalan >= 1:
            proyeksi_chart[hari_berjalan - 1] = round(saldo_aktual, 2)
            hemat_chart[hari_berjalan - 1] = round(saldo_aktual, 2)
            for offset in range(1, sisa_hari + 1):
                idx = hari_berjalan - 1 + offset
                proyeksi_chart[idx] = round(
                    saldo_aktual - burn_rate_efektif * offset, 2
                )
                hemat_chart[idx] = round(
                    saldo_aktual - (burn_rate_efektif * 0.80) * offset, 2
                )

        return {
            "is_cold_start": False,
            "jumlah_hari_aktif": jumlah_hari_aktif,
            "total_pemasukan": round(total_pemasukan, 2),
            "total_pengeluaran": round(total_pengeluaran, 2),
            "saldo_aktual": round(saldo_aktual, 2),
            "proyeksi_saldo_akhir": proyeksi_saldo_akhir,
            "burn_rate_harian": burn_rate_efektif,
            "batas_belanja_harian": batas_belanja_harian,
            "status_risiko": status_risiko,
            "estimasi_hari_habis": estimasi_hari_habis,
            "pesan_status": pesan_status,
            "chart_data": {
                "labels": labels,
                "aktual": aktual_chart,
                "proyeksi": proyeksi_chart,
                "hemat": hemat_chart,
                "hari_berjalan": hari_berjalan,
            },
        }
