# services/master_service.py
from flask import Blueprint, request, jsonify
import os
import pandas as pd

from core.db import get_connection
from migrations.master.utils import load_file_master, MASTER_COLUMNS

master_bp = Blueprint("master", __name__)
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Mapping nama kolom dari DF -> kolom di DB
DB_COLUMN_MAP = {
    "status": "status",
    "remark": "remark",
    "id_unit": "id_unit",
    "nama_operator": "nama_operator",
    "jabatan": "jabatan",
    "nik": "nik",
    "kode_activity": "kode_activity",
    "type": "tipe",  # ganti ke "type" jika kolom DB-mu memang [type]
}

TABLE_NAME = "master_data"
TABLE_SCHEMA = "dbo"

def _get_existing_columns(cur, table=TABLE_NAME, schema=TABLE_SCHEMA):
    cur.execute("""
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ?
    """, (schema, table))
    return {row[0] for row in cur.fetchall()}

@master_bp.route("/upload", methods=["POST"])
def upload_master():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    f = request.files["file"]
    path = os.path.join(UPLOAD_FOLDER, f.filename)
    f.save(path)

    try:
        # 1) Baca file Excel/CSV
        df = load_file_master(path)

        # 2) Map nama kolom DF -> kolom DB
        df_db = df.rename(columns=DB_COLUMN_MAP).copy()

        # 3) Drop kolom duplikat
        df_db = df_db.loc[:, ~pd.Index(df_db.columns).duplicated(keep="first")]

        # 4) Filter hanya kolom yg ada di tabel DB
        conn = get_connection()
        cur = conn.cursor()
        existing = _get_existing_columns(cur, table=TABLE_NAME, schema=TABLE_SCHEMA)

        use_cols = [c for c in df_db.columns if c in existing]
        if not use_cols:
            conn.close()
            return jsonify({"error": "Tidak ada kolom DF yang cocok dengan kolom tabel DB."}), 400

        # 5) Reindex sesuai urutan & pastikan NaN -> None
        df_db = df_db.reindex(columns=use_cols)
        df_db = df_db.where(pd.notna(df_db), None)

        # 6) Build SQL
        col_list = [f"[{c}]" for c in use_cols]
        placeholders = ", ".join(["?"] * len(use_cols))
        full_table = f"{TABLE_SCHEMA}.{TABLE_NAME}"
        sql = f"INSERT INTO {full_table} ({','.join(col_list)}) VALUES ({placeholders})"

        # 7) Insert
        inserted = 0
        for _, row in df_db.iterrows():
            params = [None if (isinstance(v, str) and v.strip() == "") else v for v in row]
            cur.execute(sql, tuple(params))
            inserted += 1

        conn.commit()
        conn.close()
        return jsonify({
            "message": "Master Data inserted successfully",
            "rows": inserted,
            "used_columns": use_cols,
            "preview": df_db.head(3).to_dict(orient="records")
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500
