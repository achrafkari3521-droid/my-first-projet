import os

# إعدادات المشروع
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# إعدادات الأمان
SECRET_KEY = os.environ.get(
    "SECRET_KEY",
    "facebouk-dev-key-change-before-deploy"
)

DEBUG = os.environ.get("DEBUG", "False").lower() == "true"

# إعدادات قاعدة البيانات
DATABASE_PATH = os.path.join(BASE_DIR, "database.db")

# إعدادات الملفات
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")

# إعدادات الموقع
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "mp4"}