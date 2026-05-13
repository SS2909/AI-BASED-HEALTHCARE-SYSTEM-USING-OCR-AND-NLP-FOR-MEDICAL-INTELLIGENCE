"""
Database and Flask configuration.
"""
import os

# Database configuration
DATABASE_URL = os.environ.get("DATABASE_URL") or "sqlite:///mediscan.db"
SQLALCHEMY_TRACK_MODIFICATIONS = False

# Flask configuration
SECRET_KEY = os.environ.get("SECRET_KEY") or os.urandom(24)
MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # 25 MB max upload size
