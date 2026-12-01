from flask import Blueprint, render_template, request, jsonify
from app.services.analitik_service import AnalitikService

transaksi_bp = Blueprint("transaksi", __name__)


@transaksi_bp.route("/transaksi", methods=["GET", "POST"])
def transaksi():
    return render_template("transaksi.html")


@transaksi_bp.route("/api/predict-category", methods=["POST"])
def predict_category():
    data = request.get_json(silent=True) or {}
    deskripsi = data.get("deskripsi", "")
    hasil = AnalitikService.prediksiKategoriNLP(deskripsi)
    return jsonify(hasil)
