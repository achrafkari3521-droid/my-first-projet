import os
import re
import uuid
import base64
import sqlite3

from flask import (
    Flask, jsonify, request, session,
    send_from_directory, redirect, abort
)
from werkzeug.security import check_password_hash

app = Flask(__name__)

app.secret_key = os.environ.get("FACEBOOK_SECRET_KEY") or os.urandom(32)

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATABASE = os.path.join(BASE_DIR, "database.db")
STATIC_FOLDER = os.path.join(BASE_DIR, "static")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "private_uploads")

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def is_admin():
    return "admin" in session


# الصفحة الرئيسية
@app.route("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


# ملفات الفيديو والملفات العامة
@app.route("/static/<path:filename>")
def static_files(filename):
    return send_from_directory(STATIC_FOLDER, filename)


# صفحة تسجيل الدخول
@app.route("/admin")
def admin_page():
    return send_from_directory(BASE_DIR, "admin.html")


# لوحة التحكم
@app.route("/dashboard")
def dashboard():
    if not is_admin():
        return redirect("/admin")

    return send_from_directory(BASE_DIR, "dashboard.html")


# تسجيل الدخول
@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}

    username = data.get("username", "")
    password = data.get("password", "")

    connection = get_db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT password_hash FROM admins WHERE username = ?",
        (username,)
    )

    result = cursor.fetchone()
    connection.close()

    if result and check_password_hash(result["password_hash"], password):
        session.clear()
        session["admin"] = username

        return jsonify({"success": True})

    return jsonify({
        "success": False,
        "message": "Identifiants incorrects"
    }), 401


# تسجيل الخروج
@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True})


# التحقق من المدير
@app.route("/api/admin/check")
def admin_check():
    if not is_admin():
        return jsonify({"authenticated": False}), 401

    return jsonify({"authenticated": True})


# استقبال مشاركة اختيارية بموافقة صريحة
@app.route("/api/share", methods=["POST"])
def share():
    data = request.get_json(silent=True) or {}

    if data.get("consent") is not True:
        return jsonify({"error": "Consent is required"}), 403

    image_data = data.get("image", "")
    latitude = data.get("latitude")
    longitude = data.get("longitude")

    pattern = r"^data:image/jpeg;base64,([A-Za-z0-9+/=]+)$"
    match = re.fullmatch(pattern, image_data)

    if not match:
        return jsonify({"error": "Invalid image"}), 400

    try:
        image_bytes = base64.b64decode(match.group(1), validate=True)
    except Exception:
        return jsonify({"error": "Invalid image data"}), 400

    if not image_bytes.startswith(b"\xff\xd8\xff"):
        return jsonify({"error": "Invalid JPEG"}), 400

    if len(image_bytes) > 3 * 1024 * 1024:
        return jsonify({"error": "Image too large"}), 413

    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid location"}), 400

    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return jsonify({"error": "Location out of range"}), 400

    filename = str(uuid.uuid4()) + ".jpg"
    image_path = os.path.join(UPLOAD_FOLDER, filename)

    try:
        with open(image_path, "wb") as image_file:
            image_file.write(image_bytes)

        connection = get_db()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO shared_data
            (image_path, latitude, longitude, consent)
            VALUES (?, ?, ?, ?)
        """, (filename, latitude, longitude, 1))

        connection.commit()
        connection.close()

    except Exception:
        if os.path.exists(image_path):
            os.remove(image_path)

        return jsonify({"error": "Could not save data"}), 500

    return jsonify({"success": True})


# بيانات المشاركات للمدير فقط
@app.route("/api/admin/data")
def admin_data():
    if not is_admin():
        return jsonify({"error": "Access denied"}), 401

    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT id, latitude, longitude, consent, created_at
        FROM shared_data
        ORDER BY id DESC
    """)

    rows = cursor.fetchall()
    connection.close()

    records = []

    for row in rows:
        records.append({
            "id": row["id"],
            "latitude": row["latitude"],
            "longitude": row["longitude"],
            "consent": row["consent"],
            "created_at": row["created_at"],
            "image_url": f"/api/admin/images/{row['id']}"
        })

    return jsonify({"data": records})


# صور المشاركات للمدير فقط
@app.route("/api/admin/images/<int:image_id>")
def admin_image(image_id):
    if not is_admin():
        abort(401)

    connection = get_db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT image_path FROM shared_data WHERE id = ?",
        (image_id,)
    )

    result = cursor.fetchone()
    connection.close()

    if not result:
        abort(404)

    filename = os.path.basename(result["image_path"])

    return send_from_directory(
        UPLOAD_FOLDER,
        filename,
        mimetype="image/jpeg"
    )


# حذف مشاركة وصورتها
@app.route("/api/admin/data/<int:record_id>", methods=["DELETE"])
def delete_data(record_id):
    if not is_admin():
        return jsonify({"error": "Access denied"}), 401

    connection = get_db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT image_path FROM shared_data WHERE id = ?",
        (record_id,)
    )

    result = cursor.fetchone()

    if not result:
        connection.close()
        return jsonify({"error": "Record not found"}), 404

    filename = os.path.basename(result["image_path"])

    cursor.execute(
        "DELETE FROM shared_data WHERE id = ?",
        (record_id,)
    )

    connection.commit()
    connection.close()

    image_path = os.path.join(UPLOAD_FOLDER, filename)

    if os.path.isfile(image_path):
        os.remove(image_path)

    return jsonify({"success": True})


# اختبار الخادم
@app.route("/health")
def health():
    return jsonify({
        "server": "online",
        "database": "ready"
    })


if __name__ == "__main__":
    app.run(debug=True)