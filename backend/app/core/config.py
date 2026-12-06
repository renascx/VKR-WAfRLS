import os


def _bool(name: str, default: str) -> bool:
    return os.environ.get(name, default).lower() in ("1", "true", "yes")


DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://app:app@localhost:5432/learning"
)
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
ACCESS_TOKEN_MINUTES = int(os.environ.get("ACCESS_TOKEN_MINUTES", "480"))
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "uploads")
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "10"))
ALLOWED_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".txt", ".zip", ".png", ".jpg", ".jpeg",
    ".py", ".ipynb", ".pptx", ".xlsx", ".csv",
}

ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
REMINDERS_ENABLED = _bool("REMINDERS_ENABLED", "1")
REMINDER_HOURS = int(os.environ.get("REMINDER_HOURS", "24"))
