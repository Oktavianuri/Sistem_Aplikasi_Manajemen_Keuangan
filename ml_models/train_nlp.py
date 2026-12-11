"""Skrip offline training dan evaluasi model NLP Auto-Kategorisasi Transaksi (Daffa)."""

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


def train_and_evaluate(
    dataset_path: Path = DATASET_PATH, output_path: Path = MODEL_OUTPUT_PATH
) -> dict:
    """Melatih kandidat classifier TF-IDF, mengevaluasi metrik, dan mengekspor model terbaik."""
    df = pd.read_csv(dataset_path)
    df = df.dropna(subset=["deskripsi_transaksi", "kategori"]).copy()
    df["teks_bersih"] = df["deskripsi_transaksi"].astype(str).map(bersihkan_teks)
    df = df[df["teks_bersih"].str.len() > 0]

    X = df["teks_bersih"]
    y = df["kategori"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    def buat_fitur_tfidf():
        return FeatureUnion(
            [
                ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                (
                    "char",
                    TfidfVectorizer(
                        analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True
                    ),
                ),
            ]
        )

    kandidat = {
        "MultinomialNB": Pipeline(
            [
                ("tfidf", buat_fitur_tfidf()),
                ("clf", MultinomialNB(alpha=0.3)),
            ]
        ),
        "LogisticRegression": Pipeline(
            [
                ("tfidf", buat_fitur_tfidf()),
                (
                    "clf",
                    LogisticRegression(
                        C=8.0, max_iter=1000, class_weight="balanced", random_state=42
                    ),
                ),
            ]
        ),
    }

    hasil_evaluasi = {}
    model_terbaik = None
    nama_terbaik = ""
    skor_terbaik = -1.0

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    for nama, pipeline in kandidat.items():
        cv_scores = cross_val_score(pipeline, X_train, y_train, cv=cv, scoring="accuracy")
        pipeline.fit(X_train, y_train)
        y_pred = pipeline.predict(X_test)

        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, average="weighted", zero_division=0)
        rec = recall_score(y_test, y_pred, average="weighted", zero_division=0)
        f1 = f1_score(y_test, y_pred, average="weighted", zero_division=0)

        hasil_evaluasi[nama] = {
            "cv_accuracy_mean": round(float(cv_scores.mean()), 4),
            "test_accuracy": round(float(acc), 4),
            "precision_weighted": round(float(prec), 4),
            "recall_weighted": round(float(rec), 4),
            "f1_weighted": round(float(f1), 4),
            "report": classification_report(y_test, y_pred, zero_division=0),
        }

        if (acc, f1) > (skor_terbaik, -1.0):
            skor_terbaik = acc
            nama_terbaik = nama
            model_terbaik = pipeline

    if skor_terbaik < 0.80:
        raise RuntimeError(
            f"Akurasi model terbaik ({skor_terbaik:.2%}) di bawah target NFR-04 (>= 80%)."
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
        f"F1: {m['f1_weighted']:.2%}"
    )
    print("\nClassification Report (Hold-out 20%):")
    print(m["report"])
    print(f"Model diekspor ke: {summary['model_path']}")
