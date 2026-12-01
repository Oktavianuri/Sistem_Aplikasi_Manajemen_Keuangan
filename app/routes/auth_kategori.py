from flask import Blueprint, render_template, redirect, url_for

auth_kategori_bp = Blueprint("auth_kategori", __name__)


@auth_kategori_bp.route("/")
def index():
    return redirect(url_for("dashboard.dashboard"))


@auth_kategori_bp.route("/login", methods=["GET", "POST"])
def login():
    return render_template("login_register.html")


@auth_kategori_bp.route("/register", methods=["GET", "POST"])
def register():
    return render_template("login_register.html")


@auth_kategori_bp.route("/logout")
def logout():
    return redirect(url_for("auth_kategori.login"))


@auth_kategori_bp.route("/kategori", methods=["GET", "POST"])
def kategori():
    return render_template("kategori.html")


@auth_kategori_bp.route("/admin/pengguna", methods=["GET", "POST"])
def admin_pengguna():
    return render_template("keluhan_admin.html")
