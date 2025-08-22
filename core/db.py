import pyodbc
from core.config import Config

def get_connection():
    conn = pyodbc.connect(
        f"DRIVER={Config.DB_DRIVER};"
        f"SERVER={Config.DB_SERVER};"
        f"DATABASE={Config.DB_NAME};"
        f"Trusted_Connection=yes;"
    )
    return conn
