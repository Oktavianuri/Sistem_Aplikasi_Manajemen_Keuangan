"""Skrip offline training dan evaluasi model NLP Auto-Kategorisasi Transaksi — Versi Perbaikan Luas & Presisi."""

from pathlib import Path
import sys

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.services.text_utils import bersihkan_teks

DATASET_PATH = ROOT_DIR / "data" / "dataset_transaksi_nlp.csv"
MODEL_OUTPUT_PATH = ROOT_DIR / "ml_models" / "nlp_pipeline.joblib"


def _buat_fitur_tfidf(word_weight: float = 1.25, char_weight: float = 0.75) -> FeatureUnion:
    """Ekstraksi fitur gabungan Word N-Gram (1,2) dan Char N-Gram (3,5) dengan bobot terkalibrasi."""
    return FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True
                ),
            ),
        ],
        transformer_weights={"word": word_weight, "char": char_weight},
    )


def train_and_evaluate(
    dataset_path: Path = DATASET_PATH, output_path: Path = MODEL_OUTPUT_PATH
) -> dict:
    """Melatih kandidat classifier TF-IDF (MultinomialNB & LogisticRegression), mengevaluasi metrik, dan mengekspor model terbaik."""
    df = pd.read_csv(dataset_path)
    df = df.dropna(subset=["deskripsi_transaksi", "kategori"]).copy()
    df["teks_bersih"] = df["deskripsi_transaksi"].astype(str).map(bersihkan_teks)
    df = df[df["teks_bersih"].str.len() > 0].drop_duplicates(
        subset=["teks_bersih", "kategori"]
    )

    X = df["teks_bersih"]
    y = df["kategori"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    kandidat = {
        "MultinomialNB(a=0.15)": Pipeline(
            [
                ("tfidf", _buat_fitur_tfidf(1.25, 0.75)),
                ("clf", MultinomialNB(alpha=0.15)),
            ]
        ),
        "LogisticRegression(C=6)": Pipeline(
            [
                ("tfidf", _buat_fitur_tfidf(1.25, 0.75)),
                (
                    "clf",
                    LogisticRegression(
                        C=6.0, max_iter=1000, class_weight="balanced", random_state=42
                    ),
                ),
            ]
        ),
        "LogisticRegression(C=10)": Pipeline(
            [
                ("tfidf", _buat_fitur_tfidf(1.30, 0.70)),
                (
                    "clf",
                    LogisticRegression(
                        C=10.0, max_iter=1000, class_weight="balanced", random_state=42
                    ),
                ),
            ]
        ),
    }

    hasil_evaluasi = {}
    nama_terbaik = ""
    skor_terbaik = (-1.0, -1.0, -1.0)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    for nama, pipeline in kandidat.items():
        cv_scores = cross_val_score(
            pipeline, X_train, y_train, cv=cv, scoring="accuracy"
        )
        pipeline.fit(X_train, y_train)
        y_pred = pipeline.predict(X_test)

        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, average="weighted", zero_division=0)
        rec = recall_score(y_test, y_pred, average="weighted", zero_division=0)
        f1_w = f1_score(y_test, y_pred, average="weighted", zero_division=0)
        f1_m = f1_score(y_test, y_pred, average="macro", zero_division=0)
        cv_mean = float(cv_scores.mean())

        hasil_evaluasi[nama] = {
            "cv_accuracy_mean": round(cv_mean, 4),
            "test_accuracy": round(float(acc), 4),
            "precision_weighted": round(float(prec), 4),
            "recall_weighted": round(float(rec), 4),
            "f1_weighted": round(float(f1_w), 4),
            "f1_macro": round(float(f1_m), 4),
            "report": classification_report(y_test, y_pred, zero_division=0),
        }

        kunci_skor = (acc, f1_m, cv_mean)
        if kunci_skor > skor_terbaik:
            skor_terbaik = kunci_skor
            nama_terbaik = nama

    if skor_terbaik[0] < 0.80:
        raise RuntimeError(
            f"Akurasi model terbaik ({skor_terbaik[0]:.2%}) di bawah target NFR-04 (>= 80%)."
        )

    # Fit ulang model terpilih pada seluruh dataset agar kosakata produksi maksimal
    model_final = kandidat[nama_terbaik]
    model_final.fit(X, y)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model_final, output_path)

    return {
        "total_rows": len(df),
        "classes": sorted(y.unique().tolist()),
        "selected_model": nama_terbaik,
        "metrics": hasil_evaluasi[nama_terbaik],
        "all_candidates": hasil_evaluasi,
        "model_path": str(output_path),
    }


if __name__ == "__main__":
    summary = train_and_evaluate()
    m = summary["metrics"]
    print(f"Dataset total rows: {summary['total_rows']} ({len(summary['classes'])} kelas)")
    print(f"Model terpilih    : {summary['selected_model']}")
    print(
        f"CV Acc: {m['cv_accuracy_mean']:.2%} | Test Acc: {m['test_accuracy']:.2%} | "
        f"Precision: {m['precision_weighted']:.2%} | Recall: {m['recall_weighted']:.2%} | "
        f"F1-Weighted: {m['f1_weighted']:.2%} | F1-Macro: {m['f1_macro']:.2%}"
    )
    print("\nPerbandingan Kandidat Model:")
    for nama_k, mk in summary["all_candidates"].items():
        print(
            f"  - {nama_k:26s}: CV={mk['cv_accuracy_mean']:.2%} | "
            f"Test={mk['test_accuracy']:.2%} | F1-Macro={mk['f1_macro']:.2%}"
        )
    print("\nClassification Report (Hold-out 20%):")
    print(m["report"])
    print(f"Model diekspor ke: {summary['model_path']}")
