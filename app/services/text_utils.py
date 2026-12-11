"""Utilitas prapemrosesan teks transaksi berbahasa Indonesia."""

import re

STOPWORDS_ID = {
    "di",
    "ke",
    "dari",
    "dan",
    "yang",
    "untuk",
    "buat",
    "pada",
    "dengan",
    "atau",
    "ini",
    "itu",
    "nya",
    "saya",
    "aku",
    "gua",
    "rp",
    "idr",
    "ribu",
    "rb",
    "k",
    # Kata kerja transaksi generik yang muncul di hampir semua kategori (mencegah bias ke Belanja Kebutuhan)
    "beli",
    "pembelian",
    "transaksi",
}


def bersihkan_teks(teks: str) -> str:
    """Case folding, hapus angka/tanda baca, dan stopword removal sesuai Tabel 2.7."""
    if not teks:
        return ""
    teks_bersih = teks.lower().strip()
    teks_bersih = re.sub(r"[^a-z\s]", " ", teks_bersih)
    token = [
        kata
        for kata in teks_bersih.split()
        if len(kata) > 1 and kata not in STOPWORDS_ID
    ]
    return " ".join(token)
