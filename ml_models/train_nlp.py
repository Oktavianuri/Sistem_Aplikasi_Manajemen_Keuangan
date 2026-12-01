import os
import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATASET_PATH = os.path.join(BASE_DIR, "data", "dataset_transaksi_nlp.csv")
MODEL_OUT = os.path.join(BASE_DIR, "ml_models", "nlp_pipeline.joblib")


def train():
    df = pd.read_csv(DATASET_PATH)
    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(lowercase=True)),
        ("clf", MultinomialNB()),
    ])
    pipeline.fit(df["deskripsi_transaksi"], df["kategori"])
    joblib.dump(pipeline, MODEL_OUT)
    print(f"Model NLP berhasil disimpan ke: {MODEL_OUT}")


if __name__ == "__main__":
    train()
