from flask import Blueprint, render_template

tiket_laporan_bp = Blueprint("tiket_laporan", __name__)


@tiket_laporan_bp.route("/keluhan", methods=["GET", "POST"])
def keluhan():
    return render_template("keluhan_admin.html")


@tiket_laporan_bp.route("/laporan", methods=["GET"])
def laporan():
    return render_template("laporan.html")


def generate_rekap_bulanan():
    pass
