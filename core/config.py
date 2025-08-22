import os
from dotenv import load_dotenv

# Load .env file
load_dotenv()

class Config:
    DB_SERVER = os.getenv("DB_SERVER", "localhost")
    DB_NAME = os.getenv("DB_NAME", "staging")
    DB_DRIVER = os.getenv("DB_DRIVER", "{ODBC Driver 17 for SQL Server}")
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "uploads")
    DEBUG = os.getenv("DEBUG", "True").lower() in ("true", "1", "yes")
